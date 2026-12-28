"""The study of reference size and model age, on invented people. No real data."""

import random

import pytest

from fidus_lab import long_run_eval as lr
from fidus_lab.evidence import deciban_from_logpdf, pooled


def _windows(seed, n=40, visit=0):
    """A person is a pace, a speed, a reach and a click; the visit is noise."""
    who, r = random.Random(seed), random.Random(f"{seed}-{visit}")
    centre = {"click": who.uniform(60, 200), "speed": who.uniform(300, 1500),
              "length": who.uniform(80, 600), "delay": who.uniform(300, 1500)}
    return [{s: [max(1, round(c * r.lognormvariate(0, 0.3))) for _ in range(6)] for s, c in centre.items()}
            for _ in range(n)]


def test_lines_are_read_and_implausible_ones_dropped():
    move = lr.parse_line(b"5907;NULL;45;856;1376;2018-03-29;17:40:30.5\n")
    assert move[0] == 5907 and move[2:] == (0, 1376, 856) and move[1] % 86400 == pytest.approx(63630.5)
    assert lr.parse_line(b"5907;48;NULL;NULL;NULL;2018-03-29;17:40:37.2\n")[2:] == (48, 0, 0)
    assert lr.parse_line(b"5907;90000;NULL;NULL;NULL;2018-03-29;17:40:37.2\n") is None
    assert lr.parse_line(b"5907;NULL;4;-3;10;2018-03-29;17:40:37.2\n") is None
    assert lr.parse_line("\ufeffidman;duration;angle;distance;velocity;local_date;local_time".encode()) is None


def test_splitting_a_file_loses_and_repeats_no_line(tmp_path):
    f = tmp_path / "events.csv"
    lines = [f"{i % 7};NULL;1;{10 + i};{100 + i};2018-03-29;10:{i // 60:02d}:{i % 60:02d}.0" for i in range(300)]
    f.write_text("idman;duration;angle;distance;velocity;local_date;local_time\n" + "\n".join(lines) + "\n")
    size = f.stat().st_size
    for n in range(5):
        lr._split(str(f), str(tmp_path), (n, n * size // 5, (n + 1) * size // 5))
    rows = [r for p in tmp_path.glob("*.bin") for r in lr.ROW.iter_unpack(p.read_bytes())]
    assert sorted(r[4] for r in rows) == [10 + i for i in range(300)]


def test_windows_stop_at_a_pause_and_at_their_maximum():
    ev = [(float(t), 0, 500, 100) for t in range(0, 90, 2)] + [(200.0 + t, 80, 0, 0) for t in range(5)]
    ws = lr.windows_of(ev)
    assert [round(w[0]) for w in ws] == [0, 62, 200]
    assert all(seconds <= 60 for _, seconds, _ in ws)
    assert max(d for _, _, w in ws for d in w["delay"]) == 2000  # a pause is not a delay


def test_the_evidence_is_the_engines_own():
    own, ref = lr.Table(lr.fit(_windows(1))), lr.Table(lr.fit(_windows(2)))
    w = _windows(1, n=1, visit=1)[0]
    by_hand = 0.0
    for s, values in w.items():
        e = [max(-6.0, min(6.0, deciban_from_logpdf(ref.model[s].logpdf(x), own.model[s].logpdf(x)))) for x in values]
        by_hand += min(pooled(e, 20), 10.0)
    assert lr.total(lr.score(w, own, ref), None) == pytest.approx(by_hand)
    assert lr.total({"speed": (-3.0, 50)}, 1.0) == -1.0 and lr.total({"speed": (6.0, 50)}, 1.0) == 10.0


def test_a_stranger_accuses_and_the_owner_does_not():
    own = lr.Table(lr.fit(_windows(1)))
    ref = lr.Table(lr.fit([w for i in range(10, 30) for w in _windows(i, n=5)]))

    def seen(who):
        return [lr.total(lr.score(w, own, ref), None) for w in _windows(who, visit=1)]
    # A stranger closer to the owner than to the reference is not caught: that
    # is what a likelihood ratio does, so not all twenty are.
    m = lr.measure(seen(1), [seen(i) for i in range(40, 60)])
    assert m["eer10"] < 0.1 and m["false"] == 0 and 0.6 < m["caught"] < 1


def test_an_empty_age_group_is_reported_as_empty():
    assert lr._mean([]) == {"mean": None, "ci95": None, "people": 0}


def test_a_signal_that_accuses_its_owner_loses_weight():
    from fidus_lab.calibration_eval import calibrated_weight
    assert calibrated_weight([]) == 1.0
    assert calibrated_weight([-5.0] * 9 + [5.0]) == 1.0  # rare, and paid for
    assert calibrated_weight([-1.0] * 6 + [10.0] * 4) == 0.0  # a third of the windows
    w = calibrated_weight([-1.0] * 19 + [10.0])
    assert 0 < w < 1 and sum(10 ** (w * e / 10) for e in [-1.0] * 19 + [10.0]) / 20 <= 1.0
