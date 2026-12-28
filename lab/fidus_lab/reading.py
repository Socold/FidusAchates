"""Reading habits: what the hand does while I read.

Some people park the pointer and scroll in bursts, some follow the line, some
highlight as they go. None of it fits in one segment, since a two-second pause
ends a segment and reading is mostly pauses. This module cuts the record
stream into episodes instead: pointer or wheel activity, no typing.

Reading is inferred, not known. Nothing says what is on the screen, and a held
horizontal movement may be a window being dragged. What is measured is a way
of using the pointer without typing, which is a habit whatever its cause.

- B26 line following: slow, mostly horizontal strokes to the right, each
  followed by a quick return, per minute of episode.
- B27 highlighting: mostly horizontal strokes with the button held, and
  whether a copy ends them.
- B28 scroll bursts: notches per burst, pause between bursts, direction.
- B29 pointer at rest: share of the episode with the pointer still.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

from .evidence import deciban_from_logpdf
from .stats import Categorical
from .trace import EventKind, Record, ShortcutClass

MIN_EPISODE_US = 15_000_000
# A long read is judged in slices, so that its evidence does not wait for its
# end.
MAX_EPISODE_US = 120_000_000
GAP_US = 30_000_000
REST_US = 1_000_000
BURST_GAP_US = 500_000

# A line followed: long enough, slow enough, flat enough (device counts).
LINE_TRAVEL = 100.0
LINE_MIN_US = 500_000
LINE_FLATNESS = 0.25
RETURN_SPEEDUP = 2.0
DRAG_TRAVEL = 20.0

REST_SHARE = (0.2, 0.4, 0.6, 0.8)
NOTCHES = (2, 4, 8)
BURST_PAUSE_US = (1_000_000, 2_500_000, 6_000_000)
PER_MINUTE = (1e-9, 1.0, 3.0)

CLAMP_DB = 6.0
# Not seeing a habit proves little: at most this much suspicion.
ABSENT_DB = 1.0
MIN_EPISODES = 20

# name -> (number of categories, category meaning "not seen" or None)
SIGNALS = {
    "B26_line_following": (len(PER_MINUTE) + 1, 0),
    "B27_highlighting": (3, 0),
    "B28_notches": (len(NOTCHES) + 1, None),
    "B28_pause": (len(BURST_PAUSE_US) + 1, None),
    "B28_direction": (2, None),
    "B29_rest": (len(REST_SHARE) + 1, None),
}


# What passed on 2026-12-28 (research/results/2026-12-28-habits): separates
# Balabit users better than 0.40 and holds on the owner's days. The others stay
# measured, not used.
KEPT = ("B28_notches", "B28_pause", "B29_rest")


def _bin(value: float, bounds: tuple) -> int:
    for i, b in enumerate(bounds):
        if value < b:
            return i
    return len(bounds)


@dataclass
class Episode:
    records: list[Record]
    # The shortcut that ended it by typing, if any.
    ended_by: int = int(ShortcutClass.NONE)

    @property
    def start_us(self) -> int:
        return self.records[0].time_us

    @property
    def end_us(self) -> int:
        return self.records[-1].time_us

    @property
    def duration_us(self) -> int:
        return self.end_us - self.start_us


@dataclass
class EpisodeCutter:
    """Streaming: one record in, the episode it closed out, if any."""

    _cur: list[Record] = field(default_factory=list)

    def feed(self, r: Record) -> Episode | None:
        k = r.event.kind
        if k == EventKind.KEY_DOWN:
            # A lone modifier is not typing; the key it modifies will be.
            return self.close(int(r.event.shortcut))
        if k == EventKind.KEY_UP:
            return None
        done = None
        if self._cur and (r.time_us - self._cur[-1].time_us > GAP_US
                          or r.time_us - self._cur[0].time_us > MAX_EPISODE_US):
            done = self.close()
        self._cur.append(r)
        return done

    def close(self, ended_by: int = int(ShortcutClass.NONE)) -> Episode | None:
        recs, self._cur = self._cur, []
        if len(recs) < 2 or recs[-1].time_us - recs[0].time_us < MIN_EPISODE_US:
            return None
        return Episode(recs, ended_by)


def episodes(records: Iterable[Record], breaks: Iterable[int] = ()) -> list[Episode]:
    """Episodes of a time-ordered stream; `breaks` are times that also end one
    (a change of application category)."""
    cut = EpisodeCutter()
    marks = sorted(breaks)
    i = 0
    out = []
    for r in records:
        while i < len(marks) and marks[i] <= r.time_us:
            out.append(cut.close())
            i += 1
        out.append(cut.feed(r))
    out.append(cut.close())
    return [e for e in out if e is not None]


@dataclass
class _Stroke:
    """Motion in one horizontal direction, without a rest inside."""

    start_us: int
    end_us: int
    dx: float
    dy: float
    held: bool

    @property
    def speed(self) -> float:
        return abs(self.dx) / max(self.end_us - self.start_us, 1) * 1000.0


def _strokes(recs: list[Record]) -> list[_Stroke]:
    out: list[_Stroke] = []
    cur: _Stroke | None = None
    held = False
    for r in recs:
        k = r.event.kind
        if k == EventKind.BUTTON_DOWN:
            held, cur = True, None
        elif k == EventKind.BUTTON_UP:
            held, cur = False, None
        elif k == EventKind.MOTION:
            dx, dy = r.event.dx, r.event.dy
            turned = cur is not None and dx and cur.dx and (dx > 0) != (cur.dx > 0)
            if cur is None or turned or r.time_us - cur.end_us > REST_US:
                cur = _Stroke(r.time_us, r.time_us, 0.0, 0.0, held)
                out.append(cur)
            cur.dx += dx
            cur.dy += dy
            cur.end_us = r.time_us
    return out


def _lines_followed(strokes: list[_Stroke]) -> int:
    n = 0
    for a, b in zip(strokes, strokes[1:], strict=False):
        if (not a.held and not b.held and a.dx >= LINE_TRAVEL
                and a.end_us - a.start_us >= LINE_MIN_US
                and abs(a.dy) <= LINE_FLATNESS * a.dx
                and -b.dx >= 0.5 * a.dx and b.speed >= RETURN_SPEEDUP * a.speed):
            n += 1
    return n


def features(ep: Episode) -> list[tuple[str, int]]:
    """What one episode shows, as (signal, category)."""
    out: list[tuple[str, int]] = []
    minutes = ep.duration_us / 60e6
    motion = [r.time_us for r in ep.records if r.event.kind == EventKind.MOTION]
    marks = [ep.start_us] + motion + [ep.end_us]
    rest = sum(b - a for a, b in zip(marks, marks[1:], strict=False) if b - a > REST_US)
    out.append(("B29_rest", _bin(rest / ep.duration_us, REST_SHARE)))

    strokes = _strokes(ep.records)
    if motion:
        out.append(("B26_line_following", _bin(_lines_followed(strokes) / minutes, PER_MINUTE)))
        marked = any(s.held and abs(s.dx) >= DRAG_TRAVEL and abs(s.dx) > 3 * abs(s.dy)
                     for s in strokes)
        copied = ep.ended_by == ShortcutClass.COPY
        out.append(("B27_highlighting", (2 if copied else 1) if marked else 0))

    wheel = [(r.time_us, r.event.dy) for r in ep.records
             if r.event.kind == EventKind.WHEEL and r.event.dy]
    burst: list[tuple[int, int]] = []
    last_end: int | None = None
    for i, (t, dy) in enumerate(wheel):
        burst.append((t, dy))
        if i + 1 < len(wheel) and wheel[i + 1][0] - t <= BURST_GAP_US:
            continue
        out.append(("B28_notches", _bin(len(burst), NOTCHES)))
        out.append(("B28_direction", int(sum(d for _, d in burst) > 0)))
        if last_end is not None:
            out.append(("B28_pause", _bin(burst[0][0] - last_end, BURST_PAUSE_US)))
        last_end, burst = t, []
    return out


@dataclass
class ReadingTemplate:
    n: int = 0
    models: dict[str, Categorical] = field(default_factory=dict)

    @classmethod
    def fit(cls, eps: list[Episode]) -> "ReadingTemplate":
        return cls.of([features(e) for e in eps])

    @classmethod
    def of(cls, seen: list[list[tuple[str, int]]]) -> "ReadingTemplate":
        values: dict[str, list[int]] = {}
        for f in seen:
            for sig, v in f:
                values.setdefault(sig, []).append(v)
        return cls(len(seen), {k: Categorical.fit(v, SIGNALS[k][0])
                               for k, v in values.items() if len(v) >= MIN_EPISODES})


def evidence(seen: list[tuple[str, int]], genuine: ReadingTemplate,
             reference: ReadingTemplate | None = None) -> dict[str, float]:
    """Decibans per signal for one episode, for someone else. Observations of
    one signal are averaged: ten bursts of one read are one habit."""
    if genuine.n < MIN_EPISODES:
        return {}
    per: dict[str, list[float]] = {}
    for sig, v in seen:
        g = genuine.models.get(sig)
        if g is None:
            continue
        r = reference.models.get(sig) if reference else None
        lr = r.logpmf(v) if r is not None else -math.log(g.k)
        e = deciban_from_logpdf(lr, g.logpmf(v))
        if v == SIGNALS[sig][1]:
            e = min(e, ABSENT_DB)
        per.setdefault(sig, []).append(max(-CLAMP_DB, min(CLAMP_DB, e)))
    return {k: sum(v) / len(v) for k, v in per.items()}
