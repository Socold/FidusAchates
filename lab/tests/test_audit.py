import datetime as dt
import json

import pytest

pytest.importorskip("cryptography")

from fidus_lab import audit, vault  # noqa: E402
from fidus_lab.audit import COMPANY, Journal, extract, load_key, make_key, modalities  # noqa: E402

PASS = b"a long enough passphrase"
NOW = dt.datetime(2026, 12, 28, 10, 0, tzinfo=dt.timezone.utc)
TODAY = NOW.date()


@pytest.fixture
def key(tmp_path):
    vault.configure(vault.Vault(b"k" * 32))
    public = make_key(tmp_path / "audit.pem", PASS)
    yield public, load_key(tmp_path / "audit.pem", PASS)
    vault.configure(None)


def journal(tmp_path, public, n=5, **kw):
    j = Journal(tmp_path / "data")
    j.create(public, now=NOW, **kw)
    for i in range(n):
        j.write("alarm", now=NOW + dt.timedelta(minutes=i), confidence=40 + i)
    return j


def lines(j, day="2026-12-28"):
    return (j.dir / f"{day}.jsonl").read_text().splitlines()


def put(j, ls, day="2026-12-28"):
    (j.dir / f"{day}.jsonl").write_text("".join(x + "\n" for x in ls))


def test_only_the_audit_key_reads_it_and_nothing_shows_on_disk(tmp_path, key):
    public, private = key
    j = journal(tmp_path, public)
    r = j.read(private, TODAY)
    assert r.problems == []
    assert [e["k"] for e in r.entries] == ["created"] + ["alarm"] * 5
    assert r.entries[1]["confidence"] == 40
    on_disk = b"".join(p.read_bytes() for p in j.dir.iterdir() if p.is_file())
    assert b"alarm" not in on_disk and b"confidence" not in on_disk
    # The keyring key, which opens my model, does not open the journal.
    make_key(tmp_path / "other.pem", PASS)
    with pytest.raises(ValueError):
        j.read(load_key(tmp_path / "other.pem", PASS), TODAY)
    with pytest.raises(ValueError):
        load_key(tmp_path / "audit.pem", b"not the passphrase")


def test_every_kind_of_tampering_shows(tmp_path, key):
    public, private = key
    j = journal(tmp_path, public)
    good = lines(j)

    def problems(ls):
        put(j, ls)
        return " / ".join(j.read(private, TODAY).problems)

    assert problems(good) == ""
    assert "entries 2 to 2 are missing" in problems(good[:2] + good[3:])
    assert "out of order" in problems([good[0], good[2], good[1], *good[3:]])
    assert "out of order" in problems([*good, good[-1]])
    swapped = json.loads(good[2]) | {"c": json.loads(good[3])["c"]}
    assert "changed or forged" in problems([*good[:2], json.dumps(swapped), *good[3:]])
    assert "unreadable" in problems([*good[:2], "{", *good[2:]])
    assert "are missing" in problems(good[2:])
    # The same entries filed under another day.
    put(j, good)
    (j.dir / "2026-12-28.jsonl").rename(j.dir / "2026-12-27.jsonl")
    assert "no genuine entry" in " ".join(j.read(private, TODAY).problems)


def test_an_intruder_cannot_rewrite_the_end_with_the_current_key(tmp_path, key):
    """Remove the last alarms and go on writing with the key found on the
    machine: the numbers no longer follow."""
    public, private = key
    j = journal(tmp_path, public)
    put(j, lines(j)[:-2])
    j.write("running", now=NOW)
    assert any("missing" in p for p in j.read(private, TODAY).problems)
    # Setting the counter back does not help: the older key is gone.
    state = json.loads(vault.read_bytes(j.dir / "state"))
    put(j, lines(j)[:-1])
    vault.write_bytes(j.dir / "state", json.dumps(state | {"n": 4}).encode())
    j.write("running", now=NOW)
    assert any("forged" in p for p in j.read(private, TODAY).problems)


def test_settings_cannot_be_edited_unseen(tmp_path, key):
    public, private = key
    j = journal(tmp_path, public)
    (j.dir / "journal.json").write_text(json.dumps(j.info | {"keep_days": 1}))
    assert any("journal.json" in p for p in j.read(private, TODAY).problems)


def test_a_crash_is_not_taken_for_tampering(tmp_path, key):
    public, private = key
    j = journal(tmp_path, public)
    before = (j.dir / "state").read_bytes()
    j.write("alarm", now=NOW)
    (j.dir / "state").write_bytes(before)  # died before the key was replaced
    j.write("alarm", now=NOW)
    with open(j.dir / "2026-12-28.jsonl", "a") as fh:
        fh.write('{"n": 8, "c": "abc')  # died in the middle of a line
    j.write("stop", now=NOW)
    r = j.read(private, TODAY)
    assert r.problems == [] and [e["n"] for e in r.entries] == list(range(9))


def test_retention_is_not_taken_for_tampering_but_a_lost_week_is(tmp_path, key):
    public, private = key
    j = Journal(tmp_path / "data")
    j.create(public, now=NOW, keep_days=30)
    for d in range(1, 41):
        j.write("running", now=NOW + dt.timedelta(days=d))
    today = TODAY + dt.timedelta(days=40)
    assert len(j.prune(today)) == 10
    assert j.read(private, today).problems == []
    for day in j.days()[:7]:
        (j.dir / f"{day}.jsonl").unlink()
    assert any("missing" in p for p in j.read(private, today).problems)


def test_at_work_nothing_tells_when_someone_is_there(tmp_path, key):
    public, private = key
    j = journal(tmp_path, public, n=0, profile=COMPANY)
    assert not any(j.write(k, now=NOW) for k in ("start", "stop", "hour"))
    # Three restarts in the day: one mark, without the time.
    marks = [Journal(tmp_path / "data").write("running", now=NOW, once=("day", "2026-12-28"))
             for _ in range(3)]
    assert marks == [True, False, False]
    r = j.read(private, TODAY)
    assert [(e["k"], e["t"]) for e in r.entries] == [("created", "2026-12-28T10:00Z"),
                                                     ("running", "2026-12-28T00:00Z")]
    with pytest.raises(ValueError, match="period"):
        extract(r, tmp_path / "x", "incident 12")
    extract(r, tmp_path / "x", "incident 12", since="2026-12-28", until="2026-12-28")


def test_the_extract_loads_in_timesketch_and_names_nobody(tmp_path, key, monkeypatch):
    public, private = key
    j = journal(tmp_path, public)
    j.write("doubt", now=NOW, confidence=30, weighed={"pointer": 12})
    m = extract(j.read(private, TODAY), tmp_path / "out", "test", now=NOW)
    text = (tmp_path / "out" / "timeline.jsonl").read_text()
    rows = [json.loads(x) for x in text.splitlines()]
    assert m["intact"] and m["entries"] == len(rows) == 7
    assert all({"message", "datetime", "timestamp_desc"} <= r.keys() for r in rows)
    assert dt.datetime.fromisoformat(rows[0]["datetime"]) == NOW
    import getpass
    import socket
    both = text + (tmp_path / "out" / "manifest.json").read_text()
    assert socket.gethostname() not in both and f'"{getpass.getuser()}"' not in both
    with pytest.raises(FileExistsError):
        extract(j.read(private, TODAY), tmp_path / "out", "again")
    with pytest.raises(ValueError):
        extract(j.read(private, TODAY), tmp_path / "out2", "  ")


def test_only_the_kind_of_behaviour_is_told():
    got = modalities({"A01_hold_letter": 4.0, "A16_shortcut": 3.0, "B01_velocity": 10.0,
                      "C01_repertoire": -5.0, "first_app": 2.0})
    assert got == {"pointer": 10, "typing": 7, "opening": 2}


def test_a_journal_needs_the_keyring_and_a_real_passphrase(tmp_path, key):
    public, _ = key
    vault.configure(None)
    with pytest.raises(ValueError, match="keyring"):
        Journal(tmp_path / "data").create(public)
    with pytest.raises(ValueError, match="12"):
        make_key(tmp_path / "short.pem", b"short")
    with pytest.raises(FileExistsError):
        make_key(tmp_path / "audit.pem", PASS)


def test_the_command_line_from_key_to_extract(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vault, "keyring_key", lambda create=True: b"k" * 32)
    (tmp_path / "pass").write_bytes(PASS + b"\n")
    pw = ["--passphrase-file", str(tmp_path / "pass")]
    data = ["--data", str(tmp_path / "data")]
    try:
        assert audit.main([*data, "status"]) == 1
        assert audit.main([*data, "keygen", str(tmp_path / "boss.pem"), *pw]) == 0
        assert audit.main([*data, "init", "--company", str(tmp_path / "boss.pub")]) == 0
        assert audit.main([*data, "init", "--company", str(tmp_path / "boss.pub")]) == 2
        day = dt.datetime.now(dt.timezone.utc).date().isoformat()
        cmd = [*data, "extract", "--key", str(tmp_path / "boss.pem"), "--reason", "incident 12",
               "--since", day, "--until", day, *pw]
        assert audit.main([*cmd, "--out", str(tmp_path / "one")]) == 0
        # The first opening shows in the second extract.
        assert audit.main([*cmd, "--out", str(tmp_path / "two")]) == 0
        assert "incident 12" in (tmp_path / "two" / "timeline.jsonl").read_text()
    finally:
        vault.configure(None)


def test_fine_signals_are_named_by_kind_only():
    assert set(modalities({"H02_zone_in_app": 5.0, "H03_application": 4.0})) <= {
        "pointer", "applications"}
