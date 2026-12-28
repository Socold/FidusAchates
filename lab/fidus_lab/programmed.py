"""Programmed buttons (A19): a mouse button that a program turns into a
shortcut. Observed only, never counted.

A tool such as Solaar sends the shortcut through a virtual keyboard. How long
its keys are held is the program's doing and says nothing of the hand, so the
identity signals leave it out (`Segment.by_hand`). That the button is used, for
which shortcut and in which kind of application, is a habit of its owner.

This module only describes that habit and what it would be worth: in how many
of my sessions a button known from the days before is pressed, and in how many
guest sessions. Nothing here reaches the engine. If it ever counts, it may only
confirm, and little: not pressing a button accuses no one, and a program can
press it too.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from .context import CATEGORIES
from .learning import active_seconds, split_sessions
from .segment import Segment
from .trace import EventKind, KeyClass, Record, ShortcutClass

# One press comes out within a millisecond or so. Longer or richer, it is a
# program typing, which the Attribution channel deals with.
SPLIT_US = 50_000
MAX_PRESS_US = 100_000
MAX_KEYS = 4
# A button is known after this many presses, on this many days.
KNOWN_PRESSES = 5
KNOWN_DAYS = 3
MODIFIER_ALONE = "modifier alone"


@dataclass(frozen=True)
class Press:
    time_us: int
    button: str  # what it sends, as a shortcut class, never a key
    category: int | None


def _press(burst: list[Record], category: int | None) -> Press | None:
    downs = [r.event for r in burst if r.event.kind == EventKind.KEY_DOWN]
    if not 1 <= len(downs) <= MAX_KEYS or burst[-1].time_us - burst[0].time_us > MAX_PRESS_US:
        return None
    if downs[0].key_class != KeyClass.MODIFIER:
        return None
    sent = {e.shortcut for e in downs if e.key_class != KeyClass.MODIFIER}
    if len(sent) > 1 or ShortcutClass.NONE in sent:
        return None
    name = sent.pop().name.lower().replace("_", " ") if sent else MODIFIER_ALONE
    return Press(burst[0].time_us, name, category)


def presses(seg: Segment) -> list[Press]:
    """The presses of programmed buttons in a segment."""
    out: list[Press] = []
    by_device: dict[int, list[Record]] = defaultdict(list)
    for r in seg.records:
        if r.virtual and r.event.kind in (EventKind.KEY_DOWN, EventKind.KEY_UP):
            by_device[r.device].append(r)
    for records in by_device.values():
        burst: list[Record] = []
        for r in [*records, None]:
            if burst and (r is None or r.time_us - burst[-1].time_us > SPLIT_US):
                p = _press(burst, seg.category)
                if p is not None:
                    out.append(p)
                burst = []
            if r is not None:
                burst.append(r)
    return sorted(out, key=lambda p: p.time_us)


def _known(seen: dict[str, Counter]) -> set[str]:
    return {b for b, days in seen.items() if len(days) >= KNOWN_DAYS and sum(days.values()) >= KNOWN_PRESSES}


def observe(segments: list[Segment], days: list[int], guests: list[list[Segment]] | None = None) -> dict:
    """What the console shows. `days` is the day index of each segment."""
    by_day: dict[int, list[Segment]] = defaultdict(list)
    for s, d in zip(segments, days, strict=True):
        by_day[d].append(s)
    seen: dict[str, Counter] = defaultdict(Counter)
    where: Counter = Counter()
    sessions = confirmed = 0
    for d in sorted(by_day):
        known = _known(seen)  # from the days before only
        if known:
            for session in split_sessions(by_day[d], max_segments=10**9):
                sessions += 1
                confirmed += any(p.button in known for s in session for p in presses(s))
        for s in by_day[d]:
            for p in presses(s):
                seen[p.button][d] += 1
                where[CATEGORIES[p.category] if p.category is not None else "unknown"] += 1
    total = sum(sum(c.values()) for c in seen.values())
    known = _known(seen)
    guests = [g for g in guests or [] if g]
    hours = active_seconds(segments) / 3600
    return {
        "counted": False,
        "presses": total,
        "days_used": len({d for c in seen.values() for d in c}),
        "days": len(by_day),
        "per_active_hour": round(total / hours, 2) if hours else None,
        "buttons": [{"sends": b, "presses": sum(c.values()), "days": len(c), "known": b in known}
                    for b, c in sorted(seen.items(), key=lambda kv: -sum(kv[1].values()))],
        "applications": dict(where.most_common()),
        "my_sessions": sessions,
        "my_sessions_with_a_known_button": confirmed,
        "guest_sessions": len(guests),
        "guest_sessions_with_a_known_button": sum(
            any(p.button in known for s in g for p in presses(s)) for g in guests),
    }
