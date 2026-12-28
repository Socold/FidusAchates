"""How often would my own opening be called unusual?

`python -m fidus_lab.opening_eval [--import-journal] [--out FILE]`

Past unlocks are read from the service journal, where the daemon has always
logged them, and lined up with the stored traces by the monotonic clock.

The figure that decides is the one the daemon applies (`opening_learning`): my
openings, each judged by the others, against my ordinary returns to the
machine. If the two look alike, there is no routine to recognise yet. The
second figure judges each opening by those before it only. Neither says
anything about another person, which needs guests.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import subprocess
import sys
from pathlib import Path

from . import vault
from .opening import OpeningTemplate, background, features, judge_features
from .opening_learning import ordinary_returns, prove
from .storage import Store, default_root


def journal_unlocks(lines) -> list[tuple[dt.date, int, int]]:
    """(day, monotonic time, absence) of each real unlock. The daemon also
    logs the state it finds at start; only an unlock that follows a lock seen
    by the same process counts."""
    locked: dict[tuple, int] = {}
    out = []
    for line in lines:
        try:
            d = json.loads(line)
            msg, who = d["MESSAGE"], (d["_BOOT_ID"], d["_PID"])
            mono, wall = int(d["__MONOTONIC_TIMESTAMP"]), int(d["__REALTIME_TIMESTAMP"])
        except (ValueError, KeyError, TypeError):
            continue
        if not isinstance(msg, str):
            continue
        if "screen locked" in msg:
            locked[who] = mono
        elif "screen unlocked" in msg and who in locked:
            out.append((dt.date.fromtimestamp(wall / 1e6), mono, mono - locked.pop(who)))
    return out


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95 % interval of a proportion; honest for the few openings there are."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def evaluate(store: Store, found: list[tuple[dt.date, int, int]]) -> dict:
    """The proof the daemon applies, and the same openings judged forward in
    time: each one by those before it."""
    seen, returns = [], []
    for day in store.days():
        marks = [(t, a) for d, t, a in found if d.isoformat() == day]
        runs, context, openings, spans = store.opening_day(day, marks)
        seen += [(o.variant, f) for o in openings if (f := features(o))]
        returns += [f for run in runs for f in ordinary_returns(run, context, spans)]
    ref = background(returns)
    forward = [v for i, (variant, f) in enumerate(seen)
               if (v := judge_features(variant, f, OpeningTemplate.of(seen[:i]), ref)).contributions]
    odd = sum(v.state == "unusual" for v in forward)
    lo, hi = wilson(odd, len(forward))
    proof = prove(seen, returns)
    return {
        "openings": {v: sum(x == v for x, _ in seen) for v in ("login", "short", "long")},
        "ordinary_returns": len(returns),
        "proof": {"judged": proof.judged, "eer_against_ordinary_returns": proof.eer,
                  "false_unusual": proof.false_unusual, "counts": proof.stands},
        "forward_in_time": {"judged": len(forward), "unusual": odd,
                            "interval_95": [round(lo, 3), round(hi, 3)]},
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m fidus_lab.opening_eval")
    ap.add_argument("--data", default=str(default_root()))
    ap.add_argument("--unit", default="fidusachates")
    ap.add_argument("--import-journal", action="store_true",
                    help="write the recovered unlocks to the data folder, for the daemon")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    key = vault.keyring_key(create=False)
    if key is not None:
        vault.configure(vault.Vault(key))
    store = Store(Path(args.data))
    out = subprocess.run(["journalctl", "--user", "-u", args.unit, "-o", "json", "--no-pager",
                          "--since", f"-{store.retention_days} days"],
                         capture_output=True, text=True, check=False).stdout
    found = journal_unlocks(out.splitlines())
    if args.import_journal:
        for day, mono, away in found:
            store.mark_unlock(mono, away, today=day)
    result = {"unlocks_in_journal": len(found)} | evaluate(store, found)
    text = json.dumps(result, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
