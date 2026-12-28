import datetime as dt
import random

import pytest

from fidus_lab import vault
from fidus_lab.context import CATEGORIES, ContextEvent
from fidus_lab.opening import (
    MAX_SUSPICION_DB,
    MAX_TRUST_DB,
    MIN_OPENINGS,
    WINDOW_US,
    Opening,
    OpeningTemplate,
    OpeningWatch,
    features,
    judge,
    variant_of,
)
from fidus_lab.segment import Segment
from fidus_lab.storage import Store
from fidus_lab.trace import Event, EventKind, Record

MIN = 60_000_000
DAY = dt.date(2026, 12, 1)


def move(t, dx, dy, steps=20):
    return [Record(t + i * 8_000, 1, False, Event(EventKind.MOTION, dx=dx, dy=dy))
            for i in range(steps)]


def click(t, hold=80_000):
    return [Record(t, 1, False, Event(EventKind.BUTTON_DOWN, button=0)),
            Record(t + hold, 1, False, Event(EventKind.BUTTON_UP, button=0))]


def routine(start, away=60 * MIN, seed=0, other=False):
    """Up-left, click, right, click, then the browser; `other` does the
    opposite, later, and opens nothing."""
    j = random.Random(seed).randrange(200_000)
    if other:
        recs = move(start + 35_000_000 + j, 1, 9) + click(start + 45_000_000 + j, 300_000)
        return Opening(start, away, recs, [])
    recs = (move(start + 1_500_000 + j, -5, -5) + click(start + 2_000_000 + j)
            + move(start + 4_000_000 + j, 8, 0) + click(start + 5_000_000 + j))
    return Opening(start, away, recs, [ContextEvent(start + 5_500_000 + j, 0)])


def learned(n, away=60 * MIN):
    return OpeningTemplate.fit([routine(i * 100 * MIN, away, seed=i) for i in range(n)])


def test_variants():
    assert variant_of(None) == "login"
    assert variant_of(30 * MIN - 1) == "short"
    assert variant_of(30 * MIN) == "long"


def test_silent_until_ten_openings_of_the_same_variant():
    v = judge(routine(0), learned(MIN_OPENINGS - 1))
    assert (v.state, v.evidence_db) == ("learning", 0.0)
    assert judge(routine(0), learned(MIN_OPENINGS)).state == "usual"
    # Ten long absences teach nothing about short ones.
    assert judge(routine(0, away=MIN), learned(MIN_OPENINGS)).state == "learning"


def test_usual_and_unusual_stay_within_bounds():
    tpl = learned(500)
    usual, odd = judge(routine(0), tpl), judge(routine(0, other=True), tpl)
    assert usual.state == "usual" and usual.evidence_db == -MAX_TRUST_DB
    assert odd.state == "unusual" and 3 < odd.evidence_db <= MAX_SUSPICION_DB
    for v in (usual, odd):
        assert sum(v.contributions.values()) == pytest.approx(v.evidence_db)
        assert 1 <= len(v.reasons()) <= 2


def test_nothing_happens_is_no_verdict():
    assert features(Opening(0, MIN)) == []
    assert judge(Opening(0, 60 * MIN), learned(20)).state == "empty"


def test_movement_under_way_at_unlock_is_skipped():
    op = Opening(1_000_000, MIN, move(1_000_000, 9, 0) + move(3_000_000, 0, -9))
    dirs = [v for s, _, v in features(op) if s == "O3_direction"]
    assert dirs == [2]  # only the one going up


def test_open_window_does_not_count_what_has_not_happened_yet():
    op = Opening(0, MIN, move(1_000_000, 9, 0))
    none = ("O8_application", 0, len(CATEGORIES))
    assert none in features(op, closed=True)
    assert none not in features(op, closed=False)


def test_watch_closes_on_time_or_on_a_new_lock():
    w = OpeningWatch()
    w.unlocked(100, MIN)
    w.record(Record(99, 1, False, Event(EventKind.WHEEL, dy=1)))
    w.record(Record(101, 1, False, Event(EventKind.WHEEL, dy=1)))
    assert w.covers(101) and not w.covers(99)
    assert w.close(100 + WINDOW_US) is None
    assert len(w.close(200, force=True).records) == 1
    assert w.close(10 ** 12) is None


def test_store_keeps_marks_and_rebuilds_openings(tmp_path):
    st = Store(tmp_path)
    a, b = routine(10 * MIN), routine(20 * MIN, away=None)
    st.write(a.records + b.records, today=DAY)
    st.flush()
    st.write_context(a.context, today=DAY)
    for op in (a, b, b):
        st.mark_unlock(op.start_us, op.away_us, today=DAY)
    st.mark_unlock(50 * MIN, MIN, today=DAY)  # unlocked and left alone
    got = st.load_openings()
    assert [(o.start_us, o.variant, len(o.records), len(o.context)) for o in got] == [
        (10 * MIN, "long", len(a.records), 1), (20 * MIN, "login", len(b.records), 0)]
    st.exclude(Segment(10 * MIN + 5, 10 * MIN + 6), today=DAY)
    assert [o.variant for o in st.load_openings()] == ["login"]
    st.prune(today=DAY + dt.timedelta(days=31))
    assert st.load_openings() == [] and st._unlocks() == []


def test_two_boots_with_overlapping_clocks(tmp_path):
    st = Store(tmp_path)
    op = routine(10 * MIN)
    st.write([Record(11 * MIN, 1, False, Event(EventKind.WHEEL, dy=1))] + op.records, today=DAY)
    st.flush()
    st.mark_unlock(op.start_us, op.away_us, today=DAY)
    assert len(st.load_openings()[0].records) == len(op.records)


def test_marks_sealed_with_another_key_are_not_overwritten(tmp_path):
    pytest.importorskip("cryptography")
    try:
        vault.configure(vault.Vault(b"a" * 32))
        Store(tmp_path).mark_unlock(1, None, today=DAY)
        before = (tmp_path / "unlocks.json").read_bytes()
        assert vault.is_sealed(before)
        vault.configure(vault.Vault(b"b" * 32))
        st = Store(tmp_path)
        st.mark_unlock(2, None, today=DAY)
        st.prune(today=DAY + dt.timedelta(days=99))
        assert (tmp_path / "unlocks.json").read_bytes() == before
    finally:
        vault.configure(None)


def test_journal_ignores_the_state_read_at_daemon_start():
    import json

    from fidus_lab.opening_eval import journal_unlocks

    def line(msg, mono, pid="1"):
        return json.dumps({"MESSAGE": f"fidus-daemon: screen {msg}; 0 key", "_BOOT_ID": "b",
                           "_PID": pid, "__MONOTONIC_TIMESTAMP": str(mono),
                           "__REALTIME_TIMESTAMP": "1796000000000000"})
    got = journal_unlocks([line("unlocked", 5), line("locked", 10), line("unlocked", 30),
                           line("locked", 40), line("unlocked", 50, pid="2"), "torn"])
    assert [(t, a) for _, t, a in got] == [(30, 20)]
