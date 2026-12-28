"""How many other people a reference needs, and how long a mouse model lasts.

`python -m fidus_lab.long_run_eval --events dataset.csv --work DIR --out FILE`

Plan and decision rules written beforehand:
research/results/2026-12-28-long-run/PLAN.md. The corpus gives one line per
finished movement or click, not raw motion, so the signals are rebuilt from
those lines; the laws, bounds, pooling and CUSUM are the engine's.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import struct
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path

from .evidence import Cusum, deciban_from_logpdf
from .experts import PointerExpert
from .keystream import bootstrap
from .metrics import eer_exact
from .stats import Distribution, fit_best, wide_reference

SEED = 20261228
SIGNALS = ("click", "speed", "length", "delay")
SIZES = (1, 2, 3, 5, 10, 20, 50, 150)
DRAWS = 10
BUCKETS = 48
ENROL = 2000  # events
RUN = 30  # windows of a takeover
AGES = ((0, 7), (7, 28), (28, 91), (91, 182), (182, 365), (365, 10_000))
ROW = struct.Struct("<IdHHH")  # person, second, click ms, speed, length
CLAMP = PointerExpert().clamp_db
THRESHOLDS = (25.0, 35.0, 50.0, 70.0, 100.0, 140.0, 200.0, 280.0, 400.0)
RETENTION_DAYS = 30  # the program learns from what it still holds

Window = dict[str, list[int]]  # signal -> observations
Model = dict[str, Distribution]
Score = dict[str, tuple[float, int]]  # signal -> mean evidence, observations


# --- reading ----------------------------------------------------------------------


def parse_line(line: bytes) -> tuple[int, float, int, int, int] | None:
    """(person, second, click ms, speed, length); None for what is not a
    plausible click or movement."""
    p = line.rstrip().split(b";")
    if len(p) != 7 or not p[0].isdigit():
        return None
    try:
        h, m, s = p[6].split(b":")
        t = date.fromisoformat(p[5].decode()).toordinal() * 86400 + int(h) * 3600 + int(m) * 60 + float(s)
        if p[1] != b"NULL":
            click = int(p[1])
            return (int(p[0]), t, click, 0, 0) if 5 <= click <= 5000 else None
        length, speed = int(p[3]), int(p[4])
    except ValueError:
        return None
    return (int(p[0]), t, 0, speed, length) if 1 <= speed <= 20_000 and 1 <= length <= 20_000 else None


def _split(path: str, work: str, job: tuple[int, int, int]) -> None:
    n, lo, hi = job
    out = [bytearray() for _ in range(BUCKETS)]
    with open(path, "rb") as fh:
        if lo:
            fh.seek(lo - 1)
            fh.readline()  # the line in progress belongs to the previous part
        while fh.tell() < hi and (line := fh.readline()):
            if (r := parse_line(line)) is not None:
                out[r[0] % BUCKETS] += ROW.pack(*r)
    for b, data in enumerate(out):
        with open(os.path.join(work, f"{b}-{n}.bin"), "wb") as fh:
            fh.write(data)


def windows_of(events: list[tuple[float, int, int, int]], max_s: float = 60.0, gap_s: float = 30.0,
               min_obs: int = 4) -> list[tuple[float, float, Window]]:
    """(start, seconds, observations) of each window of activity."""
    out: list[tuple[float, float, Window]] = []
    cur: Window = defaultdict(list)
    start = last = None

    def close() -> None:
        if start is not None and sum(map(len, cur.values())) >= min_obs:
            out.append((start, max(1.0, last - start), dict(cur)))

    for t, click, speed, length in events:
        if start is None or t - last > gap_s or t - start > max_s:
            close()
            cur, start = defaultdict(list), t
        elif t > last:
            cur["delay"].append(max(1, round((t - last) * 1000)))
        if click:
            cur["click"].append(click)
        else:
            cur["speed"].append(speed)
            cur["length"].append(length)
        last = t
    close()
    return out


def _even(items: list, n: int) -> list:
    return items if len(items) <= n else [items[i * len(items) // n] for i in range(n)]


def fit(windows: list[Window], cap: int = 600) -> Model:
    """The engine's law for each signal, on at most `cap` observations taken
    evenly, so that every model has the same weight of data."""
    model = {}
    for s in SIGNALS:
        v = _even([x for w in windows for x in w.get(s, ())], cap)
        if len(v) >= 20:
            model[s] = fit_best([float(x) for x in v])
    return model


def _people(work: str, bucket: int) -> list[dict]:
    """The people of one bucket who meet the minimum of the plan."""
    rows = defaultdict(list)
    for f in sorted(Path(work).glob(f"{bucket}-*.bin")):
        for r in ROW.iter_unpack(f.read_bytes()):
            rows[r[0]].append(r[1:])
    out = []
    for pid, ev in sorted(rows.items()):
        ev.sort()
        days = {int(e[0] // 86400) for e in ev}
        if len(ev) < 3000 or len(days) < 5 or sum(1 for e in ev if e[1]) < 200:
            continue
        enrol, later = windows_of(ev[:ENROL]), windows_of(ev[ENROL:])
        if len(later) < 2 * RUN:
            continue
        learned = ev[ENROL - 1][0]
        by_day = defaultdict(list)
        for w in later:
            by_day[int(w[0] // 86400)].append(w)
        # Whole days, evenly spread, about 200 windows.
        keep = _even(sorted(by_day), max(1, round(len(by_day) * min(1.0, 200 / len(later)))))
        aged = []
        for lo, hi in AGES:
            inside = [w for w in later if lo <= (w[0] - learned) / 86400 < hi][:RUN]
            if len(inside) == RUN:
                before = [e for e in ev if e[0] < inside[0][0]][-ENROL:]
                aged.append(([w[2] for w in inside], fit([w[2] for w in windows_of(before)])))
            else:
                aged.append(None)
        # Second round: a model learned again before each of up to 16 days.
        first = {}
        for i, e in enumerate(ev):
            first.setdefault(int(e[0] // 86400), i)
        recent = {d: [e for e in ev[max(0, i - ENROL):i] if e[0] >= (d - RETENTION_DAYS) * 86400]
                  for d, i in first.items() if d in by_day}
        past = {d: [w[2] for w in windows_of(e)] for d, e in recent.items() if len(e) >= 1000}
        rolled = [([w[1:] for w in by_day[d]][:60], fit(past[d]), past[d])
                  for d in _even(sorted(past), 16)]
        out.append({"id": pid, "rolled": rolled, "model": fit([w[2] for w in enrol]), "enrol": [w[2] for w in enrol],
                    "own": [w[1:] for d in keep for w in by_day[d]][:300], "aged": aged,
                    "start": [w[2] for w in later[:RUN]]})
    return out


def prepare(path: Path, work: Path, jobs: int) -> list[dict]:
    work.mkdir(parents=True, exist_ok=True)
    size, n = path.stat().st_size, jobs * 3
    with ProcessPoolExecutor(jobs) as pool:
        list(pool.map(partial(_split, str(path), str(work)),
                      [(i, i * size // n, (i + 1) * size // n) for i in range(n)]))
        people = [p for part in pool.map(partial(_people, str(work)), range(BUCKETS)) for p in part]
    for f in work.glob("*-*.bin"):
        f.unlink()
    return sorted(people, key=lambda p: p["id"])


# --- the engine's arithmetic ---------------------------------------------------------


class Table:
    """Log densities of a model, remembered: the observations are integers."""

    def __init__(self, model: Model):
        self.model = model
        self.seen: dict[str, dict[int, float]] = {s: {} for s in model}

    def __call__(self, signal: str, x: int) -> float:
        seen = self.seen[signal]
        if (v := seen.get(x)) is None:
            v = seen[x] = max(-700.0, self.model[signal].logpdf(float(x)))
        return v


def score(w: Window, own: Table, ref: Table) -> Score:
    """Bounded evidence of each signal in a window: mean and count, so that the
    pooling and the caps can be applied afterwards."""
    out = {}
    for s, values in w.items():
        if s in own.model and s in ref.model:
            e = [max(-CLAMP, min(CLAMP, deciban_from_logpdf(ref(s, x), own(s, x)))) for x in values]
            out[s] = (sum(e) / len(e), len(e))
    return out


def total(sc: Score, vouch_cap: float | None, accuse_cap: float = 10.0, n_eff: int = 20,
          only: str | None = None) -> float:
    t = 0.0
    for s, (mean, n) in sc.items():
        if only is None or s == only:
            v = min(mean * min(n, n_eff), accuse_cap)
            t += v if vouch_cap is None else max(v, -vouch_cap)
    return t


def sums(v: list[float], k: int = 10) -> list[float]:
    return [sum(v[i:i + k]) for i in range(0, len(v) - k + 1, k)]


def alarms(v: list[float], h: float) -> tuple[int, int | None]:
    """(alarms, first window that alarms), the statistic reset after each."""
    c, n, first = Cusum(h=h), 0, None
    for i, e in enumerate(v):
        if c.update(e):
            n, first = n + 1, i if first is None else first
            c.reset()
    return n, first


def measure(own: list[float], others: list[list[float]], h: float = 35.0) -> dict[str, float]:
    first = [alarms(v, h)[1] for v in others]
    return {"eer1": eer_exact(own, [x for v in others for x in v]),
            "eer10": eer_exact(sums(own), [x for v in others for x in sums(v)]),
            "false": alarms(own, h)[0], "caught": statistics.fmean(f is not None for f in first)}


_G: dict = {}


def _init(people: list[dict], refs: dict) -> None:
    _G["people"] = {p["id"]: p for p in people}
    _G["refs"] = {k: Table(m) for k, m in refs.items()}


def _owner(job: tuple[int, list[int], bool]) -> dict:
    """Everything measured for one owner."""
    pid, impostors, tuning = job
    me, refs = _G["people"][pid], _G["refs"]
    own = Table(me["model"])
    wide = Table({s: wide_reference(d) for s, d in me["model"].items()})
    mine = [w for _, w in me["own"]]
    theirs = [_G["people"][i]["start"] for i in impostors]
    out: dict = {"hours": sum(s for s, _ in me["own"]) / 3600}

    def both(ref: Table, model: Table = own) -> tuple[list[Score], list[list[Score]]]:
        return [score(w, model, ref) for w in mine], [[score(w, model, ref) for w in t] for t in theirs]

    kinds = {"wide": (both(wide), 1.0), "population": (both(refs[SIZES[-1], 0]), None)}
    if tuning:
        out["grid"] = {}
        for kind, ((a, b), cap) in kinds.items():
            for accuse in (5.0, 10.0, 20.0):
                for n_eff in (5, 10, 20):
                    f = partial(total, vouch_cap=cap, accuse_cap=accuse, n_eff=n_eff)
                    va, vb = [f(x) for x in a], [[f(x) for x in t] for t in b]
                    for h in (25.0, 35.0, 50.0, 70.0, 100.0):
                        out["grid"][kind, h, accuse, n_eff] = (
                            alarms(va, h)[0], statistics.fmean(alarms(t, h)[1] is not None for t in vb))
        return out
    out["scores"] = kinds  # kept for the settings chosen on the tuning group
    out["size"] = {}
    for key, ref in refs.items():
        a, b = kinds["population"][0] if key == (SIZES[-1], 0) else both(ref)
        out["size"][key] = measure([total(x, None) for x in a], [[total(x, None) for x in t] for t in b])
    (a, b), cap = kinds["wide"]
    out["size"][0, 0] = measure([total(x, cap) for x in a], [[total(x, cap) for x in t] for t in b])
    out["signal"] = {}
    for kind, ((a, b), cap) in kinds.items():
        for s in SIGNALS:
            f = partial(total, vouch_cap=cap, only=s)
            out["signal"][kind, s] = eer_exact(sums([f(x) for x in a]), [x for t in b for x in sums([f(x) for x in t])])
    ref = refs[SIZES[-1], 0]
    out["age"] = []
    old = [x for t in kinds["population"][0][1] for x in sums([total(y, None) for y in t])]
    for item in me["aged"]:
        if item is None:
            out["age"].append(None)
            continue
        ws, fresh = item[0], Table(item[1])
        new = [x for t in theirs for x in sums([total(score(w, fresh, ref), None) for w in t])]
        out["age"].append((eer_exact(sums([total(score(w, own, ref), None) for w in ws]), old),
                           eer_exact(sums([total(score(w, fresh, ref), None) for w in ws]), new)))
    return out


def _rolled(job: tuple[int, list[int], int]) -> dict | None:
    """Second round for one owner: alarms and takeovers at every threshold."""
    pid, impostors, draw = job
    me, refs = _G["people"][pid], _G["refs"]
    days, half = me["rolled"], len(me["rolled"]) // 2
    if len(days) < 4:
        return None
    theirs = [_G["people"][i]["start"] for i in impostors]
    hours = [sum(s for s, _ in ws) / 3600 for ws, _, _ in days]
    out: dict = {"hours": sum(hours), "hours_second": sum(hours[half:])}

    def run(models: list[Model], size: int) -> dict:
        def side(model: Model) -> tuple[Table, Table]:
            return Table(model), (refs[size, draw if size < SIZES[-1] else 0] if size else
                                  Table({s: wide_reference(d) for s, d in model.items()}))
        cap = None if size else 1.0
        own = []
        for (ws, _, _), model in zip(days, models, strict=True):
            a, b = side(model)
            own.append([total(score(w, a, b), cap) for _, w in ws])
        others = []
        for j, t in enumerate(theirs):  # the takeovers fall in the second half
            a, b = side(models[half + j * (len(days) - half) // len(theirs)])
            others.append([total(score(w, a, b), cap) for w in t])
        both, second = [x for d in own for x in d], [x for d in own[half:] for x in d]
        at = {h: (alarms(both, h)[0], alarms([x for d in own[:half] for x in d], h)[0], alarms(second, h)[0],
                  statistics.fmean(alarms(v, h)[1] is not None for v in others)) for h in THRESHOLDS}
        return {"at": at, "eer10": eer_exact(sums(both), [x for v in others for x in sums(v)])}

    fresh = [m for _, m, _ in days]
    out["again"] = {size: run(fresh, size) for size in (0, 2, 5, SIZES[-1])}
    out["fixed"] = {size: run([me["model"]] * len(days), size) for size in (0, 2, SIZES[-1])}
    out["personal"] = {}
    first_hours = out["hours"] - out["hours_second"]
    for size in (2, 5, SIZES[-1]):
        at = out["again"][size]["at"]
        h = next((h for h in THRESHOLDS if h >= 35 and 8 * at[h][1] <= first_hours), None)
        use = at[h] if h else out["again"][0]["at"][35.0]
        out["personal"][size] = (use[2], use[3], h)
    return out


def _named(ids: list[int], pid: int) -> tuple[bool | None, bool | None]:
    """Is the right person first among all, from 10 windows: soon after
    learning, and more than six months after."""
    tables = _G.setdefault("tables", {i: Table(_G["people"][i]["model"]) for i in ids})
    me = _G["people"][pid]
    late = next((a[0] for a in me["aged"][:3:-1] if a), None)
    out: list[bool | None] = []
    for probe in (me["start"][:10], late[:10] if late else None):
        if probe is None:
            out.append(None)
            continue
        obs = [(s, x) for w in probe for s, v in w.items() for x in v]
        fit_to = {i: sum(max(-12.0, t(s, x)) for s, x in obs if s in t.model) for i, t in tables.items()}
        out.append(max(fit_to, key=fit_to.get) == pid)
    return out[0], out[1]


# --- the study ------------------------------------------------------------------------


def _mean(v: list[float]) -> dict:
    v = [x for x in v if x == x]
    if not v:
        return {"mean": None, "ci95": None, "people": 0}
    return {"mean": round(statistics.fmean(v), 4), "ci95": bootstrap(v, statistics.fmean, n=1000), "people": len(v)}


def _rate(rows: list[tuple[int, float]]) -> dict:
    def f(r):
        return 8 * sum(a for a, _ in r) / sum(h for _, h in r)
    return {"per_8h": round(f(rows), 3), "ci95": bootstrap(rows, f, n=1000)}


def _second_round(tuned: list[dict], tested: list[dict]) -> dict:
    out: dict = {"tuning": len(tuned), "test": len(tested), "active_hours_test": round(sum(r["hours"] for r in tested), 1)}
    for mode in ("again", "fixed"):
        out[mode] = {}
        for size in tested[0][mode]:
            def rate(rows: list[dict], h: float, mode=mode, size=size) -> float:
                return 8 * sum(r[mode][size]["at"][h][0] for r in rows) / sum(r["hours"] for r in rows)
            h = next((h for h in THRESHOLDS if rate(tuned, h) <= 1.0), THRESHOLDS[-1])
            counts = sorted((r[mode][size]["at"][35.0][0] for r in tested), reverse=True)
            out[mode][str(size)] = {
                "eer_10_windows": _mean([r[mode][size]["eer10"] for r in tested]),
                "at_35": {"false_alarms": _rate([(r[mode][size]["at"][35.0][0], r["hours"]) for r in tested]),
                          "caught": _mean([r[mode][size]["at"][35.0][3] for r in tested]),
                          "people_with_no_false_alarm": round(counts.count(0) / len(counts), 3),
                          "share_from_the_worst_tenth": round(sum(counts[:len(counts) // 10]) / max(1, sum(counts)), 3)},
                "equal_nuisance": {"threshold": h, "tuning_rate": round(rate(tuned, h), 3),
                                   "false_alarms": _rate([(r[mode][size]["at"][h][0], r["hours"]) for r in tested]),
                                   "caught": _mean([r[mode][size]["at"][h][3] for r in tested])}}
        base = out[mode]["0"]["equal_nuisance"]["threshold"]
        for size in tested[0][mode]:
            h = out[mode][str(size)]["equal_nuisance"]["threshold"]
            out[mode][str(size)]["equal_nuisance"]["gain_over_none"] = _mean(
                [r[mode][size]["at"][h][3] - r[mode][0]["at"][base][3] for r in tested])
    none = [r["again"][0]["at"][35.0] for r in tested]
    out["personal_threshold"] = {"none_at_35": {
        "false_alarms": _rate([(n[2], r["hours_second"]) for n, r in zip(none, tested, strict=True)]),
        "caught": _mean([n[3] for n in none])}}
    for size in tested[0]["personal"]:
        rows = [r["personal"][size] for r in tested]
        used = [x[2] for x in rows if x[2]]
        out["personal_threshold"][str(size)] = {
            "false_alarms": _rate([(x[0], r["hours_second"]) for x, r in zip(rows, tested, strict=True)]),
            "caught": _mean([x[1] for x in rows]),
            "gain_over_none": _mean([x[1] - n[3] for x, n in zip(rows, none, strict=True)]),
            "false_alarm_difference_per_8h": _rate([(x[0] - n[2], r["hours_second"])
                                                    for x, n, r in zip(rows, none, tested, strict=True)]),
            "reference_used": round(len(used) / len(rows), 3), "median_threshold": statistics.median(used)}
    return out


def study(people: list[dict], jobs: int, n_ref: int = 150, n_imp: int = 200, n_tune: int = 200) -> dict:
    rng = random.Random(SEED)
    ids = [p["id"] for p in people]
    rng.shuffle(ids)
    ref, imp = ids[:n_ref], ids[n_ref:n_ref + n_imp]
    tune, test = ids[n_ref + n_imp:n_ref + n_imp + n_tune], ids[n_ref + n_imp + n_tune:]
    by = {p["id"]: p for p in people}
    refs = {}
    for size in SIZES:
        for d in range(DRAWS if size < n_ref else 1):
            who = rng.sample(ref, min(size, n_ref))
            refs[size, d] = fit([w for i in who for w in _even(by[i]["enrol"], max(4, 600 // size))], cap=1500)
    jobs_ = [(i, rng.sample(imp, 5), True) for i in tune] + [(i, rng.sample(imp, 5), False) for i in test]
    slim = [{k: v for k, v in p.items() if k != "enrol"} for p in people]
    with ProcessPoolExecutor(jobs, initializer=_init, initargs=(slim, refs)) as pool:
        got = list(pool.map(_owner, jobs_, chunksize=4))
        second = list(pool.map(_rolled, [(i, o, n % DRAWS) for n, (i, o, _) in enumerate(jobs_)], chunksize=4))
        named = list(pool.map(partial(_named, test), test, chunksize=4))
    tuned, tested = got[:len(tune)], got[len(tune):]
    out: dict = {"people": len(people), "reference": len(ref), "impostors": len(imp), "tuning": len(tune),
                 "test": len(test), "active_hours_test": round(sum(r["hours"] for r in tested), 1)}

    base = [r["size"][0, 0] for r in tested]
    out["reference_size"] = {}
    for size in (0, *SIZES):
        draws = sorted(d for s, d in tested[0]["size"] if s == size)
        per = [{m: statistics.fmean(r["size"][size, d][m] for d in draws) for m in base[0]} for r in tested]
        gain = [b["eer10"] - p["eer10"] for b, p in zip(base, per, strict=True)]
        each = [_mean([r["size"][size, d]["eer10"] for r in tested])["mean"] for d in draws]
        out["reference_size"][str(size)] = {
            "eer_window": _mean([p["eer1"] for p in per]), "eer_10_windows": _mean([p["eer10"] for p in per]),
            "gain_over_none": _mean(gain), "worst_draw": round(max(each), 4), "best_draw": round(min(each), 4),
            "draws_better_than_none": sum(e < _mean([b["eer10"] for b in base])["mean"] for e in each),
            "false_alarms": _rate([(p["false"], r["hours"]) for p, r in zip(per, tested, strict=True)]),
            "caught_in_30_windows": _mean([p["caught"] for p in per])}

    out["settings"] = {}
    for kind in ("wide", "population"):
        grid = {}
        for key in tuned[0]["grid"]:
            if key[0] == kind:
                rate = 8 * sum(r["grid"][key][0] for r in tuned) / sum(r["hours"] for r in tuned)
                grid[key[1:]] = (rate, statistics.fmean(r["grid"][key][1] for r in tuned))
        ok = {k: v for k, v in grid.items() if v[0] <= 1.0}
        best = max(ok or grid, key=lambda k, g=grid: (g[k][1], -g[k][0]))
        res = {"chosen_on_tuning": dict(zip(("threshold", "accuse_cap", "pooled"), best, strict=True)),
               "tuning_reaches_1_per_8h": bool(ok)}
        rows = {}
        for name, (h, accuse, n_eff) in (("today", (35.0, 10.0, 20)), ("chosen", best)):
            rows[name] = []
            for r in tested:
                (a, b), cap = r["scores"][kind]
                f = partial(total, vouch_cap=cap, accuse_cap=accuse, n_eff=int(n_eff))
                rows[name].append((alarms([f(x) for x in a], h)[0], r["hours"],
                                   statistics.fmean(alarms([f(x) for x in t], h)[1] is not None for t in b)))
            res[name] = {"false_alarms": _rate([x[:2] for x in rows[name]]), "caught": _mean([x[2] for x in rows[name]])}
        res["caught_difference"] = _mean([c[2] - t[2] for c, t in zip(rows["chosen"], rows["today"], strict=True)])
        out["settings"][kind] = res

    names = ["under 1 week", "1 to 4 weeks", "1 to 3 months", "3 to 6 months", "6 to 12 months", "over 12 months"]
    out["age"] = {n: {"fixed": _mean([r["age"][i][0] for r in tested if r["age"][i]]),
                      "learned_again": _mean([r["age"][i][1] for r in tested if r["age"][i]])}
                  for i, n in enumerate(names)}
    pairs = [(e, late) for r in tested if (e := next((a for a in r["age"][:2] if a), None))
             and (late := next((a for a in r["age"][:3:-1] if a), None))]
    out["same_people_early_and_late"] = {
        "early": _mean([e[0] for e, _ in pairs]), "late_fixed": _mean([x[0] for _, x in pairs]),
        "late_learned_again": _mean([x[1] for _, x in pairs]), "rise": _mean([x[0] - e[0] for e, x in pairs]),
        "rise_if_learned_again": _mean([x[1] - e[0] for e, x in pairs])}
    out["signals"] = {k: {s: _mean([r["signal"][k, s] for r in tested]) for s in SIGNALS} for k in ("wide", "population")}
    out["second_round"] = _second_round([r for r in second[:len(tune)] if r], [r for r in second[len(tune):] if r])
    late = [b for _, b in named if b is not None]
    out["named_first"] = {"candidates": len(test), "chance": round(1 / len(test), 4), "soon": _mean([float(a) for a, _ in named]),
                          "after_six_months": _mean([float(b) for b in late])}
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m fidus_lab.long_run_eval")
    ap.add_argument("--events", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True, help="empty directory for temporary files")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    result = study(prepare(args.events, args.work, args.jobs), args.jobs)
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
