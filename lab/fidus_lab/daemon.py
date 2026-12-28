"""The live daemon: recorder to engine to indicator, while I work.

    fidus-agent record --trace - | (this process)
        -> today's trace file (or the open guest session's)
        -> live segments -> Identity engine -> console + top-bar indicator

It also listens to the shell extension's `ActivityTick(category)` for the
application context, refits the templates from the stored days every half
hour, and recomputes the learning curves every few hours or on request. The
learning snapshots, hourly scores and last curve go to the history, so the
console's timeline covers the retention period across restarts.

The recorder stays the only process that reads /dev/input, confined and with
no network; this process never sees a key code, only the reduced stream. This
is the research build's live path: the production engine is the Rust port of
work package 7.

The indicator shows "learning" until the enrolment criteria are met, so a
model still learning never paints the bar red; the console shows every score
regardless.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import programmed, saved_model, vault
from .analyze import SegmentReport
from .attribution import BlindWatch, PhantomWatch, RemoteTimingWatch, attribute
from .audit import HOME, Journal, build_extract, modalities, moments
from .console import Console, publish_link, start
from .context import ContextEvent, ContextTracker
from .doubt import (
    ANSWER_WITHIN_US,
    ME,
    NONE,
    OTHER,
    PAUSE_US,
    NotificationAsker,
    new_id,
    summary,
    top_signals,
)
from .drift import ModelSnapshots
from .enrolment import CriteriaParams, EnrolmentTracker, Phase
from .explain import explain
from .fine import FineMode, FineStore, ShellObserver
from .history import History
from .learning import MIN_GUESTS, Enrolled, Population, learning_curve
from .opening import MIN_OPENINGS, Opening, OpeningWatch, Verdict, judge
from .opening_learning import OpeningLearner
from .overlay import best_overlay
from .owner_key import OwnerKey, new_passphrase, new_recovery
from .policy import Outcome, decide
from .privacy import SecretInputFilter
from .registry import SanctionRegistry
from .segment import LiveSegmenter, Segment
from .sensitivity import ActionLog, actions_path, follow
from .storage import GuestSession, Store, default_root
from .trace import EventKind, Record, read_stream

# A break this long starts a new session: fresh CUSUM, new opening sequence.
NEW_SESSION_IDLE_US = 30 * 60 * 1_000_000
REFIT_EVERY_S = 30 * 60
# While still learning, refit often: the first scores should not wait half an
# hour, and early templates change fast.
REFIT_LEARNING_S = 5 * 60
CURVE_EVERY_S = 3 * 3600
HEARTBEAT_S = 30
# How often the compositor's idle time is read for E23.
IDLE_POLL_S = 5
# How often the lock and seat states are re-read, in case a signal was missed.
STATE_POLL_S = 5
# A daemon that starts this soon after the graphical session is a login.
LOGIN_WITHIN_US = 30_000_000
# Habits the opening already counts, left out of its segments when it counts.
OPENING_COVERS = ("B25_departure", "C01_repertoire", "C02_transition", "C03_opening")
# The bar turns red above this, and only once enrolment is complete.
ALERT_ABOVE = 0.5


def now_us() -> int:
    """CLOCK_MONOTONIC, the clock the recorder selects on every device."""
    return time.monotonic_ns() // 1000


def session_just_started() -> bool:
    """Whether the daemon starts with my graphical session (a login) rather
    than in the middle of it (a restart). False when systemd cannot say."""
    try:
        out = subprocess.run(["systemctl", "--user", "show", "graphical-session.target",
                              "-p", "ActiveEnterTimestampMonotonic", "--value"],
                             capture_output=True, text=True, timeout=5, check=False).stdout
        since = int(out.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return 0 < since and now_us() - since < LOGIN_WITHIN_US


def panel_state(ready: bool, progress: float, p_impostor: float | None,
                phantom: bool = False) -> tuple[str, int]:
    """What the top bar shows: learning until enrolment is complete, then
    recognised, or the alert with its percentage. Phantom activity (E20)
    alerts at any phase: it is not about who types, but about input I
    cannot see at all."""
    if phantom:
        return "alert", 100
    if not ready:
        return "learning", int(round(progress * 100))
    if p_impostor is not None and p_impostor > ALERT_ABOVE:
        return "alert", int(round(p_impostor * 100))
    return "recognized", 0


def identity_confidence(confidence: float | None) -> int | None:
    """How sure the engine is that the person at the keyboard is me, in
    percent, shown next to the learning progress; None before any score.
    Rounded down, so the bar never reads 100 %."""
    if confidence is None:
        return None
    return min(99, max(0, int(confidence * 100)))


@dataclass
class Model:
    enrolled: Enrolled
    population: Population | None
    fitted_at: float
    owner_segments: int


class Daemon:
    def __init__(self, store: Store, agent_cmd: list[str], console: Console,
                 params: CriteriaParams = CriteriaParams(),
                 history: History | None = None, model_path: Path | None = None,
                 snapshots: ModelSnapshots | None = None,
                 population_path: Path | None = None, journal: Journal | None = None,
                 fine: FineMode | None = None) -> None:
        self.store = store
        # The fine mode (fidus_lab.fine), if it was set up here.
        self.fine = fine
        # My own key (fidus_lab.owner_key), open only between unlock and lock,
        # and the secrets of a setup in progress.
        self.key = OwnerKey(store.root)
        self._private = None
        self._pending: tuple[str, str] | None = None
        self._unlocking = threading.Lock()
        self._opening_written = False
        # The audit journal (fidus_lab.audit), if one was started here.
        self.journal = journal
        self._audited: dict = {}
        self._audit_hour: list | None = None
        self.population_path = population_path
        self.history = history
        self.model_path = model_path
        self.snapshots = snapshots
        self.agent_cmd = agent_cmd
        self.console = console
        self.params = params
        self.overlay = best_overlay()
        self.registry = SanctionRegistry()
        self.segmenter = LiveSegmenter()
        self.context = ContextTracker()
        self.secrets = SecretInputFilter()
        self.phantom = PhantomWatch(started_us=now_us())
        self.blind = BlindWatch(started_us=now_us())
        self._seat_active = True
        self._locked = False
        self.foreign_dropped = 0
        # Openings (fidus_lab.opening). Locks and focus changes come from the
        # D-Bus thread and are handled in order by the main loop.
        self.openings = OpeningWatch()
        self.opening_learner = OpeningLearner(store)
        self._opening_inbox: queue.SimpleQueue = queue.SimpleQueue()
        self._opening_shown: dict | None = None
        self._opening_next = 0
        # Questions on an alarm (fidus_lab.doubt), one at a time. Answers come
        # from other threads and are handled by the main loop.
        self.asker: NotificationAsker | None = None
        self._question: tuple[str, int] | None = None  # id, when asked
        self._last_asked_us: int | None = None
        self._answers: queue.SimpleQueue = queue.SimpleQueue()
        self._doubt_summary: dict | None = None
        # The question answered "not me": nothing is recorded until an unlock.
        self._stranger: str | None = None
        # Since when suspicion has been rising, and what pushed it.
        self._rise_us = 0
        self._rise_why: dict[str, float] = {}
        self._locked_at: int | None = None
        self.remote_timing = RemoteTimingWatch()
        self.actions = ActionLog(on_add=self._on_action)
        self._pending_context: list[ContextEvent] = []
        self._records: queue.Queue = queue.Queue(maxsize=100_000)
        self._lock = threading.Lock()
        self._model: Model | None = None
        self._engine = None
        self._guest: GuestSession | None = None
        self._guest_fine = False
        self._stop = threading.Event()
        self._refit_now = threading.Event()
        self._curve_now = threading.Event()
        self._last_record_us: int | None = None
        self._session_t = 0.0
        self._session_sum = 0.0
        self._last_p: float | None = None
        self._last_confidence: float | None = None
        self._status: dict = {"phase": "starting", "progress": 0.0, "ready": False}
        # Segments closed since the last fit: nothing new typed, nothing to
        # refit. A full refit on 4 000 segments costs about a minute of CPU
        # and the curve two more; redone every five minutes on an idle machine
        # they kept a core at 40 % for days (03/11/2026).
        self._closed_since_fit = 0
        self._index = 0
        self._register_actions()

    # --- console actions -------------------------------------------------------

    def _register_actions(self) -> None:
        a = self.console.state.actions
        a["guest_start"] = self._guest_start
        a["guest_stop"] = self._guest_stop
        a["guest_delete"] = self._guest_delete
        a["population_forget"] = self._population_forget
        a["recompute"] = self._recompute
        a["doubt_answer"] = self._doubt_answer
        a["secret_typed"] = self._secret_typed
        a["protect_begin"] = self._protect_begin
        a["protect_finish"] = self._protect_finish
        a["protect_enable"] = self._protect_enable
        a["protect_unlock"] = self._protect_unlock
        a["protect_lock"] = self._protect_lock
        a["protect_forget"] = self._protect_forget
        a["audit_open"] = self._audit_open
        a["audit_extract"] = self._audit_extract

    def _guest_start(self, body: dict) -> dict:
        label = str(body.get("label") or "")
        with self._lock:
            if self._guest is None:
                self._guest = self.store.new_guest(label, consent=body.get("consent") is True,
                                                   fine=body.get("fine") is True)
                self._guest_fine = body.get("fine") is True
                # Someone else from here on: the session starts fresh.
                self.openings.current = None
                self._opening_shown = None
                self._drop_question()
                self._stranger = None
                self._new_session()
                self._audit("guest_start")
            gid = self._guest.id
        self._publish_status()
        return {"guest": gid}

    def _guest_stop(self, _body: dict) -> dict:
        with self._lock:
            g, self._guest = self._guest, None
            if g:
                g.close()
                self._new_session()
                self._audit("guest_stop")
        self.console.state.set_guests(self.store.guests())
        self._publish_status()
        self._refit_now.set()
        return {"stopped": g.id if g else None}

    def _guest_delete(self, body: dict) -> dict:
        ok = self.store.delete_guest(str(body.get("id", "")))
        if ok:
            # Their share of the pooled reference goes with them: the next
            # refit pools whoever is left.
            self._population_forget({})
        self.console.state.set_guests(self.store.guests())
        return {"deleted": ok}

    def _population_forget(self, _body: dict) -> dict:
        hit = False
        if self.population_path is not None and self.population_path.exists():
            self.population_path.unlink()
            hit = True
        self._refit_now.set()
        return {"forgotten": hit}

    def _population(self, guests: list) -> tuple[Population | None, dict | None]:
        """The pooled guest reference: fitted from the guest sessions while
        there are any, and kept for when they have been purged. It is used
        from MIN_GUESTS sessions on; until then only described."""
        if guests:
            pop = Population.fit([s for g in guests for s in g])
            meta = {"sessions": len(guests), "ids": [g["id"] for g in self.store.guests()],
                    "fitted_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "kept": False}
            if pop is not None and self.population_path is not None:
                saved_model.save_population(self.population_path, pop, meta)
            return (pop if len(guests) >= MIN_GUESTS else None), meta
        if self.population_path is not None:
            got = saved_model.load_population(self.population_path)
            if got is not None:
                enough = got[1].get("sessions", 0) >= MIN_GUESTS
                return (got[0] if enough else None), got[1] | {"kept": True}
        return None, None

    def _recompute(self, _body: dict) -> dict:
        self._refit_now.set()
        self._curve_now.set()
        return {"queued": True}

    # --- my key: fine mode and audit journal --------------------------------------

    def _fine_name(self) -> str | None:
        """Where an observation made now belongs, None when it must not be made."""
        if not self.mine():
            return None
        g = self._guest
        if g is not None:
            return f"guest-{g.id}" if self._guest_fine else None
        return dt.date.today().isoformat()

    def _notice(self, at_us: int, click: bool) -> None:
        fine = self.fine  # may be turned off from the console at any time
        name = self._fine_name() if fine is not None else None
        if name is not None:
            fine.notice(name, at_us, click)

    def _secret_typed(self, _body: dict) -> dict:
        """The console's passphrase field has the focus: keep its keys out."""
        self.secrets.arm(now_us())
        return {"withheld": True}

    def _protect_begin(self, _body: dict) -> dict:
        """First step of the setup: the secrets, shown once and not stored."""
        if self.key.exists:
            raise ValueError("a key already exists here")
        self._pending = new_passphrase(), new_recovery()
        return {"passphrase": self._pending[0], "recovery": self._pending[1]}

    def _protect_finish(self, body: dict) -> dict:
        """Last step: both given back, so that I know they were saved."""
        with self._unlocking:
            if self._pending is None:
                raise ValueError("this setup was interrupted, start it again")
            wanted = [k for k in ("fine", "audit") if body.get(k) is True]
            if not wanted:
                raise ValueError("choose what to turn on")
            passphrase, recovery = self._pending
            if str(body.get("passphrase") or "").strip() != passphrase:
                raise ValueError("this is not the passphrase shown before")
            if str(body.get("recovery") or "").strip().upper() != recovery[-4:]:
                raise ValueError("these are not the last 4 characters of the recovery key")
            private = self.key.create(passphrase.encode("utf-8"), recovery)
            self._pending = None
            self._opened_with(private)
        for what in wanted:
            self._protect_enable({"what": what})
        return {"on": wanted}

    def _protect_enable(self, body: dict) -> dict:
        """Turn one of the two on, sealed to the key that exists."""
        what = body.get("what")
        if not self.key.exists:
            raise ValueError("set up the key first")
        if what == "fine" and self.fine is None:
            store = FineStore(self.store.root)
            if not store.exists:
                store.create()
            fine = _fine_mode(self.store.root)
            if fine is None:
                raise ValueError("the fine mode could not start here, see the service's log")
            if self._private is not None:
                fine.unlock(self._private)
            self.fine = fine
        elif what == "audit" and self.journal is None:
            journal = Journal(self.store.root)
            journal.create(self.key.public, HOME)
            self._audited, self._audit_hour = {}, None
            self.journal = journal
        self._publish_status()
        return {"on": what}

    def _opened_with(self, private) -> None:
        self._private, self._opening_written = private, False
        fine = self.fine
        if fine is not None:
            fine.unlock(private)
            self._refit_now.set()
            self._curve_now.set()

    def _protect_unlock(self, body: dict) -> dict:
        with self._unlocking:  # one guess at a time
            if not self.key.exists:
                raise ValueError("there is no key here yet")
            try:
                private = self.key.open(str(body.get("secret") or "").strip().encode("utf-8"))
            except ValueError:
                time.sleep(1)
                raise
            self._opened_with(private)
        self._publish_status()
        return {"unlocked": True}

    def _fine_out(self) -> None:
        with self._lock:
            if self._engine is not None:
                self._engine.fine = None

    def _protect_lock(self, _body: dict) -> dict:
        self._private = None
        fine = self.fine
        if fine is not None:
            fine.lock()
        self._fine_out()
        self._publish_status()
        return {"unlocked": False}

    def _protect_forget(self, body: dict) -> dict:
        """Turn one off and delete what it recorded."""
        what = body.get("what")
        if what == "fine" and self.fine is not None:
            fine, self.fine = self.fine, None
            fine.stop()
            self._fine_out()
            fine.store.forget()
        elif what == "audit" and self.journal is not None:
            journal, self.journal = self.journal, None
            journal.delete()
        if not self.key.exists:
            self._private = None
        self._publish_status()
        return {"forgotten": what}

    def _audit_status(self) -> str | None:
        """None: no journal. "mine": my key opens it. "elsewhere": an auditor's."""
        journal = self.journal
        if journal is None:
            return None
        try:
            mine = self.key.exists and base64.b64decode(journal.info["public"]) == self.key.public
        except (OSError, ValueError, KeyError):
            return "elsewhere"
        return "mine" if mine else "elsewhere"

    def _audit_reading(self):
        journal, private = self.journal, self._private
        if journal is None:
            raise ValueError("there is no audit journal here")
        if private is None:
            raise ValueError("unlock first, in the Protection tab")
        if self._audit_status() != "mine":
            raise ValueError("this journal opens with the auditor's key only")
        with journal.locked():
            return journal.read(private)

    def _audit_open(self, _body: dict) -> dict:
        r = self._audit_reading()
        if not self._opening_written:  # once per unlock, not per look
            self._opening_written = True
            self._audit("opened", reason="read in the console")
        return {"entries": r.entries, "moments": moments(r.entries), "problems": r.problems,
                "id": r.info["id"]}

    def _audit_extract(self, body: dict) -> dict:
        """The same extract as the command line, as one zip to download."""
        reason = str(body.get("reason") or "").strip()
        since, until = body.get("since") or None, body.get("until") or None
        manifest, files = build_extract(self._audit_reading(), reason, since, until)
        self._audit("opened", reason=reason, since=since, until=until)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, text in files.items():
                z.writestr(name, text)
        return {"name": f"fidusachates-audit-{dt.date.today().isoformat()}.zip",
                "zip": base64.b64encode(out.getvalue()).decode("ascii"),
                "entries": manifest["entries"], "intact": manifest["intact"]}

    def _fine_learn(self, segments: list[Segment], days: list[int], names: list[str]) -> None:
        fine = self.fine
        if fine is None:
            return
        try:
            fine.learn(segments, days, names)
        except (OSError, ValueError) as e:
            print(f"fidus-daemon: fine mode not learned: {e!r}", file=sys.stderr)

    # --- the live path ------------------------------------------------------------

    def _new_session(self) -> None:
        self.context.new_session()
        if self.openings.current is not None:
            # A long absence that ended with an unlock: `unlocked` has set
            # what the engine starts from, suspicion included.
            return
        self._session_t = 0.0
        self._session_sum = 0.0
        if self._engine is not None:
            self._engine.reset()

    def _reader(self, proc: subprocess.Popen) -> None:
        try:
            for r in read_stream(proc.stdout):
                self._records.put(r)
        except ValueError as e:
            print(f"fidus-daemon: bad stream from the recorder: {e}", file=sys.stderr)
        self._records.put(None)

    def _on_action(self, ev) -> None:
        # A prompt for a password usually follows: keep its keys out.
        if ev.action in ("elevation", "credentials"):
            self.secrets.arm(ev.time_us)

    def on_lock(self, active: bool) -> None:
        """Called from the D-Bus thread when the screen locks or unlocks."""
        self._locked = active
        if not active:
            self._stranger = None  # whoever unlocked had the password
        at = now_us()
        self.secrets.lock_changed(active, at)
        self._opening_inbox.put(("lock" if active else "unlock", at, None))
        print(f"fidus-daemon: screen {'locked' if active else 'unlocked'}; "
              f"{self.secrets.dropped} key events withheld so far", file=sys.stderr)

    def on_seat(self, active: bool) -> None:
        """Called from the D-Bus thread when my session becomes, or stops
        being, the active one on its seat."""
        self._seat_active = active
        print(f"fidus-daemon: my session is {'active' if active else 'in the background'}; "
              f"{self.foreign_dropped} events from another session dropped so far",
              file=sys.stderr)

    def mine(self) -> bool:
        """Whether input arriving now is mine: my session is the active one on
        the seat and it is not locked. Otherwise the hands on the keyboard are
        someone else's (another account, a person at the lock screen, whoever
        answered "not me"), and nothing of it is kept: keys, pointer, nothing
        (privacy 4.3)."""
        return self._seat_active and not self._locked and self._stranger is None

    def on_activity(self, category: str) -> None:
        """Called from the D-Bus thread on every focus change."""
        if self.phantom.focus(now_us()):
            print(f"fidus-daemon: phantom activity (E20): {self.phantom.describe()}",
                  file=sys.stderr)
            self._publish_status()
            self._push_panel(force=True)
        self._notice(now_us(), click=False)
        ev = self.context.tick(now_us(), category)
        if ev is None:
            return
        self._opening_inbox.put(("focus", ev.time_us, ev))
        with self._lock:
            self._pending_context.append(ev)
            if self._guest:
                self._guest.write_context([ev])
            else:
                self.store.write_context([ev])

    def on_idle(self, idle_ms: int) -> None:
        """Called from the D-Bus thread with the compositor's idle time."""
        if self.blind.idle(now_us(), idle_ms * 1000):
            print(f"fidus-daemon: blind recorder (E23): {self.blind.describe()}",
                  file=sys.stderr)
            self._publish_status()
            self._push_panel(force=True)

    def _take(self, r: Record) -> None:
        """One record past the secret-input filter: stored and segmented."""
        if (self._last_record_us is not None
                and r.time_us - self._last_record_us > NEW_SESSION_IDLE_US):
            self._new_session()
        self._last_record_us = r.time_us
        self.openings.record(r)
        self._write(r)
        closed = self.segmenter.feed(r)
        if closed is not None:
            self._close(closed)

    def _write(self, r: Record) -> None:
        with self._lock:
            if self._guest:
                self._guest.write([r])
            else:
                self.store.write([r])

    def _close(self, seg: Segment) -> None:
        with self._lock:
            self._closed_since_fit += 1
            seg.context = [e for e in self._pending_context
                           if seg.start_us <= e.time_us <= seg.end_us]
            # The category in focus when the segment ended: the last change
            # at or before its end, or the one in focus before any change.
            seg.category = (seg.context[-1].category if seg.context
                            else self._focus_at_close(seg.end_us))
            self._pending_context = [e for e in self._pending_context
                                     if e.time_us > seg.end_us]
            guest = self._guest.id if self._guest else None
            engine = self._engine
        fine = self.fine
        if fine is not None:
            seg.fine = fine.take(f"guest-{guest}" if guest else
                                      dt.date.today().isoformat(), seg)
        if self._stranger is not None and guest is None:
            # What was still in the buffers when the answer came.
            self.store.exclude(seg)
            return
        if engine is None:
            return
        if engine.suspicion == 0:
            self._rise_us, self._rise_why = seg.start_us, {}
        counted = self.opening_learner.proof.stands and self.openings.covers(seg.start_us)
        d = engine.step(seg, skip=OPENING_COVERS if counted else ())
        for k, v in d.contributions.items():
            self._rise_why[k] = self._rise_why.get(k, 0.0) + v
        a = attribute(seg, self.registry, input_path=self._input_path(seg))
        sensitivity, actions = self.actions.sensitivity(seg)
        outcome = decide(a.label, identity_diverged=d.alarmed, sensitivity=sensitivity)
        self._index += 1
        self._session_t += max(seg.duration_us, 0) / 1e6
        self._session_sum += d.evidence_db
        self._last_p = d.p_impostor
        self._last_confidence = d.confidence
        report = SegmentReport(
            index=self._index, n_events=seg.n_events, segment=seg, attribution=a,
            identity_p_impostor=d.p_impostor, identity_alarmed=d.alarmed,
            outcome=outcome, explanation=explain(d.contributions, channel="Identity"),
        )
        self._audit_window(d, outcome is Outcome.ALERT and not d.alarmed, guest is not None)
        if d.alarmed and guest is None:
            # Never learn from a window the engine flagged (threat M10).
            self.store.exclude(seg)
            self._ask(seg.end_us)
        if self.history is not None and guest is None:
            # My scores only: a guest's would blur how well it knows me.
            closed = self.history.score(d.confidence, d.p_impostor, d.alarmed)
            if closed is not None:
                self.console.state.add_history(closed)
            self.console.state.set_live_hour(self.history.current())
        self.console.state.publish(report, extra={
            "t": round(self._session_t, 1),
            "evidence_db": round(d.evidence_db, 1),
            "confidence": round(d.confidence, 3),
            "sensitivity": sensitivity.name.lower(),
            "actions": actions,
            "session_db": round(self._session_sum, 1),
            "guest": guest,
            "at": dt.datetime.now().strftime("%H:%M:%S"),
        })
        self._push_panel()

    def _input_path(self, seg: Segment) -> str | None:
        """A cue, kept across segments, that my hands are not what the
        recorder reads: a remote hop (E11). Re-timed input is not a cue here:
        on the pilot traces the spread of holds overlaps kloak's
        (docs/09-STUDY-INPUT-PATH.md, `python -m fidus_lab.retiming_check`)."""
        return "remote session timing" if self.remote_timing.feed(seg) else None

    def _focus_at_close(self, end_us: int) -> int | None:
        # Pending events are those after the segment's start; the earliest
        # one past its end tells what was focused before it.
        later = [e for e in self._pending_context if e.time_us > end_us]
        if later:
            return min(later, key=lambda e: e.time_us).previous
        return self.context.current

    # --- questions ------------------------------------------------------------------

    def _ask(self, end_us: int) -> None:
        """Ask whether it is me, after an alarm that ended at `end_us`."""
        at = now_us()
        if (self.asker is None or not self._status.get("ready") or self._locked
                or self._question is not None
                or (self._last_asked_us is not None and at - self._last_asked_us < PAUSE_US)):
            return
        qid = new_id()
        if not self.asker.ask(qid):
            return
        self._question, self._last_asked_us = (qid, at), at
        self.store.add_doubt(qid, self._rise_us, end_us, top_signals(self._rise_why))
        self._refresh_doubts()

    def _doubt_answer(self, body: dict) -> dict:
        """Console action: answer a question, or correct an answer."""
        qid, answer = str(body.get("id", "")), body.get("answer")
        if answer not in (ME, OTHER):
            raise ValueError("answer must be me or other")
        self._answers.put((qid, answer))
        return {"queued": True}

    def _drop_question(self) -> None:
        q = self._question
        if q is not None:
            self._answers.put((q[0], NONE))

    def _tick_questions(self) -> None:
        q = self._question
        if q is not None and now_us() - q[1] > ANSWER_WITHIN_US:
            self._drop_question()
        while True:
            try:
                qid, answer = self._answers.get_nowait()
            except queue.Empty:
                return
            self._answered(qid, answer)

    def _answered(self, qid: str, answer: str) -> None:
        live = self._question is not None and self._question[0] == qid
        if answer == NONE and not live:
            return
        if live:
            self._question = None
            self.asker.close()
        if not self.store.answer_doubt(qid, answer, now_us() if live and answer == OTHER
                                       else None):
            return
        if answer == OTHER and live:
            self._stranger = qid
            fine = self.fine
            if fine is not None:
                since = next(x["s"] for x in self.store.doubts() if x["id"] == qid)
                fine.drop_since(since)
            print("fidus-daemon: not me at the keyboard: nothing is recorded until the "
                  "next unlock", file=sys.stderr)
        elif answer == ME and self._stranger == qid:
            self._stranger = None
        # A correction says which question it is about.
        asked = {} if live else _asked_at(qid)
        self._audit("answer", answer=answer, **asked)
        if self._stranger == qid:
            self._audit("paused")
        self._refresh_doubts()
        self._push_panel(force=True)

    def _refresh_doubts(self) -> None:
        hours = list(self.console.state.history)
        if self.console.state.live_hour:
            hours.append(self.console.state.live_hour)
        self._doubt_summary = summary(self.store.doubts(), hours)
        self._publish_status()

    # --- audit journal ----------------------------------------------------------------

    def _audit(self, kind: str, **fields) -> None:
        journal = self.journal  # may be deleted from the console at any time
        if journal is None:
            return
        try:
            journal.write(kind, **fields)
        except Exception as e:  # noqa: BLE001  the live path must survive a full disk
            print(f"fidus-daemon: audit entry lost ({kind}): {e!r}", file=sys.stderr)

    def _audit_change(self, name: str, value: bool, yes: str, no: str) -> None:
        """Write a state only when it changes."""
        if self._audited.get(name, False) != value:
            self._audited[name] = value
            self._audit(yes if value else no)

    def _audit_window(self, d, automation: bool, guest: bool) -> None:
        """What one scored window changes: a doubt, its end, an alarm."""
        if self.journal is None or not (guest or self._status.get("ready")):
            return
        sure = {"confidence": round(100 * d.confidence)}
        if guest:
            sure["guest"] = True
        if d.alarmed:
            self._audited["doubt"] = False
            self._audit("alarm", weighed=modalities(self._rise_why), **sure)
        elif d.p_impostor > ALERT_ABOVE and not self._audited.get("doubt"):
            self._audited["doubt"] = True
            self._audit("doubt", weighed=modalities(self._rise_why), **sure)
        elif d.cumulative == 0 and self._audited.get("doubt"):
            self._audited["doubt"] = False
            self._audit("cleared", **sure)
        if automation:
            self._audit("automation", **sure)
        if not guest:
            hour = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H")
            if self._audit_hour is not None and self._audit_hour[0] != hour:
                self._close_audit_hour()
            if self._audit_hour is None:
                self._audit_hour = [hour, 0, 0.0]
            self._audit_hour[1] += 1
            self._audit_hour[2] += d.confidence

    def _close_audit_hour(self) -> None:
        if self._audit_hour is not None:
            hour, n, total = self._audit_hour
            self._audit_hour = None
            self._audit("hour", hour=f"{hour}:00Z", confidence=round(100 * total / n))

    def _tick_audit(self) -> None:
        journal = self.journal
        if journal is None:
            return
        self._audit_change("blind", self.phantom.active or self.blind.active, "blind",
                           "sees_again")
        if self._status.get("phase") != "starting":
            ready = bool(self._status.get("ready"))
            if self._audited.get("ready") != ready:
                self._audited["ready"] = ready
                self._audit("ready" if ready else "not_ready", once=("ready", ready))
        # One mark a day, so that an end cut off shows as days without one.
        day = dt.datetime.now(dt.timezone.utc).date()
        if self._audited.get("day") != day:
            self._audited["day"] = day
            self._audit("running", once=("day", day.isoformat()))
            try:
                journal.prune()
            except (OSError, ValueError) as e:
                print(f"fidus-daemon: audit retention failed: {e!r}", file=sys.stderr)

    # --- openings -------------------------------------------------------------------

    def _tick_openings(self) -> None:
        """Main loop: locks and focus changes in the order they came, then the
        verdict so far. Records reach the opening through `_take`, after the
        secret-input filter: nothing of the lock screen gets here."""
        while True:
            try:
                kind, at, ev = self._opening_inbox.get_nowait()
            except queue.Empty:
                break
            if kind == "focus":
                self.openings.context(ev)
            elif kind == "lock":
                self._drop_question()
                self._finish_opening(self.openings.close(at, force=True))
                self._locked_at = at
            elif self._locked_at is not None:
                # Without a lock seen first, "unlocked" is only the state read
                # at start.
                self._start_opening(at, at - self._locked_at)
                self._locked_at = None
        # Records arrive late by the filter's delay: wait for them.
        done = self.openings.close(now_us() - self.secrets.delay_us)
        if done is not None:
            self._finish_opening(done)
        elif (op := self.openings.current) is not None and now_us() >= self._opening_next:
            # The whole minute is read again each time: once a second is
            # enough for the eye, and pointer events come by the hundred.
            self._opening_next = now_us() + 1_000_000
            self._show_opening(op, closed=False)

    def _start_opening(self, at_us: int, away_us: int | None) -> None:
        if self._guest is not None:
            return
        self.openings.unlocked(at_us, away_us)
        with self._lock:
            if self._engine is not None:
                self._engine.unlocked()
                self._last_confidence = self._engine.confidence
        self._push_panel()

    def _judge_opening(self, op: Opening, closed: bool) -> Verdict:
        ln = self.opening_learner
        return judge(op, ln.template, closed=closed, reference=ln.reference)

    def _show_opening(self, op: Opening, closed: bool) -> None:
        v = self._judge_opening(op, closed)
        proof = self.opening_learner.proof
        shown = {"state": v.state if closed or v.state == "learning" else "checking",
                 "variant": v.variant, "learned": min(v.learned, MIN_OPENINGS),
                 "needed": MIN_OPENINGS, "reasons": v.reasons() if closed else [],
                 "counts": proof.stands, "separation": proof.eer}
        if shown != self._opening_shown:
            self._opening_shown = shown
            self._publish_status()

    def _finish_opening(self, op: Opening | None) -> None:
        if op is None:
            return
        self._show_opening(op, closed=True)
        # Marked even after an alarm: a flagged span is left out when read back,
        # and comes back if I say it was me.
        self.store.mark_unlock(op.start_us, op.away_us)
        if not self.opening_learner.proof.stands:
            return
        v = self._judge_opening(op, closed=True)
        if v.state == "unusual":
            self._audit("opening", evidence_db=round(v.evidence_db))
        alarmed = False
        with self._lock:
            if self._engine is not None and v.contributions:
                if self._engine.suspicion == 0:
                    self._rise_us, self._rise_why = op.start_us, {}
                for k, e in v.contributions.items():
                    self._rise_why[k] = self._rise_why.get(k, 0.0) + e
                alarmed = self._engine.add(v.evidence_db)
                self._last_confidence = self._engine.confidence
        if alarmed:
            self._audit("alarm", weighed=modalities(self._rise_why))
            self.store.exclude_span(op.start_us, op.end_us)
            self._ask(op.end_us)
        self._push_panel()

    def _push_panel(self, force: bool = False) -> None:
        st = self._status
        state, pct = panel_state(st.get("ready", False), st.get("progress", 0.0), self._last_p,
                                 phantom=self.phantom.active or self.blind.active
                                 or self._stranger is not None)
        self.overlay.set_status(state, pct, identity_confidence(self._last_confidence),
                                force=force)

    def _publish_status(self) -> None:
        with self._lock:
            st = dict(self._status)
            st["guest"] = ({"id": self._guest.id, "label": self._guest.label}
                           if self._guest else None)
            st["phantom"] = self.phantom.describe() if self.phantom.active else None
            st["opening"] = self._opening_shown
            st["doubts"] = self._doubt_summary
            st["paused"] = self._stranger is not None
            fine = self.fine
            st["fine"] = fine.status() if fine is not None else None
            st["protection"] = {"key": self.key.exists, "unlocked": self._private is not None,
                                "audit": self._audit_status()}
            st["blind"] = self.blind.describe() if self.blind.active else None
        self.console.state.set_status(st)

    # --- background: refit and curves --------------------------------------------

    def _refit(self) -> None:
        self.opening_learner.refresh()
        names = self.store.days()
        segments, days = self.store.load_owner()
        self._fine_learn(segments, days, names)
        guests = self.store.load_guest_sessions()
        tracker = EnrolmentTracker(params=self.params)
        for s in segments:
            tracker.feed(s)
        enrolled = Enrolled.fit(segments) if segments else None
        population, pop_meta = self._population(guests)
        curve = self.console.state.learning or {}
        performance_ok = bool(curve.get("ready_at_minutes"))
        conv = tracker.convergence(performance_ok=performance_ok,
                                   n_days=len(set(days)) if days else 0)
        progress = (conv.volume + conv.stability + conv.coverage + conv.performance) / 4
        status = {
            "curve_kind": curve.get("impostor_kind"),
            "phase": conv.phase().value,
            "ready": conv.ready,
            "progress": round(progress, 3),
            "criteria": {"volume": conv.volume, "stability": conv.stability,
                         "coverage": conv.coverage, "performance": conv.performance},
            "owner_segments": len(segments),
            "owner_keystrokes": tracker.n_keystrokes,
            "days": len(set(days)),
            "guests": len(guests),
            "population_reference": population is not None,
            "population": pop_meta,
            "fitted_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        enrolled, status = self._fresh_or_saved(enrolled, status)
        if self.snapshots is not None and enrolled is not None:
            # Measured only, no alert: what my own drift looks like comes first.
            status["drift"] = self.snapshots.drift(enrolled)
        with self._lock:
            if enrolled is not None:
                self._model = Model(enrolled, population, time.time(), len(segments))
                self._engine = enrolled.engine(population)
                fine = self.fine
                if fine is not None:
                    self._engine.fine = fine.counting
            self._status = status
        self._refresh_doubts()
        if self.history is not None:
            line = self.history.fit(self._status)
            if line is not None:
                self.console.state.add_history(line)
        self.console.state.set_guests(self.store.guests())
        self._push_panel()

    def _fresh_or_saved(self, enrolled, status: dict):
        """The fresh fit, saved for later; or, when the stored days no longer
        support it (a long absence emptied them), the last model saved."""
        if self.model_path is None:
            return enrolled, status
        saved = saved_model.load(self.model_path)
        if saved is not None and saved_model.prefer_saved(
                status if enrolled is not None else None, saved[1]):
            old = saved[1]
            return saved[0], old | {
                "restored_from": old.get("fitted_at"),
                "guests": status["guests"],
                "population_reference": status["population_reference"],
                "population": status.get("population"),
                "curve_kind": status["curve_kind"]}
        if saved is not None and saved[1].get("ready") and not status["ready"]:
            # Ready once and still fed: my latest activity, without going back
            # to learning because the last curve dipped.
            status = status | {"ready": True, "phase": Phase.OPERATIONAL.value}
        if enrolled is not None:
            saved_model.save(self.model_path, enrolled, status)
            if self.snapshots is not None:
                self.snapshots.save_daily(enrolled, status)
        return enrolled, status

    def _curve(self) -> None:
        names = self.store.days()
        segments, days = self.store.load_owner()
        guests = self.store.load_guest_sessions()
        curve = learning_curve(segments, guests, days=days, params=self.params,
                               population=self._population(guests)[0])
        d = curve.as_dict()
        d["computed_at"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        d["programmed"] = programmed.observe(segments, days, guests)  # shown, never counted
        self.console.state.set_learning(d)
        if self.history is not None:
            self.console.state.add_history(self.history.curve(d))
        fine = self.fine
        if fine is not None and fine.unlocked:
            self._fine_learn(segments, days, names)
            fine.measure(segments, days, [(g["id"], self.store.guest_segments(g["id"]))
                                               for g in self.store.guests() if g.get("fine")])

    def _background(self) -> None:
        next_refit = 0.0
        next_curve = time.time() + 600  # let a few refits land first
        while not self._stop.is_set():
            t = time.time()
            try:
                fresh = self._closed_since_fit > 0 or self._model is None
                if t >= next_refit or self._refit_now.is_set():
                    forced = self._refit_now.is_set()
                    self._refit_now.clear()
                    if fresh or forced:
                        self.store.prune()
                        self.store.seal_closed()
                        if self.history is not None:
                            self.history.prune()
                        if self.snapshots is not None:
                            self.snapshots.prune()
                        self._closed_since_fit = 0
                        self._refit()
                    ready = self._status.get("ready", False)
                    next_refit = t + (REFIT_EVERY_S if ready else REFIT_LEARNING_S)
                if t >= next_curve or self._curve_now.is_set():
                    forced = self._curve_now.is_set()
                    self._curve_now.clear()
                    if fresh or forced:
                        self._curve()
                        self._closed_since_fit = 0
                        self._refit()  # C3 may have just been met
                    next_curve = t + CURVE_EVERY_S
            except Exception as e:  # noqa: BLE001  the live path must survive a bad fit
                print(f"fidus-daemon: background step failed: {e!r}", file=sys.stderr)
            self._stop.wait(5)

    def _heartbeat(self) -> None:
        while not self._stop.wait(HEARTBEAT_S):
            self._push_panel(force=True)

    # --- main --------------------------------------------------------------------

    def run(self) -> int:
        proc = subprocess.Popen(self.agent_cmd, stdout=subprocess.PIPE, bufsize=0)
        threading.Thread(target=self._reader, args=(proc,), daemon=True).start()
        threading.Thread(target=self._background, daemon=True).start()
        threading.Thread(target=self._heartbeat, daemon=True).start()
        threading.Thread(target=follow, args=(actions_path(), self.actions, self._stop, now_us),
                         daemon=True).start()
        start_activity_listener(self.on_activity, self.on_lock, self.on_seat, self.on_idle)
        if self.history is not None:
            # What the last run knew, before the first refit lands.
            self.console.state.set_learning(self.history.load_learning())
            self.console.state.set_history(self.history.load())
        self._refresh_doubts()
        self._audit("start")
        self._new_session()
        if session_just_started():
            self._start_opening(now_us(), None)
        self.overlay.set_status("learning", 0)
        last_flush = time.time()
        try:
            while True:
                try:
                    r = self._records.get(timeout=0.5)
                except queue.Empty:
                    r = False
                if r is None:
                    print("fidus-daemon: the recorder stopped", file=sys.stderr)
                    return proc.wait() or 1
                if r:
                    ended = self.phantom.input(r.time_us)
                    ended = self.blind.input(r.time_us) or ended
                    if ended:
                        print("fidus-daemon: input reaches the recorder again", file=sys.stderr)
                        self._publish_status()
                        self._push_panel(force=True)
                    if self.mine():
                        self.secrets.push(r)
                        if r.event.kind == EventKind.BUTTON_DOWN and not r.virtual:
                            self._notice(r.time_us, click=True)
                    else:
                        self.foreign_dropped += 1
                for rr in self.secrets.release(now_us()):
                    self._take(rr)
                self._tick_openings()
                self._tick_questions()
                self._tick_audit()
                fine = self.fine
                if fine is not None:
                    fine.write()
                closed = self.segmenter.tick(now_us() - self.secrets.delay_us)
                if closed is not None:
                    self._close(closed)
                if time.time() - last_flush > 2:
                    with self._lock:
                        self.store.flush()
                        if self._guest:
                            self._guest.trace.flush()
                    last_flush = time.time()
        except KeyboardInterrupt:
            return 0
        finally:
            self._stop.set()
            for rr in self.secrets.release(now_us(), flush=True):
                self._take(rr)
            proc.terminate()
            with self._lock:
                self.store.flush()
                if self._guest:
                    self._guest.close()
            if self.history is not None:
                self.history.flush()
            if self.fine is not None:
                self.fine.stop()
            self._close_audit_hour()
            self._audit("stop")
            self.overlay.set_status("off", 0, force=True)


def start_activity_listener(callback, on_lock=None, on_seat=None, on_idle=None) -> bool:
    """Subscribe to the extension's ActivityTick, to GNOME's screen lock for
    `on_lock`, and to logind for `on_seat` (is my graphical session the active
    one on its seat), and poll Mutter's idle time every IDLE_POLL_S for
    `on_idle`, on a GLib loop in its own thread. Without PyGObject or
    the extension, context simply stays empty; without logind, my session is
    taken as active."""
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, ValueError):
        return False

    def on_signal(_conn, _sender, _path, _iface, _signal, params):
        try:
            callback(params.unpack()[0])
        except Exception:  # noqa: BLE001  a bad tick must not kill the loop
            pass

    def loop() -> None:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.signal_subscribe(None, "org.fidusachates.Overlay", "ActivityTick",
                             "/org/fidusachates/Overlay", None,
                             Gio.DBusSignalFlags.NONE, on_signal)
        if on_lock is not None:
            lock = OnChange(on_lock)
            bus.signal_subscribe(None, "org.gnome.ScreenSaver", "ActiveChanged",
                                 "/org/gnome/ScreenSaver", None,
                                 Gio.DBusSignalFlags.NONE,
                                 lambda *a: lock(bool(a[-1].unpack()[0])))

            def read_lock() -> bool:
                try:
                    active = bus.call_sync("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
                                           "org.gnome.ScreenSaver", "GetActive", None, None,
                                           Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
                except Exception:  # noqa: BLE001  no screensaver service: nothing to track
                    return False
                lock(bool(active))
                return True

            # The signal alone is not enough: one missed ActiveChanged left
            # every key withheld as a password for a day. Re-read it.
            if read_lock():
                GLib.timeout_add_seconds(STATE_POLL_S, read_lock)
        if on_seat is not None:
            _watch_seat(Gio, GLib, on_seat)
        if on_idle is not None:
            GLib.timeout_add_seconds(IDLE_POLL_S, _poll_idle, Gio, bus, on_idle)
        GLib.MainLoop().run()

    threading.Thread(target=loop, daemon=True).start()
    return True


class OnChange:
    """Forward a boolean state to `fn` only when it differs from the last
    one forwarded, so that a periodic re-read and the change signal can both
    feed it."""

    def __init__(self, fn) -> None:
        self.fn = fn
        self.last: bool | None = None

    def __call__(self, value: bool) -> None:
        if value != self.last:
            self.last = value
            self.fn(value)


def _poll_idle(Gio, bus, on_idle) -> bool:
    """One idle-time sample from Mutter, in ms. Keeps polling unless the
    service is missing (another desktop): then E23 is simply unavailable."""
    try:
        idle = bus.call_sync("org.gnome.Mutter.IdleMonitor",
                             "/org/gnome/Mutter/IdleMonitor/Core",
                             "org.gnome.Mutter.IdleMonitor", "GetIdletime", None, None,
                             Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
    except Exception:  # noqa: BLE001  no Mutter: stop polling
        return False
    try:
        on_idle(int(idle))
    except Exception:  # noqa: BLE001  a bad sample must not kill the loop
        pass
    return True


def _watch_seat(Gio, GLib, on_seat) -> None:
    """Follow the Active property of my user's display session in logind.
    Another person logged in on the same machine uses the same keyboard and
    mouse, and my account can read them (group `input`); only while my
    session is the active one is the input mine."""
    import os

    try:
        sysbus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        user = sysbus.call_sync("org.freedesktop.login1", "/org/freedesktop/login1",
                                "org.freedesktop.login1.Manager", "GetUser",
                                GLib.Variant("(u)", (os.getuid(),)), None,
                                Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        display = sysbus.call_sync("org.freedesktop.login1", user,
                                   "org.freedesktop.DBus.Properties", "Get",
                                   GLib.Variant("(ss)", ("org.freedesktop.login1.User",
                                                         "Display")),
                                   None, Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        session = display[1]
        if not session or session == "/":
            return

        def changed(_c, _s, _p, _i, _sig, params):
            iface, props, _inv = params.unpack()
            if iface == "org.freedesktop.login1.Session" and "Active" in props:
                seat(bool(props["Active"]))

        seat = OnChange(on_seat)
        sysbus.signal_subscribe("org.freedesktop.login1", "org.freedesktop.DBus.Properties",
                                "PropertiesChanged", session, None,
                                Gio.DBusSignalFlags.NONE, changed)

        def read_seat() -> bool:
            try:
                active = sysbus.call_sync(
                    "org.freedesktop.login1", session, "org.freedesktop.DBus.Properties",
                    "Get", GLib.Variant("(ss)", ("org.freedesktop.login1.Session", "Active")),
                    None, Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
            except Exception:  # noqa: BLE001  logind gone: keep the last state
                return True
            seat(bool(active))
            return True

        read_seat()
        # A missed PropertiesChanged left my own input dropped as another
        # session's for a day. Re-read it.
        GLib.timeout_add_seconds(STATE_POLL_S, read_seat)
    except Exception:  # noqa: BLE001  no logind: my session is taken as active
        return


def _read_passphrase(path: str | None) -> bytes | None:
    """The passphrase from a file, first line, newline stripped. None when no
    path is given or the file is empty."""
    if not path:
        return None
    data = Path(path).read_bytes().split(b"\n", 1)[0].rstrip(b"\r")
    return data or None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m fidus_lab.daemon")
    ap.add_argument("--agent", default=str(Path.home() / ".local/bin/fidus-agent"),
                    help="the recorder binary (research-trace build)")
    ap.add_argument("--layout", default="qwerty", choices=("qwerty", "azerty"))
    ap.add_argument("--data", default=str(default_root()))
    ap.add_argument("--retention-days", type=int, default=30)
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--passphrase-file", default=os.environ.get("FIDUS_PASSPHRASE_FILE"),
                    help="when no keyring is available, derive the at-rest key from "
                         "the passphrase in this file (first line)")
    ap.add_argument("--allow-clear-at-rest", action="store_true",
                    help="permit writing templates and traces in clear when no key "
                         "is available; off by default")
    ap.add_argument("--no-questions", action="store_true",
                    help="do not ask whether it is me when an alarm is raised")
    args = ap.parse_args(argv)

    data = Path(args.data)
    key = vault.keyring_key()
    source = "keyring"
    if key is None:
        passphrase = _read_passphrase(args.passphrase_file)
        if passphrase is not None:
            key = vault.derive_key(passphrase, vault.passphrase_salt(data))
            source = "passphrase"
    if key is not None:
        vault.configure(vault.Vault(key))
        resealed = [p for p in [data / "model.json", data / "population.json",
                                *sorted((data / "models").glob("*.json"))] if vault.reseal(p)]
        print(f"fidus-daemon: templates and closed days sealed ({source};"
              f" {len(resealed)} older template files sealed now)", file=sys.stderr)
    elif args.allow_clear_at_rest:
        print("fidus-daemon: WARNING, no key: behavioural templates and traces are "
              "written IN CLEAR at rest (--allow-clear-at-rest). A copy of "
              f"{data} that leaves this session can be used to impersonate you.",
              file=sys.stderr)
    else:
        print("fidus-daemon: refusing to write behavioural templates in clear.\n"
              "  A template, and a day of trace, are enough to impersonate you, so\n"
              "  they are not persisted without protection. Choose one:\n"
              "    - run in a desktop session with a keyring (the default), or\n"
              "    - pass --passphrase-file FILE to derive a key from a passphrase, or\n"
              "    - pass --allow-clear-at-rest to accept clear storage on purpose.",
              file=sys.stderr)
        return 2
    store = Store(data, retention_days=args.retention_days)
    sealed = store.seal_closed()
    if sealed:
        print(f"fidus-daemon: {len(sealed)} closed day files sealed", file=sys.stderr)
    console = start(port=args.port, rearm=True)
    link = publish_link(console)
    threading.Thread(target=console.serve_forever, daemon=True).start()
    print(f"fidus-daemon: console link in {link}", file=sys.stderr)
    cmd = [args.agent, "record", "--trace", "-", "--layout", args.layout]
    # systemd stops the service with SIGTERM (the Monitoring switch, logout):
    # take the same way out as Ctrl-C, so the trace is flushed and the
    # indicator turns off at once instead of after its heartbeat.
    signal.signal(signal.SIGTERM, _terminate)
    journal = Journal(data)
    fine = _fine_mode(data)
    history = History(Path(args.data), retention_days=args.retention_days)
    snapshots = ModelSnapshots(Path(args.data), retention_days=args.retention_days)
    daemon = Daemon(store, cmd, console, history=history,
                    model_path=Path(args.data) / "model.json", snapshots=snapshots,
                    population_path=Path(args.data) / "population.json",
                    journal=journal if journal.exists else None, fine=fine)
    if not args.no_questions:
        try:
            daemon.asker = NotificationAsker(lambda qid, a: daemon._answers.put((qid, a)))
        except Exception as e:  # noqa: BLE001  no PyGObject or no session bus
            print(f"fidus-daemon: no questions on alarms: {e}", file=sys.stderr)
    return daemon.run()


def _asked_at(qid: str) -> dict:
    """When a question was asked, from its id, for the audit journal."""
    try:
        at = dt.datetime.strptime(qid[:15], "%Y%m%d-%H%M%S").astimezone(dt.timezone.utc)
    except ValueError:
        return {}
    return {"asked": at.strftime("%Y-%m-%dT%H:%MZ")}


def _fine_mode(data: Path) -> FineMode | None:
    """The fine mode if I set it up; the strict mode works without it."""
    store = FineStore(data)
    if not store.exists:
        return None
    try:
        fine = FineMode(store, ShellObserver(), now_us)
        fine.start()
    except Exception as e:  # noqa: BLE001  no PyGObject, no bus, no keyring key
        print(f"fidus-daemon: fine mode not started: {e}", file=sys.stderr)
        return None
    print("fidus-daemon: fine mode on, locked until its passphrase is given", file=sys.stderr)
    return fine


def _terminate(_signum, _frame) -> None:
    raise KeyboardInterrupt


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
