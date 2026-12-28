"""What removing content costs, and whether a model travels between devices.

`python -m fidus_lab.transfer_eval --aalto ZIP --neuroqwerty DIR --sapimouse DIR --balabit DIR --out FILE`

Plan written beforehand: research/results/2026-12-28-transfer/PLAN.md. Mixing
corpora is what the evaluation protocol forbids for measuring a detector; here
the mix is the subject, to measure how much it distorts.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import random
import statistics
import sys
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from .corpus import balabit_sessions, load_balabit_labels
from .exposure_eval import nq_people
from .keystream import LEVELS, Vector, auc, bootstrap, distance, parse_aalto, scales, vector

SEED = 20261228
DRAWS = 2000
Trial = tuple[list[float], list[float]]  # one person: genuine distances, impostor distances


def _crossing(rows: list[tuple[float, int, bool]], w: list[int]) -> float:
    ng = sum(w[p] for _, p, g in rows if g)
    ni = sum(w[p] for _, p, g in rows if not g)
    fr, fa, gap, best = ng, 0, 2.0, 0.5
    for _, p, g in rows:  # threshold just above this distance: accepted
        if g:
            fr -= w[p]
        else:
            fa += w[p]
        if abs(d := fr / ng - fa / ni) < gap:
            gap, best = abs(d), (fr / ng + fa / ni) / 2
        elif d < 0:
            break
    return best


def eer(trials: list[Trial], draws: int = DRAWS) -> dict:
    """Pooled equal error rate, interval over people."""
    rows = sorted([(x, n, True) for n, t in enumerate(trials) for x in t[0] if math.isfinite(x)]
                  + [(x, n, False) for n, t in enumerate(trials) for x in t[1] if math.isfinite(x)])
    rng, n = random.Random(SEED), len(trials)
    vals = []
    for _ in range(draws):
        w = [0] * n
        for i in rng.choices(range(n), k=n):
            w[i] += 1
        vals.append(_crossing(rows, w))
    vals.sort()
    return {"eer": round(_crossing(rows, [1] * n), 4), "people": n,
            "ci95": [round(vals[int(0.025 * draws)], 4), round(vals[int(0.975 * draws) - 1], 4)]}


def rank1(better: list[int], n: int, gallery: int) -> float:
    """Expected rank-1 rate in a random gallery of the given size, from the
    number of the n - 1 others that beat the right person for each probe."""
    def none_drawn(b: int) -> float:
        p = 1.0
        for i in range(gallery - 1):
            p *= max(0, n - 1 - b - i) / (n - 1 - i)
        return p
    return statistics.fmean(none_drawn(b) for b in better)


# --- Aalto --------------------------------------------------------------------------


def _read(path: Path, names: list[tuple[str, dict]]) -> list[dict]:
    out = []
    with zipfile.ZipFile(path) as z:
        for name, info in names:
            sent = parse_aalto(z.read(name).decode("utf-8", errors="replace"))
            if len(sent) == 15:
                out.append({"info": info, "sentences": sent})
    return out


def aalto_people(path: Path, n: int, jobs: int, seed: int = SEED, any_keyboard: bool = True) -> list[dict]:
    """n people drawn at random among those with a physical QWERTY keyboard."""
    with zipfile.ZipFile(path) as z:
        files = {Path(x).name: x for x in z.namelist()}
        meta = z.read(files["metadata_participants.txt"]).decode("utf-8", errors="replace")
    rows = [r for r in csv.DictReader(io.StringIO(meta.replace("\r", "")), delimiter="\t", quoting=csv.QUOTE_NONE)
            if r["LAYOUT"] == "qwerty" and r["KEYBOARD_TYPE"] in ("full", "laptop")
            and f"{r['PARTICIPANT_ID']}_keystrokes.txt" in files]
    rows.sort(key=lambda r: int(r["PARTICIPANT_ID"]))
    rows = random.Random(seed).sample(rows, min(len(rows), n + n // 10))
    names = [(files[f"{r['PARTICIPANT_ID']}_keystrokes.txt"], r) for r in rows]
    with ProcessPoolExecutor(jobs) as pool:
        parts = pool.map(partial(_read, path), [names[i::jobs * 4] for i in range(jobs * 4)])
        people = [p for part in parts for p in part]
    people.sort(key=lambda p: int(p["info"]["PARTICIPANT_ID"]))
    random.Random(seed).shuffle(people)
    return people[:n]


def _row(own: list[Vector], cohort: list[Vector], scale: dict, probe: Vector) -> tuple[list[float], list[float]]:
    return ([distance(o, probe, scale) for o in own], sorted(distance(c, probe, scale) for c in cohort)[:5])


def _aalto_level(people: list[dict], level: str, n_test: int, n_dev: int, n_cohort: int) -> dict:
    """Everything for one level. The people are cut in test, development and
    cohorts that never overlap."""
    enrol = [vector([s for x in p["sentences"][:10] for s in x], level) for p in people]
    kind = [p["info"]["KEYBOARD_TYPE"] for p in people]
    scale = scales(enrol[n_test:n_test + n_dev])
    rest = range(n_test + n_dev, len(people))
    cohorts = {k: [enrol[i] for i in rest if kind[i] == k][:n_cohort] for k in ("full", "laptop")}
    rng = random.Random(SEED)
    better, base, trials = [], [], defaultdict(list)
    for t in range(n_test):
        probe = vector([s for x in people[t]["sentences"][10:] for s in x], level)
        row, _ = _row(enrol[:n_test], [], scale, probe)
        better.append(sum(d < row[t] for i, d in enumerate(row) if i != t))
        same = [i for i in range(n_test) if i != t and kind[i] == kind[t]]
        other = [i for i in range(n_test) if kind[i] != kind[t]]
        pick = {"same": rng.sample(same, 20), "other": rng.sample(other, 20)}
        base.append(([row[t]], [row[i] for i in rng.sample([i for i in range(n_test) if i != t], 20)]))
        for k, ids in pick.items():
            trials["impostors_" + k].append(([row[t]], [row[i] for i in ids]))
        # Cohort: the distance to me, less the distance to the closest reference people.
        for k, name in (("same", kind[t]), ("other", "laptop" if kind[t] == "full" else "full")):
            near = statistics.fmean(_row([], cohorts[name], scale, probe)[1])
            trials["cohort_" + k].append(([row[t] - near], [row[i] - near for i in pick["same"]]))
    return {"level": level, "features": len(scale), "all": eer(base),
            "rank1": {str(g): round(rank1(better, n_test, g), 4) for g in sorted({min(10, n_test), min(100, n_test), n_test})},
            **{k: eer(v) for k, v in trials.items()}}


def _joined(ref: list[dict], probe: list[dict], dev: list[dict]) -> list[list[float]]:
    """Added after the first run. The keys alone are thinly spread over a few
    sentences, so the fair question is whether they add to the hands: both
    distances, each divided by its usual size between development people."""
    out = [[0.0] * len(ref) for _ in probe]
    for level in ("sides", "keys"):
        sc = scales([v[level] for v in dev])
        usual = statistics.median(d for i, a in enumerate(dev[:40]) for b in dev[:i]
                                  if math.isfinite(d := distance(a[level], b[level], sc)))
        for n, p in enumerate(probe):
            for m, q in enumerate(ref):
                d = distance(q[level], p[level], sc)
                out[n][m] += d / usual if math.isfinite(d) else 1.0
    return out


def _aalto_joined(people: list[dict], n_test: int, n_dev: int) -> dict:
    def both(p, part):
        return {k: vector([s for x in p["sentences"][part] for s in x], k) for k in ("sides", "keys")}
    ref = [both(p, slice(0, 10)) for p in people[:n_test + n_dev]]
    rows = _joined(ref[:n_test], [both(p, slice(10, 15)) for p in people[:n_test]], ref[n_test:])
    rng = random.Random(SEED)
    trials = [([row[t]], [row[i] for i in rng.sample([i for i in range(n_test) if i != t], 20)]) for t, row in enumerate(rows)]
    better = [sum(d < row[t] for i, d in enumerate(row) if i != t) for t, row in enumerate(rows)]
    return {"all": eer(trials), "rank1": {str(g): round(rank1(better, n_test, g), 4)
                                          for g in sorted({min(10, n_test), min(100, n_test), n_test})}}


def run_aalto(path: Path, jobs: int, n_test: int = 1000, n_dev: int = 300, n_cohort: int = 150) -> dict:
    people = aalto_people(path, n_test + n_dev + 5 * n_cohort, jobs)
    kinds = [p["info"]["KEYBOARD_TYPE"] for p in people[:n_test]]
    with ProcessPoolExecutor(min(jobs, 5)) as pool:
        joined = pool.submit(_aalto_joined, people, n_test, n_dev)
        levels = list(pool.map(partial(_aalto_level, people, n_test=n_test, n_dev=n_dev, n_cohort=n_cohort), LEVELS))
    return {"people_test": n_test, "laptop": kinds.count("laptop"), "full": kinds.count("full"),
            "levels": {x.pop("level"): x for x in levels}, "sides_and_keys": joined.result()}


# --- same laptop ------------------------------------------------------------------------


def run_same_laptop(root: Path) -> dict:
    people = nq_people(root)
    twice = sorted(p for p, d in people.items() if len(d["visits"]) == 2)
    dev = [d["visits"][0] for p, d in sorted(people.items()) if len(d["visits"]) == 1]
    out: dict = {"people": len(twice), "people_dev": len(dev)}
    for level in LEVELS:
        scale = scales([vector(v, level) for v in dev])
        res = {}
        for name in ("same_day", "other_day"):
            ref, probe = {}, {}
            for p in twice:
                one, two = people[p]["visits"]
                half = len(one) // 2
                # Same amount of typing on both sides, so that only the day changes.
                ref[p] = vector(one[:half], level)
                probe[p] = vector(one[half:] if name == "same_day" else two[:half], level)
            trials = [([distance(ref[p], probe[p], scale)], [distance(ref[p], probe[q], scale) for q in twice if q != p])
                      for p in twice]
            hits = [min(twice, key=lambda q, p=p: distance(ref[q], probe[p], scale)) == p for p in twice]
            res[name] = eer(trials) | {"rank1": round(statistics.fmean(hits), 3),
                                       "rank1_ci95": bootstrap(hits, statistics.fmean)}
        out[level] = res

    def both(strokes):
        return {k: vector(strokes, k) for k in ("sides", "keys")}
    firsts = [people[p]["visits"][0] for p in twice]
    rows = _joined([both(v[:len(v) // 2]) for v in firsts],
                   [both(people[p]["visits"][1][:len(v) // 2]) for p, v in zip(twice, firsts, strict=True)],
                   [both(v) for v in dev])
    out["sides_and_keys"] = {"other_day": eer([([r[i]], r[:i] + r[i + 1:]) for i, r in enumerate(rows)])
                             | {"rank1": round(statistics.fmean(min(r) == r[i] for i, r in enumerate(rows)), 3)}}
    return out


# --- pointer --------------------------------------------------------------------------------

# What a gesture owes mostly to the mouse and the capture, and mostly to the hand.
DEVICE = ("interval", "speed", "length")
GESTURE = ("duration", "straightness", "click", "pause")


def pointer_rows(path: str | Path) -> list[tuple[float, str, float, float]]:
    """(ms, state, x, y) of a session, in either format."""
    out = []
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        seconds = "record timestamp" in (reader.fieldnames or [])
        for r in reader:
            try:
                out.append((float(r["client timestamp"]) * (1000 if seconds else 1), r["state"], float(r["x"]), float(r["y"])))
            except (TypeError, ValueError):
                continue
    return out


def pointer_vector(rows: list[tuple[float, str, float, float]]) -> Vector:
    got = defaultdict(list)
    move: list[tuple[float, float, float]] = []

    def close() -> None:
        if len(move) >= 6 and move[-1][0] - move[0][0] >= 50:
            steps = [math.dist(a[1:], b[1:]) for a, b in zip(move, move[1:], strict=False)]
            path, span = sum(steps), move[-1][0] - move[0][0]
            if path >= 20:
                got["interval"].append(math.log(max(1.0, statistics.median(
                    b[0] - a[0] for a, b in zip(move, move[1:], strict=False)))))
                got["speed"].append(math.log(path / span))
                got["length"].append(math.log(path))
                got["duration"].append(math.log(span))
                got["straightness"].append(math.dist(move[0][1:], move[-1][1:]) / path)
        move.clear()

    down = None
    for t, state, x, y in rows:
        if state in ("Move", "Drag"):
            if move and t - move[-1][0] > 300:
                close()
            move.append((t, x, y))
        elif state == "Pressed":
            if move and 1 <= t - move[-1][0] <= 3000:
                got["pause"].append(math.log(t - move[-1][0]))
            close()
            down = t
        elif state == "Released" and down is not None:
            if 5 <= t - down <= 1000:
                got["click"].append(math.log(t - down))
            down = None
    close()
    return {k: tuple(statistics.quantiles(v, n=4, method="inclusive")) for k, v in got.items() if len(v) >= 4}


def _keep(v: Vector, names: tuple[str, ...]) -> Vector:
    return {k: v[k] for k in names if k in v}


def run_pointer(sapi: Path, balabit: Path, jobs: int) -> dict:
    users = sorted((d for d in sapi.iterdir() if d.is_dir()), key=lambda d: int(d.name[4:]))
    pairs = [(sorted(d.glob("*_3min.csv")), sorted(d.glob("*_1min.csv"))) for d in users]
    pairs = [(a[0], b[0]) for a, b in pairs if a and b]
    labels = load_balabit_labels(str(balabit / "public_labels.csv"))
    train = balabit_sessions(str(balabit), "training")
    test = {u: [p for p in ps if labels.get(Path(p).name) is False] for u, ps in balabit_sessions(str(balabit), "test").items()}
    with ProcessPoolExecutor(jobs) as pool:
        load = partial(_vectors, pool)
        s_ref, s_probe = load([a for a, _ in pairs]), load([b for _, b in pairs])
        b_all = {u: load([ps])[0] for u, ps in sorted(train.items())}
        b_sessions = {u: load(ps) for u, ps in sorted(train.items())}
        b_probe = {u: load(ps) for u, ps in sorted(test.items())}
    order = list(range(len(pairs)))
    random.Random(SEED).shuffle(order)
    dev, held = order[:40], order[40:]
    b_flat = [v for vs in b_sessions.values() for v in vs]
    out: dict = {"sapimouse_people": len(held), "balabit_people": len(b_all)}
    out["corpus_recognised_auc"] = {
        k: round(max(a := auc([v[k][1] for v in s_ref if k in v], [v[k][1] for v in b_flat if k in v]), 1 - a), 3)
        for k in DEVICE + GESTURE}
    rng = random.Random(SEED)
    for label, names in (("all_signals", DEVICE + GESTURE), ("gesture_only", GESTURE)):
        ref, probe = [_keep(v, names) for v in s_ref], [_keep(v, names) for v in s_probe]
        bref = {u: _keep(v, names) for u, v in b_all.items()}
        bses = [_keep(v, names) for v in b_flat]
        bprobe = {u: [_keep(v, names) for v in vs] for u, vs in b_probe.items()}
        sc = scales([ref[i] for i in dev])
        res = defaultdict(list)
        for i in held:
            me = distance(ref[i], probe[i], sc)
            others = [j for j in held if j != i]
            res["impostors_same_corpus"].append(([me], [distance(ref[i], probe[j], sc) for j in others]))
            res["impostors_other_corpus"].append(([me], [distance(ref[i], v, sc) for v in rng.sample(bses, 40)]))
            for name, cohort in (("cohort_same_corpus", [ref[j] for j in dev]), ("cohort_other_corpus", bses)):
                def near(v, cohort=cohort, sc=sc):
                    return statistics.fmean(sorted(distance(c, v, sc) for c in cohort)[:5])
                res[name].append(([me - near(probe[i])],
                                  [distance(ref[i], probe[j], sc) - near(probe[j]) for j in others[::4]]))
        part = {"sapimouse": {k: eer(v) for k, v in res.items()}}
        bs = scales(bses)
        trials = {"impostors_same_corpus": [], "impostors_other_corpus": []}
        for u, vs in bprobe.items():
            me = [distance(bref[u], v, bs) for v in vs]
            trials["impostors_same_corpus"].append((me, [distance(bref[u], v, bs) for o, ws in bprobe.items() if o != u for v in ws]))
            trials["impostors_other_corpus"].append((me, [distance(bref[u], v, bs) for v in probe]))
        part["balabit"] = {k: eer(v) for k, v in trials.items()}
        out[label] = part
    return out


def _one(paths) -> Vector:
    paths = paths if isinstance(paths, list) else [paths]
    return pointer_vector([r for p in paths for r in pointer_rows(p)])


def _vectors(pool, items: list) -> list[Vector]:
    return list(pool.map(_one, items, chunksize=8))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m fidus_lab.transfer_eval")
    for name in ("aalto", "neuroqwerty", "sapimouse", "balabit", "out"):
        ap.add_argument(f"--{name}", type=Path)
    ap.add_argument("--jobs", type=int, default=6)
    args = ap.parse_args(argv)
    out: dict = {}
    if args.aalto:
        out["aalto"] = run_aalto(args.aalto, args.jobs)
    if args.neuroqwerty:
        out["same_laptop"] = run_same_laptop(args.neuroqwerty)
    if args.sapimouse and args.balabit:
        out["pointer"] = run_pointer(args.sapimouse, args.balabit, args.jobs)
    text = json.dumps(out, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
