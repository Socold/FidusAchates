"""Asking "is it you?" when the engine raises an alarm (test period).

The answer is ground truth (FR-46): it tells a false alarm from a real one,
which nothing else can on a live machine.

It is a plain question, so whoever is at the keyboard can answer it. That is
fit for measuring, not for protecting: nothing is unlocked or blocked by it,
and the hardened mode asks for a proof instead (docs/design, "Lifting a
doubt").

The question is a desktop notification and not a modal window: a modal would
take the keyboard and swallow what I am typing.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable

from .explain import _label
from .opening import LABELS

# Answers. NONE: nobody answered in time, or the question was dismissed.
ME, OTHER, NONE = "me", "other", "none"

# No second question this soon after one: ten in a row would teach me to click
# without reading.
PAUSE_US = 15 * 60 * 1_000_000
# A question left this long is about a moment I no longer remember.
ANSWER_WITHIN_US = 2 * 60 * 1_000_000
TOP_SIGNALS = 3
# How many the console's timeline is given.
MAX_MOMENTS = 200


def label(signal: str) -> str:
    return LABELS.get(signal) or _label(signal)


def top_signals(contributions: dict[str, float]) -> dict[str, float]:
    """What pushed towards the alarm the most, in decibans."""
    top = sorted(contributions.items(), key=lambda kv: -kv[1])[:TOP_SIGNALS]
    return {k: round(v, 1) for k, v in top if v > 0}


def alarm_rate(history: list[dict], confirmed: int) -> dict:
    """Alarms per 8 hours in which I used the machine, those confirmed as
    someone else left out. An unanswered alarm counts as false, so the figure
    never flatters (AC-4 wants less than 1)."""
    hours = [x for x in history if x.get("k") == "hour" and x.get("n")]
    n = max(sum(x.get("alarms", 0) for x in hours) - confirmed, 0)
    return {"hours": len(hours), "per_8h": round(8 * n / len(hours), 1) if hours else None}


def summary(doubts: list[dict], history: list[dict], shown: int = 10) -> dict:
    """What the console shows of the questions asked."""
    answers = {a: sum(d.get("a") == a for d in doubts) for a in (ME, OTHER, NONE)}
    misled: dict[str, float] = {}
    for d in doubts:
        if d.get("a") == ME:
            for k, v in d["why"].items():
                misled[k] = misled.get(k, 0.0) + v
    return {
        "asked": len(doubts), "answers": answers,
        "misleading": [label(k) for k in top_signals(misled)],
        "rate": alarm_rate(history, answers[OTHER]),
        "last": [{"id": d["id"], "at": d["w"], "answer": d.get("a"),
                  "why": [label(k) for k in d["why"]]} for d in reversed(doubts[-shown:])],
        # For the timeline. Older questions did not keep when the rise began.
        "moments": [{"from": d.get("b", d["w"]), "to": d["w"], "kind": "alarm",
                     "answer": d.get("a"), "why": [label(k) for k in d["why"]]}
                    for d in doubts[-MAX_MOMENTS:]],
    }


def new_id(now: dt.datetime | None = None) -> str:
    return (now or dt.datetime.now()).strftime("%Y%m%d-%H%M%S")


class NotificationAsker:
    """One question at a time through the desktop's notification service. The
    answers come on the GLib loop's thread, through `on_answer(id, answer)`."""

    BUS = "org.freedesktop.Notifications"
    PATH = "/org/freedesktop/Notifications"
    # Buttons, in order: action key, label.
    ACTIONS = [ME, "It is me", OTHER, "Not me"]

    def __init__(self, on_answer: Callable[[str, str], None]) -> None:
        import gi  # imported here: optional dependency

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib

        self._gio, self._glib = Gio, GLib
        self._on_answer = on_answer
        self._open: tuple[int, str] | None = None  # notification id, question id
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        for name in ("ActionInvoked", "NotificationClosed"):
            # Named sender: another program cannot answer in my place by
            # emitting the same signal.
            self._bus.signal_subscribe(self.BUS, self.BUS, name, self.PATH, None,
                                       Gio.DBusSignalFlags.NONE, self._signal)

    def _call(self, method: str, args):
        return self._bus.call_sync(self.BUS, self.PATH, self.BUS, method, args, None,
                                   self._gio.DBusCallFlags.NONE, 1000, None)

    def ask(self, question: str) -> bool:
        G = self._glib
        # Critical: it stays on screen until answered, and `close` removes it.
        # No reason is given: it would tell an intruder what gave them away.
        args = G.Variant("(susssasa{sv}i)", (
            "FidusAchates", 0, "security-low-symbolic", "Is it you at the keyboard?",
            "The last few moments did not look like you. Your answer tells how often the "
            "detector is wrong. Nothing gets locked.",
            self.ACTIONS, {"urgency": G.Variant("y", 2)}, 0))
        try:
            nid = self._call("Notify", args).unpack()[0]
        except Exception:  # noqa: BLE001  no notification service: no question
            return False
        self._open = (nid, question)
        return True

    def close(self) -> None:
        was, self._open = self._open, None
        if was is not None:
            try:
                self._call("CloseNotification", self._glib.Variant("(u)", (was[0],)))
            except Exception:  # noqa: BLE001  already gone
                pass

    def _signal(self, _conn, _sender, _path, _iface, name, params) -> None:
        nid, what = params.unpack()
        if self._open is None or nid != self._open[0]:
            return
        if name == "ActionInvoked" and what not in (ME, OTHER):
            return
        question = self._open[1]
        self._open = None
        self._on_answer(question, what if name == "ActionInvoked" else NONE)
