"""Should a signal weigh less when it accuses its owner?

`python -m fidus_lab.calibration_eval pilot --out FILE`
`python -m fidus_lab.calibration_eval corpus --events dataset.csv --work DIR --out FILE`

Plan and decision rule: research/results/2026-12-28-calibration/PLAN.md.
Only aggregates are written.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import random
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from . import long_run_eval as lr
from .alarm_eval import AFTER, MIN_WINDOWS, Window, collect
from .learning import Enrolled, active_seconds, simulate_impostor, split_sessions, spread
from .segment import Segment
from .stats import wide_reference

Weights = dict[str, float]


def calibrated_weight(own: list[float], steps: int = 30) -> float:
    """The largest weight in [0, 1] for which a signal does not accuse its
    owner on average. `own` is its evidence, in decibans, on the owner's own
    windows. A likelihood ratio of impostor over owner has a mean of 1 on the
    owner's data: above 1, the signal claims more than it knows, because its
    observations are not independent or its caps are not symmetrical."""
    if not own:
        return 1.0

    def mean_ratio(w: float) -> float:
        return sum(10.0 ** (w * e / 10.0) for e in own) / len(own)

    if mean_ratio(1.0) <= 1.0:
        return 1.0
    if sum(own) >= 0:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(steps):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if mean_ratio(mid) <= 1.0 else (lo, mid)
    return lo


def weights_of(windows: list[dict[str, float]]) -> Weights:
    by = defaultdict(list)
    for w in windows:
        for k, v in w.items():
            by[k].append(v)
    return {k: calibrated_weight(v) for k, v in by.items()}


def weighted(contributions: dict[str, float], weights: Weights) -> float:
    return sum(v * weights.get(k, 1.0) for k, v in contributions.items())


# --- the pilot --------------------------------------------------------------------

_DAYS: dict[str, list[Segment]] = {}


def by_hand(segments: list[Segment]) -> list[Segment]:
    out = [replace(s, records=[r for r in s.records if not r.virtual]) for s in segments]
    return [s for s in out if s.records]


def _day(job: tuple[str, bool]) -> tuple[str, bool, list, list, Weights]:
    day, clean = job
    days = {d: by_hand(v) if clean else v for d, v in _DAYS.items() if d <= day}
    past = [s for d in sorted(days) if d < day for s in days[d]][-4000:]
    engine = Enrolled.fit(past).engine()
    own = [AFTER.contributions(w) for w in collect(engine, spread(past, 1500))]
    mine = [[AFTER.contributions(w) for w in collect(engine, s)] for s in split_sessions(days[day], 10**9)]
    others = []
    for i, s in enumerate(split_sessions(days[day], 30)):
        fake = simulate_impostor(s, seed=i)
        for a, b in zip(fake, s, strict=True):
            a.category, a.context = b.category, b.context
        got: list[Window] = collect(engine, fake)
        if len(got) >= MIN_WINDOWS:
            others.append([AFTER.contributions(w) for w in got])
    return day, clean, mine, others, weights_of(own)


def pilot(root: Path, since: str, jobs: int) -> dict:
    from . import vault
    from .storage import Store, _segments_of

    vault.configure(vault.Vault(vault.keyring_key(create=False)))
    store = Store(root)
    for d in store.days():
        _DAYS[d] = [s for s in _segments_of(store.root / "traces" / f"{d}.fidustr",
                                            store.root / "context" / f"{d}.jsonl") if s.records]
    days = [d for d in sorted(_DAYS) if d >= since and _DAYS[d]]
    with mp.get_context("fork").Pool(jobs) as pool:
        rows = pool.map(_day, [(d, c) for c in (True, False) for d in reversed(days)], chunksize=1)
    hours = sum(active_seconds(_DAYS[d]) for d in days) / 3600
    clock = sum(len({s.start_us // 3_600_000_000 for s in _DAYS[d]}) for d in days)
    out: dict = {"days": len(days), "active_hours": round(hours, 1), "clock_hours": clock}
    for name, clean, use in (("after_fix", False, False), ("virtual_removed_first", True, False), ("weighted", True, True)):
        got: dict = {"alarms": {}, "caught": 0, "of": 0}
        for day, c, mine, others, w in rows:
            if c == clean:
                f = w if use else {}
                got["alarms"][day] = sum(lr.alarms([weighted(x, f) for x in s], AFTER.h)[0] for s in mine)
                got["caught"] += sum(lr.alarms([weighted(x, f) for x in s], AFTER.h)[1] is not None for s in others)
                got["of"] += len(others)
        # Added after the first run: alarms and takeovers at each threshold, to
        # compare at equal nuisance.
        got["by_threshold"] = {}
        for h in THRESHOLDS[:19]:
            n = caught = 0
            for _, c, mine, others, w in rows:
                if c == clean:
                    f = w if use else {}
                    n += sum(lr.alarms([weighted(x, f) for x in s], h)[0] for s in mine)
                    caught += sum(lr.alarms([weighted(x, f) for x in s], h)[1] is not None for s in others)
            got["by_threshold"][str(h)] = {"alarms": n, "caught": caught}
        got["alarms"] = dict(sorted(got["alarms"].items()))
        got["total"] = sum(got["alarms"].values())
        got["per_8_active_hours"] = round(8 * got["total"] / hours, 2)
        got["per_8_clock_hours"] = round(8 * got["total"] / clock, 2)
        out[name] = got
    last = next(w for day, c, _, _, w in rows if c and day == days[-1])
    out["weights_last_day"] = {k: round(v, 2) for k, v in sorted(last.items())}
    return out


# --- the corpus -------------------------------------------------------------------


def _contributions(w: lr.Window, own: lr.Table, ref: lr.Table, cap: float | None) -> dict[str, float]:
    sc = lr.score(w, own, ref)
    return {s: lr.total({s: v}, cap) for s, v in sc.items()}


def _owner(job: tuple[int, list[int], int]) -> dict | None:
    pid, impostors, draw = job
    me, refs = lr._G["people"][pid], lr._G["refs"]
    days = me["rolled"]
    half = len(days) // 2
    if len(days) < 4:
        return None
    theirs = [lr._G["people"][i]["start"] for i in impostors]
    out: dict = {"hours": sum(s for ws, _, _ in days for s, _ in ws) / 3600}
    for size in (0, 2, 5, lr.SIZES[-1]):
        cap = None if size else 1.0
        judged = []
        for ws, model, past in days:
            own = lr.Table(model)
            ref = (refs[size, draw if size < lr.SIZES[-1] else 0] if size else
                   lr.Table({s: wide_reference(d) for s, d in model.items()}))
            judged.append((own, ref, weights_of([_contributions(w, own, ref, cap) for w in past]), ws))
        for name, use in (("plain", False), ("weighted", True)):
            mine = [weighted(_contributions(w, o, r, cap), f if use else {}) for o, r, f, ws in judged for _, w in ws]
            others = []
            for j, t in enumerate(theirs):
                o, r, f, _ = judged[half + j * (len(days) - half) // len(theirs)]
                others.append([weighted(_contributions(w, o, r, cap), f if use else {}) for w in t])
            out[name, size] = {h: (lr.alarms(mine, h)[0], statistics.fmean(lr.alarms(v, h)[1] is not None for v in others))
                               for h in THRESHOLDS}
    return out


THRESHOLDS = (5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 42.0, 50.0, 60.0, 70.0, 85.0, 100.0, 120.0, 140.0, 170.0,
              200.0, 240.0, 280.0, 340.0, 400.0, 500.0, 600.0, 800.0)


def corpus(events: Path, work: Path, jobs: int, n_ref: int = 150, n_imp: int = 200, n_tune: int = 200) -> dict:
    people = lr.prepare(events, work, jobs)
    # The same groups and takeovers as the long-run study.
    rng = random.Random(lr.SEED)
    ids = [p["id"] for p in people]
    rng.shuffle(ids)
    ref, imp = ids[:n_ref], ids[n_ref:n_ref + n_imp]
    tune, test = ids[n_ref + n_imp:n_ref + n_imp + n_tune], ids[n_ref + n_imp + n_tune:]
    by = {p["id"]: p for p in people}
    refs = {}
    for size in lr.SIZES:
        for d in range(lr.DRAWS if size < n_ref else 1):
            who = rng.sample(ref, min(size, n_ref))
            if size in (2, 5, lr.SIZES[-1]):
                refs[size, d] = lr.fit([w for i in who for w in lr._even(by[i]["enrol"], max(4, 600 // size))], cap=1500)
    todo = [(i, rng.sample(imp, 5), n % lr.DRAWS) for n, i in enumerate(tune + test)]
    slim = [{k: p[k] for k in ("id", "rolled", "start")} for p in people]
    with ProcessPoolExecutor(jobs, initializer=lr._init, initargs=(slim, refs)) as pool:
        got = list(pool.map(_owner, todo, chunksize=4))
    tuned, tested = [r for r in got[:len(tune)] if r], [r for r in got[len(tune):] if r]
    out: dict = {"tuning": len(tuned), "test": len(tested), "active_hours_test": round(sum(r["hours"] for r in tested), 1)}
    for size in (0, 2, 5, lr.SIZES[-1]):
        res: dict = {}
        for name in ("plain", "weighted"):
            key = name, size

            def rate(h: float, key=key) -> float:
                return 8 * sum(r[key][h][0] for r in tuned) / sum(r["hours"] for r in tuned)
            h = next((h for h in THRESHOLDS if rate(h) <= 1.0), THRESHOLDS[-1])
            res[name] = {}
            for label, t in (("at_35", 35.0), ("equal_nuisance", h)):
                res[name][label] = {"threshold": t, "false_alarms": lr._rate([(r[key][t][0], r["hours"]) for r in tested]),
                                    "caught": lr._mean([r[key][t][1] for r in tested])}
        a, b = (res[n]["equal_nuisance"]["threshold"] for n in ("plain", "weighted"))
        res["gain_at_equal_nuisance"] = lr._mean([r["weighted", size][b][1] - r["plain", size][a][1] for r in tested])
        out[str(size)] = res
    return out


def main(argv: list[str]) -> int:
    from .storage import default_root

    ap = argparse.ArgumentParser(prog="python -m fidus_lab.calibration_eval")
    ap.add_argument("what", choices=("pilot", "corpus"))
    ap.add_argument("--data", type=Path, default=default_root())
    ap.add_argument("--since", default="2026-12-09")
    ap.add_argument("--events", type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--jobs", type=int, default=7)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    res = pilot(a.data, a.since, a.jobs) if a.what == "pilot" else corpus(a.events, a.work, a.jobs)
    text = json.dumps(res, indent=2)
    if a.out:
        a.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
