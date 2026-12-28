"""A reference made of public data, for someone who has no guests.

`python -m fidus_lab.public_reference --balabit DIR [--mine] [--out FILE]`

Without other people's data the engine compares me with a widened copy of
myself, which any hand on my mouse resembles. This builds a reference from the
Balabit users instead, and measures whether it helps before anything uses it.

Only signals that depend little on the hardware may enter: a reference that
recognises someone else's mouse would call every stranger on *my* mouse me.
Speeds, distances in counts and wheel cadence are therefore left out.

Measured on Balabit with three groups that never mix: the user, half of the
others as reference, the other half as impostors, and then the halves
exchanged. On the owner's traces (`--mine`), what the reference does to my own
evidence. The step that decides, a real guest on my own hardware, cannot be
done here.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .corpus import balabit_sessions, load_balabit_labels, load_balabit_session
from .experts import HabitExpert, HabitTemplate, PointerExpert, PointerTemplate
from .learning import spread
from .metrics import eer_exact
from .segment import Segment, segment_trace

# Durations and shapes of a gesture; nothing in counts or counts per second.
POINTER_SIGNALS = ("B09_pause_before_click", "B10_click_duration")
HABIT_SIGNALS = ("B07_overshoot", "B08_micro_corrections", "B15_approach", "B25_departure")
MAX_SEGMENTS = 300


def light(p: PointerTemplate, h: HabitTemplate) -> tuple[PointerTemplate, HabitTemplate]:
    """The templates with the hardware-light signals only."""
    return (PointerTemplate(models={k: v for k, v in p.models.items() if k in POINTER_SIGNALS}),
            HabitTemplate(categorical={k: v for k, v in h.categorical.items()
                                       if k in HABIT_SIGNALS}))


def fit_light(segments: list[Segment]) -> tuple[PointerTemplate, HabitTemplate]:
    segs = spread(segments, MAX_SEGMENTS)
    return light(PointerTemplate.fit(segs), HabitTemplate.fit(segs))


def session_score(segs: list[Segment], own, ref) -> float | None:
    """Mean evidence per segment of a session, light signals only."""
    pe, he = PointerExpert(), HabitExpert()
    rp, rh = ref if ref else (PointerTemplate(), None)
    out = []
    for s in segs:
        a, n = pe.evidence(s, own[0], rp)
        b, m = he.evidence(s, own[1], rh)
        if n + m >= 4:
            out.append(sum(a.values()) + sum(b.values()))
    return statistics.fmean(out) if out else None


def _one_user(u: str, train: dict, test: dict, own: dict) -> dict[str, float]:
    others = [o for o in sorted(train) if o != u]
    got: dict[str, list[float]] = {"fallback": [], "public": []}
    for ref_users, imp in ((others[::2], others[1::2]), (others[1::2], others[::2])):
        ref = fit_light([s for o in ref_users for s in spread(train[o], MAX_SEGMENTS // 4)])
        for name, r in (("fallback", None), ("public", ref)):
            gen = [x for s in test[u] if (x := session_score(s, own[u], r)) is not None]
            bad = [x for o in imp for s in test[o]
                   if (x := session_score(s, own[u], r)) is not None]
            if gen and bad:
                got[name].append(eer_exact(gen, bad))
    return {n: statistics.fmean(v) for n, v in got.items() if v}


def compare(train: dict[str, list[Segment]], test: dict[str, list[list[Segment]]],
            jobs: int = 1) -> dict:
    """Session EER per user, with the wide fallback and with the public
    reference; one process per user when `jobs` allows."""
    users = sorted(train)
    own = {u: fit_light(train[u]) for u in users}
    train = {u: spread(train[u], MAX_SEGMENTS) for u in users}
    n = len(users)
    args = (users, [train] * n, [test] * n, [own] * n)
    if jobs > 1:
        with ProcessPoolExecutor(jobs) as pool:
            each = list(pool.map(_one_user, *args))
    else:
        each = list(map(_one_user, *args))
    out = {}
    for name in ("fallback", "public"):
        v = {u: e[name] for u, e in zip(users, each, strict=True) if name in e}
        out[name] = {"mean": round(statistics.fmean(v.values()), 3),
                     "worst": round(max(v.values()), 3),
                     "per_user": {u: round(x, 3) for u, x in v.items()}}
    return out


def load_balabit(root: str) -> tuple[dict, dict]:
    illegal = load_balabit_labels(str(Path(root) / "public_labels.csv"))
    train = {u: [s for p in ps for s in segment_trace(load_balabit_session(p))]
             for u, ps in balabit_sessions(root, "training").items()}
    test = {u: [spread(list(segment_trace(load_balabit_session(p))), 20)
                for p in ps if illegal.get(Path(p).name) is False]
            for u, ps in balabit_sessions(root, "test").items()}
    return train, test


def mine(train: dict[str, list[Segment]], data: Path) -> dict:
    """My newest 30 % scored with the model of my oldest 70 %, with and
    without the public reference."""
    from . import vault
    from .storage import Store

    key = vault.keyring_key(create=False)
    if key is not None:
        vault.configure(vault.Vault(key))
    segs, _ = Store(data).load_owner()
    cut = int(len(segs) * 0.7)
    own = fit_light(segs[:cut])
    ref = fit_light([s for u in train for s in spread(train[u], MAX_SEGMENTS // 8)])
    out = {}
    for name, r in (("fallback", None), ("public", ref)):
        xs = [x for s in spread(segs[cut:], 600) if (x := session_score([s], own, r)) is not None]
        out[name] = {"segments": len(xs), "mean_db": round(statistics.fmean(xs), 2),
                     "share_against_me": round(sum(x > 0 for x in xs) / len(xs), 3)}
    return out


def main(argv: list[str]) -> int:
    from .storage import default_root

    ap = argparse.ArgumentParser(prog="python -m fidus_lab.public_reference")
    ap.add_argument("--balabit", required=True)
    ap.add_argument("--mine", action="store_true")
    ap.add_argument("--data", default=str(default_root()))
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    train, test = load_balabit(args.balabit)
    result = {"balabit_session_eer": compare(train, test, args.jobs)}
    if args.mine:
        result["mine"] = mine(train, Path(args.data))
    text = json.dumps(result, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
