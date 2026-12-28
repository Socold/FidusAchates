"""What the live daemon writes in the audit journal."""

import datetime as dt

import pytest

pytest.importorskip("cryptography")

from fidus_lab import vault  # noqa: E402
from fidus_lab.audit import Journal, load_key, make_key  # noqa: E402
from tests.test_doubt import alarm, live, window  # noqa: E402, F401

PASS = b"a long enough passphrase"


@pytest.fixture
def audited(live, tmp_path):  # noqa: F811
    d, clock = live
    vault.configure(vault.Vault(b"k" * 32))
    public = make_key(tmp_path / "audit.pem", PASS)
    d.journal = Journal(tmp_path)
    d.journal.create(public)

    def entries():
        r = d.journal.read(load_key(tmp_path / "audit.pem", PASS))
        assert r.problems == []
        return [e for e in r.entries if e["k"] != "created"]

    yield d, clock, entries
    vault.configure(None)


def test_a_doubt_then_an_alarm_then_the_answer(audited):
    d, clock, entries = audited
    alarm(d, clock)
    d._answers.put(("q0", "me"))
    d._tick_questions()
    got = entries()
    assert [e["k"] for e in got] == ["doubt", "alarm", "answer"]
    assert got[1]["weighed"] == {"pointer": 30} and got[2]["answer"] == "me"
    assert set(got[1]) == {"n", "t", "k", "weighed", "confidence"}


def test_a_doubt_that_fades_is_closed_once(audited):
    d, clock, entries = audited
    window(d, clock, 10.0)
    window(d, clock, 10.0)
    d._engine.step = lambda seg, skip=(): _calm()
    window(d, clock, 0.0)
    window(d, clock, 0.0)
    assert [e["k"] for e in entries()] == ["doubt", "cleared"]


def _calm():
    from types import SimpleNamespace
    return SimpleNamespace(alarmed=False, evidence_db=-5.0, p_impostor=0.01, cumulative=0.0,
                           confidence=0.9, contributions={})


def test_someone_else_pauses_and_a_guest_is_marked(audited):
    d, clock, entries = audited
    alarm(d, clock)
    d._answers.put(("q0", "other"))
    d._tick_questions()
    d._guest_start({"consent": True, "label": "Alex"})
    alarm(d, clock)
    d._guest_stop({})
    got = entries()
    assert [e["k"] for e in got] == ["doubt", "alarm", "answer", "paused", "guest_start",
                                     "doubt", "alarm", "guest_stop"]
    assert got[6]["guest"] is True and "Alex" not in str(got)


def test_nothing_is_said_while_learning_and_ready_is_said_once(audited):
    d, clock, entries = audited
    d._status = {"phase": "enrolment", "ready": False}
    alarm(d, clock)
    d._tick_audit()
    d._status = {"phase": "operational", "ready": True}
    d._tick_audit()
    d._audited = {}  # a restart
    d._status = {"phase": "starting", "ready": False}
    d._tick_audit()
    d._status = {"phase": "operational", "ready": True}
    d._tick_audit()
    assert [e["k"] for e in entries()] == ["not_ready", "running", "ready"]


def test_the_hour_is_closed_at_the_stop(audited):
    d, clock, entries = audited
    window(d, clock, 0.0)
    d._close_audit_hour()
    e = entries()[-1]
    assert e["k"] == "hour" and e["hour"].startswith(str(dt.datetime.now(dt.timezone.utc).year))


def test_a_full_disk_does_not_stop_the_detector(audited, monkeypatch):
    d, clock, _ = audited

    def full(*_a, **_k):
        raise OSError("no space left")

    monkeypatch.setattr(d.journal, "write", full)
    alarm(d, clock)
    assert d.asker.asked == ["q0"]
