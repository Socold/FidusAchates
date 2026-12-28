from fidus_lab.public_reference import HABIT_SIGNALS, POINTER_SIGNALS, compare, fit_light
from fidus_lab.segment import segment_trace
from fidus_lab.synth import Mouser


def segs(seed, pause, n=60):
    m = Mouser(vel_mu=0.5, vel_sigma=0.3, pause_mu=pause, pause_sigma=0.2,
               click_mu=11.3 + pause / 50, click_sigma=0.2, seed=seed)
    return list(segment_trace(m.move_and_click(n), max_us=5_000_000))


def test_only_hardware_light_signals_enter():
    p, h = fit_light(segs(1, 12.0))
    assert set(p.models) == set(POINTER_SIGNALS)
    assert set(h.categorical) <= set(HABIT_SIGNALS) and h.law is None


def test_people_with_different_hands_are_told_apart():
    hands = {f"u{i}": 11.0 + i * 0.6 for i in range(5)}
    train = {u: segs(i, mu) for i, (u, mu) in enumerate(hands.items())}
    test = {u: [segs(100 + i * 10 + k, mu, 20) for k in range(4)]
            for i, (u, mu) in enumerate(hands.items())}
    got = compare(train, test)
    assert set(got["public"]["per_user"]) == set(hands)
    assert got["public"]["mean"] < 0.25
