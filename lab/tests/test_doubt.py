import datetime as dt
from types import SimpleNamespace

import pytest

from fidus_lab import daemon as dmod
from fidus_lab.console import start
from fidus_lab.doubt import ANSWER_WITHIN_US, ME, NONE, OTHER, PAUSE_US, alarm_rate, summary
from fidus_lab.segment import Segment
from fidus_lab.storage import Store

S = 1_000_000
T0 = 10_000 * S


class FakeAsker:
    def __init__(self):
        self.asked, self.closed, self.works = [], 0, True

    def ask(self, qid):
        if self.works:
            self.asked.append(qid)
        return self.works

    def close(self):
        self.closed += 1


class FakeEngine:
    """Raises the alarm on demand, with a suspicion that rises like the real one."""

    def __init__(self):
        self.suspicion, self.confidence, self.next_db = 0.0, 0.5, 0.0

    def step(self, seg, skip=()):
        s = max(0.0, self.suspicion + self.next_db)
        alarmed = s >= 25
        self.suspicion = 0.0 if alarmed else s
        return SimpleNamespace(alarmed=alarmed, evidence_db=self.next_db, p_impostor=0.9, cumulative=s,
                               confidence=0.1, contributions={"B10_click_duration": self.next_db})

    def reset(self):
        self.suspicion = 0.0

    def unlocked(self):
        pass


@pytest.fixture
def live(tmp_path, monkeypatch):
    clock = {"t": T0}
    ids = iter(f"q{i}" for i in range(100))
    monkeypatch.setattr(dmod, "now_us", lambda: clock["t"])
    monkeypatch.setattr(dmod, "new_id", lambda: next(ids))
    monkeypatch.setattr(dmod, "best_overlay", dmod_null)
    console = start()
    d = dmod.Daemon(Store(tmp_path), ["true"], console)
    d.asker, d._engine = FakeAsker(), FakeEngine()
    d._status = {"phase": "operational", "ready": True, "progress": 1.0}
    yield d, clock
    console.server.server_close()


def dmod_null():
    from fidus_lab.overlay import ChangeOnly, NullOverlay
    return ChangeOnly(NullOverlay())


def window(d, clock, db):
    """One window of 2 s with this much evidence."""
    a = clock["t"]
    clock["t"] += 2 * S
    seg = Segment(a, clock["t"])
    d._engine.next_db = db
    d._close(seg)
    return seg


def alarm(d, clock):
    return [window(d, clock, 10.0) for _ in range(3)]


def spans(d):
    return d.store._excluded().get(dt.date.today().isoformat(), [])


def test_an_alarm_asks_once_and_then_leaves_me_alone(live):
    d, clock = live
    first = alarm(d, clock)
    assert d.asker.asked == ["q0"]
    (q,) = d.store.doubts()
    # The question is about the whole rise, not its last window.
    assert (q["s"], q["e"]) == (first[0].start_us, first[-1].end_us)
    assert q["why"] == {"B10_click_duration": 30.0} and q["a"] is None
    d._answers.put(("q0", ME))
    d._tick_questions()
    alarm(d, clock)
    assert d.asker.asked == ["q0"]
    clock["t"] += PAUSE_US
    alarm(d, clock)
    assert d.asker.asked == ["q0", "q1"]


def test_me_gives_back_the_moment_and_only_that_one(live):
    d, clock = live
    alarm(d, clock)
    second = alarm(d, clock)
    assert len(spans(d)) == 2
    d._answers.put(("q0", ME))
    d._tick_questions()
    assert spans(d) == [(second[-1].start_us, second[-1].end_us)]
    assert d.mine()


def test_not_me_keeps_the_whole_rise_out_and_stops_recording(live):
    d, clock = live
    first = alarm(d, clock)
    clock["t"] += 20 * S
    d._answers.put(("q0", OTHER))
    d._tick_questions()
    assert (first[0].start_us, clock["t"]) in spans(d)
    assert not d.mine()
    assert d.console.state.status["paused"] is True
    # A window still in the buffers is neither scored nor learned.
    seg = window(d, clock, -50.0)
    assert (seg.start_us, seg.end_us) in spans(d)
    d.on_lock(True)
    assert not d.mine()
    d.on_lock(False)
    assert d.mine()


def test_a_mistaken_not_me_can_be_corrected(live):
    d, clock = live
    alarm(d, clock)
    d._answers.put(("q0", OTHER))
    d._tick_questions()
    d.console.state.actions["doubt_answer"]({"id": "q0", "answer": ME})
    d._tick_questions()
    assert d.mine() and spans(d) == []


def test_relabelling_an_old_question_does_not_stop_recording(live):
    d, clock = live
    alarm(d, clock)
    d._answers.put(("q0", ME))
    d._tick_questions()
    d._doubt_answer({"id": "q0", "answer": OTHER})
    d._tick_questions()
    assert d.mine() and d.store.doubts()[0]["a"] == OTHER


def test_no_answer_teaches_nothing(live):
    d, clock = live
    alarm(d, clock)
    clock["t"] += ANSWER_WITHIN_US + 1
    d._tick_questions()
    assert d.store.doubts()[0]["a"] == NONE and d.asker.closed == 1
    assert len(spans(d)) == 1 and d.mine()


def test_locking_the_screen_withdraws_the_question(live):
    d, clock = live
    alarm(d, clock)
    d.on_lock(True)
    d._tick_openings()
    d._tick_questions()
    assert d.store.doubts()[0]["a"] == NONE and d.asker.closed == 1


def test_never_asked_while_learning_with_a_guest_or_without_a_desktop(live):
    d, clock = live
    d._status["ready"] = False
    alarm(d, clock)
    d._status["ready"] = True
    d._guest_start({"label": "Alice", "consent": True})
    alarm(d, clock)
    d._guest_stop({})
    assert d.asker.asked == [] and d.store.doubts() == []
    d.asker.works = False
    alarm(d, clock)
    assert d.store.doubts() == [] and d._question is None


def test_a_guest_session_ends_the_question_and_the_pause(live):
    d, clock = live
    alarm(d, clock)
    d._answers.put(("q0", OTHER))
    d._tick_questions()
    d._guest_start({"label": "Alice", "consent": True})
    assert d.mine()


def test_unknown_question_and_bad_answer(live):
    d, _ = live
    d._answers.put(("nope", OTHER))
    d._tick_questions()
    assert d.mine()
    with pytest.raises(ValueError):
        d._doubt_answer({"id": "q0", "answer": "maybe"})


def test_unreadable_file_is_never_overwritten(tmp_path):
    st = Store(tmp_path)
    (tmp_path / "doubts.json").write_text("not json")
    st.add_doubt("q", 0, 1, {})
    assert not st.answer_doubt("q", ME)
    assert (tmp_path / "doubts.json").read_text() == "not json"


def test_questions_go_with_the_traces(tmp_path):
    st = Store(tmp_path, retention_days=30)
    now = dt.datetime.now()
    st.add_doubt("old", 0, 1, {}, now=now - dt.timedelta(days=40))
    st.add_doubt("new", 0, 1, {}, now=now)
    st.prune()
    assert [d["id"] for d in st.doubts()] == ["new"]


def test_rate_counts_unanswered_alarms_as_false():
    hours = [{"k": "hour", "n": 5, "alarms": 2}] * 4 + [{"k": "fit"}]
    assert alarm_rate(hours, confirmed=0) == {"hours": 4, "per_8h": 16.0}
    assert alarm_rate(hours, confirmed=8)["per_8h"] == 0.0
    assert alarm_rate([], 0)["per_8h"] is None


def test_summary_says_which_signals_mislead():
    q = {"d": "2026-12-28", "w": "2026-12-28T10:00", "s": 0, "e": 1}
    got = summary([q | {"id": "a", "a": ME, "why": {"B10_click_duration": 20.0}},
                   q | {"id": "b", "a": OTHER, "why": {"A08_speed": 90.0}},
                   q | {"id": "c", "a": None, "why": {}}], [])
    assert got["answers"] == {ME: 1, OTHER: 1, NONE: 0} and got["asked"] == 3
    assert got["misleading"] == ["click duration"]
    assert [x["id"] for x in got["last"]] == ["c", "b", "a"]
