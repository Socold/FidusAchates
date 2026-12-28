"""The audit journal: what the detector decided, for someone to check later.

    python -m fidus_lab.audit init                     at home: sealed to my own key
    python -m fidus_lab.audit init --company AUDITOR.pub    the auditor made theirs
    python -m fidus_lab.audit keygen KEY.pem           what the auditor runs, elsewhere
    python -m fidus_lab.audit status
    python -m fidus_lab.audit extract [--key KEY.pem] --reason TEXT --out DIR

At home the console does all of it (tab Protection, then Timeline); the key is
mine (fidus_lab.owner_key), the one of the fine mode.

Off until I set it up. The computer then writes entries it cannot read back: each
one is sealed to a public key, and only the private key, behind a passphrase,
opens them. An auditor's key opens nothing else: not my model, not my traces,
which stay under the keyring key.

**Tampering.** Each entry carries a MAC whose key is replaced by its own hash
right after use. Whoever takes over my session finds the current key only:
they can stop the journal or write false entries from then on, but cannot
change, reorder or remove earlier ones unseen. The first key is in the
journal, sealed to the auditor, who recomputes them all. What remains
possible is to delete everything and start again, which shows as another
journal id; `init` prints the id to be kept elsewhere.

**Content.** When, what kind of event, how sure, and which kind of behaviour
weighed (typing, pointer, applications, opening). Never a name, an account, a
machine name, an application, a window or a single timing. It is still about
one person: pseudonymous, not anonymous (docs/05-PRIVACY.md 4.1).

**At work** (`company`) nothing in it may measure presence: no start, no stop,
no hourly line, and one mark, without the time, per day the detector ran. A
doubt or an alarm still carries its time: that is what it is for.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import re
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from . import vault
from .owner_key import OwnerKey
from .privacy import ask_secret
from .sealbox import b64 as _b64
from .sealbox import load_key, make_key, open_with, seal_to

FORMAT = 1
HOME, COMPANY = "home", "company"
KEEP_DAYS = 30
_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")
_INFO = b"fidusachates audit v1"

# Event kinds and what an extract says of them.
MESSAGES = {
    "created": "Audit journal created",
    "start": "Detector started",
    "stop": "Detector stopped",
    "running": "Detector running",
    "hour": "Recognition over one hour of activity",
    "ready": "The model is ready: alerts are on",
    "not_ready": "The model is learning: alerts are off",
    "doubt": "Doubt: the behaviour stopped looking like the usual user",
    "cleared": "Doubt cleared by the behaviour that followed",
    "alarm": "Alarm: the behaviour does not match the usual user",
    "opening": "Unusual opening routine after an unlock",
    "automation": "Unsanctioned automation doing something sensitive",
    "answer": "Answer to the question asked on an alarm",
    "paused": "Recording paused until the next unlock",
    "guest_start": "Declared guest session started",
    "guest_stop": "Declared guest session ended",
    "blind": "Activity without any input reaching the recorder",
    "sees_again": "Input reaches the recorder again",
    "opened": "Audit journal opened",
}
# Not written at work: they tell when someone is there.
PRESENCE = {"start", "stop", "hour"}


def modalities(contributions: dict[str, float]) -> dict[str, float]:
    """What weighed towards someone else, by kind of behaviour only."""
    out: dict[str, float] = {}
    for k, v in contributions.items():
        if k[:1] == "H":  # fine mode (fidus_lab.fine)
            kind = "applications" if k.startswith("H03") else "pointer"
            out[kind] = out.get(kind, 0.0) + v
            continue
        kind = ("opening" if k[:1] not in ("A", "B", "C") or not k[1:3].isdigit() else
                {"A": "typing", "B": "pointer", "C": "applications"}[k[0]])
        out[kind] = out.get(kind, 0.0) + v
    return {k: round(v) for k, v in sorted(out.items(), key=lambda kv: -kv[1]) if round(v) > 0}


# --- the journal ---------------------------------------------------------------------


def _next(key: bytes) -> bytes:
    return hashlib.sha256(b"next" + key).digest()


def _mac(key: bytes, n: int, day: str, sealed: str) -> str:
    return hmac.new(key, f"{n}|{day}|{sealed}".encode(), hashlib.sha256).hexdigest()


class Journal:
    """`<data>/audit/`: `journal.json` (public), `state` (the current MAC key,
    under the keyring key) and one file of sealed entries per day."""

    def __init__(self, root: Path) -> None:
        self.dir = Path(root) / "audit"

    @property
    def exists(self) -> bool:
        return (self.dir / "journal.json").exists()

    @property
    def info(self) -> dict:
        return json.loads((self.dir / "journal.json").read_text(encoding="utf-8"))

    def create(self, public: bytes, profile: str = HOME, keep_days: int = KEEP_DAYS,
               now: dt.datetime | None = None) -> str:
        if self.exists:
            raise ValueError("an audit journal already exists here")
        if profile not in (HOME, COMPANY) or keep_days < 1:
            raise ValueError("unknown profile or retention")
        if vault.active() is None:
            # The MAC key in clear on the disk would let a copy of the folder
            # continue the journal in my name.
            raise ValueError("the audit journal needs the keyring key")
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        first = os.urandom(32)
        info = {"format": FORMAT, "id": str(uuid.uuid4()), "profile": profile,
                "keep_days": keep_days, "public": _b64(public),
                "first_key": _b64(seal_to(public, first, _INFO))}
        self._save_state(0, first)
        tmp = self.dir / "journal.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
        os.replace(tmp, self.dir / "journal.json")
        # The settings again, under the MAC: the public file could be edited.
        self.write("created", now=now, id=info["id"], profile=profile, keep_days=keep_days)
        return info["id"]

    def _save_state(self, n: int, key: bytes, said: dict | None = None) -> None:
        vault.write_bytes(self.dir / "state", json.dumps(
            {"n": n, "key": _b64(key), "said": said or {}}).encode("utf-8"))

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        # The daemon and the command line both write.
        fd = os.open(self.dir / "lock", os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def days(self) -> list[str]:
        return sorted(m.group(1) for p in self.dir.iterdir() if (m := _DAY_RE.match(p.name)))

    def _settle(self, n: int) -> int | None:
        """After a crash: drop a half-written last line, and return the number
        of the last entry of the newest file."""
        days = self.days()
        if not days:
            return None
        path = self.dir / f"{days[-1]}.jsonl"
        data = path.read_bytes()
        if data and not data.endswith(b"\n"):
            data = data[:data.rfind(b"\n") + 1]
            with open(path, "r+b") as fh:
                fh.truncate(len(data))
        lines = data.splitlines()
        try:
            return int(json.loads(lines[-1])["n"]) if lines else None
        except (ValueError, KeyError, TypeError):
            return None  # damaged: `read` will say so, writing goes on

    def write(self, kind: str, now: dt.datetime | None = None,
              once: tuple[str, object] | None = None, **fields) -> bool:
        """Append one entry; False when this journal does not record it. With
        `once` (name, value), only when the value differs from the last one
        written under that name, restarts included: an entry per restart would
        tell when I log in."""
        if kind not in MESSAGES:
            raise ValueError(f"unknown audit event: {kind}")
        info = self.info
        if info["profile"] == COMPANY and kind in PRESENCE:
            return False
        now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
        day = now.date().isoformat()
        if info["profile"] == COMPANY and kind == "running":
            now = now.replace(hour=0, minute=0)  # the day only, not the first login
        entry = {"t": now.strftime("%Y-%m-%dT%H:%MZ"), "k": kind} | fields
        with self.locked():
            state = json.loads(vault.read_bytes(self.dir / "state"))
            n, key = int(state["n"]), base64.b64decode(state["key"])
            said = state.get("said") or {}
            if once is not None:
                if said.get(once[0]) == once[1]:
                    return False
                said[once[0]] = once[1]
            if self._settle(n) == n:
                # Written just before a crash, before its key was replaced.
                n, key = n + 1, _next(key)
            sealed = _b64(seal_to(base64.b64decode(info["public"]),
                                  json.dumps(entry).encode("utf-8"), _INFO))
            line = json.dumps({"n": n, "c": sealed, "m": _mac(key, n, day, sealed)})
            fd = os.open(self.dir / f"{day}.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            self._save_state(n + 1, _next(key), said)
        return True

    def prune(self, today: dt.date | None = None) -> list[Path]:
        cutoff = (today or dt.datetime.now(dt.timezone.utc).date()) - dt.timedelta(
            days=self.info["keep_days"])
        old = [self.dir / f"{d}.jsonl" for d in self.days() if dt.date.fromisoformat(d) < cutoff]
        for p in old:
            p.unlink()
        return old

    def delete(self) -> None:
        """Remove the journal, and my key when nothing else is sealed to it."""
        with self.locked():
            for name in ["journal.json", "journal.tmp", "state", "state.tmp",
                         *(f"{d}.jsonl" for d in self.days())]:
                (self.dir / name).unlink(missing_ok=True)
        (self.dir / "lock").unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            self.dir.rmdir()
        OwnerKey(self.dir.parent).forget_if_unused()

    def read(self, private, today: dt.date | None = None) -> "Reading":
        """Every entry that proves genuine, and what is wrong with the rest."""
        info = self.info
        key = open_with(private, base64.b64decode(info["first_key"]), _INFO)
        at, problems, entries = 0, [], []
        expected: int | None = None
        for day in self.days():
            raw = (self.dir / f"{day}.jsonl").read_text(encoding="utf-8", errors="replace")
            for i, line in enumerate(raw.splitlines(), start=1):
                where = f"{day} line {i}"
                try:
                    d = json.loads(line)
                    n, sealed, mac = int(d["n"]), str(d["c"]), str(d["m"])
                except (ValueError, KeyError, TypeError):
                    problems.append(f"{where}: unreadable")
                    continue
                if n < at or n > at + 10_000_000:
                    problems.append(f"{where}: entry {n} is out of order")
                    continue
                k = key
                for _ in range(n - at):
                    k = _next(k)
                if not hmac.compare_digest(mac, _mac(k, n, day, sealed)):
                    problems.append(f"{where}: entry {n} was changed or forged")
                    continue
                if expected is None:
                    first_day, first_n = day, n
                elif n != expected:
                    problems.append(f"{where}: entries {expected} to {n - 1} are missing")
                at, key, expected = n + 1, _next(k), n + 1
                try:
                    entries.append({"n": n} | json.loads(
                        open_with(private, base64.b64decode(sealed), _INFO)))
                except ValueError:
                    problems.append(f"{where}: entry {n} does not open")
        if expected is None:
            problems.append("no genuine entry at all")
        elif first_n > 0:
            today = today or dt.datetime.now(dt.timezone.utc).date()
            # Retention removes whole old days. Anything younger was not
            # removed by it. The first kept day may be later than the limit
            # when nothing was written in between, hence a warning in words.
            limit = today - dt.timedelta(days=info["keep_days"])
            if dt.date.fromisoformat(first_day) > limit + dt.timedelta(days=1):
                problems.append(f"entries 0 to {first_n - 1} are missing: retention explains it "
                                f"only if nothing was written between {limit} and {first_day}")
        for e in entries:
            if e["k"] == "created" and any(e.get(f) != info[f]
                                           for f in ("id", "profile", "keep_days")):
                problems.append("journal.json was changed after the journal was created")
        return Reading(info, entries, problems)


@dataclass
class Reading:
    info: dict
    entries: list[dict]
    problems: list[str]


def moments(entries: list[dict]) -> list[dict]:
    """The stretches worth looking at, for a timeline: each doubt until it was
    lifted or became an alarm, with the answer given, and the guest sessions."""
    out: list[dict] = []
    doubt = alarm = guest = None

    def close(m: dict | None, at: str) -> None:
        if m is not None:
            m["to"] = at
            out.append(m)

    for e in entries:
        k, t = e["k"], e["t"]
        if k == "doubt":
            close(doubt, t)
            doubt = {"from": t, "kind": "doubt", "weighed": e.get("weighed", {}),
                     "guest": bool(e.get("guest"))}
        elif k == "alarm":
            alarm = (doubt or {"from": t}) | {"kind": "alarm", "weighed": e.get("weighed", {}),
                                              "guest": bool(e.get("guest")), "answer": None,
                                              "at": t}
            doubt = None
            close(alarm, t)
        elif k == "answer":
            if "asked" in e:  # an earlier answer, corrected
                about = [m for m in out if m["kind"] == "alarm" and m["at"] <= e["asked"]]
                if about:
                    about[-1]["answer"] = e.get("answer")
                    if e.get("answer") != "other":
                        about[-1]["to"] = about[-1]["at"]
            elif alarm is not None:
                alarm["answer"] = e.get("answer")
                if alarm["answer"] == "other":
                    alarm["to"] = t  # they were there until I said so
        elif k == "guest_start":
            guest = {"from": t, "kind": "guest"}
        elif k == "guest_stop":
            close(guest, t)
            guest = None
        elif k in ("cleared", "stop", "start"):
            # After a crash there is no "stop": the doubt ended before this.
            close(doubt, doubt["from"] if doubt and k == "start" else t)
            doubt = None
    for m in (doubt, guest):
        close(m, entries[-1]["t"] if entries else "")
    return sorted(out, key=lambda m: m["from"])


# --- the extract -----------------------------------------------------------------------


def timesketch(e: dict, journal_id: str) -> dict:
    """One line of the extract: the three fields Timesketch needs, then ours."""
    rest = {k: v for k, v in e.items() if k not in ("t", "k", "n")}
    said = ", ".join(f"{k} {json.dumps(v) if isinstance(v, dict) else v}"
                     for k, v in rest.items())
    return {"message": MESSAGES.get(e["k"], e["k"]) + (f" ({said})" if said else ""),
            "datetime": e["t"].replace("Z", ":00+00:00"),
            "timestamp_desc": "FidusAchates decision", "event": e["k"], "entry": e["n"],
            "journal": journal_id} | rest


def build_extract(reading: Reading, reason: str, since: str | None = None,
                  until: str | None = None,
                  now: dt.datetime | None = None) -> tuple[dict, dict[str, str]]:
    """The manifest, and the two files of an extract by name."""
    if not reason.strip():
        raise ValueError("an extract needs a reason")
    for d in (since, until):
        if d is not None:
            dt.date.fromisoformat(d)
    if reading.info["profile"] == COMPANY and not (since and until):
        raise ValueError("at work, an extract covers a stated period: give --since and --until")
    chosen = [e for e in reading.entries
              if (since is None or e["t"][:10] >= since) and (until is None or e["t"][:10] <= until)]
    body = "".join(json.dumps(timesketch(e, reading.info["id"])) + "\n" for e in chosen)
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    manifest = {
        "journal": reading.info["id"], "profile": reading.info["profile"],
        "extracted_at": now.isoformat(timespec="seconds"), "reason": reason.strip(),
        "since": since, "until": until, "entries": len(chosen),
        "last_entry_in_journal": reading.entries[-1]["t"] if reading.entries else None,
        "intact": not reading.problems, "problems": reading.problems,
        "sha256": {"timeline.jsonl": hashlib.sha256(body.encode()).hexdigest()},
        "note": "Pseudonymous data about one person. A doubt or an alarm is a statistical "
                "statement about behaviour, not proof of who was there.",
    }
    return manifest, {"timeline.jsonl": body,
                      "manifest.json": json.dumps(manifest, indent=2) + "\n"}


def extract(reading: Reading, out: Path, reason: str, since: str | None = None,
            until: str | None = None, now: dt.datetime | None = None) -> dict:
    """Write `timeline.jsonl` and `manifest.json` into a new folder."""
    manifest, files = build_extract(reading, reason, since, until, now)
    out.mkdir(parents=True, mode=0o700)  # never into an existing folder
    for name, text in files.items():
        fd = os.open(out / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
    return manifest


# --- command line ------------------------------------------------------------------------


def _passphrase(path: str | None, twice: bool = False) -> bytes:
    if path:
        return Path(path).read_bytes().split(b"\n", 1)[0].rstrip(b"\r")
    return ask_secret("Audit passphrase: ", twice)


def _init(args, journal: Journal) -> None:
    if journal.exists:
        raise ValueError("an audit journal already exists here")
    if args.company:
        public = base64.b64decode(Path(args.company).read_text().strip(), validate=True)
        if len(public) != 32:
            raise ValueError("not an audit public key")
    else:
        from .fine import create_key

        key = OwnerKey(journal.dir.parent)
        create_key(key, _passphrase(args.passphrase_file) if args.passphrase_file else None)
        public = key.public
    jid = journal.create(public, COMPANY if args.company else HOME, args.keep_days)
    print(f"Journal id: {jid}\nKeep this id elsewhere: another id later means the journal "
          "was replaced.\nRestart the detector to start writing: "
          "systemctl --user restart fidusachates")


def main(argv: list[str]) -> int:
    from .storage import default_root

    ap = argparse.ArgumentParser(prog="python -m fidus_lab.audit")
    ap.add_argument("--data", default=str(default_root()))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="start a journal on this computer")
    p.add_argument("--company", metavar="AUDITOR.pub", help="seal to this auditor's public key")
    p.add_argument("--keep-days", type=int, default=KEEP_DAYS)
    p.add_argument("--passphrase-file")
    p = sub.add_parser("keygen", help="make an auditor's key pair")
    p.add_argument("key")
    p.add_argument("--passphrase-file")
    sub.add_parser("status")
    p = sub.add_parser("extract", help="open the journal and write a timeline")
    p.add_argument("--key", help="the auditor's private key; without it, my own key")
    p.add_argument("--reason", required=True)
    p.add_argument("--out", required=True, help="a new folder")
    p.add_argument("--since", metavar="YYYY-MM-DD")
    p.add_argument("--until", metavar="YYYY-MM-DD")
    p.add_argument("--passphrase-file")
    args = ap.parse_args(argv)

    key = vault.keyring_key(create=False)
    if key is not None:
        vault.configure(vault.Vault(key))
    journal = Journal(Path(args.data))
    try:
        if args.cmd == "keygen":
            public = make_key(Path(args.key), _passphrase(args.passphrase_file, twice=True))
            pub = Path(args.key).with_suffix(".pub")
            pub.write_text(_b64(public) + "\n", encoding="utf-8")
            print(f"Private key: {args.key} (stays with the auditor)\nPublic key: {pub}")
        elif args.cmd == "init":
            _init(args, journal)
        elif not journal.exists:
            print("No audit journal here. Start one with: python -m fidus_lab.audit init")
            return 1
        elif args.cmd == "status":
            i = journal.info
            print(f"journal {i['id']}, {i['profile']}, kept {i['keep_days']} days, "
                  f"{len(journal.days())} day(s) of sealed entries")
        else:
            secret = _passphrase(args.passphrase_file)
            reading = journal.read(load_key(Path(args.key), secret) if args.key else
                                   OwnerKey(Path(args.data)).open(secret))
            m = extract(reading, Path(args.out), args.reason, args.since, args.until)
            try:
                journal.write("opened", reason=args.reason.strip(), since=args.since,
                              until=args.until)
            except (OSError, ValueError):
                print("This opening could not be written to the journal (a copy, or no "
                      "keyring here).", file=sys.stderr)
            print(f"{m['entries']} entries written to {args.out}")
            print("The journal is intact." if m["intact"] else
                  "THE JOURNAL IS NOT INTACT:\n  " + "\n  ".join(m["problems"]))
            return 0 if m["intact"] else 3
    except (OSError, ValueError) as e:
        print(f"fidus-audit: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
