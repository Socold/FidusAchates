"""What raises the alarms: `python -m fidus_lab.alarm_eval [--balabit DIR] [--out FILE]`

Each of my days is scored by a model fitted only on the days before it, as
live, and by the saved model if there is one. The evidence is collected once,
without any bound, and the bounds and the threshold are applied afterwards, so
every policy is compared on the same windows.

- My own windows give the false alarms, per 8 clock hours in which I was
  active (AC-4). Every alarm counts as false: nobody else is known to have
  used the machine, but nobody checked at the time either.
- Someone else is simulated from the same day (`learning.simulate_impostor`),
  in stretches of 30 windows, with my own applications: an intruder uses what
  I left open, so context must not give them away here.
- Balabit gives real other people, mouse only and on their own hardware.

Only aggregates are written.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .engine import IdentityEngine
from .learning import Enrolled, simulate_impostor, split_sessions, spread
from .segment import Segment
from .storage import Store, _segments_of, default_root

HOUR_US = 3600 * 1_000_000
# Shorter stretches say little about whether someone would be caught.
MIN_WINDOWS = 10


@dataclass(frozen=True)
class Window:
    start_us: int
    seconds: float
    evidence: dict[str, float]  # no bound applied
    referenced: frozenset[str]  # signals judged against a real population


@dataclass(frozen=True)
class Policy:
    accuse_db: float = 10.0
    vouch_db: float = 1.0
    # False: only pointer habits are held to `vouch_db`, as before 2026-12-28.
    vouch_all: bool = True
    h: float = 35.0
    red_db: float = 25.0

    def contributions(self, w: Window) -> dict[str, float]:
        out = {}
        for k, v in w.evidence.items():
            if k not in w.referenced and (self.vouch_all or k.startswith("B")):
                v = max(v, -self.vouch_db)
            out[k] = min(v, self.accuse_db)
        return out

    def evidence(self, w: Window) -> float:
        return sum(self.contributions(w).values())


BEFORE = Policy(accuse_db=math.inf, vouch_all=False, h=25.0, red_db=10.0)
AFTER = Policy()


def collect(engine: IdentityEngine, segments: list[Segment]) -> list[Window]:
    """The windows that vote, with their unbounded evidence."""
    engine.accuse_cap_db = math.inf
    for ex in (engine.keystroke_expert, engine.pointer_expert, engine.habit_expert):
        ex.fallback_vouch_cap_db = None
    known = set(engine.pointer_reference.models) if engine.pointer_reference else set()
    if engine.habits_reference:
        known |= set(engine.habits_reference.categorical)
        known |= {"B06_pointing_time"} if engine.habits_reference.law else set()
    out = []
    for s in segments:
        ev, n = engine._collect(s)
        if n >= engine.min_quality:
            out.append(Window(s.start_us, max(s.duration_us, 0) / 1e6, ev, frozenset(known)))
    return out


def run(windows: list[Window], p: Policy) -> tuple[int, int, bool]:
    """Over one stretch: alarms, windows with the bar red, whether any alarm."""
    s, alarms, red = 0.0, 0, 0
    for w in windows:
        s = max(0.0, s + p.evidence(w))
        red += s > p.red_db
        if s >= p.h:
            alarms, s = alarms + 1, 0.0
    return alarms, red, alarms > 0


def score(mine: list[list[Window]], others: list[list[Window]], p: Policy,
          hours: float) -> dict:
    got = [run(s, p) for s in mine]
    caught = [run(s, p)[2] for s in others if len(s) >= MIN_WINDOWS]
    n = sum(map(len, mine))
    return {"alarms": sum(g[0] for g in got),
            "per_8h": round(8 * sum(g[0] for g in got) / hours, 2) if hours else None,
            "red_share": round(sum(g[1] for g in got) / n, 3) if n else None,
            "caught": sum(caught), "of": len(caught)}


def hours_active(stretches: list[list[Window]]) -> int:
    return sum(len({w.start_us // HOUR_US for w in s}) for s in stretches)


def what_accuses(mine: list[list[Window]], p: Policy) -> dict:
    """The alarms taken apart: how many windows each took, whether anything was
    typed, and what the signals added between them."""
    alarms = one = no_keys = 0
    by: dict[str, float] = defaultdict(float)
    for stretch in mine:
        s, rise = 0.0, []
        for w in stretch:
            if s == 0:
                rise = []
            s = max(0.0, s + p.evidence(w))
            rise.append(w)
            if s >= p.h:
                alarms, s = alarms + 1, 0.0
                one += len(rise) == 1
                no_keys += not any(k.startswith("A") for r in rise for k in r.evidence)
                for r in rise:
                    for k, v in p.contributions(r).items():
                        by[k] += v
    top = sorted(by.items(), key=lambda kv: -kv[1])[:5]
    return {"alarms": alarms, "in_one_window": one, "nothing_typed": no_keys,
            "top_signals_db": {k: round(v) for k, v in top}}


_DAYS: dict[str, list[Segment]] = {}
_SAVED: dict = {}


def _day(job: tuple[str, str]) -> tuple[str, str, list, list]:
    kind, day = job
    if kind == "fresh":
        past = [s for d in sorted(_DAYS) if d < day for s in _DAYS[d]][-4000:]
        make = Enrolled.fit(past).engine
        pop = None
    else:
        make = _SAVED["model"].engine
        pop = _SAVED["population"] if kind == "saved+guest" else None
    engine = make(pop)
    mine = [collect(engine, s) for s in split_sessions(_DAYS[day], 10 ** 9)]
    others = []
    for i, s in enumerate(split_sessions(_DAYS[day], 30)):
        fake = simulate_impostor(s, seed=i)
        for a, b in zip(fake, s, strict=True):
            a.category, a.context = b.category, b.context
        others.append(collect(engine, fake))
    return kind, day, mine, others


def _user(u: str) -> tuple[list, list]:
    train, test = _SAVED["balabit"]
    engine = Enrolled.fit(train[u][:int(len(train[u]) * 0.6)]).engine()
    others = [collect(engine, spread(train[o], 600)[i:i + 30])
              for o in sorted(train) if o != u for i in range(0, 600, 30)]
    return [collect(engine, s) for s in test[u]], others


def evaluate(store: Store, since: str, jobs: int, balabit: str | None) -> dict:
    from . import saved_model

    for d in store.days():
        _DAYS[d] = [s for s in _segments_of(store.root / "traces" / f"{d}.fidustr",
                                            store.root / "context" / f"{d}.jsonl") if s.records]
    days = [d for d in sorted(_DAYS) if d >= since and _DAYS[d]]
    kinds = ["fresh"]
    saved = saved_model.load(store.root / "model.json")
    fitted = str((saved[1] if saved else {}).get("fitted_at") or "9999")[:10]
    if fitted < since:  # otherwise it learned from the days it would judge
        _SAVED["model"] = saved[0]
        kinds.append("saved")
        pop = saved_model.load_population(store.root / "population.json")
        if pop is not None:
            _SAVED["population"] = pop[0]
            kinds.append("saved+guest")
    if balabit:
        from .public_reference import load_balabit

        _SAVED["balabit"] = load_balabit(balabit)
    # fork: the days are opened once, not by every process.
    with mp.get_context("fork").Pool(jobs) as pool:
        people = pool.map_async(_user, sorted(_SAVED["balabit"][0]) if balabit else [], 1)
        rows = pool.map(_day, [(k, d) for k in kinds for d in days], chunksize=1)
        people = people.get()
    out: dict = {"days": len(days), "since": since, "mine": {}}
    policies = {"before": BEFORE, "bound_on_accusing_only": Policy(vouch_all=False, h=25.0),
                "both_bounds_h25": Policy(h=25.0), "both_bounds_h30": Policy(h=30.0),
                "after": AFTER, "both_bounds_h40": Policy(h=40.0)}
    for kind in kinds:
        mine = [s for k, _, m, _ in rows if k == kind for s in m]
        others = [s for k, _, _, o in rows if k == kind for s in o]
        hours = hours_active(mine)
        out["mine"][kind] = {"hours": hours, "what_accuses_before": what_accuses(mine, BEFORE),
                             **{n: score(mine, others, p, hours) for n, p in policies.items()}}
    if people:
        mine, others = [s for m, _ in people for s in m], [s for _, o in people for s in o]
        # Active hours: these sessions have no idle time around them.
        hours = sum(w.seconds for s in mine for w in s) / 3600
        out["balabit"] = {"active_hours": round(hours, 1),
                          **{n: score(mine, others, p, hours) for n, p in policies.items()}}
    return out


def main(argv: list[str]) -> int:
    from . import vault

    ap = argparse.ArgumentParser(prog="python -m fidus_lab.alarm_eval")
    ap.add_argument("--data", default=str(default_root()))
    ap.add_argument("--since", default="2026-12-09", help="first day scored")
    ap.add_argument("--balabit")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    key = vault.keyring_key(create=False)
    if key is not None:
        vault.configure(vault.Vault(key))
    text = json.dumps(evaluate(Store(Path(args.data)), args.since, args.jobs, args.balabit),
                      indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
