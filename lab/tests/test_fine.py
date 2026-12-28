import json
import os
import random
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from fidus_lab import daemon as dmod  # noqa: E402
from fidus_lab import fine as fmod  # noqa: E402
from fidus_lab import owner_key, vault  # noqa: E402
from fidus_lab.console import start  # noqa: E402
from fidus_lab.engine import IdentityEngine  # noqa: E402
from fidus_lab.experts import KeystrokeTemplate  # noqa: E402
from fidus_lab.fine import (  # noqa: E402
    FineEvent,
    FineMode,
    FineStore,
    FineTemplate,
    Proof,
    prove,
)
from fidus_lab.segment import Segment  # noqa: E402
from fidus_lab.storage import Store  # noqa: E402
from fidus_lab.trace import Event, EventKind, Record  # noqa: E402
from tests.test_doubt import dmod_null  # noqa: E402

PASS = b"a long enough passphrase"
APP, OTHER_APP = "a" * 16, "b" * 16
S = 1_000_000


@pytest.fixture(autouse=True)
def cheap_and_keyed(monkeypatch):
    """The real key derivation takes 128 MiB and half a second each time; it
    has its own test."""
    real = owner_key._kek
    monkeypatch.setattr(owner_key, "_kek", lambda s, salt: __import__("hashlib").sha256(s + salt).digest())
    vault.configure(vault.Vault(b"k" * 32))
    yield real
    vault.configure(None)


def store(tmp_path):
    f = FineStore(tmp_path)
    code = owner_key.new_recovery()
    f.key.create(PASS, code)
    f.create()
    return f, code


def clicks(rng, zones, n, app=APP, t0=0):
    return [FineEvent(t0 + i * S, app, rng.choice(zones)) for i in range(n)]


def test_the_computer_writes_what_it_cannot_read(tmp_path):
    f, code = store(tmp_path)
    ev = [FineEvent(5, APP, 3), FineEvent(6, APP, None)]
    f.append("2026-12-28", ev)
    f.append("2026-12-28", [FineEvent(1, "", 8)])
    on_disk = b"".join(p.read_bytes() for p in f.dir.iterdir())
    assert APP.encode() not in on_disk
    # Nothing on this computer opens it without me: not even the keyring key.
    info = json.loads(f.key.path.read_text())
    assert set(info) == {"format", "public", "passphrase", "recovery"}
    assert f.read("2026-12-28", f.key.open(PASS)) == [FineEvent(1, "", 8), *ev]
    assert f.read("2026-12-28", owner_key.new_private()) == []
    # The recovery key, as I would copy it by hand.
    assert f.read("2026-12-28", f.key.open(code.lower().replace("-", " ").encode()))
    for wrong in (b"", b"not the passphrase", b"A" * 32, "é".encode()):
        with pytest.raises(ValueError):
            f.key.open(wrong)
    assert all(os.stat(p).st_mode & 0o077 == 0 for d in (f.dir, f.key.path.parent) for p in [d, *d.iterdir()])


def test_the_real_key_derivation(cheap_and_keyed):
    a = cheap_and_keyed(PASS, b"s" * 16)
    assert len(a) == 32 and a != cheap_and_keyed(PASS, b"t" * 16)


def test_changing_the_passphrase_keeps_the_data_and_the_recovery_key(tmp_path):
    f, code = store(tmp_path)
    f.append("2026-12-28", [FineEvent(1, APP, 2)])
    f.key.change_passphrase(code.encode(), b"another long passphrase")
    with pytest.raises(ValueError):
        f.key.open(PASS)
    assert f.read("2026-12-28", f.key.open(b"another long passphrase"))
    assert f.read("2026-12-28", f.key.open(code.encode()))
    with pytest.raises(ValueError):
        f.key.change_passphrase(b"another long passphrase", b"short")


def test_it_is_deleted_with_the_rest(tmp_path):
    import datetime as dt

    f, _ = store(tmp_path)
    st = Store(tmp_path)
    g = st.new_guest("Alex", consent=True, fine=True)
    g.close()
    for name in ("2026-10-01", dt.date.today().isoformat(), f"guest-{g.id}"):
        f.append(name, [FineEvent(1, APP, 2)])
    st.prune()
    assert "2026-10-01" not in f.files() and len(f.files()) == 2
    st.delete_guest(g.id)
    assert f.files() == [dt.date.today().isoformat()]
    with open(f.dir / f"{f.files()[0]}.jsonl", "a") as fh:
        fh.write("torn")
    assert len(f.read(f.files()[0], f.key.open(PASS))) == 1
    f.forget()
    assert not f.dir.exists() and not f.key.exists
    with pytest.raises(ValueError):
        f.append("../model", [])


def seg(events, i=0):
    a, b = events[0].time_us, events[-1].time_us
    s = Segment(a, b)
    s.fine = events
    return s


def test_other_places_and_other_applications_accuse():
    rng = random.Random(1)
    mine = [seg(clicks(rng, [0, 0, 0, 1], 10)
                + [FineEvent(20 * S, APP, None)]) for _ in range(30)]
    t = FineTemplate.fit(mine)
    same, n = t.evidence(seg(clicks(rng, [0, 0, 0, 1], 10)))
    assert n == 10 and same["H02_zone_in_app"] == -1.0  # vouches up to the cap only
    away, _ = t.evidence(seg(clicks(rng, [8], 10)))
    assert away["H02_zone_in_app"] > 10
    app, _ = t.evidence(seg([FineEvent(0, OTHER_APP, None)]))
    assert app["H03_application"] > 3
    # An application too little used falls back on where I click in general.
    assert "H01_click_zone" in t.evidence(seg(clicks(rng, [8], 5, app=OTHER_APP)))[0]
    assert FineTemplate.fit(mine[:1]).empty


def test_the_engine_uses_it_bounded_and_only_when_given():
    rng = random.Random(2)
    t = FineTemplate.fit([seg(clicks(rng, [0], 10)) for _ in range(30)])
    eng = IdentityEngine(genuine=KeystrokeTemplate())
    away = seg(clicks(rng, [8], 10))
    assert eng.step(away).contributions == {}
    eng.fine = t
    assert eng.step(away).contributions == {"H02_zone_in_app": eng.accuse_cap_db}


def test_it_must_prove_itself_on_guests():
    rng = random.Random(3)

    def stretch(zones, n, t0):
        return [seg(clicks(rng, zones, 8, t0=t0 + i * 20 * S)) for i in range(n)]

    mine = stretch([0, 1], 120, 0)
    days = [i // 15 for i in range(120)]
    far, near = stretch([7, 8], 30, 10**10), stretch([0, 1], 30, 10**10)
    p = prove(mine, days, [far, far])
    assert p.stands and p.caught_fine == p.stretches and p.alarms_fine == 0
    # People who click where I do: collecting this brings nothing, it stays out.
    assert not prove(mine, days, [near, near]).stands
    # One guest, or too few days, prove nothing, and cost no computation.
    assert prove(mine, days, [far]) == Proof(days=8, guests=1)
    assert not prove(mine, [0] * 120, [far, far]).stands
    # A gain paid for with false alarms is not one.
    assert not Proof(9, 2, 10, 1, 9, 0, 1).stands


@pytest.fixture
def live(tmp_path, monkeypatch):
    clock = {"t": 1000 * S}
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(dmod, "now_us", lambda: clock["t"])
    monkeypatch.setattr(dmod, "best_overlay", dmod_null)
    monkeypatch.setattr(dmod.time, "sleep", lambda _s: None)
    data = tmp_path / "data"
    f, code = store(data)
    seen = {"now": (4, APP)}
    fine = FineMode(f, lambda: seen["now"], lambda: clock["t"])
    console = start()
    d = dmod.Daemon(Store(data), ["true"], console, fine=fine)
    yield d, fine, seen, clock
    console.server.server_close()


def answer_all(fine):
    while not fine._asked.empty():
        fine.answer(*fine._asked.get_nowait())


def today():
    import datetime as dt
    return dt.date.today().isoformat()


def test_only_what_is_mine_is_observed(live):
    d, fine, seen, clock = live
    d._notice(clock["t"], click=True)
    d.on_activity("browser")
    d._locked = True
    d._notice(clock["t"], click=True)
    d._locked = False
    d._guest_start({"consent": True, "label": "Alex"})  # did not agree to this
    d._notice(clock["t"], click=True)
    d._guest_stop({})
    d._guest_start({"consent": True, "label": "Bo", "fine": True})
    d._notice(clock["t"], click=True)
    d._guest_stop({})
    answer_all(fine)
    fine.write(force=True)
    names = fine.store.files()
    assert len(names) == 2 and names[0] == today() and names[1].startswith("guest-")
    private = fine.store.key.open(PASS)
    assert [e.zone for e in fine.store.read(names[0], private)] == [4, None]


def test_late_missing_or_odd_answers_are_dropped(live):
    d, fine, seen, clock = live
    d._notice(clock["t"] - S, click=True)
    answer_all(fine)
    for odd in (None, (-2, ""), (-1, APP), (9, APP)):
        seen["now"] = odd
        d._notice(clock["t"], click=True)
        answer_all(fine)
    assert fine.answers is True and fine._unwritten == []
    seen["now"] = (4, "firefox.desktop")  # never stored, whatever the shell says
    d._notice(clock["t"], click=True)
    answer_all(fine)
    assert fine._unwritten[0][1].app == ""


def test_not_me_forgets_what_was_not_written(live):
    d, fine, seen, clock = live
    d._notice(clock["t"], click=True)
    answer_all(fine)
    d.store.add_doubt("q", clock["t"] - S, clock["t"], {})
    d._question = ("q", clock["t"])
    d.asker = type("A", (), {"close": lambda self: None})()
    d._answered("q", "other")
    assert fine._unwritten == [] and d._fine_name() is None


def test_unlock_learn_and_lock(live):
    d, fine, seen, clock = live
    with pytest.raises(ValueError):
        d._protect_unlock({"secret": "wrong"})
    assert not fine.unlocked
    d._protect_unlock({"secret": PASS.decode()})
    segs = []
    for _ in range(4):
        t0 = clock["t"] + S
        for _ in range(10):
            clock["t"] += S
            d._notice(clock["t"], click=True)
            answer_all(fine)
        segs.append(Segment(t0, clock["t"]))
    d._engine = None
    d._close(segs[-1])
    assert len(segs[-1].fine) == 10
    fine.write(force=True)
    fine.learn(segs, [0] * 4, [today()])
    assert fine.template.zones.n == 40
    # Learned, shown, but without a proof it has no say.
    assert fine.counting is None and fine.status()["clicks"] == 40
    fine.proof = Proof(9, 2, 10, 1, 9, 0, 0)
    d._engine = IdentityEngine(genuine=KeystrokeTemplate())
    d._engine.fine = fine.counting
    assert d._engine.fine is not None
    d._protect_lock({})
    assert d._engine.fine is None and fine.template is None and fine.proof is None
    # No trace of what was learned on the disk.
    assert {p.name for p in fine.store.dir.iterdir()} == {"tag-key",
                                                         f"{today()}.jsonl"}


def test_the_extension_is_told_by_a_file_that_goes_away(live):
    _, fine, _, _ = live
    fine.start()
    path = fmod.tag_path()
    assert path.read_text() == fine.store.tag_key().hex()
    assert os.stat(path).st_mode & 0o777 == 0o600
    fine.stop()
    assert not path.exists()


def test_a_passphrase_typed_in_the_console_or_a_terminal_is_not_recorded(live, monkeypatch):
    from fidus_lab import privacy
    from fidus_lab.sensitivity import actions_path, parse_line
    from fidus_lab.trace import KeyClass

    d, _, _, clock = live
    d._secret_typed({})
    key = Event(EventKind.KEY_DOWN, key_class=KeyClass.LETTER)
    d.secrets.push(Record(clock["t"] + 1000, 0, False, key))
    assert d.secrets.release(clock["t"] + 10 * S) == [] and d.secrets.dropped == 1

    answers = iter(["one phrase", "one phrase"])
    monkeypatch.setattr(privacy.getpass, "getpass", lambda _p: next(answers))
    assert privacy.ask_secret("x", twice=True) == b"one phrase"
    lines = actions_path().read_text().splitlines()
    import time
    assert len(lines) == 2  # one per prompt: each Enter ends one
    assert parse_line(lines[0], time.time(), clock["t"]).action == "credentials"


def test_without_the_mode_nothing_changes(tmp_path):
    assert dmod._fine_mode(tmp_path) is None
    assert not (tmp_path / "fine").exists()


@pytest.mark.skipif(shutil.which("gjs") is None, reason="needs gjs")
def test_what_the_extension_tells(tmp_path):
    ext = next((Path(__file__).parents[2] / "shell-extension").glob("*/fine.js"))
    (tmp_path / "fidusachates").mkdir()
    main = tmp_path / "t.js"
    main.write_text(f"""
import {{readKey, zoneOf, fingerprint}} from 'file://{ext}';
const m = [{{x: 0, y: 0, width: 1920, height: 1080}}, {{x: 1920, y: 0, width: 900, height: 900}}];
print(JSON.stringify([readKey() === null,
  [[0, 0], [1919, 1079], [960, 540], [1920, 0], [2819, 899], [1919, 1080], [-1, 0]]
    .map(p => zoneOf(...p, m)),
  fingerprint(new Uint8Array(32).fill(1), 'org.example.é.desktop'), fingerprint(null, '')]));
""")
    env = os.environ | {"XDG_RUNTIME_DIR": str(tmp_path)}

    def run():
        return json.loads(subprocess.run(["gjs", "-m", str(main)], env=env, timeout=20,
                                         capture_output=True, text=True, check=True).stdout)

    import hashlib
    import hmac
    off, zones, tag, none = run()
    assert off and zones == [0, 8, 4, 0, 8, -1, -1] and none == ""
    assert tag == hmac.new(b"\1" * 32, "org.example.é.desktop".encode(),
                           hashlib.sha256).hexdigest()[:16]
    (tmp_path / "fidusachates" / "fine-key").write_text("01" * 32)
    assert run()[0] is False
