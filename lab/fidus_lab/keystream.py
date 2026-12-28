"""Typing and pointer corpora reduced to one comparable description.

A stroke is (symbol, group, press time, hold time) in milliseconds. The four
levels say what the symbol keeps of the key: the key itself, the project's key
classes, the hand only, or nothing. A person is then a vector of quartiles, and
two vectors are compared by a mean absolute difference scaled on people who are
never tested.
"""

from __future__ import annotations

import csv
import io
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from .corpus import digraph_class, qwerty_position

LEVELS = ("keys", "classes", "sides", "times")
MAX_LATENCY_MS = 2000.0
MIN_COUNT = 4


class Stroke(NamedTuple):
    key: str  # the character, or a name such as "space"; "L"/"R" when that is all there is
    press: float
    hold: float


Vector = dict[str, tuple[float, float, float]]


def side(key: str) -> str:
    if key in ("L", "R"):
        return key
    if key in ("space", " "):
        return "S"
    cell = qwerty_position(key.lower())
    return cell[0] if cell else "O"


def _kind(key: str) -> str:
    if key in ("space", " "):
        return "space"
    if len(key) > 1:
        return "correction" if key.lower() in ("backspace", "delete") else "other"
    return "letter" if key.isalpha() else "digit" if key.isdigit() else "punctuation"


def symbols(prev: str, key: str, level: str) -> tuple[str, str]:
    """(symbol of the key, symbol of the pair) at a level."""
    if level == "keys":
        return key.lower(), f"{prev.lower()}>{key.lower()}"
    if level == "classes":
        a, b = _kind(prev), _kind(key)
        pair = digraph_class(prev.lower(), key.lower()) if len(prev) == len(key) == 1 else -1
        return b, f"{a}>{b}:{pair}"
    if level == "sides":
        return side(key), side(prev) + side(key)
    return "*", "*"


def vector(strokes: list[Stroke], level: str, min_count: int = MIN_COUNT) -> Vector:
    """Quartiles of log hold per symbol and of log latency (press to press) per
    pair. Pauses above two seconds are left out: they are not typing."""
    got: dict[str, list[float]] = defaultdict(list)
    prev = None
    for s in strokes:
        sym, pair = symbols(prev.key if prev else "", s.key, level)
        if 5 <= s.hold <= 1000:
            got["h:" + sym].append(math.log(s.hold))
        if prev is not None and 5 <= s.press - prev.press <= MAX_LATENCY_MS:
            got["l:" + pair].append(math.log(s.press - prev.press))
        prev = s
    return {k: tuple(statistics.quantiles(v, n=4, method="inclusive"))
            for k, v in got.items() if len(v) >= min_count}


def scales(vectors: list[Vector]) -> dict[str, tuple[float, ...]]:
    """Mean absolute deviation between people, per feature and quartile."""
    out = {}
    for name in sorted({k for v in vectors for k in v}):
        cols = list(zip(*[v[name] for v in vectors if name in v], strict=True))
        if len(cols[0]) >= 10:
            mids = [statistics.median(c) for c in cols]
            out[name] = tuple(max(statistics.fmean(abs(x - m) for x in c), 1e-3)
                              for c, m in zip(cols, mids, strict=True))
    return out


def distance(a: Vector, b: Vector, scale: dict[str, tuple[float, ...]]) -> float:
    total, n = 0.0, 0
    for name, x in a.items():
        y, s = b.get(name), scale.get(name)
        if y is not None and s is not None:
            total += sum(abs(p - q) / w for p, q, w in zip(x, y, s, strict=True)) / len(s)
            n += 1
    return total / n if n else float("inf")


# --- statistics over people -------------------------------------------------------


def auc(pos: list[float], neg: list[float]) -> float:
    """Chance that a positive scores above a negative (ties count half)."""
    if not pos or not neg:
        return float("nan")
    ranked = sorted([(x, 1) for x in pos] + [(x, 0) for x in neg])
    total, i = 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        total += (i + j + 1) / 2 * sum(r[1] for r in ranked[i:j])
        i = j
    return (total - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def bootstrap(items: list, stat, n: int = 2000, seed: int = 20261228) -> list[float]:
    """95 % percentile interval of `stat` over resampled people."""
    rng = random.Random(seed)
    vals = sorted(v for _ in range(n) if (v := stat(rng.choices(items, k=len(items)))) == v)
    return [round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)]


# --- readers ----------------------------------------------------------------------


_AALTO_NAMES = {" ": "space", "BKSP": "backspace", "SHIFT": "shift", "CAPS_LOCK": "caps"}


def parse_aalto(text: str) -> list[list[Stroke]]:
    """Sentences of one participant, in the order they were typed."""
    out: dict[str, list[Stroke]] = {}
    for row in csv.DictReader(io.StringIO(text.replace("\r", "")), delimiter="\t", quoting=csv.QUOTE_NONE):
        try:
            press, release = float(row["PRESS_TIME"]), float(row["RELEASE_TIME"])
        except (KeyError, TypeError, ValueError):
            continue
        key = row.get("LETTER") or "other"
        out.setdefault(row["TEST_SECTION_ID"], []).append(
            Stroke(_AALTO_NAMES.get(key, key), press, release - press))
    for s in out.values():
        s.sort(key=lambda k: k.press)
    return sorted((s for s in out.values() if s), key=lambda s: s[0].press)


def load_neuroqwerty(path: str | Path) -> list[Stroke]:
    """key, hold, release, press: in seconds."""
    out = []
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        for row in csv.reader(fh):
            try:
                hold, press = float(row[1]) * 1000, float(row[3]) * 1000
            except (IndexError, ValueError):
                continue
            if not row[0].startswith("mouse"):
                out.append(Stroke(row[0], press, hold))
    return sorted(out, key=lambda k: k.press)


def parse_tappy_line(line: str) -> tuple[str, str, float, str, float, str, float] | None:
    """(user, day, second of the day, side, hold, pair, latency), or None for
    one of the truncated lines of the corpus."""
    p = line.rstrip("\n").split("\t")
    if len(p) < 8 or p[3] not in ("L", "R", "S") or len(p[0]) != 10 or len(p[5]) != 2:
        return None
    try:
        h, m, s = p[2].split(":")
        return p[0], p[1], int(h) * 3600 + int(m) * 60 + float(s), p[3], float(p[4]), p[5], float(p[6])
    except ValueError:
        return None
