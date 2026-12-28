"""The Identity decision engine over a segment stream (ADR-0007).

Ties the experts (keystroke, pointer), logistic fusion and the CUSUM detector
into a running decision. Each expert returns per-signal evidence, the fusion is
a weighted sum over all of them, so every signal's contribution is exact and
the explanation is the sum read term by term. This is the Python reference the
Rust agent will later have to match by replay (FR-71).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .evidence import Cusum, LogisticFusion, RecognitionMeter, probability_from_evidence
from .experts import (
    HabitExpert,
    HabitTemplate,
    KeystrokeExpert,
    KeystrokeTemplate,
    PointerExpert,
    PointerTemplate,
)
from .fine import FineTemplate
from .segment import Segment


@dataclass
class IdentityEngine:
    genuine: KeystrokeTemplate
    # The impostor reference. None means no impostor population is enrolled;
    # the experts then fall back to a wide reference around the genuine model,
    # which is weaker but honest. Never pass the genuine template here: the
    # LLR would be identically zero and the channel inert.
    reference: KeystrokeTemplate | None = None
    # Pointer templates are optional: without them the engine is blind when
    # nobody types, which is exactly the gap the pointer expert closes.
    pointer: PointerTemplate | None = None
    pointer_reference: PointerTemplate | None = None
    # Modes: one keystroke template per regime of the same person (decision
    # engine 6.1). When given, a segment is scored against its best-matching
    # mode, so a person on two keyboards is not their own impostor, while an
    # impostor still has to be far from every mode. `genuine` is then only a
    # fallback and may be any of them.
    modes: list[KeystrokeTemplate] | None = None
    # Habits (shortcuts, pointing shape, application sequence): optional like
    # the pointer, with its own population reference when one is enrolled.
    habits: HabitTemplate | None = None
    habits_reference: HabitTemplate | None = None
    # Per usage (application category, context.CATEGORIES index): how I type
    # and point when I play, write, browse... A segment whose category has its
    # own templates is scored against those only, so an impostor cannot
    # borrow my gaming rhythm while writing; a category without them falls
    # back to the global templates above. Keystrokes get modes within a usage
    # too: chatting in a game is still me, typing as I write.
    context_keystroke: dict[int, list[KeystrokeTemplate]] = field(default_factory=dict)
    context_pointer: dict[int, PointerTemplate] = field(default_factory=dict)
    # The fine mode's own template, given only once it has proven its worth.
    fine: FineTemplate | None = None
    # Alarm threshold, from the measured run length to a false alarm on my own
    # traces (research/results/2026-12-28-false-alarms).
    cusum_h: float = 35.0
    # Prior of the displayed probability: P(impostor) = 0.5, where the bar
    # turns red, is reached at S = 25 dB.
    prior_db: float = -25.0
    # Prior of the recognition meter: what it says before any evidence.
    recognition_prior_db: float = -10.0
    # The most one signal may accuse in one segment. Its observations come from
    # one gesture or one scroll and the models' tails are not exact: without a
    # bound, one odd flick of the wheel reached 120 dB and raised the alarm by
    # itself.
    accuse_cap_db: float = 10.0
    keystroke_expert: KeystrokeExpert = field(
        default_factory=lambda: KeystrokeExpert(fallback_vouch_cap_db=1.0))
    pointer_expert: PointerExpert = field(default_factory=PointerExpert)
    habit_expert: HabitExpert = field(default_factory=HabitExpert)
    fusion: LogisticFusion = field(default_factory=LogisticFusion)
    min_quality: int = 4
    # Bound of the recognition meter on each side, in decibans.
    recognition_bound_db: float = 20.0

    def __post_init__(self) -> None:
        self._cusum = Cusum(h=self.cusum_h)
        self._recognition = RecognitionMeter(bound_db=self.recognition_bound_db)
        if self.reference is not None and self.reference is self.genuine:
            raise ValueError(
                "reference must not be the genuine template: evidence would be "
                "identically zero. Pass None to use the wide fallback."
            )
        if self.pointer_reference is not None and self.pointer_reference is self.pointer:
            raise ValueError("pointer_reference must not be the genuine pointer template")
        if self.habits_reference is not None and self.habits_reference is self.habits:
            raise ValueError("habits_reference must not be the genuine habit template")

    @property
    def reference_kind(self) -> str:
        return "population" if self.reference is not None else "wide-fallback"

    def _keystroke_evidence(self, seg: Segment) -> tuple[dict[str, float], int]:
        """Against the best-matching mode when modes are enrolled: the mode
        with the least total evidence for the impostor hypothesis. Its
        per-signal contributions are what gets explained."""
        ref = self.reference or KeystrokeTemplate()
        ctx = self.context_keystroke.get(seg.category) if seg.category is not None else None
        candidates = ctx or self.modes or [self.genuine]
        best: tuple[dict[str, float], int] | None = None
        best_total = None
        for tpl in candidates:
            ev, n = self.keystroke_expert.evidence(seg, tpl, ref)
            total = sum(ev.values())
            if best is None or total < best_total:
                best, best_total = (ev, n), total
        return best  # type: ignore[return-value]

    def _collect(self, seg: Segment) -> tuple[dict[str, float], int]:
        """Per-signal evidence from every enrolled expert, and total quality.
        Only what the hand did: a mouse button that sends a shortcut through a
        virtual keyboard, held 0 ms, looked like someone else. Injected input
        is the Humanity channel's business."""
        seg = seg.by_hand()
        ev, n = self._keystroke_evidence(seg)
        pointer = self.pointer
        if seg.category is not None and seg.category in self.context_pointer:
            pointer = self.context_pointer[seg.category]
        if pointer is not None:
            pev, pn = self.pointer_expert.evidence(
                seg, pointer, self.pointer_reference or PointerTemplate()
            )
            ev.update(pev)
            n += pn
        if self.habits is not None:
            hev, hn = self.habit_expert.evidence(seg, self.habits, self.habits_reference)
            ev.update(hev)
            n += hn
        fine = self.fine  # locked from another thread at any time
        if fine is not None and seg.fine:
            fev, fn = fine.evidence(seg)
            ev.update(fev)
            n += fn
        return {k: min(v, self.accuse_cap_db) for k, v in ev.items()}, n

    def unlocked(self) -> None:
        """The screen was just unlocked: who is there is an open question, so
        recognition starts from even odds rather than from the prior. The
        suspicion already gathered stays, or locking and unlocking would be a
        way to erase it."""
        self._recognition.r = min(self.recognition_bound_db, -self.recognition_prior_db)

    def add(self, evidence_db: float) -> bool:
        """Evidence that belongs to no segment (an opening), counted once.
        True when it raises the alarm."""
        self._recognition.update(evidence_db)
        alarmed = self._cusum.update(evidence_db)
        if alarmed:
            self._cusum.reset()
        return alarmed

    @property
    def suspicion(self) -> float:
        """Evidence gathered towards the next alarm, 0 when there is none."""
        return self._cusum.s

    @property
    def confidence(self) -> float:
        return self._confidence()

    def step(self, seg: Segment, skip: tuple[str, ...] = ()) -> "Decision":
        """`skip` names signals already counted elsewhere for this segment."""
        contributions, n = self._collect(seg)
        if skip:
            contributions = {k: v for k, v in contributions.items() if k not in skip}
        # Quality gate: a segment with too few observations does not vote.
        if n < self.min_quality:
            return Decision(seg, evidence_db=0.0, cumulative=self._cusum.s,
                            p_impostor=self._p(self._cusum.s), alarmed=False,
                            quality=n, contributions={},
                            confidence=self._confidence())
        weighted = self.fusion.contributions(contributions)
        fused = self.fusion.fuse(contributions)
        alarmed = self._cusum.update(fused)
        self._recognition.update(fused)
        # The statistic at the moment of decision, before any reset, is what
        # the decision reports and what the probability is derived from.
        s_at_decision = self._cusum.s
        if alarmed:
            # L4: alert, full decision event, and the statistic resets so that
            # one alarm does not make every later window "alarmed" for good
            # (decision engine 4.3).
            self._cusum.reset()
        return Decision(seg, evidence_db=fused, cumulative=s_at_decision,
                        p_impostor=self._p(s_at_decision), alarmed=alarmed,
                        quality=n, contributions=weighted,
                        confidence=self._confidence())

    def _p(self, s: float) -> float:
        return probability_from_evidence(s, self.prior_db)

    def _confidence(self) -> float:
        """P(the enrolled user) from the recognition meter and the prior."""
        return 1.0 - probability_from_evidence(self._recognition.r,
                                              self.recognition_prior_db)

    def reset(self) -> None:
        self._cusum.reset()
        self._recognition.reset()


@dataclass(frozen=True)
class Decision:
    segment: Segment
    evidence_db: float
    cumulative: float
    p_impostor: float
    alarmed: bool
    quality: int
    # Weighted per-signal contributions; they sum to evidence_db minus the
    # fusion bias. This is what the explanation renders.
    contributions: dict[str, float] = field(default_factory=dict)
    # How sure the engine is that this is the enrolled user, from the
    # two-sided recognition meter; unlike 1 - p_impostor it is not floored at
    # the prior.
    confidence: float = 0.0
