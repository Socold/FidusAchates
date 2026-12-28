"""The bench must apply the bounds exactly as the engine does."""

from fidus_lab.alarm_eval import AFTER, BEFORE, Policy, Window, collect, run, what_accuses
from fidus_lab.engine import IdentityEngine
from fidus_lab.learning import Enrolled, Population, simulate_impostor
from tests.test_habits import OWNER, person_segments


def test_the_bench_and_the_engine_agree():
    mine = person_segments(OWNER, 20, seed=1)
    other = [s for i in range(3) for s in simulate_impostor(person_segments(OWNER, 4, seed=5), i)]
    pop = Population.fit(simulate_impostor(mine, seed=9))
    pop.keystroke = None  # the bench knows pointer and habit references only
    enrolled = Enrolled.fit(mine)
    for reference in (None, pop):
        live = enrolled.engine(reference)
        windows = collect(enrolled.engine(reference), other)
        got = [d.evidence_db for s in other if (d := live.step(s)).contributions]
        assert len(windows) == len(got) > 0
        assert all(abs(AFTER.evidence(w) - e) < 1e-9 for w, e in zip(windows, got, strict=True))
    fresh = IdentityEngine(genuine=enrolled.modes[0])
    assert (AFTER.accuse_db, AFTER.h, AFTER.red_db) == (fresh.accuse_cap_db, fresh.cusum_h,
                                                        -fresh.prior_db)


def test_alarms_are_counted_and_taken_apart():
    w = Window(0, 1.0, {"B13_wheel_interval": 60.0}, frozenset())
    assert run([w], BEFORE) == (1, 1, True)
    assert run([w, w, w], AFTER) == (0, 1, False)
    assert run([w] * 4, AFTER)[0] == 1
    assert Policy(vouch_db=1.0).evidence(Window(0, 1.0, {"A01": -50.0}, frozenset())) == -1.0
    assert Policy().evidence(Window(0, 1.0, {"A01": -50.0}, frozenset({"A01"}))) == -50.0
    assert what_accuses([[w, w]], BEFORE) == {"alarms": 2, "in_one_window": 2, "nothing_typed": 2,
                                              "top_signals_db": {"B13_wheel_interval": 120}}
