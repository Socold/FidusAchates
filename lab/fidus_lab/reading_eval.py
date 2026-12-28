"""Do the reading signals tell people apart, and do they hold from day to day?

`python -m fidus_lab.reading_eval --balabit DIR [--mine] [--out FILE]`

Between people: Balabit, ten users of the same remote-desktop task. Each user
is enrolled on the training sessions and tested on the test sessions labelled
legal. The reference pools half of the others,
and the impostors are the training sessions of the other half, never seen in
the reference: an impostor who helped build the reference flatters the result.
Both halves take turns. The worst user is reported next to the mean.

On the owner's days (`--mine`): fitted on the oldest 70 % of their episodes, how much
evidence against me each signal gives on the newest 30 %. Close to zero or
below is stable; above, the habit moved.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from . import vault
from .corpus import balabit_sessions, load_balabit_labels, load_balabit_session
from .metrics import eer_exact
from .reading import KEPT, SIGNALS, ReadingTemplate, episodes, evidence, features
from .storage import Store, _context_of, _records_of, default_root, monotonic_runs

# Episodes judged together: one says little.
GROUP = 10
# A signal is kept when it separates people this well.
MAX_EER = 0.40


def grouped(values: list[float], k: int = GROUP) -> list[float]:
    return [sum(values[i:i + k]) for i in range(0, len(values) - k + 1, k)]


def _scores(seen: list, g: ReadingTemplate, r: ReadingTemplate, sig: str | None) -> list[float]:
    out = []
    for f in seen:
        e = evidence(f, g, r)
        if sig is None:
            out.append(sum(e.values()))
        elif sig in e:
            out.append(e[sig])
    return grouped(out)


def between(train: dict[str, list], test: dict[str, list]) -> dict:
    """EER per signal (and all together) over the users: mean and worst."""
    users = sorted(train)
    per: dict[str, dict[str, float]] = {s: {} for s in [*SIGNALS, "all"]}
    for u in users:
        others = [o for o in users if o != u]
        g = ReadingTemplate.of(train[u])
        got: dict[str, list[float]] = {}
        for ref, imp in ((others[::2], others[1::2]), (others[1::2], others[::2])):
            r = ReadingTemplate.of([f for o in ref for f in train[o]])
            for sig in per:
                s = None if sig == "all" else sig
                gen = _scores(test[u], g, r, s)
                bad = [x for o in imp for x in _scores(train[o], g, r, s)]
                if gen and bad:
                    got.setdefault(sig, []).append(eer_exact(gen, bad))
        for sig, v in got.items():
            per[sig][u] = statistics.fmean(v)
    return {s: {"mean": round(statistics.fmean(v.values()), 3), "worst": round(max(v.values()), 3),
                "users": len(v)} for s, v in per.items() if v}


def stability(seen: list) -> dict:
    cut = int(len(seen) * 0.7)
    g = ReadingTemplate.of(seen[:cut])
    vals: dict[str, list[float]] = {}
    for f in seen[cut:]:
        for s, e in evidence(f, g).items():
            vals.setdefault(s, []).append(e)
    shown = {s: sum(any(k == s and v != SIGNALS[s][1] for k, v in f) for f in seen)
             for s in SIGNALS}
    return {"episodes": len(seen),
            "signals": {s: {"self_db": round(statistics.fmean(v), 2),
                            "episodes_showing_it": round(shown[s] / len(seen), 3)}
                        for s, v in vals.items()}}


def balabit_features(root: str, split: str) -> dict[str, list]:
    """Per user, the features of their own sessions. The test folder mixes in
    impostor sessions: only those labelled legal are the user's."""
    sessions = balabit_sessions(root, split)
    if split == "test":
        illegal = load_balabit_labels(str(Path(root) / "public_labels.csv"))
        sessions = {u: [p for p in ps if illegal.get(Path(p).name) is False]
                    for u, ps in sessions.items()}
    return {u: [features(e) for p in ps for e in episodes(load_balabit_session(p))]
            for u, ps in sessions.items()}


def my_features(store: Store) -> list:
    out = []
    for day in store.days():
        breaks = [e.time_us for e in _context_of(store.root / "context" / f"{day}.jsonl")]
        for run in monotonic_runs(_records_of(store.root / "traces" / f"{day}.fidustr")):
            out += [features(e) for e in episodes(run, breaks)]
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m fidus_lab.reading_eval")
    ap.add_argument("--balabit")
    ap.add_argument("--mine", action="store_true")
    ap.add_argument("--data", default=str(default_root()))
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    result: dict = {"group": GROUP}
    if args.balabit:
        train = balabit_features(args.balabit, "training")
        test = balabit_features(args.balabit, "test")
        result["episodes"] = {u: [len(train[u]), len(test[u])] for u in train}
        eer = between(train, test)
        only = [{u: [[x for x in f if x[0] in KEPT] for f in fs] for u, fs in d.items()}
                for d in (train, test)]
        eer["kept"] = between(*only)["all"]
        result["balabit_eer"] = eer
        result["passes"] = [s for s in SIGNALS if s in eer and eer[s]["mean"] <= MAX_EER]
    if args.mine:
        key = vault.keyring_key(create=False)
        if key is not None:
            vault.configure(vault.Vault(key))
        result["mine"] = stability(my_features(Store(Path(args.data))))
    text = json.dumps(result, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
