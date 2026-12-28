"""The guided setup in the console: one key, the fine mode, the audit journal."""

import base64
import hashlib
import io
import json
import re
import zipfile

import pytest

pytest.importorskip("cryptography")

from fidus_lab import audit, owner_key, vault  # noqa: E402
from fidus_lab import daemon as dmod  # noqa: E402
from fidus_lab.audit import Journal, moments  # noqa: E402
from fidus_lab.console import render_page, start  # noqa: E402
from fidus_lab.fine import FineStore, tag_path  # noqa: E402
from fidus_lab.owner_key import OwnerKey, new_passphrase, new_recovery  # noqa: E402
from fidus_lab.storage import Store  # noqa: E402
from tests.test_doubt import dmod_null  # noqa: E402

PASS = b"a long enough passphrase"


@pytest.fixture
def d(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(owner_key, "_kek", lambda s, salt: hashlib.sha256(s + salt).digest())
    monkeypatch.setattr(dmod, "best_overlay", dmod_null)
    monkeypatch.setattr(dmod, "ShellObserver", lambda: lambda: (4, "a" * 16))
    monkeypatch.setattr(dmod.time, "sleep", lambda _s: None)
    vault.configure(vault.Vault(b"k" * 32))
    console = start()
    yield dmod.Daemon(Store(tmp_path / "data"), ["true"], console)
    console.server.server_close()
    vault.configure(None)


def do(d, name, **body):
    return d.console.state.actions[name](body)


def setup(d, **want):
    got = do(d, "protect_begin")
    do(d, "protect_finish", passphrase=got["passphrase"], recovery=got["recovery"][-4:], **want)
    return got


def test_the_generated_secrets():
    many = {new_passphrase() for _ in range(200)}
    assert len(many) == 200 and all(re.fullmatch(r"([a-z]{4}-){5}[a-z]{4}", p) for p in many)
    assert re.fullmatch(r"([A-Z2-7]{4}-){7}[A-Z2-7]{4}", new_recovery())


def test_setup_ends_only_when_both_secrets_come_back(d):
    with pytest.raises(ValueError, match="interrupted"):
        do(d, "protect_finish", fine=True)
    got = do(d, "protect_begin")
    ok = {"passphrase": got["passphrase"], "recovery": got["recovery"][-4:], "audit": True}
    for bad in ({"passphrase": "something else"}, {"passphrase": ""}, {"recovery": "0000"},
                {"recovery": ""}, {"audit": False}):
        with pytest.raises(ValueError):
            do(d, "protect_finish", **ok | bad)
        assert not d.key.exists and d.journal is None
    do(d, "protect_finish", **ok)
    assert d.key.exists and d.journal is not None and d.fine is None
    # Neither is kept, on the disk or in what the page is given.
    kept = json.dumps(d.console.state.snapshot()) + str(d._pending) + "".join(
        p.read_text(errors="replace") for p in d.store.root.rglob("*") if p.is_file())
    assert got["passphrase"] not in kept and got["recovery"] not in kept
    with pytest.raises(ValueError):
        do(d, "protect_begin")  # never over an existing key


def test_both_turn_on_at_once_and_open_with_either_secret(d):
    got = setup(d, fine=True, audit=True)
    st = d.console.state.status
    assert st["protection"] == {"key": True, "unlocked": True, "audit": "mine"}
    assert st["fine"]["unlocked"] and tag_path().exists()
    do(d, "protect_lock")
    assert not d.fine.unlocked
    with pytest.raises(ValueError, match="unlock first"):
        do(d, "audit_open")
    with pytest.raises(ValueError, match="wrong"):
        do(d, "protect_unlock", secret="nope")
    for secret in (got["passphrase"], got["recovery"].lower(), f" {got['passphrase']} "):
        do(d, "protect_unlock", secret=secret)
        assert d.fine.unlocked and do(d, "audit_open")["problems"] == []
        do(d, "protect_lock")


def test_the_second_one_needs_no_new_secret(d):
    with pytest.raises(ValueError):
        do(d, "protect_enable", what="audit")
    setup(d, fine=True)
    do(d, "protect_lock")
    do(d, "protect_enable", what="audit")
    assert d._audit_status() == "mine"
    do(d, "protect_enable", what="audit")  # twice does nothing


def test_reading_and_extracting_leave_a_trace(d):
    setup(d, audit=True)
    d._audit("alarm", weighed={"typing": 20}, confidence=3)
    assert [e["k"] for e in do(d, "audit_open")["entries"]] == ["created", "alarm"]
    got = do(d, "audit_open")
    assert [e["k"] for e in got["entries"]] == ["created", "alarm", "opened"]
    assert [m["kind"] for m in got["moments"]] == ["alarm"]
    with pytest.raises(ValueError, match="reason"):
        do(d, "audit_extract", reason=" ")
    with pytest.raises(ValueError):
        do(d, "audit_extract", reason="x", since="yesterday")
    out = do(d, "audit_extract", reason="incident 12", since="", until="")
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(out["zip"])))
    manifest = json.loads(z.read("manifest.json"))
    assert out["entries"] == 3 and out["intact"] and manifest["reason"] == "incident 12"
    assert manifest["sha256"]["timeline.jsonl"] == hashlib.sha256(
        z.read("timeline.jsonl")).hexdigest()
    assert do(d, "audit_open")["entries"][-1]["reason"] == "incident 12"


def test_an_auditors_journal_does_not_open_here(d, tmp_path):
    setup(d, fine=True)
    d.journal = Journal(d.store.root)
    d.journal.create(audit.make_key(tmp_path / "boss.pem", PASS), audit.COMPANY)
    assert d._audit_status() == "elsewhere"
    with pytest.raises(ValueError, match="auditor"):
        do(d, "audit_open")


def test_turning_off_deletes_and_the_key_goes_last(d):
    setup(d, fine=True, audit=True)
    d.fine.store.append("2026-12-28", [])
    do(d, "protect_forget", what="fine")
    assert d.fine is None and not (d.store.root / "fine").exists() and not tag_path().exists()
    assert d.key.exists and do(d, "audit_open")["problems"] == []
    d._notice(0, click=True)
    d._tick_audit()
    do(d, "protect_forget", what="audit")
    assert not (d.store.root / "audit").exists() and not d.key.exists and d._private is None
    d._audit("start")
    assert not (d.store.root / "audit").exists()
    do(d, "protect_begin")  # and it can be set up again


def test_a_key_made_by_the_first_version_still_opens(tmp_path, monkeypatch):
    monkeypatch.setattr(owner_key, "_kek", lambda s, salt: hashlib.sha256(s + salt).digest())
    vault.configure(vault.Vault(b"k" * 32))
    try:
        f = FineStore(tmp_path)
        f.key.create(PASS, new_recovery())
        f.create()
        f.key.path.rename(tmp_path / "fine" / "key.json")
        (tmp_path / "key").rmdir()
        again = FineStore(tmp_path)
        assert again.exists and OwnerKey(tmp_path).open(PASS)
        assert not (tmp_path / "fine" / "key.json").exists()
    finally:
        vault.configure(None)


def test_moments():
    def e(t, k, **f):
        return {"n": 0, "t": f"2026-12-28T{t}Z", "k": k} | f

    got = moments([
        e("08:00", "start"), e("09:00", "doubt", weighed={"typing": 9}), e("09:05", "cleared"),
        e("10:00", "doubt"), e("10:04", "alarm", weighed={"pointer": 20}),
        e("10:06", "answer", answer="other"),
        e("11:00", "alarm"), e("11:01", "answer", answer="me"),
        e("11:30", "answer", answer="none", asked="2026-12-28T10:04Z"),
        e("12:00", "guest_start"), e("12:10", "alarm", guest=True), e("12:15", "guest_stop"),
        e("13:00", "doubt"), e("15:00", "start"), e("16:00", "doubt"), e("16:30", "hour")])
    short = [(m["kind"], m["from"][11:16], m["to"][11:16], m.get("answer")) for m in got]
    assert short == [
        ("doubt", "09:00", "09:05", None), ("alarm", "10:00", "10:04", "none"),
        ("alarm", "11:00", "11:00", "me"), ("guest", "12:00", "12:15", None),
        ("alarm", "12:10", "12:10", None),
        # A crash: nothing says it lasted until the next start.
        ("doubt", "13:00", "13:00", None), ("doubt", "16:00", "16:30", None)]
    assert moments([]) == []
    there = moments([e("10:00", "alarm"), e("10:06", "answer", answer="other")])
    assert there[0]["to"].endswith("10:06Z")  # they were there until I said so


def test_the_page_names_the_entries_in_words():
    page = render_page({})
    assert "AUDIT_MESSAGES" not in page and audit.MESSAGES["cleared"] in page
