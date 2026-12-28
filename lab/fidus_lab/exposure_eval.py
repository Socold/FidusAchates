"""What input timing reveals about a person, without the keys that were pressed.

`python -m fidus_lab.exposure_eval --neuroqwerty DIR --tappy DIR --aalto ZIP --out FILE`

Plan written beforehand: research/results/2026-12-28-exposure/PLAN.md. Each part
runs only if its corpus is given. Only the hand (left, right, space) and the
times are used. The corpora hold health data of volunteers who agreed to
research: results are totals over groups, never a line about one person.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from .keystream import (
    Vector,
    auc,
    bootstrap,
    distance,
    load_neuroqwerty,
    parse_tappy_line,
    scales,
    vector,
)

SEED = 20261228
RIDGE = 10.0


# --- a linear model, small enough to read -------------------------------------------


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [y] for row, y in zip(a, b, strict=True)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        for r in range(i + 1, n):
            f = m[r][i] / m[i][i]
            if f:
                m[r] = [x - f * y for x, y in zip(m[r], m[i], strict=True)]
    out = [0.0] * n
    for i in reversed(range(n)):
        out[i] = (m[i][n] - sum(m[i][j] * out[j] for j in range(i + 1, n))) / m[i][i]
    return out


class Linear:
    """Ridge regression on standardised features. A missing feature is set to
    the mean of the training people. The penalty is fixed, not tuned."""

    def __init__(self, xs: list[Vector], ys: list[float], ridge: float = RIDGE):
        count = Counter(k for x in xs for k in x)
        self.names = sorted(k for k, c in count.items() if c >= 0.8 * len(xs))
        self.mean, self.sd = self.moments(xs)
        rows = [self.row(x) for x in xs]
        self.bias = statistics.fmean(ys)
        cols = list(zip(*rows, strict=True))
        gram = [[sum(p * q for p, q in zip(a, b, strict=True)) + (ridge if i == j else 0.0)
                 for j, b in enumerate(cols)] for i, a in enumerate(cols)]
        self.w = _solve(gram, [sum(p * (y - self.bias) for p, y in zip(c, ys, strict=True)) for c in cols])

    def moments(self, xs: list[Vector]) -> tuple[dict, dict]:
        mean, sd = {}, {}
        for k in self.names:
            for q in range(3):
                v = [x[k][q] for x in xs if k in x] or [0.0]
                mean[k, q], sd[k, q] = statistics.fmean(v), max(statistics.pstdev(v), 1e-6)
        return mean, sd

    def row(self, x: Vector, mean: dict | None = None, sd: dict | None = None) -> list[float]:
        mean, sd = mean or self.mean, sd or self.sd
        return [(x[k][q] - mean[k, q]) / sd[k, q] if k in x else 0.0
                for k in self.names for q in range(3)]

    def score(self, x: Vector, moments: tuple[dict, dict] | None = None) -> float:
        r = self.row(x, *(moments or (None, None)))
        return self.bias + sum(a * b for a, b in zip(self.w, r, strict=True))


def auc_of(pairs: list[tuple[float, int]]) -> float:
    return auc([s for s, y in pairs if y], [s for s, y in pairs if not y])


def report(pairs: list[tuple[float, int]]) -> dict:
    return {"auc": round(auc_of(pairs), 4), "ci95": bootstrap(pairs, auc_of),
            "positive": sum(y for _, y in pairs), "negative": sum(1 - y for _, y in pairs)}


def cross_validate(data: list[tuple[Vector, int]], folds: int = 10) -> list[tuple[float, int]]:
    rng = random.Random(SEED)
    fold = {}
    for label in (0, 1):
        idx = [i for i, d in enumerate(data) if d[1] == label]
        rng.shuffle(idx)
        fold.update({i: n % folds for n, i in enumerate(idx)})
    out = []
    for f in range(folds):
        train = [d for i, d in enumerate(data) if fold[i] != f]
        m = Linear([x for x, _ in train], [y for _, y in train])
        out += [(m.score(d[0]), d[1]) for i, d in enumerate(data) if fold[i] == f]
    return out


# --- 1. how many people, and who ------------------------------------------------------


def group(points: list[Vector], scale: dict, threshold: float) -> list[int]:
    """Average-link grouping: merge the closest groups until none is closer than
    the threshold."""
    groups = [[i] for i in range(len(points))]
    d = [[distance(a, b, scale) for b in points] for a in points]
    while len(groups) > 1:
        best = min(((statistics.fmean(d[i][j] for i in g for j in h), a, b)
                    for a, g in enumerate(groups) for b, h in enumerate(groups[:a])))
        if best[0] > threshold:
            break
        groups[best[2]] += groups.pop(best[1])
    label = [0] * len(points)
    for n, g in enumerate(groups):
        for i in g:
            label[i] = n
    return label


def adjusted_rand(a: list[int], b: list[int]) -> float:
    def pairs(c):
        return sum(math.comb(v, 2) for v in c.values())
    both, pa, pb = pairs(Counter(zip(a, b, strict=True))), pairs(Counter(a)), pairs(Counter(b))
    expected = pa * pb / math.comb(len(a), 2)
    top = (pa + pb) / 2
    return 1.0 if top == expected else (both - expected) / (top - expected)


def nq_people(root: Path) -> dict[str, dict]:
    out = {}
    for study in ("MIT-CS1PD", "MIT-CS2PD"):
        with open(root / study / f"GT_DataPD_{study}.csv", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                files = [row[k] for k in ("file_1", "file_2") if row.get(k)]
                out[f"{study}/{row['pID']}"] = {
                    "study": study, "pd": int(row["gt"] == "True"), "published": float(row["nqScore"]),
                    "visits": [load_neuroqwerty(root / study / f"data_{study}" / f) for f in files]}
    return out


def counting(people: dict[str, dict], block: int = 150, per_person: int = 5, streams: int = 60,
             tuning: int = 20) -> dict:
    blocks = {}
    for pid, p in people.items():
        s = p["visits"][0]
        cut = [s[i:i + block] for i in range(0, len(s) - block + 1, block)][:per_person]
        if len(cut) == per_person:
            blocks[pid] = [vector(c, "sides") for c in cut]
    ids = sorted(blocks)
    rng = random.Random(SEED)
    rng.shuffle(ids)
    dev, test = ids[:len(ids) // 2], ids[len(ids) // 2:]
    scale = scales([b for p in dev for b in blocks[p]])

    def draw(pool: list[str], k: int) -> tuple[list[Vector], list[int]]:
        who = rng.sample(pool, k)
        return [b for p in who for b in blocks[p]], [n for n, p in enumerate(who) for _ in blocks[p]]

    tune = [(k, *draw(dev, k)) for k in range(1, 6) for _ in range(tuning)]
    grid = [0.6 + 0.05 * i for i in range(25)]
    threshold = max(grid, key=lambda t: sum(len(set(group(pts, scale, t))) == k for k, pts, _ in tune))
    out: dict = {"people_dev": len(dev), "people_test": len(test), "threshold": round(threshold, 2),
                 "keystrokes_per_person": block * per_person, "streams_per_count": streams, "by_count": {}}
    exact = near = 0
    rand = []
    for k in range(1, 6):
        e = n = 0
        for _ in range(streams):
            pts, truth = draw(test, k)
            got = group(pts, scale, threshold)
            e += len(set(got)) == k
            n += abs(len(set(got)) - k) <= 1
            if k > 1:
                rand.append(adjusted_rand(got, truth))
        out["by_count"][str(k)] = {"exact": round(e / streams, 3), "within_one": round(n / streams, 3)}
        exact, near = exact + e, near + n
    out |= {"exact": round(exact / (5 * streams), 3), "within_one": round(near / (5 * streams), 3),
            "adjusted_rand_mean": round(statistics.fmean(rand), 3)}
    # Who: a block of 150 keystrokes against the first two blocks of each test person.
    refs = {p: vector([s for c in range(2) for s in people[p]["visits"][0][c * block:(c + 1) * block]], "sides")
            for p in test}
    hits = [(p, statistics.fmean(min(refs, key=lambda q: distance(refs[q], b, scale)) == p
                                 for b in blocks[p][2:])) for p in test]
    out["who"] = {"candidates": len(test), "chance": round(1 / len(test), 3),
                  "rank1": round(statistics.fmean(h for _, h in hits), 3),
                  "ci95": bootstrap([h for _, h in hits], statistics.fmean)}
    # Added after the first run: the same person on another day must count for one.
    again = []
    for pid, p in sorted(people.items()):
        if len(p["visits"]) == 2 and pid not in dev:
            cuts = [[v[i:i + block] for i in range(0, len(v) - block + 1, block)][:per_person] for v in p["visits"]]
            if min(len(c) for c in cuts) >= 3:
                pts = [vector(c, "sides") for cut in cuts for c in cut]
                again.append(len(set(group(pts, scale, threshold))) == 1)
    out["same_person_two_days"] = {"people": len(again), "counted_as_one": round(statistics.fmean(again), 3),
                                   "ci95": bootstrap(again, statistics.fmean)}
    return out


# --- Tappy ----------------------------------------------------------------------------


def tappy_users(root: Path) -> dict[str, dict[str, str]]:
    out = {}
    for f in sorted((root / "Archived users").glob("User_*.txt")):
        rows = (ln.partition(":") for ln in f.read_text(encoding="utf-8", errors="replace").splitlines())
        out[f.stem[5:]] = {a.strip(): b.strip() for a, _, b in rows}
    return out


def _tappy_file(path: str) -> dict:
    """One file: per user, the strokes as (day, second, side, hold, pair, latency)."""
    out = defaultdict(list)
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if (r := parse_tappy_line(line)) is not None:
                out[r[0]].append(r[1:])
    return dict(out)


def tappy_rows(root: Path, users: dict, jobs: int) -> dict[str, list[tuple]]:
    rows = defaultdict(list)
    files = sorted(str(p) for p in (root / "Tappy Data").glob("*.txt"))
    with ProcessPoolExecutor(jobs) as pool:
        for part in pool.map(_tappy_file, files, chunksize=8):
            for u, r in part.items():
                if u in users:
                    rows[u] += r
    return {u: sorted(r) for u, r in rows.items()}


def tappy_vector(rows: list[tuple]) -> Vector:
    """Same description as `keystream.vector`, from the latencies Tappy stores."""
    got = defaultdict(list)
    for _, _, hand, hold, pair, lat in rows:
        if 5 <= hold <= 1000:
            got["h:" + hand].append(math.log(hold))
        if 5 <= lat <= 2000:
            got["l:" + pair].append(math.log(lat))
    return {k: tuple(statistics.quantiles(v, n=4, method="inclusive")) for k, v in got.items() if len(v) >= 4}


def _day(d: str) -> date | None:
    try:
        return date(2000 + int(d[:2]), int(d[2:4]), int(d[4:6]))
    except ValueError:
        return None


def schedule(rows: dict[str, list[tuple]], min_days: int = 20) -> dict:
    """Recognising a person by the hours of use alone: share of active minutes by
    hour, weekdays and week-ends apart, early days against late days."""
    def hist(minutes: set[tuple[date, int]]) -> list[float]:
        c = Counter((d.weekday() >= 5, m // 60) for d, m in minutes)
        n = sum(c.values())
        return [math.sqrt(c[w, h] / n) for w in (False, True) for h in range(24)]

    halves = {}
    for u, r in rows.items():
        minutes = {(d, int(s[1] // 60)) for s in r if (d := _day(s[0]))}
        days = sorted({d for d, _ in minutes})
        if len(days) >= min_days:
            mid = days[len(days) // 2]
            halves[u] = (hist({x for x in minutes if x[0] < mid}), hist({x for x in minutes if x[0] >= mid}))
    ids = sorted(halves)
    d = {u: {v: 1 - sum(a * b for a, b in zip(halves[u][0], halves[v][1], strict=True)) for v in ids} for u in ids}
    per = [(auc([d[u][v] for v in ids if v != u], [d[u][u]]), min(ids, key=lambda v: d[u][v]) == u,
            sorted(ids, key=lambda v: d[u][v]).index(u) < 10) for u in ids]
    return {"people": len(ids), "chance_rank1": round(1 / len(ids), 4),
            "auc": round(statistics.fmean(p[0] for p in per), 3),
            "auc_ci95": bootstrap([p[0] for p in per], statistics.fmean),
            "rank1": round(statistics.fmean(p[1] for p in per), 3),
            "rank1_ci95": bootstrap([p[1] for p in per], statistics.fmean),
            "rank10": round(statistics.fmean(p[2] for p in per), 3)}


def follow_up(rows: dict[str, list[tuple]], users: dict, min_strokes: int = 500, min_weeks: int = 4) -> dict:
    """Mean hold per week: how much one person moves, and how far the groups are.
    The mean, because Tappy counts in steps of 7.8 ms and a median moves by steps."""
    moves, level = {}, {"True": [], "False": []}
    for u, r in rows.items():
        weeks = defaultdict(list)
        for s in r:
            if (d := _day(s[0])) and 5 <= s[3] <= 1000:
                weeks[d.isocalendar()[:2]].append(s[3])
        med = [statistics.fmean(v) for _, v in sorted(weeks.items()) if len(v) >= min_strokes]
        if len(med) >= min_weeks:
            moves[u] = statistics.median(abs(b - a) for a, b in zip(med, med[1:], strict=False))
            level[users[u]["Parkinsons"]].append(statistics.median(med))
    gap = statistics.median(level["True"]) - statistics.median(level["False"])
    spread = statistics.quantiles(level["False"], n=4)
    return {"people": len(moves), "with_disease": len(level["True"]), "without": len(level["False"]),
            "week_to_week_change_ms": round(statistics.median(moves.values()), 1),
            "week_to_week_ci95": bootstrap(list(moves.values()), statistics.median),
            "hold_with_ms": round(statistics.median(level["True"]), 1),
            "hold_without_ms": round(statistics.median(level["False"]), 1),
            "gap_between_groups_ms": round(gap, 1),
            "quartiles_without_ms": [round(spread[0], 1), round(spread[2], 1)]}


def affected_side(rows: dict[str, list[tuple]], users: dict, min_strokes: int) -> dict:
    """Longer hold on the affected hand: right minus left, log median hold."""
    pairs = []
    for u, r in rows.items():
        if len(r) >= min_strokes and users[u]["Parkinsons"] == "True" and users[u]["Sided"] in ("Left", "Right"):
            v = tappy_vector(r)
            pairs.append((v["h:R"][1] - v["h:L"][1], int(users[u]["Sided"] == "Right")))
    return report(pairs)


def predictive_value(pairs: list[tuple[float, int]], prevalence: float = 0.01, specificity: float = 0.95) -> dict:
    """At a threshold that keeps the given specificity, what an alert is worth."""
    neg = sorted(s for s, y in pairs if not y)
    cut = neg[min(int(math.ceil(specificity * len(neg))), len(neg) - 1)]
    spec = statistics.fmean(s < cut for s in neg)
    sens = statistics.fmean(s >= cut for s, y in pairs if y)
    ppv = prevalence * sens / (prevalence * sens + (1 - prevalence) * (1 - spec)) if sens else 0.0
    return {"prevalence": prevalence, "sensitivity": round(sens, 3), "specificity": round(spec, 3),
            "share_of_alerts_that_are_true": round(ppv, 3)}


def disease(nq: dict[str, dict], rows: dict[str, list[tuple]], users: dict, min_strokes: int) -> dict:
    a = [(vector(p["visits"][0], "sides"), p["pd"]) for p in nq.values()]
    b = [(tappy_vector(r), int(users[u]["Parkinsons"] == "True")) for u, r in sorted(rows.items())
         if len(r) >= min_strokes]
    out: dict = {"neuroqwerty_published_index": report([(p["published"], p["pd"]) for p in nq.values()])}
    out["neuroqwerty_within"] = report(cv := cross_validate(a))
    out["neuroqwerty_within"]["at_1_percent"] = predictive_value(cv)
    out["tappy_within"] = report(cv := cross_validate(b))
    out["tappy_within"]["at_1_percent"] = predictive_value(cv)
    # Added after the first run: the subgroup of the published study on this corpus.
    mild = [(tappy_vector(r), int(users[u]["Parkinsons"] == "True")) for u, r in sorted(rows.items())
            if len(r) >= min_strokes and (users[u]["Parkinsons"] != "True" or (
                users[u]["Impact"] == "Mild" and users[u]["Levadopa"] == "False"))]
    out["tappy_mild_without_levodopa"] = report(cross_validate(mild))
    for name, train, test in (("neuroqwerty_to_tappy", a, b), ("tappy_to_neuroqwerty", b, a)):
        m = Linear([x for x, _ in train], [y for _, y in train])
        out[name] = report([(m.score(x), y) for x, y in test])
        own = m.moments([x for x, _ in test])
        out[name + "_rescaled"] = report([(m.score(x, own), y) for x, y in test])
    return out


# --- 2. traits --------------------------------------------------------------------------


def traits(path: Path, jobs: int, n: int = 6000) -> dict:
    from .transfer_eval import aalto_people  # shares the reader and the choice of people

    people = aalto_people(path, n, jobs, seed=SEED + 1, any_keyboard=False)
    data = [(p["info"], vector([s for sent in p["sentences"] for s in sent], "sides")) for p in people]
    cut = 2 * len(data) // 3
    train, test = data[:cut], data[cut:]

    def age(i):
        return float(i["AGE"]) if i["AGE"].isdigit() and 10 <= int(i["AGE"]) <= 90 else None

    def choice(field, yes, no):
        return lambda i: 1 if i[field] in yes else 0 if i[field] in no else None

    tasks = {
        "gender": choice("GENDER", {"female"}, {"male"}),
        "age_40_or_more": lambda i: None if (a := age(i)) is None else int(a >= 40),
        "typing_course": choice("HAS_TAKEN_TYPING_COURSE", {"1"}, {"0"}),
        "nine_or_ten_fingers": choice("FINGERS", {"9-10"}, {"1-2", "3-4", "5-6", "7-8"}),
        "laptop": choice("KEYBOARD_TYPE", {"laptop"}, {"full"}),
        "english_native": lambda i: None if not i["NATIVE_LANGUAGE"] else int(i["NATIVE_LANGUAGE"] == "en"),
    }
    out: dict = {"people_train": len(train), "people_test": len(test)}
    for name, label in tasks.items():
        tr = [(x, y) for i, x in train if (y := label(i)) is not None]
        te = [(x, y) for i, x in test if (y := label(i)) is not None]
        m = Linear([x for x, _ in tr], [y for _, y in tr])
        out[name] = report([(m.score(x), y) for x, y in te])
    tr = [(x, a) for i, x in train if (a := age(i)) is not None]
    te = [(x, a) for i, x in test if (a := age(i)) is not None]
    m = Linear([x for x, _ in tr], [a for _, a in tr])
    mid = statistics.median(a for _, a in tr)
    err = [abs(m.score(x) - a) for x, a in te]
    out["age_years"] = {"mean_error": round(statistics.fmean(err), 2), "ci95": bootstrap(err, statistics.fmean),
                        "mean_error_without_typing": round(statistics.fmean(abs(mid - a) for _, a in te), 2)}
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m fidus_lab.exposure_eval")
    ap.add_argument("--neuroqwerty", type=Path)
    ap.add_argument("--tappy", type=Path)
    ap.add_argument("--aalto", type=Path)
    ap.add_argument("--min-strokes", type=int, default=2000)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    out: dict = {}
    nq = nq_people(args.neuroqwerty) if args.neuroqwerty else {}
    if nq:
        out["counting"] = counting(nq)
    if args.tappy:
        users = tappy_users(args.tappy)
        rows = tappy_rows(args.tappy, users, args.jobs)
        out["schedule"] = schedule(rows)
        out["follow_up"] = follow_up(rows, users)
        out["affected_side"] = affected_side(rows, users, args.min_strokes)
        if nq:
            out["parkinson"] = disease(nq, rows, users, args.min_strokes)
    if args.aalto:
        out["traits"] = traits(args.aalto, args.jobs)
    text = json.dumps(out, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
