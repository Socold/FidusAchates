"""The decision the whole project exists to make, on synthetic typists.

Enrol on a genuine user, then: the same user is not falsely alarmed, and a
different user (impostor) is detected within a bounded number of segments. No
real corpus needed to validate the machinery; corpus numbers are separate.
"""

from fidus_lab.engine import IdentityEngine
from fidus_lab.experts import KeystrokeTemplate
from fidus_lab.segment import segment_trace
from fidus_lab.synth import Typist

# Genuine: fast, tight typist. Impostor: slower, looser. mu in log-microseconds
# (exp(11.4) ~= 90 ms hold, exp(11.9) ~= 147 ms).
GENUINE = dict(hold_mu=11.4, hold_sigma=0.25, gap_mu=11.5, gap_sigma=0.3)
IMPOSTOR = dict(hold_mu=11.9, hold_sigma=0.35, gap_mu=12.1, gap_sigma=0.4)


def segments_from(typist, n_segments, keys=40, seed_start=0):
    segs = []
    t = 0
    for i in range(n_segments):
        ty = Typist(seed=seed_start + i, **typist)
        recs = ty.type_segment(keys, start_us=t)
        segs.extend(segment_trace(recs))
        # Big gap so each call is its own segment.
        t = recs[-1].time_us + 10_000_000
    return segs


def build_engine():
    enrol = segments_from(GENUINE, n_segments=8, seed_start=100)
    genuine_tpl = KeystrokeTemplate.fit(enrol)
    # Impostor reference from a population distinct from the test impostor.
    ref = KeystrokeTemplate.fit(segments_from(IMPOSTOR, n_segments=8, seed_start=200))
    return IdentityEngine(genuine=genuine_tpl, reference=ref, cusum_h=25.0)


def test_genuine_user_is_not_alarmed():
    eng = build_engine()
    test_segs = segments_from(GENUINE, n_segments=20, seed_start=500)
    alarms = sum(1 for s in test_segs if eng.step(s).alarmed)
    assert alarms == 0, "genuine user falsely alarmed"


def test_impostor_is_detected_within_a_bound():
    eng = build_engine()
    impostor_segs = segments_from(IMPOSTOR, n_segments=20, seed_start=700)
    detected_at = None
    for i, s in enumerate(impostor_segs, start=1):
        if eng.step(s).alarmed:
            detected_at = i
            break
    assert detected_at is not None, "impostor never detected"
    assert detected_at <= 10, f"detection too slow: {detected_at} segments"


def test_evidence_points_the_right_way():
    # A genuine segment should give non-positive evidence on average.
    g = segments_from(GENUINE, 1, seed_start=900)[0]
    imp = segments_from(IMPOSTOR, 1, seed_start=901)[0]
    eng_g = build_engine().step(g).evidence_db
    eng_i = build_engine().step(imp).evidence_db
    assert eng_i > eng_g, "impostor evidence not higher than genuine"


def test_alarm_resets_the_statistic_so_it_does_not_stick():
    """Bug fixed: after an alarm the CUSUM must reset. Otherwise one alarm
    made every subsequent window 'alarmed' for the rest of the session."""
    eng = build_engine()
    impostor_segs = segments_from(IMPOSTOR, n_segments=6, seed_start=800)
    fired = [eng.step(s).alarmed for s in impostor_segs]
    assert any(fired), "impostor never detected"
    # After the first alarm the statistic restarts from zero: a genuine
    # segment right after must NOT report an alarm.
    genuine_seg = segments_from(GENUINE, 1, seed_start=950)[0]
    d = eng.step(genuine_seg)
    assert not d.alarmed
    assert d.cumulative < eng.cusum_h


def test_genuine_as_reference_is_refused():
    """Bug fixed: passing the genuine template as the impostor reference made
    every LLR exactly zero, an inert channel that looked like a working one."""
    import pytest
    tpl = KeystrokeTemplate.fit(segments_from(GENUINE, 4, seed_start=1))
    with pytest.raises(ValueError):
        IdentityEngine(genuine=tpl, reference=tpl)


def test_wide_fallback_still_separates_without_a_population():
    """With no impostor population, the wide fallback must still push an
    impostor's evidence above a genuine user's."""
    tpl = KeystrokeTemplate.fit(segments_from(GENUINE, 8, seed_start=100))
    g = segments_from(GENUINE, 1, seed_start=900)[0]
    i = segments_from(IMPOSTOR, 1, seed_start=901)[0]
    eg = IdentityEngine(genuine=tpl, reference=None).step(g).evidence_db
    ei = IdentityEngine(genuine=tpl, reference=None).step(i).evidence_db
    assert ei > eg


def test_confidence_rises_past_the_prior_then_turns_on_a_takeover():
    eng = build_engine()
    for s in segments_from(GENUINE, n_segments=10, seed_start=1100):
        d = eng.step(s)
    # Not floored at the prior's 91 %, which 1 - p_impostor is.
    assert d.confidence > 0.99
    turned_at = None
    for i, s in enumerate(segments_from(IMPOSTOR, n_segments=10, seed_start=1300), start=1):
        if eng.step(s).confidence < 0.5:
            turned_at = i
            break
    assert turned_at is not None and turned_at <= 5, turned_at


class _Says:
    """An expert that always gives the same evidence."""

    def __init__(self, **evidence):
        self._ev = evidence

    def evidence(self, *_):
        return dict(self._ev), 10


def _engine_hearing(**evidence):
    eng = IdentityEngine(genuine=KeystrokeTemplate())
    eng.keystroke_expert = _Says(**evidence)
    return eng


def test_one_signal_cannot_raise_the_alarm_in_one_window():
    seg = segments_from(GENUINE, 1)[0]
    eng = _engine_hearing(B13_wheel_interval=120.0)
    d = eng.step(seg)
    assert d.evidence_db == eng.accuse_cap_db and not d.alarmed and d.p_impostor < 0.5
    # Insisting, it still does; and several signals together do so faster.
    assert [eng.step(seg).alarmed for _ in range(3)] == [False, False, True]
    many = _engine_hearing(a=120.0, b=50.0, c=30.0, d=10.0)
    assert many.step(seg).alarmed


def test_typing_vouches_only_up_to_the_cap_without_a_population():
    tpl = KeystrokeTemplate.fit(segments_from(GENUINE, 8, seed_start=100))
    ref = KeystrokeTemplate.fit(segments_from(IMPOSTOR, 8, seed_start=200))
    seg = segments_from(GENUINE, 1, seed_start=900)[0]
    alone = IdentityEngine(genuine=tpl).step(seg).contributions
    assert min(alone.values()) == -1.0
    # A real population is evidence, not a straw man: no cap.
    assert min(IdentityEngine(genuine=tpl, reference=ref).step(seg).contributions.values()) < -5


def test_the_bar_turns_red_before_the_alarm():
    seg = segments_from(GENUINE, 1)[0]
    eng = _engine_hearing(a=9.0)
    ps = [eng.step(seg) for _ in range(4)]
    assert [d.p_impostor > 0.5 for d in ps] == [False, False, True, True]
    assert [d.alarmed for d in ps] == [False, False, False, True]
    # Before any evidence the meter keeps its own prior.
    assert abs(IdentityEngine(genuine=KeystrokeTemplate()).confidence - 1 / 1.1) < 1e-9
