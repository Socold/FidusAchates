"""The exposure and transfer studies, on invented people. No real data here."""

import io
import random
import zipfile

from fidus_lab import exposure_eval as ex
from fidus_lab import transfer_eval as tr
from fidus_lab.keystream import (
    LEVELS,
    Stroke,
    auc,
    distance,
    parse_aalto,
    parse_tappy_line,
    scales,
    side,
    symbols,
    vector,
)

TEXT = "the quick brown fox jumps over the lazy dog and runs back home "


def _typing(seed, n=750, visit=0):
    """A person is a hold time per hand and a pace; the visit only changes the noise."""
    who, r = random.Random(seed), random.Random(f"{seed}-{visit}")
    left, right, pace = who.uniform(60, 160), who.uniform(60, 160), who.uniform(110, 300)
    out, t = [], 0.0
    for i in range(n):
        ch = TEXT[i % len(TEXT)]
        t += pace * r.lognormvariate(0, 0.2)
        out.append(Stroke("space" if ch == " " else ch, t, (left if side(ch) == "L" else right) * r.lognormvariate(0, 0.1)))
    return out


def test_only_the_first_level_knows_the_key():
    assert symbols("a", "l", "keys") == ("l", "a>l")
    assert symbols("a", "l", "sides") == ("R", "LR")
    for level in LEVELS[1:]:  # q and w: same hand, same row, both letters
        assert symbols("d", "q", level)[0] == symbols("d", "w", level)[0]
    assert symbols("a", "l", "times") == symbols("q", " ", "times")


def test_a_person_is_closer_to_themselves_than_to_others():
    refs = [vector(_typing(i), "sides") for i in range(12)]
    again = [vector(_typing(i, visit=1), "sides") for i in range(12)]
    sc = scales(refs)
    assert all(min(range(12), key=lambda j, i=i: distance(refs[j], again[i], sc)) == i for i in range(12))
    assert distance(refs[0], {}, sc) == float("inf")


def test_auc_and_eer_on_known_cases():
    assert auc([2, 3], [0, 1]) == 1.0 and auc([1, 1], [1, 1]) == 0.5
    assert tr.eer([([0.1], [1.0, 2.0])] * 5, draws=50)["eer"] == 0.0
    r = random.Random(1)
    chance = tr.eer([([r.random()], [r.random() for _ in range(20)]) for _ in range(200)], draws=50)
    assert 0.42 < chance["eer"] < 0.58 and chance["ci95"][0] <= chance["eer"] <= chance["ci95"][1]


def test_rank1_in_a_smaller_gallery():
    assert tr.rank1([0, 0], 100, 100) == 1.0
    assert tr.rank1([1], 100, 100) == 0.0
    assert abs(tr.rank1([1], 101, 11) - 0.9) < 1e-9  # one better person, drawn 10 times out of 100


def test_grouping_finds_the_people():
    people = {f"MIT/{i}": {"visits": [_typing(i), _typing(i, visit=1)]} for i in range(24)}
    got = ex.counting(people, streams=2, tuning=2)
    assert got["exact"] > 0.5 and got["who"]["rank1"] > 0.8
    assert got["same_person_two_days"]["people"] == 12
    assert ex.adjusted_rand([0, 0, 1, 1], [5, 5, 3, 3]) == 1.0


def test_linear_model_learns_and_does_not_leak():
    r = random.Random(3)
    real = [({"h:L": (y + r.gauss(0, 0.5),) * 3}, y) for y in [0, 1] * 60]
    noise = [({"h:L": (r.random(), r.random(), r.random())}, y) for y in [0, 1] * 60]
    assert ex.auc_of(ex.cross_validate(real)) > 0.85
    assert 0.3 < ex.auc_of(ex.cross_validate(noise)) < 0.7


def test_rare_condition_makes_most_alerts_false():
    pairs = [(i / 100, 0) for i in range(100)] + [(0.5 + i / 100, 1) for i in range(100)]
    got = ex.predictive_value(pairs)
    assert got["sensitivity"] > 0.5 and got["share_of_alerts_that_are_true"] < 0.2


def test_readers_reject_broken_lines():
    good = "0EA27ICBLF\t160722\t18:41:04.336\tL\t0101.6\tLL\t0234.4\t0156.3\t\n"
    assert parse_tappy_line(good) == ("0EA27ICBLF", "160722", 67264.336, "L", 101.6, "LL", 234.4)
    assert parse_tappy_line("0EA27ICBLF\t160731\t13:25:17.6680EA27ICBLF\t160725\t23:51\tL\tLL\t11\t\n") is None
    head = "PARTICIPANT_ID\tTEST_SECTION_ID\tSENTENCE\tUSER_INPUT\tKEYSTROKE_ID\tPRESS_TIME\tRELEASE_TIME\tLETTER\tKEYCODE\n"
    text = head + '1\t9\tx\tx\ry\t2\t300\t390\t"\t50\n1\t9\tx\tx\t1\t100\t180\ta\t65\n1\t8\tx\tx\t3\t50\tbad\ta\t65\n'
    assert parse_aalto(text) == [[Stroke("a", 100.0, 80.0), Stroke('"', 300.0, 90.0)]]


def _aalto_zip(path, n):
    head = "PARTICIPANT_ID\tTEST_SECTION_ID\tSENTENCE\tUSER_INPUT\tKEYSTROKE_ID\tPRESS_TIME\tRELEASE_TIME\tLETTER\tKEYCODE\n"
    cols = ("PARTICIPANT_ID", "AGE", "HAS_TAKEN_TYPING_COURSE", "COUNTRY", "LAYOUT", "NATIVE_LANGUAGE", "FINGERS", "GENDER", "KEYBOARD_TYPE")
    meta = io.StringIO()
    meta.write("\t".join(cols) + "\n")
    with zipfile.ZipFile(path, "w") as z:
        for i in range(n):
            meta.write("\t".join((str(i), str(20 + i % 40), str(i % 2), "FR", "qwerty", "en" if i % 3 else "fr",
                                  "9-10" if i % 2 else "1-2", "male" if i % 2 else "female", "laptop" if i % 2 else "full")) + "\n")
            rows = [f"{i}\t{k // 50}\ts\ts\t{k}\t{s.press}\t{s.press + s.hold}\t{' ' if s.key == 'space' else s.key}\t0"
                    for k, s in enumerate(_typing(i))]
            z.writestr(f"Keystrokes/files/{i}_keystrokes.txt", head + "\n".join(rows) + "\n")
        z.writestr("Keystrokes/files/metadata_participants.txt", meta.getvalue())


def test_aalto_study_end_to_end(tmp_path):
    _aalto_zip(tmp_path / "k.zip", 150)
    got = tr.run_aalto(tmp_path / "k.zip", 2, n_test=60, n_dev=20, n_cohort=10)
    assert set(got["levels"]) == set(LEVELS) and got["laptop"] + got["full"] == 60
    assert got["levels"]["sides"]["all"]["eer"] < 0.2
    assert {"impostors_other", "cohort_other"} <= set(got["levels"]["sides"])
    assert set(ex.traits(tmp_path / "k.zip", 2, n=120)) >= {"gender", "age_years", "laptop"}


def test_pointer_vector_reads_a_gesture():
    rows, t = [], 0.0
    for _ in range(6):
        for i in range(20):
            rows.append((t := t + 10, "Move", i * 10.0, 0.0))
        rows += [(t := t + 100, "Pressed", 190.0, 0.0), (t := t + 80, "Released", 190.0, 0.0)]
        t += 1000
    v = tr.pointer_vector(rows)
    assert set(v) == set(tr.DEVICE + tr.GESTURE)
    assert v["straightness"] == (1.0, 1.0, 1.0) and abs(2.718281828 ** v["click"][1] - 80) < 1e-3
