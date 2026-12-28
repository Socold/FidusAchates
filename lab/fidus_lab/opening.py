"""The opening routine: what I do in the first minute after an unlock.

People do nearly the same things each time they open their session. The habits
expert sees them one segment at a time, mixed with the rest of the day; this
module takes the minute after an unlock as one unit and learns it apart.

Everything here comes from the reduced trace and the content-free focus
category. A click has a rank and a delay, never a place: positions are not
recorded.

Three variants are learned separately, chosen by a rule because there are too
few openings to find groups in: a login, a return after a short absence, a
return after a long one. A variant says nothing before `MIN_OPENINGS`.

The evidence is bounded on both sides. An unusual opening alone must never
turn the bar red (above 50 %, which is 25 dB with the engine's prior): a person
may change habits. And a usual one may only vouch a little, since without other
people's openings to compare with, what I share with everyone counts as mine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .context import CATEGORIES, ContextEvent
from .evidence import deciban_from_logpdf
from .experts.habits import N_OCTANTS, REST_US, Gesture, gestures, octant
from .segment import Segment
from .stats import Categorical
from .trace import EventKind, Record

WINDOW_US = 60_000_000
SHORT_ABSENCE_US = 30 * 60 * 1_000_000
MIN_OPENINGS = 10
RANKS = 3
# Bounds of one opening, in decibans: for suspicion, below the 25 dB at which
# the bar turns red; for trust, what an unreferenced comparison deserves.
MAX_SUSPICION_DB = 9.0
MAX_TRUST_DB = 6.0
# One observation cannot decide an opening.
CLAMP_DB = 3.0
# Above this, the console calls an opening unusual.
UNUSUAL_DB = 3.0

VARIANTS = ("login", "short", "long")

# Upper bounds of the bins; the last bin is everything above.
FIRST_DELAY_US = (1_000_000, 3_000_000, 10_000_000, 30_000_000)
CLICK_DELAY_US = (3_000_000, 8_000_000, 20_000_000, 40_000_000)
CLICK_HOLD_US = (60_000, 90_000, 130_000)
LENGTH_COUNTS = (50.0, 200.0, 800.0)
SPEED_COUNTS_MS = (0.3, 1.0, 3.0)
MIN_GESTURE = 20.0

# Fewest ordinary returns that make a reference.
MIN_BACKGROUND = 30
# An ordinary return: activity after this long without any, screen unlocked.
RETURN_US = 120_000_000

# (signal, rank, category)
Features = list[tuple[str, int, int]]

# What can come first, second, third.
POINTER, CLICK, WHEEL, KEY, APP = range(5)
_KIND = {EventKind.MOTION: POINTER, EventKind.BUTTON_DOWN: CLICK,
         EventKind.WHEEL: WHEEL, EventKind.KEY_DOWN: KEY}

LABELS = {
    "O1_first_delay": "time before the first action after unlocking",
    "O2_order": "order of the first actions (pointer, click, wheel, keys, application)",
    "O3_direction": "direction of the first movements",
    "O4_length": "length of the first movements",
    "O5_speed": "speed of the first movements",
    "O6_click_delay": "time before the first clicks",
    "O7_click_hold": "how long the first clicks are held",
    "O8_application": "first applications",
}


def variant_of(away_us: int | None) -> str:
    """The variant of an opening from how long I was away; None is a login."""
    if away_us is None:
        return "login"
    return "short" if away_us < SHORT_ABSENCE_US else "long"


def _bin(value: float, bounds: tuple) -> int:
    for i, b in enumerate(bounds):
        if value < b:
            return i
    return len(bounds)


@dataclass
class Opening:
    start_us: int
    away_us: int | None
    records: list[Record] = field(default_factory=list)
    context: list[ContextEvent] = field(default_factory=list)

    @property
    def variant(self) -> str:
        return variant_of(self.away_us)

    @property
    def end_us(self) -> int:
        return self.start_us + WINDOW_US


def own_records(op: Opening) -> list[Record]:
    """The opening's records, without a pointer movement already under way at
    the unlock: it began on the lock screen."""
    recs = [r for r in op.records if op.start_us <= r.time_us <= op.end_us]
    i, last = 0, op.start_us
    while (i < len(recs) and recs[i].event.kind == EventKind.MOTION
           and recs[i].time_us - last < REST_US):
        last = recs[i].time_us
        i += 1
    return recs[i:]


def _speed(g: Gesture) -> float:
    ms = (g.path[-1][0] - g.path[0][0]) / 1000.0
    travel = sum(math.hypot(x1 - x0, y1 - y0) for (_, x0, y0), (_, x1, y1)
                 in zip(g.path, g.path[1:], strict=False))
    return travel / ms if ms > 0 else 0.0


# name -> number of categories. Ranked signals get one model per rank, since
# the first movement and the third are not the same habit.
_K = {
    "O1_first_delay": len(FIRST_DELAY_US) + 1,
    "O2_order": 5,
    "O3_direction": N_OCTANTS,
    "O4_length": len(LENGTH_COUNTS) + 1,
    "O5_speed": len(SPEED_COUNTS_MS) + 1,
    "O6_click_delay": len(CLICK_DELAY_US) + 1,
    "O7_click_hold": len(CLICK_HOLD_US) + 1,
    # The last value is "no application change", a habit of its own.
    "O8_application": len(CATEGORIES) + 1,
}


def features(op: Opening, closed: bool = True) -> Features:
    """What the opening shows, as (signal, rank, category). While the window
    is still open (`closed` False), what has not happened yet is not counted
    as absent."""
    recs = own_records(op)
    ctx = [e for e in op.context if op.start_us <= e.time_us <= op.end_us]
    if not recs and not ctx:
        return []  # unlocked and left alone: nothing to judge
    out: Features = []

    firsts: dict[int, int] = {}
    for r in recs:
        k = _KIND.get(r.event.kind)
        if k is not None:
            firsts.setdefault(k, r.time_us)
    if firsts:
        out.append(("O1_first_delay", 0,
                    _bin(min(firsts.values()) - op.start_us, FIRST_DELAY_US)))
    if ctx:
        firsts[APP] = min(e.time_us for e in ctx)
    for rank, (kind, _) in enumerate(sorted(firsts.items(), key=lambda kv: (kv[1], kv[0]))[:RANKS]):
        out.append(("O2_order", rank, kind))

    if recs:
        gs = [g for g in gestures(Segment(recs[0].time_us, recs[-1].time_us, recs))
              if g.distance >= MIN_GESTURE]
        for rank, g in enumerate(gs[:RANKS]):
            out.append(("O3_direction", rank, octant(*g.end)))
            out.append(("O4_length", rank, _bin(g.distance, LENGTH_COUNTS)))
            out.append(("O5_speed", rank, _bin(_speed(g), SPEED_COUNTS_MS)))

    down: dict[int | None, tuple[int, int]] = {}
    clicks = 0
    for r in recs:
        if r.event.kind == EventKind.BUTTON_DOWN and clicks < RANKS:
            out.append(("O6_click_delay", clicks, _bin(r.time_us - op.start_us, CLICK_DELAY_US)))
            down[r.event.button] = (r.time_us, clicks)
            clicks += 1
        elif r.event.kind == EventKind.BUTTON_UP and r.event.button in down:
            t, rank = down.pop(r.event.button)
            out.append(("O7_click_hold", rank, _bin(r.time_us - t, CLICK_HOLD_US)))

    for rank, e in enumerate(ctx[:RANKS]):
        out.append(("O8_application", rank, e.category))
    if closed and not ctx:
        out.append(("O8_application", 0, len(CATEGORIES)))
    return out


@dataclass
class VariantModel:
    n: int
    models: dict[tuple[str, int], Categorical] = field(default_factory=dict)


def _model(seen: list[Features]) -> VariantModel:
    values: dict[tuple[str, int], list[int]] = {}
    for f in seen:
        for sig, rank, v in f:
            values.setdefault((sig, rank), []).append(v)
    return VariantModel(len(seen), {k: Categorical.fit(vs, _K[k[0]]) for k, vs in values.items()})


def background(seen: list[Features]) -> VariantModel | None:
    """My ordinary returns to the machine, without an unlock: the reference an
    opening is compared with. Against a uniform one every minute of mine
    passed for a usual opening (research/results/2026-12-28-opening). The
    first delay has no meaning there, so it is left out."""
    kept = [[x for x in f if x[0] != "O1_first_delay"] for f in seen]
    kept = [f for f in kept if f]
    return _model(kept) if len(kept) >= MIN_BACKGROUND else None


@dataclass
class OpeningTemplate:
    variants: dict[str, VariantModel] = field(default_factory=dict)

    @classmethod
    def fit(cls, openings: list[Opening]) -> "OpeningTemplate":
        return cls.of([(op.variant, features(op)) for op in openings])

    @classmethod
    def of(cls, seen: list[tuple[str, Features]]) -> "OpeningTemplate":
        by: dict[str, list[Features]] = {}
        for variant, f in seen:
            if f:
                by.setdefault(variant, []).append(f)
        return cls({name: _model(fs) for name, fs in by.items()})

    def count(self, variant: str) -> int:
        m = self.variants.get(variant)
        return m.n if m else 0


@dataclass(frozen=True)
class Verdict:
    variant: str
    learned: int
    # Bounded total and per-signal parts, evidence for someone else.
    evidence_db: float = 0.0
    contributions: dict[str, float] = field(default_factory=dict)

    @property
    def state(self) -> str:
        """learning, empty, usual or unusual."""
        if self.learned < MIN_OPENINGS:
            return "learning"
        if not self.contributions:
            return "empty"
        return "unusual" if self.evidence_db > UNUSUAL_DB else "usual"

    def reasons(self, n: int = 2) -> list[str]:
        """The strongest signals on the side of the verdict, in words."""
        sign = 1 if self.evidence_db > UNUSUAL_DB else -1
        top = sorted(self.contributions.items(), key=lambda kv: -sign * kv[1])[:n]
        return [LABELS[k] for k, v in top if sign * v > 0]


def judge(op: Opening, template: OpeningTemplate, closed: bool = True,
          reference: VariantModel | None = None) -> Verdict:
    """How unlike my openings of the same variant this one is."""
    return judge_features(op.variant, features(op, closed), template, reference)


def judge_features(variant: str, seen: Features, template: OpeningTemplate,
                   reference: VariantModel | None = None) -> Verdict:
    """Against `reference` (see `background`), or uniform without one. Ranks
    of one signal are averaged, not summed: the three first movements are one
    habit seen three times."""
    m = template.variants.get(variant)
    n = m.n if m else 0
    if m is None or n < MIN_OPENINGS:
        return Verdict(variant, n)
    per: dict[str, list[float]] = {}
    for sig, rank, v in seen:
        g = m.models.get((sig, rank))
        r = reference.models.get((sig, rank)) if reference else None
        if g is None or (reference is not None and r is None):
            continue
        e = deciban_from_logpdf(r.logpmf(v) if r else -math.log(g.k), g.logpmf(v))
        per.setdefault(sig, []).append(max(-CLAMP_DB, min(CLAMP_DB, e)))
    # Trust in the model grows with what it has seen: half at 10 openings.
    w = n / (n + MIN_OPENINGS)
    parts = {k: w * sum(v) / len(v) for k, v in per.items()}
    raw = sum(parts.values())
    total = max(-MAX_TRUST_DB, min(MAX_SUSPICION_DB, raw))
    if raw:
        # The parts shown must sum to the evidence used, bound included.
        parts = {k: v * total / raw for k, v in parts.items()}
    return Verdict(variant, n, total, parts)


@dataclass
class OpeningWatch:
    """The live side: collects the minute after each unlock."""

    current: Opening | None = None

    def unlocked(self, at_us: int, away_us: int | None) -> Opening:
        self.current = Opening(at_us, away_us)
        return self.current

    def record(self, r: Record) -> None:
        op = self.current
        if op is not None and op.start_us <= r.time_us <= op.end_us:
            op.records.append(r)

    def context(self, e: ContextEvent) -> None:
        op = self.current
        if op is not None and op.start_us <= e.time_us <= op.end_us:
            op.context.append(e)

    def close(self, now_us: int, force: bool = False) -> Opening | None:
        """The finished opening, once its minute has passed or the screen
        locks again."""
        op = self.current
        if op is None or not (force or now_us > op.end_us):
            return None
        self.current = None
        return op

    def covers(self, start_us: int) -> bool:
        op = self.current
        return op is not None and op.start_us <= start_us <= op.end_us
