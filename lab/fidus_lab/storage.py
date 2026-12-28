"""Where the live daemon keeps what it records, and for how long.

    ~/.local/share/fidusachates/
        traces/YYYY-MM-DD.fidustr     my activity, one reduced trace per day
        context/YYYY-MM-DD.jsonl      focus categories, same days
        unlocks.json                  when the screen was unlocked, sealed
        guests/<id>.fidustr|.jsonl    someone else's labelled session
        guests/<id>.json              its label and day
        fine/                         the fine mode's own data (fidus_lab.fine)

A day that is over, and a guest session from an earlier day, are sealed
(`.sealed` appended, AES-GCM, key in the keyring: `fidus_lab.vault`) when the
daemon has a key; reading opens them in memory. Today's files stay plain
while they are being appended to.

Reduced traces only (classes, deltas, monotonic times), never a key code. The
file name carries the day, which the trace itself never does; that is what
lets the enrolment criteria count real days. Everything older than the
retention period is deleted, guest sessions included: they are another
person's behavioural data and are kept no longer than mine.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from . import vault
from .context import ContextEvent, attach, parse_events, read_events, write_events
from .opening import Opening
from .segment import Segment, segment_trace
from .trace import MAGIC, Record, encode, read_stream, read_trace

RETENTION_DAYS = 30
_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.(fidustr|jsonl)(\.sealed)?$")
SEALED = ".sealed"


def sealed_path(path: Path) -> Path:
    return path.with_name(path.name + SEALED)


def resolve(path: Path) -> Path | None:
    """The file for a plain name: itself, or its sealed copy."""
    if path.exists():
        return path
    s = sealed_path(path)
    return s if s.exists() else None


def seal_file(path: Path) -> bool:
    """Replace a plain file by its sealed copy, once the copy reads back the
    same. Nothing happens without a key."""
    v = vault.active()
    if v is None or not path.exists():
        return False
    plain = path.read_bytes()
    target = sealed_path(path)
    vault.write_bytes(target, plain)
    if vault.read_bytes(target) != plain:
        target.unlink()
        return False
    path.unlink()
    return True


def default_root() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "fidusachates"


class AppendTrace:
    """An append-only trace file: the magic once, then records."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = not path.exists() or path.stat().st_size == 0
        self._fh = open(path, "ab")
        os.chmod(path, 0o600)
        if fresh:
            self._fh.write(MAGIC)

    def write(self, r: Record) -> None:
        self._fh.write(encode(r))

    def flush(self) -> None:
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()


@dataclass
class Store:
    root: Path
    retention_days: int = RETENTION_DAYS

    def __post_init__(self) -> None:
        # Mine only, the root included: it holds the model and the flagged
        # windows next to the per-day folders.
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)
        for d in ("traces", "context", "guests"):
            (self.root / d).mkdir(parents=True, exist_ok=True, mode=0o700)
        # Marks are added by the main loop and pruned in the background, each
        # time by rewriting the file.
        self._marks_lock = threading.Lock()
        self._day: str | None = None
        self._trace: AppendTrace | None = None

    # --- writing my activity -------------------------------------------------

    def write(self, records: Iterable[Record], today: dt.date | None = None) -> None:
        day = (today or dt.date.today()).isoformat()
        if day != self._day:
            if self._trace:
                self._trace.close()
            self._trace = AppendTrace(self.root / "traces" / f"{day}.fidustr")
            self._day = day
        for r in records:
            self._trace.write(r)

    def flush(self) -> None:
        if self._trace:
            self._trace.flush()

    def write_context(self, events: list[ContextEvent], today: dt.date | None = None) -> None:
        day = (today or dt.date.today()).isoformat()
        write_events(self.root / "context" / f"{day}.jsonl", events)

    def exclude(self, seg: Segment, today: dt.date | None = None) -> None:
        """Keep a flagged window out of every future enrolment."""
        self.exclude_span(seg.start_us, seg.end_us, today)

    def exclude_span(self, start_us: int, end_us: int, today: dt.date | None = None) -> None:
        day = (today or dt.date.today()).isoformat()
        fd = os.open(self.root / "excluded.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"d": day, "s": start_us, "e": end_us}) + "\n")

    # --- openings --------------------------------------------------------------

    def _sealed_list(self, name: str, keys: set[str]) -> list[dict] | None:
        """The entries of a small sealed file; None when it is there but does
        not open, so that nothing is written over it."""
        p = self.root / name
        if not p.exists():
            return []
        try:
            entries = json.loads(vault.read_bytes(p).decode("utf-8"))
        except (OSError, ValueError):
            return None
        return [m for m in entries if isinstance(m, dict) and keys <= m.keys()]

    def _write_list(self, name: str, entries: list[dict]) -> None:
        vault.write_bytes(self.root / name, json.dumps(entries).encode("utf-8"))

    def _prune_list(self, name: str, entries: list[dict] | None, cutoff: dt.date) -> bool:
        keep = [m for m in entries or [] if dt.date.fromisoformat(m["d"]) >= cutoff]
        if len(keep) == len(entries or []):
            return False
        self._write_list(name, keep)
        return True

    # --- questions (fidus_lab.doubt) --------------------------------------------

    def _doubts(self) -> list[dict] | None:
        return self._sealed_list("doubts.json", {"id", "d", "w", "s", "e", "why"})

    def doubts(self) -> list[dict]:
        """The questions asked on an alarm, oldest first, with their answers."""
        return self._doubts() or []

    def add_doubt(self, qid: str, start_us: int, end_us: int, why: dict[str, float],
                  now: dt.datetime | None = None) -> None:
        now = now or dt.datetime.now()
        began = now - dt.timedelta(microseconds=max(0, end_us - start_us))
        with self._marks_lock:
            doubts = self._doubts()
            if doubts is None:
                return
            doubts.append({"id": qid, "d": now.date().isoformat(),
                           "w": now.isoformat(timespec="minutes"),
                           "b": began.isoformat(timespec="minutes"),
                           "s": start_us, "e": end_us, "why": why, "a": None})
            self._write_list("doubts.json", doubts)

    def answer_doubt(self, qid: str, answer: str, until_us: int | None = None) -> bool:
        """Record an answer, or change it. "Someone else" keeps the whole span
        out of enrolment, up to `until_us`: the suspicion rose over several
        windows and only the last one was flagged. "Me" gives back the flagged
        windows of the span (see `_excluded`)."""
        with self._marks_lock:
            doubts = self._doubts() or []
            d = next((x for x in doubts if x["id"] == qid), None)
            if d is None:
                return False
            d["a"] = answer
            d["e"] = max(d["e"], until_us or 0)
            self._write_list("doubts.json", doubts)
        if answer == "other":
            self.exclude_span(d["s"], d["e"], dt.date.fromisoformat(d["d"]))
        return True

    # --- unlock marks -----------------------------------------------------------

    def _unlocks(self) -> list[dict] | None:
        return self._sealed_list("unlocks.json", {"d", "t", "a"})

    def mark_unlock(self, at_us: int, away_us: int | None, today: dt.date | None = None) -> None:
        """Remember when the screen was unlocked (monotonic clock) and after
        how long an absence (None: a login), so the opening can be learned
        again from the stored trace. A few lines a day, rewritten whole and
        sealed like the templates."""
        day = (today or dt.date.today()).isoformat()
        with self._marks_lock:
            marks = self._unlocks()
            if marks is None or any(m["d"] == day and m["t"] == at_us for m in marks):
                return
            marks.append({"d": day, "t": at_us, "a": away_us})
            marks.sort(key=lambda m: m["d"])
            self._write_list("unlocks.json", marks)

    def load_openings(self, marks: list[tuple] | None = None) -> list[Opening]:
        """My past openings, oldest first, from the stored marks or from the
        (day, time, absence) given."""
        if marks is None:
            days = sorted({m["d"] for m in self._unlocks() or []})
            return [o for d in days for o in self.opening_day(d)[2]]
        return [o for d in sorted({m[0] for m in marks})
                for o in self.opening_day(d, [(t, a) for x, t, a in marks if x == d])[2]]

    def opening_day(self, day: str, marks: list[tuple] | None = None,
                    ) -> tuple[list[list[Record]], list[ContextEvent], list[Opening],
                               list[tuple[int, int]]]:
        """One day as the openings see it: its runs, its focus changes, the
        openings to learn, and the spans of every unlock. An opening during
        which the engine raised an alarm is not learned: it may not be mine
        (threat M10)."""
        if marks is None:
            marks = [(m["t"], m["a"]) for m in self._unlocks() or [] if m["d"] == day]
        flagged = self._excluded().get(day, [])
        runs = list(monotonic_runs(_records_of(self.root / "traces" / f"{day}.fidustr")))
        context = sorted(_context_of(self.root / "context" / f"{day}.jsonl"),
                         key=lambda e: e.time_us)
        out, spans = [], []
        for t, away in marks:
            op = Opening(int(t), None if away is None else int(away))
            spans.append((op.start_us, op.end_us))
            if any(op.start_us <= e and op.end_us >= b for b, e in flagged):
                continue
            # A day can hold two boots with overlapping clocks: take the run
            # that has input in the window.
            for run in runs:
                recs = [r for r in run if op.start_us <= r.time_us <= op.end_us]
                if len(recs) > len(op.records):
                    op.records = recs
            op.context = [e for e in context if op.start_us <= e.time_us <= op.end_us]
            if op.records:
                out.append(op)
        return runs, context, out, spans

    def _excluded(self) -> dict[str, list[tuple[int, int]]]:
        """Flagged spans per day, but for those I said were me."""
        out: dict[str, list[tuple[int, int]]] = {}
        p = self.root / "excluded.jsonl"
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    d = json.loads(line)
                    out.setdefault(d["d"], []).append((int(d["s"]), int(d["e"])))
                except (ValueError, KeyError, TypeError):
                    continue
        for d in self.doubts():
            if d.get("a") == "me" and d["d"] in out:
                out[d["d"]] = [(b, e) for b, e in out[d["d"]]
                               if not (d["s"] <= b and e <= d["e"])]
        return out

    # --- guests ---------------------------------------------------------------

    def new_guest(self, label: str, consent: bool, today: dt.date | None = None,
                  fine: bool = False) -> "GuestSession":
        """Open a guest session. Consent is a precondition, logged with the
        session before anything is collected (privacy 4.3 and 7.1). `fine`: they
        also agreed to the fine observations."""
        if consent is not True:
            raise ValueError("a guest session needs the person's explicit consent first")
        day = (today or dt.date.today()).isoformat()
        n = len(list((self.root / "guests").glob("*.json"))) + 1
        gid = f"{day}-{n:02d}"
        safe = re.sub(r"[^\w .-]", "", label)[:40] or f"guest {n}"
        meta = self.root / "guests" / f"{gid}.json"
        meta.write_text(json.dumps({"id": gid, "label": safe, "day": day, "consent": True,
                                    "fine": fine is True,
                                    "consent_at": dt.datetime.now().isoformat(timespec="seconds")}))
        return GuestSession(gid, safe, AppendTrace(self.root / "guests" / f"{gid}.fidustr"),
                            self.root / "guests" / f"{gid}.jsonl")

    def guests(self) -> list[dict]:
        out = []
        for meta in sorted((self.root / "guests").glob("*.json")):
            try:
                d = json.loads(meta.read_text())
            except (OSError, ValueError):
                continue
            trace = resolve(meta.with_suffix(".fidustr"))
            d["bytes"] = trace.stat().st_size if trace is not None else 0
            out.append(d)
        return out

    def delete_guest(self, gid: str) -> bool:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}", gid):
            return False
        hit = False
        for ext in (".json", ".fidustr", ".jsonl", ".fidustr" + SEALED, ".jsonl" + SEALED):
            p = self.root / "guests" / f"{gid}{ext}"
            if p.exists():
                p.unlink()
                hit = True
        (self.root / "fine" / f"guest-{gid}.jsonl").unlink(missing_ok=True)
        return hit

    def load_guest_sessions(self) -> list[list[Segment]]:
        return [segs for d in self.guests() if (segs := self.guest_segments(d["id"]))]

    def guest_segments(self, gid: str) -> list[Segment]:
        trace = self.root / "guests" / f"{gid}.fidustr"
        return _segments_of(trace, trace.with_suffix(".jsonl"))

    # --- reading my activity back --------------------------------------------

    def days(self) -> list[str]:
        return sorted({m.group(1) for p in (self.root / "traces").iterdir()
                       if (m := _DAY_RE.match(p.name))})

    def seal_closed(self, today: dt.date | None = None) -> list[Path]:
        """Seal every day before today, mine and the guests'. Returns the
        plain files that were replaced; none without a key."""
        if vault.active() is None:
            return []
        day = (today or dt.date.today()).isoformat()
        done = []
        for sub in ("traces", "context"):
            for p in sorted((self.root / sub).iterdir()):
                m = _DAY_RE.match(p.name)
                if m and not m.group(3) and m.group(1) < day and seal_file(p):
                    done.append(p)
        for d in self.guests():
            if d.get("day", day) < day:
                for ext in (".fidustr", ".jsonl"):
                    p = self.root / "guests" / f"{d['id']}{ext}"
                    if seal_file(p):
                        done.append(p)
        return done

    def load_owner(self, max_segments: int = 4000) -> tuple[list[Segment], list[int]]:
        """My most recent segments, oldest first, and the day index of each,
        newest days first until the cap so a long history stays affordable."""
        days = self.days()
        excluded = self._excluded()
        picked: list[tuple[int, list[Segment]]] = []
        total = 0
        for i in range(len(days) - 1, -1, -1):
            day = days[i]
            segs = _segments_of(self.root / "traces" / f"{day}.fidustr",
                                self.root / "context" / f"{day}.jsonl")
            spans = excluded.get(day, [])
            segs = [s for s in segs
                    if not any(s.start_us <= e and s.end_us >= b for b, e in spans)]
            picked.append((i, segs))
            total += len(segs)
            if total >= max_segments:
                break
        picked.reverse()
        segments: list[Segment] = []
        day_index: list[int] = []
        for i, segs in picked:
            segments += segs
            day_index += [i] * len(segs)
        if len(segments) > max_segments:
            segments, day_index = segments[-max_segments:], day_index[-max_segments:]
        return segments, day_index

    # --- retention ------------------------------------------------------------

    def prune(self, today: dt.date | None = None) -> list[Path]:
        cutoff = (today or dt.date.today()) - dt.timedelta(days=self.retention_days)
        removed = []
        for sub in ("traces", "context", "fine"):
            if not (self.root / sub).exists():
                continue  # the fine mode was never set up
            for p in (self.root / sub).iterdir():
                m = _DAY_RE.match(p.name)
                if m and dt.date.fromisoformat(m.group(1)) < cutoff:
                    p.unlink()
                    removed.append(p)
        if self._prune_excluded(cutoff):
            removed.append(self.root / "excluded.jsonl")
        with self._marks_lock:
            for name, entries in (("unlocks.json", self._unlocks()),
                                  ("doubts.json", self._doubts())):
                if self._prune_list(name, entries, cutoff):
                    removed.append(self.root / name)
        for d in self.guests():
            if dt.date.fromisoformat(d["day"]) < cutoff:
                self.delete_guest(d["id"])
                removed.append(self.root / "guests" / d["id"])
        return removed


    def _prune_excluded(self, cutoff: dt.date) -> bool:
        """Drop flagged windows whose day is past the retention: their
        trace is gone, so they guard nothing."""
        p = self.root / "excluded.jsonl"
        if not p.exists():
            return False
        lines = p.read_text(encoding="utf-8").splitlines()
        keep = []
        for line in lines:
            try:
                if dt.date.fromisoformat(json.loads(line)["d"]) < cutoff:
                    continue
            except (ValueError, KeyError, TypeError):
                continue  # unreadable: nothing it could still guard
            keep.append(line)
        if len(keep) == len(lines):
            return False
        tmp = p.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.writelines(line + "\n" for line in keep)
        os.replace(tmp, p)
        return True


@dataclass
class GuestSession:
    id: str
    label: str
    trace: AppendTrace
    context_path: Path

    def write(self, records: Iterable[Record]) -> None:
        for r in records:
            self.trace.write(r)

    def write_context(self, events: list[ContextEvent]) -> None:
        write_events(self.context_path, events)

    def close(self) -> None:
        self.trace.close()


def monotonic_runs(records: Iterable[Record]) -> Iterator[list[Record]]:
    """Split where time goes backwards: a reboot restarts the monotonic clock,
    and one day's file can hold two boots."""
    run: list[Record] = []
    for r in records:
        if run and r.time_us < run[-1].time_us:
            yield run
            run = []
        run.append(r)
    if run:
        yield run


def _records_of(trace: Path) -> list[Record]:
    """A day's or a session's records, sealed or not; none if unreadable."""
    found = resolve(trace)
    if found is None:
        return []
    if found != trace:
        try:
            return list(read_stream(io.BytesIO(vault.read_bytes(found))))
        except ValueError:
            return []  # sealed with a key this session does not have
    try:
        return list(read_trace(trace))
    except ValueError:
        # A crash can leave a torn final record; keep what precedes it.
        return _read_prefix(trace)


def _context_of(context: Path) -> list[ContextEvent]:
    found = resolve(context)
    if found is None:
        return []
    if found == context:
        return list(read_events(context))
    try:
        return list(parse_events(vault.read_bytes(found).decode("utf-8").splitlines()))
    except ValueError:
        return []  # segments without their categories rather than none


def _segments_of(trace: Path, context: Path) -> list[Segment]:
    segs: list[Segment] = []
    for run in monotonic_runs(_records_of(trace)):
        segs += list(segment_trace(run))
    attach(segs, _context_of(context))
    return segs


def _read_prefix(path: Path) -> list[Record]:
    out = []
    it = read_trace(path)
    while True:
        try:
            out.append(next(it))
        except (StopIteration, ValueError):
            return out
