"""What the daemon knows of my openings, and whether it may count them.

Openings and ordinary returns (activity after two idle minutes, no lock) are
read back from the stored days. A closed day never changes, so only its
features are kept in memory and it is read once per run.

An opening counts in the decision only when my own data shows that it is one:
each opening judged by the others must stand apart from my ordinary returns,
and must rarely be called unusual. Until then the console shows it and the
engine ignores it. Passing says the routine is recognisable, not that a
stranger would fail it; that takes guests.
"""

from __future__ import annotations

import bisect
import datetime as dt
from dataclasses import dataclass, field

from .metrics import eer_exact
from .opening import (
    MIN_OPENINGS,
    RETURN_US,
    UNUSUAL_DB,
    WINDOW_US,
    Features,
    Opening,
    OpeningTemplate,
    VariantModel,
    background,
    features,
    judge_features,
)
from .storage import Store

MAX_EER = 0.25
MAX_FALSE_UNUSUAL = 0.10


@dataclass(frozen=True)
class Proof:
    judged: int = 0
    # Openings against ordinary returns; 0.5 is chance.
    eer: float | None = None
    false_unusual: float | None = None

    @property
    def stands(self) -> bool:
        return (self.judged >= MIN_OPENINGS and self.eer is not None and self.eer <= MAX_EER
                and self.false_unusual is not None and self.false_unusual <= MAX_FALSE_UNUSUAL)


def prove(seen: list[tuple[str, Features]], returns: list[Features]) -> Proof:
    """Leave-one-out on my openings; half of the returns make the reference,
    the other half are the ones to tell apart."""
    ref = background(returns[::2])
    if ref is None:
        return Proof()
    own, other = [], []
    for i, (variant, f) in enumerate(seen):
        v = judge_features(variant, f, OpeningTemplate.of(seen[:i] + seen[i + 1:]), ref)
        if v.contributions:
            own.append(v.evidence_db)
    full = OpeningTemplate.of(seen)
    for variant in full.variants:
        for f in returns[1::2]:
            v = judge_features(variant, f, full, ref)
            if v.contributions:
                other.append(v.evidence_db)
    if not own or not other:
        return Proof(len(own))
    return Proof(len(own), round(eer_exact(own, other), 3),
                 round(sum(e > UNUSUAL_DB for e in own) / len(own), 3))


def ordinary_returns(run: list, context: list, openings: list[tuple[int, int]]) -> list[Features]:
    """Features of each minute that follows an idle stretch, unlocks aside.
    `openings` are (start, end) spans to stay away from."""
    times = [r.time_us for r in run]
    out = []
    for i in range(1, len(times)):
        if times[i] - times[i - 1] < RETURN_US:
            continue
        start = times[i] - 400_000  # so the first movement is not taken as under way
        if any(a - RETURN_US <= start <= b for a, b in openings):
            continue
        j = bisect.bisect_right(times, start + WINDOW_US)
        f = features(Opening(start, None, run[i:j],
                             [e for e in context if start <= e.time_us <= start + WINDOW_US]))
        if f:
            out.append(f)
    return out


@dataclass
class OpeningLearner:
    store: Store
    template: OpeningTemplate = field(default_factory=OpeningTemplate)
    reference: VariantModel | None = None
    proof: Proof = field(default_factory=Proof)
    _days: dict[str, tuple[list, list]] = field(default_factory=dict)

    def refresh(self, today: dt.date | None = None) -> None:
        now = (today or dt.date.today()).isoformat()
        days = self.store.days()
        self._days = {d: v for d, v in self._days.items() if d in days and d < now}
        for day in days:
            if day not in self._days:
                self._days[day] = self._read(day)
        seen = [x for d in days for x in self._days[d][0]]
        returns = [x for d in days for x in self._days[d][1]]
        self.template = OpeningTemplate.of(seen)
        self.reference = background(returns)
        self.proof = prove(seen, returns)

    def _read(self, day: str) -> tuple[list, list]:
        runs, context, openings, spans = self.store.opening_day(day)
        seen = [(o.variant, f) for o in openings if (f := features(o))]
        return seen, [f for run in runs for f in ordinary_returns(run, context, spans)]
