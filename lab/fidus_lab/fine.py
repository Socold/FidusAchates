"""The fine mode: two extra observations, more intrusive, under my own key.

    python -m fidus_lab.fine init | status | passwd | forget

Off until `init`. It then records, and nothing else (ADR-0016):

- **where I click, on a 3 by 3 grid** of the screen under the pointer;
- **which application** I am in, as a keyed fingerprint computed inside the
  shell extension: the name never leaves it.

**The key works like a disk's.** Observations are sealed to a public key, so
the computer writes them at any time and cannot read them back. Reading and
learning need the private key, which my passphrase opens from the console, or
the recovery key printed once by `init`. It then stays in memory until I lock
it or the daemon stops. The keyring key, which protects the strict data, does
not open these, and nothing learned from them is ever written.

**It counts only once proven.** Until at least two guests show that it catches
more of them without accusing me more, its evidence never reaches the engine:
collecting more than what helps is what this project refuses.
"""

from __future__ import annotations

import argparse
import base64
import bisect
import contextlib
import json
import os
import queue
import re
import secrets
import sys
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import vault
from .evidence import deciban_from_logpdf, pooled
from .privacy import ask_secret
from .sealbox import b64, check_passphrase, new_private, open_with, private_from, seal_to
from .segment import Segment
from .stats import Categorical

FORMAT = 1
_INFO = b"fidusachates fine v1"
N_ZONES = 9
_TAG_RE = re.compile(r"^[0-9a-f]{16}$")
_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}|guest-\d{4}-\d{2}-\d{2}-\d{2,})\.jsonl$")
# An answer from the shell later than this is about another moment.
MAX_DELAY_US = 300_000
WRITE_EVERY_US = 60 * 1_000_000

MIN_OBSERVATIONS = 20
MIN_CLICKS_IN_APP = 30
CLAMP_DB = 6.0
N_EFF_MAX = 20
VOUCH_CAP_DB = 1.0

MIN_DAYS = 5
MIN_GAIN = 0.10  # of the guests' stretches, caught on top of the strict mode


@dataclass(frozen=True)
class FineEvent:
    time_us: int
    app: str            # fingerprint, "" when unknown
    zone: int | None    # 0 to 8 for a click, None for a focus change


# --- the sealed store ------------------------------------------------------------------


def _kek(secret: bytes, salt: bytes) -> bytes:
    import hashlib

    # About 128 MiB: it runs once per unlock, and slows down guessing on a copy.
    return hashlib.scrypt(secret, salt=salt, n=2 ** 17, r=8, p=1,
                          maxmem=256 * 1024 * 1024, dklen=32)


def _wrap(secret: bytes, raw: bytes) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    salt, nonce = os.urandom(16), os.urandom(12)
    return {"salt": b64(salt), "nonce": b64(nonce),
            "key": b64(AESGCM(_kek(secret, salt)).encrypt(nonce, raw, _INFO))}


def _unwrap(secret: bytes, w: dict) -> bytes | None:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    d = {k: base64.b64decode(v) for k, v in w.items()}
    try:
        return AESGCM(_kek(secret, d["salt"])).decrypt(d["nonce"], d["key"], _INFO)
    except InvalidTag:
        return None


def _recovery_form(text: str) -> bytes:
    return re.sub(r"[^A-Z2-7]", "", text.upper()).encode("ascii")


class FineStore:
    """`<data>/fine/`: the wrapped key, the fingerprint key (under the keyring
    key: it is needed to write) and sealed observations, one file per day and
    per guest session."""

    def __init__(self, root: Path) -> None:
        self.dir = Path(root) / "fine"

    @property
    def exists(self) -> bool:
        return (self.dir / "key.json").exists()

    def _info(self) -> dict:
        return json.loads((self.dir / "key.json").read_text(encoding="utf-8"))

    def _save_info(self, info: dict) -> None:
        tmp = self.dir / "key.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.dir / "key.json")

    def create(self, passphrase: bytes) -> str:
        """Start the fine mode; returns the recovery key, shown once."""
        if self.exists:
            raise ValueError("the fine mode is already set up here")
        check_passphrase(passphrase)
        if vault.active() is None:
            raise ValueError("the fine mode needs the keyring key")
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        vault.write_bytes(self.dir / "tag-key", os.urandom(32))
        private = new_private()
        raw = private.private_bytes_raw()
        code = base64.b32encode(secrets.token_bytes(20)).decode("ascii")  # 160 bits
        self._save_info({"format": FORMAT, "public": b64(private.public_key().public_bytes_raw()),
                         "passphrase": _wrap(passphrase, raw),
                         "recovery": _wrap(code.encode("ascii"), raw)})
        return "-".join(code[i:i + 4] for i in range(0, 32, 4))

    def open(self, secret: bytes):
        """The private key, from the passphrase or the recovery key."""
        info = self._info()
        raw = _unwrap(secret, info["passphrase"])
        if raw is None:
            code = _recovery_form(secret.decode("utf-8", errors="ignore"))
            raw = _unwrap(code, info["recovery"]) if len(code) == 32 else None
        if raw is None:
            raise ValueError("wrong passphrase or recovery key")
        return private_from(raw)

    def change_passphrase(self, secret: bytes, new: bytes) -> None:
        check_passphrase(new)
        raw = self.open(secret).private_bytes_raw()
        self._save_info(self._info() | {"passphrase": _wrap(new, raw)})

    def tag_key(self) -> bytes:
        return vault.read_bytes(self.dir / "tag-key")

    def append(self, name: str, events: Iterable[FineEvent]) -> None:
        if not _FILE_RE.match(f"{name}.jsonl"):
            raise ValueError("neither a day nor a guest session")
        plain = json.dumps([[e.time_us, e.app, e.zone] for e in events]).encode("utf-8")
        line = b64(seal_to(base64.b64decode(self._info()["public"]), plain, _INFO))
        fd = os.open(self.dir / f"{name}.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="ascii") as fh:
            fh.write(line + "\n")

    def read(self, name: str, private) -> list[FineEvent]:
        try:
            lines = (self.dir / f"{name}.jsonl").read_text(encoding="ascii").splitlines()
        except (OSError, ValueError):
            return []
        out = []
        for line in lines:
            try:
                rows = json.loads(open_with(private, base64.b64decode(line), _INFO))
                out += [FineEvent(int(t), str(a), None if z is None else int(z))
                        for t, a, z in rows]
            except (ValueError, TypeError):
                continue  # a torn last line after a crash
        return sorted(out, key=lambda e: e.time_us)

    def files(self) -> list[str]:
        if not self.dir.exists():
            return []
        return sorted(m.group(1) for p in self.dir.iterdir() if (m := _FILE_RE.match(p.name)))

    def forget(self) -> None:
        """Delete everything, the keys first: what a disk may still hold of the
        rest then opens for nobody."""
        names = ["key.json", "tag-key", "key.tmp", "tag-key.tmp"]
        for name in names + [f"{f}.jsonl" for f in self.files()]:
            (self.dir / name).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            self.dir.rmdir()


# --- the signals -------------------------------------------------------------------------


def attach(segments: list[Segment], events: list[FineEvent]) -> None:
    """Give each segment the observations made during it. `events` sorted."""
    times = [e.time_us for e in events]
    for s in segments:
        s.fine = events[bisect.bisect_left(times, s.start_us):bisect.bisect_right(times, s.end_us)]


@dataclass
class FineTemplate:
    """Where I click, in general and in the applications I use most, and how
    often I turn to each application. Kept in memory only."""

    zones: Categorical | None = None
    zones_in: dict[str, Categorical] = field(default_factory=dict)
    apps: dict[str, int] = field(default_factory=dict)

    @classmethod
    def fit(cls, segments: list[Segment]) -> "FineTemplate":
        events = [e for s in segments for e in s.fine]
        clicks = [e for e in events if e.zone is not None]
        by: dict[str, list[int]] = {}
        for e in clicks:
            if e.app:
                by.setdefault(e.app, []).append(e.zone)
        apps = Counter(e.app for e in events if e.zone is None and e.app)
        return cls(
            zones=(Categorical.fit([e.zone for e in clicks], N_ZONES)
                   if len(clicks) >= MIN_OBSERVATIONS else None),
            zones_in={a: Categorical.fit(z, N_ZONES) for a, z in by.items()
                      if len(z) >= MIN_CLICKS_IN_APP},
            apps=dict(apps) if apps.total() >= MIN_OBSERVATIONS else {})

    @property
    def empty(self) -> bool:
        return self.zones is None and not self.apps

    def evidence(self, seg: Segment) -> tuple[dict[str, float], int]:
        """Per-signal decibans against a uniform choice, bounded like the other
        experts that have no population to compare with."""
        uniform = Categorical.uniform(N_ZONES)
        # One more than the applications known: any I never opened.
        known = Categorical(tuple(self.apps.values()) + (0,))
        rank = {a: i for i, a in enumerate(self.apps)}
        per: dict[str, list[float]] = {}
        for e in seg.fine:
            if e.zone is None:
                if not self.apps or not e.app:
                    continue
                name, mine, any_ = "H03_application", known, Categorical.uniform(known.k)
                value = rank.get(e.app, len(rank))
            else:
                mine, any_, value = self.zones_in.get(e.app), uniform, e.zone
                name = "H02_zone_in_app" if mine is not None else "H01_click_zone"
                mine = mine or self.zones
                if mine is None:
                    continue
            db = deciban_from_logpdf(any_.logpmf(value), mine.logpmf(value))
            per.setdefault(name, []).append(max(-CLAMP_DB, min(CLAMP_DB, db)))
        return ({k: max(pooled(v, N_EFF_MAX), -VOUCH_CAP_DB) for k, v in per.items()},
                sum(map(len, per.values())))


# --- what it is worth ------------------------------------------------------------------


@dataclass(frozen=True)
class Proof:
    """The same guests and the same days of mine, with and without."""

    days: int
    guests: int
    stretches: int = 0
    caught_strict: int = 0
    caught_fine: int = 0
    alarms_strict: int = 0
    alarms_fine: int = 0

    @property
    def stands(self) -> bool:
        return (self.days >= MIN_DAYS and self.guests >= 2 and self.stretches > 0
                and self.caught_fine - self.caught_strict >= MIN_GAIN * self.stretches
                and self.alarms_fine <= self.alarms_strict)

    def as_dict(self) -> dict:
        return asdict(self) | {"stands": self.stands}


def prove(mine: list[Segment], days: list[int], guests: list[list[Segment]]) -> Proof:
    """Learn on my oldest 70 %, judge my newest 30 % and the guests. Only what
    was recorded with the fine mode on is of any use here."""
    from .learning import MIN_GUESTS, Enrolled, replay, split_sessions

    guests = [g for g in guests if any(s.fine for s in g)]
    seen = {d for s, d in zip(mine, days, strict=True) if s.fine}
    if len(seen) < MIN_DAYS or len(guests) < MIN_GUESTS:
        return Proof(days=len(seen), guests=len(guests))
    since = min(seen)
    mine = [s for s, d in zip(mine, days, strict=True) if d >= since]
    cut = int(len(mine) * 0.7)
    enrolled, fine = Enrolled.fit(mine[:cut]), FineTemplate.fit(mine[:cut])
    held = split_sessions(mine[cut:])
    others = [x for g in guests for x in split_sessions(g)]

    def judged(with_fine: bool) -> tuple[int, int]:
        def alarms(session: list[Segment]) -> int:
            engine = enrolled.engine()
            engine.fine = fine if with_fine else None
            return replay(engine, session).alarms
        return sum(alarms(s) > 0 for s in others), sum(alarms(s) for s in held)

    (cs, as_), (cf, af) = judged(False), judged(True)
    return Proof(days=len(seen), guests=len(guests), stretches=len(others), caught_strict=cs,
                 caught_fine=cf, alarms_strict=as_, alarms_fine=af)


# --- live ------------------------------------------------------------------------------------


def tag_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "fidusachates" / "fine-key"


class ShellObserver:
    """Asks the shell extension which zone the pointer is in and which
    application has the focus. None when it cannot answer."""

    def __init__(self) -> None:
        import gi  # imported here: optional dependency

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        self._gio = Gio
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def __call__(self) -> tuple[int, str] | None:
        name = "org.fidusachates.Overlay"
        try:
            zone, app = self._bus.call_sync(name, "/org/fidusachates/Overlay", name, "GetFine",
                                            None, None, self._gio.DBusCallFlags.NO_AUTO_START,
                                            MAX_DELAY_US // 1000, None).unpack()
        except Exception:  # noqa: BLE001  no extension, or an older one
            return None
        return zone, app


class FineMode:
    """The live side: observations asked for as events come, sealed every
    minute, and what they teach while the key is open."""

    def __init__(self, store: FineStore, observe: Callable[[], tuple[int, str] | None],
                 now_us: Callable[[], int]) -> None:
        self.store, self._observe, self._now = store, observe, now_us
        self._private = None
        self.template: FineTemplate | None = None
        self.proof: Proof | None = None
        self.answers: bool | None = None  # whether the extension answers
        self._asked: queue.Queue = queue.Queue(maxsize=100)
        self._recent: list[tuple[str, FineEvent]] = []   # for the live windows
        self._unwritten: list[tuple[str, FineEvent]] = []
        self._written_at = now_us()
        self._lock = threading.Lock()

    def start(self) -> None:
        # The extension computes the fingerprints with this key, and answers
        # only while the file is there.
        path = tag_path()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(self.store.tag_key().hex())
        threading.Thread(target=self._work, daemon=True).start()

    def stop(self) -> None:
        self.write(force=True)
        self.lock()
        tag_path().unlink(missing_ok=True)

    # --- observing ---

    def notice(self, name: str, at_us: int, click: bool) -> None:
        """Something of mine happened now: ask where and in what. Never waits."""
        with contextlib.suppress(queue.Full):
            self._asked.put_nowait((name, at_us, click))

    def _work(self) -> None:
        while True:
            self.answer(*self._asked.get())

    def answer(self, name: str, at_us: int, click: bool) -> None:
        got = self._observe()
        self.answers = got is not None and got[0] >= -1
        if got is None or self._now() - at_us > MAX_DELAY_US:
            return
        zone, app = got
        app = app if _TAG_RE.match(app) else ""
        if click and not 0 <= zone < N_ZONES or not click and not app:
            return
        e = (name, FineEvent(at_us, app, zone if click else None))
        with self._lock:
            self._recent.append(e)
            self._unwritten.append(e)

    def drop_since(self, at_us: int) -> None:
        """Forget what was not written yet from `at_us` on: it was not mine."""
        with self._lock:
            self._recent = [x for x in self._recent if x[1].time_us < at_us]
            self._unwritten = [x for x in self._unwritten if x[1].time_us < at_us]

    def take(self, name: str, seg: Segment) -> list[FineEvent]:
        """The observations made during a window that just closed."""
        with self._lock:
            got = [e for n, e in self._recent if n == name and seg.start_us <= e.time_us
                   <= seg.end_us]
            self._recent = [x for x in self._recent if x[1].time_us > seg.end_us]
        return got

    def write(self, force: bool = False) -> None:
        if not force and self._now() - self._written_at < WRITE_EVERY_US:
            return
        self._written_at = self._now()
        with self._lock:
            todo, self._unwritten = self._unwritten, []
        by: dict[str, list[FineEvent]] = {}
        for name, e in todo:
            by.setdefault(name, []).append(e)
        for name, events in by.items():
            try:
                self.store.append(name, events)
            except (OSError, ValueError) as err:
                print(f"fidus-daemon: fine observations lost: {err!r}", file=sys.stderr)

    # --- learning ---

    @property
    def unlocked(self) -> bool:
        return self._private is not None

    def unlock(self, secret: bytes) -> None:
        self._private = self.store.open(secret)

    def lock(self) -> None:
        self._private = self.template = self.proof = None

    def _give(self, segments: list[Segment], name: str) -> None:
        private = self._private
        if private is not None:
            attach(segments, self.store.read(name, private))

    def learn(self, segments: list[Segment], days: list[int], names: list[str]) -> None:
        """Attach my observations to my windows, and fit. `days` gives for each
        window its place in `names`, the stored days."""
        if not self.unlocked:
            return
        for i in set(days):
            self._give([s for s, d in zip(segments, days, strict=True) if d == i], names[i])
        t = FineTemplate.fit(segments)
        if self.unlocked:  # it may have been locked meanwhile
            self.template = None if t.empty else t

    def measure(self, segments: list[Segment], days: list[int],
                guests: list[tuple[str, list[Segment]]]) -> None:
        """What the mode is worth, on windows `learn` has already completed."""
        if not self.unlocked:
            return
        for gid, segs in guests:
            self._give(segs, f"guest-{gid}")
        proof = prove(segments, days, [s for _, s in guests])
        if self.unlocked:
            self.proof = proof

    @property
    def counting(self) -> FineTemplate | None:
        """The template the engine may use: none until the proof stands."""
        return self.template if self.proof is not None and self.proof.stands else None

    def status(self) -> dict:
        t = self.template
        return {"unlocked": self.unlocked, "answers": self.answers,
                "days": sum(not f.startswith("guest-") for f in self.store.files()),
                "clicks": t.zones.n if t and t.zones else 0, "apps": len(t.apps) if t else 0,
                "proof": self.proof.as_dict() if self.proof else None,
                "counts": self.counting is not None}


# --- command line -------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    from .storage import default_root

    ap = argparse.ArgumentParser(prog="python -m fidus_lab.fine")
    ap.add_argument("--data", default=str(default_root()))
    ap.add_argument("cmd", choices=("init", "status", "passwd", "forget"))
    args = ap.parse_args(argv)
    key = vault.keyring_key(create=False)
    if key is not None:
        vault.configure(vault.Vault(key))
    store = FineStore(Path(args.data))
    try:
        if args.cmd == "init":
            if store.exists:
                raise ValueError("the fine mode is already set up here")
            print("The fine mode also records which ninth of the screen I click in, and a\n"
                  "fingerprint of the application I use. Sealed: only my passphrase opens them.")
            code = store.create(ask_secret("Fine mode passphrase: ", twice=True))
            print(f"\nRecovery key, shown only now: {code}\nWrite it down off this computer. "
                  "Without it and the passphrase, these data are lost.\n\nRestart the detector: "
                  "systemctl --user restart fidusachates\nThen unlock in the console, tab Fine mode.")
        elif not store.exists:
            print("The fine mode is off. To start it: python -m fidus_lab.fine init")
            return 1
        elif args.cmd == "status":
            files = store.files()
            print(f"On, {sum(not f.startswith('guest-') for f in files)} day(s) and "
                  f"{sum(f.startswith('guest-') for f in files)} guest session(s) of sealed "
                  f"observations, last written {files[-1] if files else 'never'}.")
        elif args.cmd == "passwd":
            store.change_passphrase(ask_secret("Current passphrase or recovery key: "),
                                    ask_secret("New passphrase: ", twice=True))
            print("Passphrase changed. The recovery key is the same.")
        else:
            if input("Delete every fine observation and its keys? Type yes: ").strip() != "yes":
                return 1
            store.forget()
            print("Deleted. Restart the detector: systemctl --user restart fidusachates")
    except (OSError, ValueError) as e:
        print(f"fidus-fine: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
