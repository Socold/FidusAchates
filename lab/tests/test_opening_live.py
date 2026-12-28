import pytest

from fidus_lab import daemon as dmod
from fidus_lab.console import start
from fidus_lab.context import ContextEvent
from fidus_lab.engine import IdentityEngine
from fidus_lab.experts import KeystrokeTemplate
from fidus_lab.opening import MAX_SUSPICION_DB, MIN_OPENINGS, OpeningTemplate, features
from fidus_lab.opening_learning import Proof, prove
from fidus_lab.storage import Store
from tests.test_opening import MIN, routine

S = 1_000_000


@pytest.fixture
def live(tmp_path, monkeypatch):
    clock = {"t": 1000 * MIN}
    monkeypatch.setattr(dmod, "now_us", lambda: clock["t"])
    console = start()
    d = dmod.Daemon(Store(tmp_path), ["true"], console)
    d._engine = IdentityEngine(genuine=KeystrokeTemplate())
    d._status = {"phase": "operational", "ready": True, "progress": 1.0}

    def at(t):
        clock["t"] = t
    yield d, at
    console.server.server_close()


def unlock(d, at, t, away=60 * MIN):
    at(t - away)
    d.on_lock(True)
    d._tick_openings()
    at(t)
    d.on_lock(False)
    d._tick_openings()


def play(d, at, op):
    for r in op.records:
        d._take(r)
    for e in op.context:
        d._opening_inbox.put(("focus", e.time_us, e))
    at(op.end_us + 2 * S)
    d._tick_openings()


def test_state_read_at_start_is_not_an_opening(live):
    d, _ = live
    d.on_lock(False)
    d._tick_openings()
    assert d.openings.current is None and d.store._unlocks() == []


def test_unlock_puts_confidence_at_even_odds_and_keeps_suspicion(live):
    d, at = live
    d._engine._cusum.s = 7.0
    d._engine._recognition.r = -20.0
    assert d._engine.confidence > 0.99
    unlock(d, at, 2000 * MIN)
    assert d._engine.confidence == pytest.approx(0.5)
    assert d._engine._cusum.s == 7.0
    # The first event after a long absence starts a session, and must not
    # wipe either of them.
    d._last_record_us = 1000 * MIN
    d._take(routine(2000 * MIN).records[0])
    assert d._engine._cusum.s == 7.0
    assert d._engine.confidence == pytest.approx(0.5)


def test_opening_is_marked_and_shown_but_does_not_count_unproven(live):
    d, at = live
    d.opening_learner.template = OpeningTemplate.fit([routine(0, seed=i) for i in range(50)])
    op = routine(2000 * MIN, other=True)
    unlock(d, at, op.start_us)
    play(d, at, op)
    assert d._opening_shown["state"] == "unusual" and d._opening_shown["reasons"]
    assert d._opening_shown["counts"] is False
    assert d._engine._cusum.s == 0.0
    assert [(m["t"], m["a"]) for m in d.store._unlocks()] == [(op.start_us, 60 * MIN)]


def test_most_unusual_opening_alone_never_turns_the_bar_red(live):
    d, at = live
    d.opening_learner.template = OpeningTemplate.fit([routine(0, seed=i) for i in range(500)])
    d.opening_learner.proof = Proof(judged=20, eer=0.1, false_unusual=0.0)
    op = routine(2000 * MIN, other=True)
    unlock(d, at, op.start_us)
    play(d, at, op)
    s = d._engine._cusum.s
    assert 0 < s <= MAX_SUSPICION_DB
    assert dmod.panel_state(True, 1.0, d._engine._p(s))[0] == "recognized"


def test_locking_again_closes_the_window(live):
    d, at = live
    unlock(d, at, 2000 * MIN)
    for r in routine(2000 * MIN).records[:20]:
        d._take(r)
    at(2000 * MIN + 10 * S)
    d.on_lock(True)
    d._tick_openings()
    assert d.openings.current is None and len(d.store._unlocks()) == 1


def test_unlocking_and_leaving_is_no_verdict(live):
    d, at = live
    d.opening_learner.template = OpeningTemplate.fit([routine(0, seed=i) for i in range(50)])
    unlock(d, at, 2000 * MIN)
    at(2002 * MIN)
    d._tick_openings()
    assert d._opening_shown["state"] == "empty"


def test_a_guest_is_neither_marked_nor_judged(live):
    d, at = live
    d._guest_start({"label": "Alice", "consent": True})
    unlock(d, at, 2000 * MIN)
    assert d.openings.current is None
    play(d, at, routine(2000 * MIN))
    assert d.store._unlocks() == []


def test_a_guest_who_takes_over_during_the_minute_is_not_marked(live):
    d, at = live
    unlock(d, at, 2000 * MIN)
    d._guest_start({"label": "Alice", "consent": True})
    play(d, at, routine(2000 * MIN))
    assert d.store._unlocks() == []


def test_proof_needs_a_routine_that_stands_apart():
    mine = [("long", features(routine(0, seed=i))) for i in range(20)]
    same = [f for _, f in mine] * 4
    other = [features(routine(0, seed=i, other=True)) for i in range(80)]
    assert prove(mine, other).stands
    assert not prove(mine, same).stands
    assert not prove(mine[:MIN_OPENINGS - 1], other).stands
    assert not prove(mine, other[:5]).stands


def test_learner_reads_the_store_once_per_closed_day(tmp_path):
    import datetime as dt

    from fidus_lab.opening_learning import OpeningLearner

    st = Store(tmp_path)
    day = dt.date(2026, 12, 1)
    op = routine(10 * MIN)
    st.write(op.records + routine(20 * MIN).records, today=day)
    st.flush()
    st.write_context([ContextEvent(1, 0)], today=day)
    st.mark_unlock(op.start_us, op.away_us, today=day)
    ln = OpeningLearner(st)
    ln.refresh(today=day + dt.timedelta(days=1))
    assert ln.template.count("long") == 1
    assert len(ln._days["2026-12-01"][1]) == 1  # the other minute is an ordinary return
    ln._read = None  # a second read would fail
    ln.refresh(today=day + dt.timedelta(days=1))


def test_a_guest_during_the_minute_still_starts_from_a_fresh_engine(live):
    d, at = live
    unlock(d, at, 2000 * MIN)
    d._engine._cusum.s = 7.0
    d._guest_start({"label": "Alice", "consent": True})
    assert d._engine._cusum.s == 0.0


def test_marks_written_while_pruning_are_not_lost(tmp_path):
    import datetime as dt
    import threading

    st = Store(tmp_path)
    today = dt.date.today()
    old = today - dt.timedelta(days=90)

    def prune():
        for i in range(60):
            st.mark_unlock(i, None, today=old)
            st.prune()
    t = threading.Thread(target=prune)
    t.start()
    for i in range(60):
        st.mark_unlock(1000 + i, None, today=today)
    t.join()
    assert sum(m["t"] >= 1000 for m in st._unlocks()) == 60
