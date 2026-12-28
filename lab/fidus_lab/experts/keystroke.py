"""A first keystroke expert (work packages 4-5, in Python per ADR-0010).

It models two things the recorder gives us content-free:
- hold time per key class (down-to-up of the same key),
- inter-key-down latency per biomechanical digraph class.

Both are latencies, so both are modelled log-normal (design review B7). The
expert compares a segment's observations against a genuine template and against
an impostor reference, and returns evidence in decibans for the whole segment.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from ..evidence import deciban_from_logpdf, pooled
from ..segment import Segment
from ..stats import Distribution, fit_best, wide_reference
from ..trace import EventKind, KeyClass, has_digraph


def _hold_times(seg: Segment) -> list[tuple[KeyClass, float]]:
    """Match each key-up to the oldest pending key-down of the same class.

    The trace carries no key identity, only its class, so two letters held at
    once (rollover, which fast typing does all the time) cannot be told apart.
    Keys are mostly released in the order they were pressed, so first-in,
    first-out is the right guess. Keeping only the last down per class, as
    before, overwrote the first one: its hold was measured from the wrong
    down and the second was lost (53.5 % of CMU repetitions; the keystroke
    expert's EER on CMU went from 0.219 to 0.129 with this matcher)."""
    pending: dict[KeyClass, deque[int]] = {}
    out: list[tuple[KeyClass, float]] = []
    for r in seg.records:
        kc = r.event.key_class
        if r.event.kind == EventKind.KEY_DOWN:
            pending.setdefault(kc, deque()).append(r.time_us)
        elif r.event.kind == EventKind.KEY_UP and pending.get(kc):
            out.append((kc, float(r.time_us - pending[kc].popleft())))
    return out


def _digraph_latencies(seg: Segment) -> list[tuple[int, float]]:
    """Inter-key-down intervals tagged with the current key's digraph class."""
    out: list[tuple[int, float]] = []
    last_t: int | None = None
    for r in seg.records:
        if r.event.kind != EventKind.KEY_DOWN:
            continue
        # NONE is written as 0x18, not 0: a truthiness test let "no digraph"
        # through as a fake class 24 (first key, modifiers, keys outside the
        # letter block).
        if last_t is not None and has_digraph(r.event.digraph):
            out.append((r.event.digraph, float(r.time_us - last_t)))
        last_t = r.time_us
    return out


@dataclass
class KeystrokeTemplate:
    """Fitted per-class distributions for one actor (genuine or reference)."""

    # Each class is a single log-normal, or a two-component mixture when the
    # data is clearly bimodal (the close-impostor remedy, decision engine 3).
    hold: dict[int, Distribution] = field(default_factory=dict)
    digraph: dict[int, Distribution] = field(default_factory=dict)

    @classmethod
    def fit(cls, segments: list[Segment], min_obs: int = 4) -> "KeystrokeTemplate":
        holds: dict[int, list[float]] = {}
        digs: dict[int, list[float]] = {}
        for seg in segments:
            for kc, dt in _hold_times(seg):
                holds.setdefault(int(kc), []).append(dt)
            for dc, dt in _digraph_latencies(seg):
                digs.setdefault(dc, []).append(dt)
        hold = {k: fit_best(v) for k, v in holds.items() if len(v) >= min_obs}
        digraph = {k: fit_best(v) for k, v in digs.items() if len(v) >= min_obs}
        return cls(hold=hold, digraph=digraph)


@dataclass
class KeystrokeExpert:
    name: str = "keystroke"
    # Per-observation evidence is clamped so one weird keystroke cannot swamp
    # the segment (robustness against outliers and model tails).
    clamp_db: float = 6.0
    # At most this many observations' worth per signal and segment.
    n_eff_max: int = 20
    # Without a population for its class, how much one signal may say "this is
    # me" in one segment (see PointerExpert.fallback_vouch_cap_db). The engine
    # sets it; None, the default, measures the bare expert.
    fallback_vouch_cap_db: float | None = None

    def evidence(
        self,
        seg: Segment,
        genuine: KeystrokeTemplate,
        reference: KeystrokeTemplate,
    ) -> tuple[dict[str, float], int]:
        """Per-signal decibans for the segment, and the observation count.

        Keys name the signal family and class ("A01_hold_letter",
        "A05_digraph_5"), so the fusion can weight them and the explanation
        can show them as separate bars, not one opaque number.
        """
        per: dict[str, list[float]] = {}
        n = 0
        referenced = set()
        for kc, dt in _hold_times(seg):
            e = self._one(dt, genuine.hold.get(int(kc)), reference.hold.get(int(kc)))
            key = f"A01_hold_{KeyClass(kc).name.lower()}"
            if int(kc) in reference.hold:
                referenced.add(key)
            per.setdefault(key, []).append(e)
            n += 1
        for dc, dt in _digraph_latencies(seg):
            e = self._one(dt, genuine.digraph.get(dc), reference.digraph.get(dc))
            key = f"A05_digraph_{dc}"
            if dc in reference.digraph:
                referenced.add(key)
            per.setdefault(key, []).append(e)
            n += 1
        out = {k: pooled(v, self.n_eff_max) for k, v in per.items()}
        cap = self.fallback_vouch_cap_db
        if cap is not None:
            out = {k: v if k in referenced else max(v, -cap) for k, v in out.items()}
        return out, n

    def _one(self, x: float, g: Distribution | None, r: Distribution | None) -> float:
        # Need the genuine model; without an impostor model, fall back to a wide
        # reference so an out-of-distribution value still scores as suspicious.
        if g is None:
            return 0.0
        logp_g = g.logpdf(x)
        logp_r = r.logpdf(x) if r is not None else self._wide_logpdf(x, g)
        e = deciban_from_logpdf(logp_r, logp_g)
        return max(-self.clamp_db, min(self.clamp_db, e))

    @staticmethod
    def _wide_logpdf(x: float, g: Distribution) -> float:
        # A reference three times as broad as the genuine model's envelope,
        # same centre. For a mixture the envelope is its overall moments, so
        # the reference stays unimodal and wide while the genuine density
        # stays sharp: that contrast is what exposes a close impostor.
        return wide_reference(g).logpdf(x)


def hold_dispersion_ratio(seg: Segment, tpl: KeystrokeTemplate,
                          min_per_class: int = 4) -> tuple[float, int]:
    """How much more scattered the segment's holds are than the template's, per
    key class: the standard deviation of log-holds over the template's sigma
    (the pooled component sigma for a mixture), averaged with the hold counts
    as weights. Returns the ratio and the holds it rests on (0 if none).

    A tool that re-times keys between the keyboard and the recorder adds the
    same zero-mean noise to every hold, and my holds are tight; the ratio is
    the candidate cue (research/articles/2026-11-04-hiding-for-real.md). On my
    own free text it overlaps kloak's (`fidus_lab.retiming_check`), so it is
    measured, not used to label anything."""
    import math
    import statistics

    from ..stats import LogNormalMixture

    by: dict[int, list[float]] = {}
    for kc, dt in _hold_times(seg):
        if dt > 0:
            by.setdefault(int(kc), []).append(math.log(dt))
    num = 0.0
    n = 0
    for kc, logs in by.items():
        d = tpl.hold.get(kc)
        if d is None or len(logs) < min_per_class:
            continue
        sigma = (math.sqrt((d.sigmas[0] ** 2 + d.sigmas[1] ** 2) / 2)
                 if isinstance(d, LogNormalMixture) else d.sigma)
        if sigma <= 0:
            continue
        num += len(logs) * statistics.pstdev(logs) / sigma
        n += len(logs)
    return (num / n, n) if n else (0.0, 0)
