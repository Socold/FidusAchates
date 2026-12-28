#!/usr/bin/env python3
"""Draw the figures of the research report from the committed results.

    python3 research/figures/build.py            # write the SVG files and data.json
    python3 research/figures/build.py --check    # fail if they are out of date

Every plotted value is read from `research/results/*/`, never typed here.
Standard library only, deterministic (seeded bootstrap).

The visual grammar (barcode lollipop, hairline line, plumb scatter, tick rows,
rung bars, dumbbell queue) and the "porcelain" palette are adapted from
Lieflat Charts, https://github.com/larashero3-dotcom/lieflat-charts, under the
PolyForm Noncommercial License 1.0.0; see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
W = 760

STYLE = """
.lf{--bg:#F7F2EB;--ink:#081F5C;--data:#334EAC;--soft:#7096D1;--mut:#4C5C86;--grid:#D9D8DB;--floor:#B9BFCF;
font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
@media screen and (prefers-color-scheme:dark){.lf{--bg:#07143A;--ink:#EDEFF1;--data:#9EB3CD;--soft:#4D82C6;--mut:#A9B8D2;--grid:#1D2C57;--floor:#3A4D80}}
.lf .bg{fill:var(--bg)}.lf text{fill:var(--mut);font-size:12px}
.lf .v{fill:var(--ink);font-weight:700}.lf .n{fill:var(--ink);font-weight:600}.lf .cap{font-size:11px;letter-spacing:.04em}
.lf .halo{paint-order:stroke;stroke:var(--bg);stroke-width:4px;stroke-linejoin:round}
.lf .grid{stroke:var(--grid);stroke-width:1}.lf .floor{stroke:var(--floor);stroke-width:1}
.lf .ref{stroke:var(--mut);stroke-width:1.5;stroke-dasharray:6 4}
.lf .s-ink{stroke:var(--ink)}.lf .s-data{stroke:var(--data)}.lf .s-soft{stroke:var(--soft)}
.lf .f-ink{fill:var(--ink)}.lf .f-data{fill:var(--data)}.lf .f-soft{fill:var(--soft)}.lf .f-bg{fill:var(--bg)}
.lf .line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.lf .hit{fill:transparent}.lf .box{fill:var(--bg);stroke:var(--data);stroke-width:1.5}
"""


def load(name: str, file: str = "metrics.json") -> dict:
    return json.loads((RESULTS / name / file).read_text(encoding="utf-8"))


# --- statistics -------------------------------------------------------------------

def bootstrap_mean(values: list[float], seed: int = 20261228, n: int = 10_000) -> tuple[float, float]:
    """95 % percentile interval of the mean, resampling the subjects."""
    rng = random.Random(seed)
    k = len(values)
    means = sorted(sum(values[int(rng.random() * k)] for _ in range(k)) / k for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def wilson(hits: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p, d = hits / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


# --- drawing ----------------------------------------------------------------------

def f(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


class Svg:
    def __init__(self, height: int, label: str):
        self.h, self.label, self.parts = height, label, []

    def line(self, x1, y1, x2, y2, cls, **kw):
        self.parts.append(f'<line x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}" class="{cls}"{_kw(kw)}/>')

    def path(self, pts, cls):
        self.parts.append('<path d="M' + " L".join(f"{f(x)} {f(y)}" for x, y in pts) + f'" class="line {cls}"/>')

    def dot(self, x, y, r=4.5, tone="ink", hollow=False, tip=""):
        cls = f"f-bg s-{tone}" if hollow else f"f-{tone}"
        sw = 2 if hollow else 0
        self.parts.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" class="{cls}" stroke-width="{sw}"/>')
        if tip:
            self.hit(x - 11, y - 11, 22, 22, tip)

    def hit(self, x, y, w, h, tip):
        self.parts.append(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" class="hit">'
                          f"<title>{escape(tip)}</title></rect>")

    def text(self, x, y, s, cls="", anchor="start"):
        a = "" if anchor == "start" else f' text-anchor="{anchor}"'
        c = f' class="{cls}"' if cls else ""
        self.parts.append(f'<text x="{f(x)}" y="{f(y)}"{a}{c}>{escape(str(s))}</text>')

    def render(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {self.h}" class="lf" role="img" '
                f'aria-label="{escape(self.label, {chr(34): "&quot;"})}"><style>{STYLE}</style>'
                f'<rect width="{W}" height="{self.h}" class="bg"/>' + "\n".join(self.parts) + "</svg>\n")


def _kw(kw: dict) -> str:
    return "".join(f' {k.replace("_", "-")}="{v}"' for k, v in kw.items())


def pct(x: float, d: int = 0) -> str:
    return f"{100 * x:.{d}f} %"


# --- figures ----------------------------------------------------------------------
# Each returns (svg, table) where the table is [header, *rows]: the values drawn.

def pipeline():
    s = Svg(250, "Processing pipeline: capture, reduction, experts, fusion and sequential test, with two outputs")
    top = [("Capture", "evdev events", "no root, no network"), ("Reduction", "timing, key class,", "pointer deltas"),
           ("Experts", "log-likelihood ratio", "per signal, bounded"), ("Fusion", "sum of evidence", "in decibans"),
           ("CUSUM", "S = max(0, S + E)", "alarm at S = 35 dB")]
    bw, gap, y = 128, 24, 40
    for i, (a, b, c) in enumerate(top):
        x = 12 + i * (bw + gap)
        s.parts.append(f'<rect x="{x}" y="{y}" width="{bw}" height="78" rx="4" class="box"/>')
        s.text(x + bw / 2, y + 24, a, "v", "middle")
        s.text(x + bw / 2, y + 46, b, "cap", "middle")
        s.text(x + bw / 2, y + 63, c, "cap", "middle")
        if i:
            s.path([(x - gap + 3, y + 39), (x - 4, y + 39)], "s-data")
            s.path([(x - 9, y + 34), (x - 4, y + 39), (x - 9, y + 44)], "s-data")
    outs = [(1, "s-soft", "Dropped here", "key codes, text,", "secret input"),
            (2, "s-ink", "Attribution", "human or automation?", "no enrolment"),
            (4, "s-ink", "Identity", "same person?", "alarm, then a question")]
    for i, tone, a, b, c in outs:
        x = 12 + i * (bw + gap) + bw / 2
        s.path([(x, 118), (x, 168)], tone)
        s.text(x, 188, a, "v", "middle")
        s.text(x, 207, b, "cap", "middle")
        s.text(x, 224, c, "cap", "middle")
    s.text(12, 22, "ONE EVENT, FROM THE DEVICE TO A DECISION", "cap")
    return s.render(), None


def _eer_rows():
    m = load("2026-10-21-public-corpora")
    c, b = m["cmu"], m["balabit"]["wide_combined"]["eer"]
    old = c["before_the_hold_matcher_fix"]
    src = [("CMU", "Scaled Manhattan, 31 features", c["scaled_manhattan_all_31_features"]),
           ("CMU", "Scaled Manhattan, pooled classes", c["scaled_manhattan_classes"]),
           ("CMU", "Keystroke expert, true digraphs", c["keystroke_expert_true_digraphs"]),
           ("CMU", "Keystroke expert, digraph classes", c["keystroke_expert_digraph_classes"]),
           ("CMU", "Same, before the hold-pairing fix", old["keystroke_expert_digraph_classes"]),
           ("Balabit", "Pointer expert, 1 segment", b["k1"]), ("Balabit", "Pointer expert, 5 segments", b["k5"]),
           ("Balabit", "Pointer expert, whole session", b["session"])]
    out = []
    for corpus, name, d in src:
        v = list(d["per_unit"].values())
        lo, hi = bootstrap_mean(v)
        out.append((corpus, name, len(v), d["mean"], lo, hi, max(v)))
    return out


def eer_intervals():
    rows = _eer_rows()
    s = Svg(372, "Mean equal error rate with 95 % bootstrap intervals over subjects, on CMU and Balabit")
    x0, x1 = 268, 720

    def X(v):
        return x0 + v / 0.5 * (x1 - x0)

    for g in range(6):
        s.line(X(g / 10), 34, X(g / 10), 322, "grid")
        s.text(X(g / 10), 340, f"{g / 10:.1f}", "", "middle")
    y = 52
    for i, (corpus, name, n, mean, lo, hi, _worst) in enumerate(rows):
        if i == 0 or corpus != rows[i - 1][0]:
            y += 0 if i == 0 else 14
            s.text(12, y - 14 if i == 0 else y - 12, f"{corpus}, n = {n} people", "cap")
            y += 8
        s.text(258, y + 4, name, "n", "end")
        s.path([(X(lo), y), (X(hi), y)], "s-soft")
        for e in (lo, hi):
            s.line(X(e), y - 5, X(e), y + 5, "s-soft", stroke_width=2)
        s.dot(X(mean), y, 5, "ink", tip=f"{name}: EER {mean:.3f}, 95 % CI {lo:.3f} to {hi:.3f}")
        s.text(X(hi) + 10, y + 4, f"{mean:.3f}", "v halo")
        y += 33
    s.text((x0 + x1) / 2, 362, "EQUAL ERROR RATE · 0.5 IS CHANCE", "cap", "middle")
    table = [["Corpus", "Detector", "People", "Mean EER", "95 % CI", "Worst person"]]
    table += [[c, n, k, f"{m:.3f}", f"{lo:.3f} to {hi:.3f}", f"{w:.3f}"] for c, n, k, m, lo, hi, w in rows]
    return s.render(), table


def cmu_subjects():
    m = load("2026-10-21-public-corpora")["cmu"]
    d = m["scaled_manhattan_all_31_features"]
    rows = sorted(d["per_unit"].items(), key=lambda kv: kv[1])
    s = Svg(330, "Equal error rate of each of the 51 CMU subjects, sorted, scaled Manhattan detector")
    base, top = 276, 36

    def Y(v):
        return base - v / 0.35 * (base - top)

    for g in (0.1, 0.2, 0.3):
        s.line(44, Y(g), 744, Y(g), "grid")
        s.text(36, Y(g) + 4, f"{g:.1f}", "", "end")
    s.text(36, base + 4, "0", "", "end")
    s.line(44, base, 744, base, "floor")
    step = 13.6
    for i, (name, v) in enumerate(rows):
        x = 54 + i * step
        s.line(x, base, x, Y(v), "s-soft", stroke_width=1.6)
        big = i in (0, len(rows) - 1)
        s.dot(x, Y(v), 5 if big else 3.4, "ink" if big else "data")
        s.hit(x - step / 2, top, step, base - top, f"Subject {name}: EER {v:.3f}")
    s.line(44, Y(d["mean"]), 744, Y(d["mean"]), "ref")
    s.text(52, Y(d["mean"]) - 8, f"mean {d['mean']:.3f} · published {m['published_eer_scaled_manhattan']:.3f}", "n halo")
    s.text(54, Y(rows[0][1]) - 12, f"{rows[0][1]:.3f}", "v halo", "middle")
    s.text(54 + 50 * step, Y(rows[-1][1]) - 12, f"{rows[-1][1]:.3f}", "v halo", "middle")
    s.text(394, 306, "ONE STEM = ONE SUBJECT, SORTED BY ERROR", "cap", "middle")
    return s.render(), [["Subject", "EER"]] + [[a, f"{b:.4f}"] for a, b in rows]


def kloak_averaging():
    m = load("2026-11-04-kloak")["delays"]
    ks = ["k1", "k5", "k10", "k20"]
    s = Svg(350, "Identification rate against the number of repetitions averaged, without kloak and at 100 and 200 ms")
    base, top = 286, 30

    def X(k):
        return 60 + (k - 1) / 19 * 520

    def Y(v):
        return base - v / 0.8 * (base - top)

    for g in (0.2, 0.4, 0.6, 0.8):
        s.line(48, Y(g), 592, Y(g), "grid")
        s.text(40, Y(g) + 4, pct(g), "", "end")
    s.line(48, base, 592, base, "floor")
    for k in range(1, 21):
        s.line(X(k), base, X(k), base - (7 if k in (1, 5, 10, 20) else 4), "floor")
    for k in (1, 5, 10, 20):
        s.text(X(k), base + 18, f"{k}", "n", "middle")
        s.text(X(k), base + 33, f"{11 * k} keys", "cap", "middle")
    chance = 1 / 51
    s.line(48, Y(chance), 592, Y(chance), "ref")
    s.text(600, Y(chance) + 4, "chance, 2 %")
    for delay, tone, hollow, name in (("0ms", "ink", False, "no kloak"), ("100ms", "data", True, "100 ms (default)"),
                                      ("200ms", "soft", False, "200 ms")):
        pts = [(int(k[1:]), m[delay]["aware"][k]["identification"]) for k in ks]
        s.path([(X(k), Y(v)) for k, v in pts], f"s-{tone}")
        for k, v in pts:
            s.dot(X(k), Y(v), 4.5, tone, hollow, f"{name}, {11 * k} keys: {pct(v, 1)} identified")
        s.text(600, Y(pts[-1][1]) + 4, pct(pts[-1][1]), "v")
        s.text(638, Y(pts[-1][1]) + 4, name, "n")
    s.text(320, 344, "REPETITIONS AVERAGED BY THE OBSERVER", "cap", "middle")
    table = [["Maximum delay"] + [f"{11 * int(k[1:])} keys" for k in ks]]
    table += [[d.replace("ms", " ms")] + [pct(m[d]["aware"][k]["identification"], 1) for k in ks] for d in m]
    return s.render(), table


def buffers():
    k, p = load("2026-11-04-kloak")["delays"], load("2026-11-04-input-paths")["buffers"]
    pts = [("no defence", 0.0, k["0ms"]["aware"]["k20"]["identification"], True)]
    for d in ("25ms", "50ms", "100ms", "200ms"):
        pts.append((f"kloak {d[:-2]} ms", k[d]["lag"]["mean_ms"], k[d]["aware"]["k20"]["identification"], True))
    names = {"cadence_150ms": "clock 150 ms", "cadence_250ms": "clock 250 ms", "cadence_400ms": "clock 400 ms",
             "foreign_median_donor": "median donor", "foreign_slowest_donor": "slowest donor"}
    pts += [(names[n], v["lag_mean_ms"], v["identity_aware"]["k20"]["identification"], False) for n, v in p.items()]
    s = Svg(372, "Identification after 220 keystrokes against the mean lag of each defence")
    base, top = 300, 34

    def X(ms):
        return 66 + math.sqrt(ms) / math.sqrt(1500) * 640

    def Y(v):
        return base - v / 0.8 * (base - top)

    for g in (0.2, 0.4, 0.6, 0.8):
        s.line(48, Y(g), 740, Y(g), "grid")
        s.text(40, Y(g) + 4, pct(g), "", "end")
    s.line(48, base, 740, base, "floor")
    for ms, lab in ((0, "0"), (50, "50 ms"), (200, "200 ms"), (500, "0.5 s"), (1000, "1 s"), (1500, "1.5 s")):
        s.line(X(ms), base, X(ms), base - 7, "floor")
        s.text(X(ms), base + 18, lab, "", "middle")
    skip = {"kloak 25 ms", "kloak 50 ms"}
    for _, ms, v, _ in pts:
        s.line(X(ms), base, X(ms), Y(v), "floor")
    for name, ms, v, jitter in pts:
        s.dot(X(ms), Y(v), 5, "data" if jitter else "ink", jitter,
              f"{name}: mean lag {ms:.0f} ms, {pct(v, 1)} identified")
        if name in skip:
            continue
        if name == "no defence":
            s.text(X(ms), Y(v) - 13, f"{name} · {pct(v)}", "n halo")
        elif name == "clock 250 ms":
            s.text(X(ms) + 12, Y(v) + 15, f"{name} · {pct(v)}", "n halo")
        elif name == "slowest donor":
            s.text(X(ms), Y(v) - 12, f"{name} · {pct(v)}", "n halo", "middle")
        else:
            s.text(X(ms) + 2, Y(v) - 12, f"{name} · {pct(v)}", "n halo")
    s.dot(454, 20, 5, "data", True)
    s.text(466, 24, "random jitter (kloak)")
    s.dot(612, 20, 5, "ink")
    s.text(624, 24, "re-timing buffer")
    s.text(394, 348, "MEAN LAG ADDED TO EACH KEY (SQUARE-ROOT SCALE)", "cap", "middle")
    table = [["Defence", "Mean lag", "Identified after 220 keys"]]
    table += [[n, f"{ms:.0f} ms", pct(v, 1)] for n, ms, v, _ in pts]
    return s.render(), table


def forgery():
    a = load("2026-11-04-mimicry")["acceptance"]
    rows = [("Ordinary impostor", "zero_effort"), ("Stolen template", "template_sampled"),
            ("Observed 55 keys", "observed_5"), ("Observed 550 keys", "observed_50"),
            ("550 keys through kloak, unaware", "observed_kloak_50"),
            ("55 keys through kloak, aware", "observed_kloak_deflated_5"),
            ("550 keys through kloak, aware", "observed_kloak_deflated_50")]
    s = Svg(420, "Share of forged attempts accepted by the scaled Manhattan detector and by the keystroke expert")
    x0, px = 250, 4.4
    for i, (name, key) in enumerate(rows):
        y = 58 + i * 48
        s.text(238, y + 9, name, "n", "end")
        for j, (det, tone, label) in enumerate((("manhattan", "soft", "Scaled Manhattan"), ("expert", "ink", "Keystroke expert"))):
            v = a[det][key]["mean"]
            yy = y + j * 19
            s.line(x0, yy + 6.5, x0 + 100 * px, yy + 6.5, "grid")
            for t in range(round(100 * v)):
                s.line(x0 + (t + .5) * px, yy + 6, x0 + (t + .5) * px, yy - 7, f"s-{tone}", stroke_width=2)
            s.text(x0 + round(100 * v) * px + 8, yy + 4, pct(v), "v halo")
            s.hit(x0, yy - 9, 100 * px, 18, f"{name}, {label}: {pct(v, 1)} accepted, "
                  f"{a[det][key]['victims_over_half']} of 51 victims forged more than half the time")
    for x, tone, lab in ((x0, "soft", "scaled Manhattan"), (x0 + 150, "ink", "keystroke expert")):
        for t in range(3):
            s.line(x + 2 + t * px, 26, x + 2 + t * px, 14, f"s-{tone}", stroke_width=2)
        s.text(x + 22, 24, lab)
    s.text(x0 + 50 * px, 408, "ONE TICK = 1 % OF FORGED ATTEMPTS ACCEPTED", "cap", "middle")
    table = [["Forger", "Scaled Manhattan", "Keystroke expert"]]
    table += [[n, pct(a["manhattan"][k]["mean"], 1), pct(a["expert"][k]["mean"], 1)] for n, k in rows]
    return s.render(), table


def texture():
    e = load("2026-11-04-session")["eer"]
    ks = ["k1", "k5", "k10", "k20", "k50"]
    series = [("gauss_full", "full covariance", "ink", False), ("observed_50", "observed 50 attempts", "data", False),
              ("observed_5", "observed 5 attempts", "data", True), ("gauss_diagonal", "exact spreads only", "soft", False),
              ("laplace_independent", "stolen template", "soft", True)]
    s = Svg(372, "Detection error against the number of consecutive attempts, for five forgers")
    base, top = 312, 26

    def X(k):
        return 60 + math.log(k) / math.log(50) * 500

    def Y(v):
        return base - v / 0.7 * (base - top)

    for g in (0.2, 0.4, 0.6):
        s.line(48, Y(g), 572, Y(g), "grid")
        s.text(40, Y(g) + 4, f"{g:.1f}", "", "end")
    s.text(40, base + 4, "0", "", "end")
    s.line(48, base, 572, base, "floor")
    for k in (1, 5, 10, 20, 50):
        s.line(X(k), base, X(k), base - 7, "floor")
        s.text(X(k), base + 18, k, "n", "middle")
    s.line(48, Y(.5), 572, Y(.5), "ref")
    s.text(580, Y(.5) + 4, "0.5, chance")
    for key, name, tone, hollow in series:
        pts = [(int(k[1:]), e[key][k]["texture"]) for k in ks]
        s.path([(X(k), Y(v)) for k, v in pts], f"s-{tone}")
        for k, v in pts:
            s.dot(X(k), Y(v), 4.5, tone, hollow, f"{name}, {k} attempts: EER {v:.3f}")
        dy = {"gauss_diagonal": 0, "laplace_independent": 6}.get(key, 4)
        s.text(580, Y(pts[-1][1]) + dy, f"{pts[-1][1]:.2f}", "v")
        s.text(612, Y(pts[-1][1]) + dy, name, "n")
    s.text(310, 354, "CONSECUTIVE ATTEMPTS IN THE WINDOW (LOG SCALE)", "cap", "middle")
    table = [["Forger holds"] + [k[1:] for k in ks]]
    table += [[n] + [f"{e[key][k]['texture']:.3f}" for k in ks] for key, n, _, _ in series]
    return s.render(), table


def _dumbbell(s: Svg, rows, x0, x1, vmax, y0, step, lab, room=14, digits=2):
    def X(v):
        return x0 + v / vmax * (x1 - x0)
    s.line(X(.5), y0 - 16, X(.5), y0 + (len(rows) - 1) * step + 18, "ref")
    s.text(X(.5) + 6, y0 - 18, "0.5, chance")
    for i, (name, hollow, solid) in enumerate(rows):
        y = y0 + i * step
        s.text(x0 - room, y + 4, name, "n", "end")
        s.line(x0, y, x1, y, "grid")
        n = round(abs(hollow - solid) * 100)
        for k in range(1, n):
            s.parts.append(f'<circle cx="{f(X(min(hollow, solid) + k / 100))}" cy="{f(y)}" r="1.7" class="f-soft"/>')
        s.dot(X(hollow), y, 5, "ink", True)
        s.dot(X(solid), y, 5, "ink")
        right, left = (hollow, solid) if hollow > solid else (solid, hollow)
        s.text(X(right) + 11, y + 4, f"{right:.{digits}f}", ("v" if right == solid else "") + " halo")
        s.text(X(left) - 11, y + 4, f"{left:.{digits}f}", ("v" if left == solid else "") + " halo", "end")
        s.hit(x0, y - step / 2, x1 - x0, step, lab(name, hollow, solid))
    return X


def balabit_users():
    d = load("2026-12-28-habits", "public-reference.json")["balabit_session_eer"]
    rows = [(u, d["fallback"]["per_user"][u], d["public"]["per_user"][u]) for u in d["fallback"]["per_user"]]
    rows.sort(key=lambda r: r[2] - r[1])
    s = Svg(424, "Session error rate of each Balabit user with the self-referential fallback and with a population reference")
    X = _dumbbell(s, rows, 96, 720, 0.6, 62, 32,
                  lambda n, a, b: f"{n}: EER {a:.3f} with the fallback, {b:.3f} with other people as reference")
    for g in range(7):
        s.text(X(g / 10), 386, f"{g / 10:.1f}", "", "middle")
    s.dot(102, 20, 5, "ink", True)
    s.text(114, 24, "widened self-model")
    s.dot(262, 20, 5, "ink")
    s.text(274, 24, "reference built from other people")
    s.text(408, 412, "SESSION EER · ONE BEAD = 0.01", "cap", "middle")
    return s.render(), [["User", "Widened self-model", "Other people as reference"]] + [
        [u, f"{a:.3f}", f"{b:.3f}"] for u, a, b in rows]


def _rungs(s: Svg, panels, names, kept, base=268, height=184, pitch=32, half=10):
    for p, (title, unit, vals, rung, fmt, vmax) in enumerate(panels):
        ox = 14 + p * 250
        s.text(ox, 22, title, "v")
        s.text(ox, 39, unit)
        s.line(ox, base + 3, ox + 230, base + 3, "floor")
        for i, v in enumerate(vals):
            x, dark = ox + 8 + half + i * pitch, i == kept
            n, step = round(v / rung), height / (vmax / rung)
            for k in range(n):
                s.line(x - half, base - k * step, x + half, base - k * step, "s-ink" if dark else "s-soft",
                       stroke_width=f(min(3, max(1.4, step * .5))))
            s.text(x, base - max(n - 1, 0) * step - 9, fmt.format(v), "v halo" if dark else "halo", "middle")
            s.text(x, base + 20, names[i], "v" if dark else "", "middle")
            s.hit(x - pitch / 2, 50, pitch, base - 26, f"{names[i]}: {title.lower()} {fmt.format(v)}")
    return [["Setting"] + [p[0] for p in panels]] + [
        [names[i]] + [p[4].format(p[2][i]) for p in panels] for i in range(len(names))]


def vouch_cap():
    caps = load("2026-11-14-mouse-vouching")["own"]["caps"]
    s = Svg(330, "Effect of the vouching cap on false alarms, simulated impostors caught and guest sessions alarmed")
    panels = [("False alarms per hour", "1 rung = 0.1", [c["owner_false_alarms_per_hour"] for c in caps], .1, "{:.1f}", 5.2),
              ("Simulated impostors caught, %", "1 rung = 1 %", [100 * c["simulated_detected_share"] for c in caps], 1, "{:.0f}", 52),
              ("Guest sessions alarmed, of 6", "1 rung = 1 session", [c["guests"][0]["sessions_alarmed"] for c in caps], 1, "{:.0f}", 6)]
    names = ["none" if c["cap_db"] is None else f"{c['cap_db']:g}" for c in caps]
    table = _rungs(s, panels, names, names.index("1"))
    table[0][0] = "Cap (dB)"
    s.text(380, 318, "CAP ON THE EVIDENCE A SELF-REFERENCE MAY GIVE TO THE OWNER, IN DB · DARK = VALUE RETAINED", "cap", "middle")
    return s.render(), table


def smoothing():
    d = load("2026-11-04-delivery")["careful_remote"]
    ways = [d["raw"], d["spread"], d["playout_250ms"]]
    s = Svg(330, "Three ways of delivering remote keys: error of the burst detector, error of the owner's template, impostors accepted")
    panels = [("Burst detector, EER", "1 rung = 0.01 · 0.5 is chance", [w["blind_detection"]["k1"]["bursts"] for w in ways], .01, "{:.2f}", .52),
              ("Owner's template, EER", "1 rung = 0.01 · 0.5 is chance", [w["my_template_notices"] for w in ways], .01, "{:.2f}", .52),
              ("Remote impostors accepted, %", f"1 rung = 0.2 % · {100 * d['local_impostor_acceptance']:.1f} % when local",
               [100 * w["impostor_acceptance"] for w in ways], .2, "{:.1f}", 10.4)]
    table = _rungs(s, panels, ["raw", "spread", "250 ms buffer"], 2, pitch=76, half=24)
    table[0][0] = "Delivery"
    s.text(380, 318, "DELIVERY OF KEYS OVER A 150 MS PATH · DARK = THE CAREFUL OPERATOR", "cap", "middle")
    return s.render(), table


def remote_hop():
    d = load("2026-11-04-input-paths")["remote"]
    paths = (("lan", "LAN, 2 ms"), ("wan", "WAN, 40 ms"), ("far", "Far, 150 ms"))
    rows = [(f"{lab} · {name}", d[p]["blind_detection"]["k1"][key], d[p]["blind_detection"]["k5"][key])
            for key, lab in (("bursts", "Bursts"), ("hold_spread", "Hold spread")) for p, name in paths]
    s = Svg(312, "Error of two enrolment-free detectors of a remote hop, on 11 and 55 keys, for three network paths")
    X = _dumbbell(s, rows, 240, 720, 0.6, 70, 32,
                  lambda n, a, b: f"{n}: EER {a:.3f} on 11 keys, {b:.3f} on 55", room=60, digits=3)
    for g in range(7):
        s.text(X(g / 10), 268, f"{g / 10:.1f}", "", "middle")
    s.dot(246, 20, 5, "ink", True)
    s.text(258, 24, "11 keys")
    s.dot(330, 20, 5, "ink")
    s.text(342, 24, "55 keys")
    s.text(480, 298, "DETECTION EER · ONE BEAD = 0.01", "cap", "middle")
    return s.render(), [["Statistic and path", "EER, 11 keys", "EER, 55 keys"]] + [[n, f"{a:.4f}", f"{b:.4f}"] for n, a, b in rows]


def synthetic_remedies():
    v = load("2026-09-20-off-model-validation")
    r = load("2026-09-20-off-model-remedies")
    one, two = r["case_1_bimodal_within_segments_mixture_remedy"], r["case_2_bimodal_across_segments_modes_remedy"]
    single, modes = two["single_template_per_signal_mixtures"], two["modes_joint_templates"]
    s = Svg(330, "Share of synthetic impostors caught before and after each remedy")
    unit = "1 rung = 2 % of 60 sessions"
    panels = [("Close impostor caught, %", unit, [100 * v["close_impostor"]["detected_fraction"],
                                                100 * one["close_impostor"]["detected_fraction"]], 2, "{:.0f}", 104),
              ("Mixed-regime impostor caught, %", unit, [100 * single["cross_impostor"]["detected_fraction"],
                                                       100 * modes["cross_impostor"]["detected_fraction"]], 2, "{:.0f}", 104),
              ("False alarms, %", unit, [100 * max(v["false_alarm_rate_per_session_6_segments"], single["false_alarm_rate"]),
                                       100 * max(one["false_alarm_rate"], modes["false_alarm_rate"])], 2, "{:.0f}", 104)]
    table = _rungs(s, panels, ["before", "after"], 1, pitch=100, half=30)
    s.text(380, 318, "REMEDY: MIXTURE PER SIGNAL (LEFT), ONE TEMPLATE PER REGIME (MIDDLE) · SYNTHETIC DATA", "cap", "middle")
    return s.render(), table


def usage_aware():
    d = load("2026-10-21-usage-aware")
    cases = (("impostor_with_my_playing_rhythm_writing", "Owner's other rhythm, %"),
             ("impostor_cross_writing", "Mixed rhythm, %"), ("impostor_between_my_usages_writing", "In-between rhythm, %"))
    s = Svg(330, "Share of synthetic impostor sessions caught with one model for all usages and with one per usage")
    panels = [(name, "1 rung = 2 % of 30 sessions", [100 * d[k][e]["alarmed_fraction"] for e in ("global", "usage_aware")],
               2, "{:.0f}", 104) for k, name in cases]
    table = _rungs(s, panels, ["all usages", "per usage"], 1, pitch=100, half=30)
    s.text(380, 318, "IMPOSTOR SESSIONS CAUGHT · MODEL FOR ALL USAGES OR PER USAGE · SYNTHETIC DATA", "cap", "middle")
    return s.render(), table


def false_alarms():
    d = load("2026-12-28-false-alarms", "alarms.json")
    keys = [("before", "unbounded, 25 dB"), ("both_bounds_h25", "25"), ("both_bounds_h30", "30"),
            ("after", "35"), ("both_bounds_h40", "40")]
    sets = [("Pilot, n = 1, simulated impostors", d["mine"]["fresh"], 5, .5), ("Balabit, 10 people, real impostors", d["balabit"], 35, .7)]
    s = Svg(372, "Share of impostor stretches caught against false alarms per 8 hours, for each alarm threshold")
    base, top = 296, 66
    table = [["Data", "Setting", "False alarms per 8 h", "Caught", "95 % interval"]]
    for p, (title, m, xmax, ymax) in enumerate(sets):
        ox = 52 + p * 380

        def X(v, ox=ox, xmax=xmax):
            return ox + v / xmax * 300

        def Y(v, ymax=ymax):
            return base - v / ymax * (base - top)

        s.text(ox - 40, 24, title, "v")
        for g in range(1, int(ymax * 10) + 1):
            if g % 2 == 0 or ymax <= .5:
                s.line(ox - 6, Y(g / 10), ox + 306, Y(g / 10), "grid")
                s.text(ox - 12, Y(g / 10) + 4, pct(g / 10), "", "end")
        s.line(ox - 6, base, ox + 306, base, "floor")
        for t in range(6):
            v = xmax * t / 5
            s.line(X(v), base, X(v), base - 6, "floor")
            s.text(X(v), base + 18, f"{v:g}", "", "middle")
        pts = [(k, n, m[k]["per_8h"], m[k]["caught"] / m[k]["of"]) for k, n in keys]
        for _, _, x, y in pts:
            s.line(X(x), base, X(x), Y(y), "floor")
        s.path([(X(x), Y(y)) for _, _, x, y in pts[1:]], "s-soft")
        for k, n, x, y in pts:
            lo, hi = wilson(m[k]["caught"], m[k]["of"])
            tip = f"{n}{' dB' if k != 'before' else ''}: {x:.2f} alarms per 8 h, {pct(y)} caught ({m[k]['caught']} of {m[k]['of']})"
            s.dot(X(x), Y(y), 6 if k == "after" else 4.5, "ink" if k in ("after", "before") else "data", k == "before", tip)
            if k == "before":
                s.text(X(x) + 4, Y(y) - 13, "no bounds", "n halo", "end" if x / xmax > .7 else "middle")
            elif k == "after":
                s.text(X(x) + 11, Y(y) + 13, "35 dB, retained", "v halo")
            else:
                s.text(X(x) + 9, Y(y) + (14 if k == "both_bounds_h40" else 4), f"{n} dB", "halo")
            table.append([title, n + (" dB, both bounds" if k != "before" else ""), f"{x:.2f}",
                          f"{m[k]['caught']} of {m[k]['of']} ({pct(y)})", f"{pct(lo)} to {pct(hi)}"])
    s.text(12, 48, "Impostor stretches caught")
    s.text(380, 344, "FALSE ALARMS PER 8 HOURS · CLOCK HOURS WITH ACTIVITY (LEFT), ACTIVE HOURS (RIGHT)", "cap", "middle")
    return s.render(), table


def reading_signals():
    d = load("2026-12-28-habits", "reading.json")["balabit_eer"]
    names = {"all": "All six together", "B28_notches": "Wheel notches per burst", "B28_pause": "Pause between bursts",
             "B29_rest": "Pointer at rest", "B26_line_following": "Following the line",
             "B27_highlighting": "Highlighting", "B28_direction": "Scroll direction"}
    rows = [(n, d[k]["worst"], d[k]["mean"]) for k, n in names.items()]
    s = Svg(338, "Mean and worst-user error rate of each reading-habit signal on Balabit")
    X = _dumbbell(s, rows, 196, 720, 1.0, 62, 32, lambda n, a, b: f"{n}: mean EER {b:.3f}, worst user {a:.3f}")
    for g in range(0, 11, 2):
        s.text(X(g / 10), 294, f"{g / 10:.1f}", "", "middle")
    s.dot(202, 20, 5, "ink")
    s.text(214, 24, "mean over users")
    s.dot(334, 20, 5, "ink", True)
    s.text(346, 24, "worst user")
    s.text(458, 324, "EER OVER TEN EPISODES · ONE BEAD = 0.01", "cap", "middle")
    return s.render(), [["Signal", "Mean EER", "Worst user"]] + [[n, f"{b:.3f}", f"{a:.3f}"] for n, a, b in rows]


FIGURES = {"pipeline": pipeline, "eer-intervals": eer_intervals, "cmu-subjects": cmu_subjects,
           "kloak-averaging": kloak_averaging, "buffers": buffers, "forgery": forgery, "texture": texture,
           "vouch-cap": vouch_cap, "remote-hop": remote_hop, "synthetic-remedies": synthetic_remedies,
           "usage-aware": usage_aware, "smoothing": smoothing, "balabit-users": balabit_users, "false-alarms": false_alarms,
           "reading-signals": reading_signals}


def build() -> dict[str, str]:
    files, tables = {}, {}
    for name, fn in FIGURES.items():
        svg, table = fn()
        files[f"{name}.svg"] = svg
        if table:
            tables[name] = [[str(c) for c in row] for row in table]
    files["data.json"] = json.dumps(tables, indent=1, ensure_ascii=False) + "\n"
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed files, write nothing")
    args = ap.parse_args()
    stale = []
    for name, content in build().items():
        path = HERE / name
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(name)
        else:
            path.write_text(content, encoding="utf-8")
    if stale:
        print("out of date: " + ", ".join(stale), file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
