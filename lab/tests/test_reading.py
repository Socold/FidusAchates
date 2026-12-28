import pytest

from fidus_lab.reading import (
    ABSENT_DB,
    MAX_EPISODE_US,
    ReadingTemplate,
    episodes,
    evidence,
    features,
)
from fidus_lab.trace import Event, EventKind, Record, ShortcutClass

S = 1_000_000


def motion(t, dx, dy, steps, step_us):
    return [Record(t + i * step_us, 1, False, Event(EventKind.MOTION, dx=dx, dy=dy))
            for i in range(steps)]


def button(t, down=True):
    kind = EventKind.BUTTON_DOWN if down else EventKind.BUTTON_UP
    return [Record(t, 1, False, Event(kind, button=0))]


def wheel(t, dy=-1):
    return [Record(t, 1, False, Event(EventKind.WHEEL, dy=dy))]


def key(t, shortcut=ShortcutClass.NONE):
    return [Record(t, 0, False, Event(EventKind.KEY_DOWN, shortcut=shortcut))]


def follower(n=8):
    out = []
    for i in range(n):
        out += motion(i * 3 * S, 4, 0, 100, 20_000)            # 400 counts in 2 s
        out += motion(i * 3 * S + 2_100_000, -40, 2, 10, 10_000)  # back in 0.1 s
    return out


def scroller(n=10, notches=3):
    return [r for i in range(n) for j in range(notches)
            for r in wheel(i * 3 * S + j * 100_000)]


def one(records):
    eps = episodes(records)
    assert len(eps) == 1
    return features(eps[0])


def test_typing_and_long_silence_end_an_episode():
    recs = scroller(6) + key(18 * S) + [r for r in scroller(6)]
    assert len(episodes(sorted(recs, key=lambda r: r.time_us))) == 1
    far = [Record(r.time_us + 100 * S, 1, False, r.event) for r in scroller(6)]
    assert len(episodes(scroller(6) + far)) == 2
    assert episodes(scroller(3)) == []  # under 15 seconds
    assert len(episodes(scroller(12), breaks=[17 * S])) == 2


def test_a_long_read_is_sliced():
    n = 2 * MAX_EPISODE_US // (3 * S) + 5
    assert len(episodes(scroller(n))) == 2


def test_line_following_seen_and_not_seen():
    assert ("B26_line_following", 3) in one(follower())
    assert ("B26_line_following", 0) in one(motion(0, 4, 0, 1000, 20_000))  # no return
    assert ("B26_line_following", 0) in one(motion(0, 0, 4, 1000, 20_000))  # vertical


def test_highlighting_with_and_without_copy():
    held = button(2 * S) + motion(2 * S + 1, 5, 0, 20, 10_000) + button(3 * S, down=False)
    assert ("B27_highlighting", 1) in one(held + scroller()[9:])
    assert ("B27_highlighting", 2) in one(held + scroller()[9:]
                                          + key(40 * S, ShortcutClass.COPY))
    free = motion(2 * S + 1, 5, 0, 20, 10_000)
    assert ("B27_highlighting", 0) in one(free + scroller()[9:])


def test_scroll_bursts_and_rest():
    f = one(scroller(10, notches=3))
    assert [v for s, v in f if s == "B28_notches"] == [1] * 10
    assert [v for s, v in f if s == "B28_direction"] == [0] * 10
    assert [v for s, v in f if s == "B28_pause"] == [2] * 9
    assert ("B29_rest", 4) in f
    assert ("B29_rest", 0) in one(motion(0, 1, 1, 2000, 10_000))


def test_absence_accuses_little_and_a_contrary_habit_in_full():
    follows = ReadingTemplate.fit(episodes(follower()) * 60)
    still = one(motion(0, 0, 4, 1000, 20_000))
    assert evidence(still, follows)["B26_line_following"] == pytest.approx(ABSENT_DB)
    scrolls = ReadingTemplate.fit(episodes(scroller(10, 2)) * 60)
    assert evidence(one(scroller(10, 12)), scrolls)["B28_notches"] == 6.0
    assert evidence(one(scroller(10, 2)), scrolls)["B28_notches"] < 0


def test_silent_until_enough_episodes():
    assert evidence(one(scroller()), ReadingTemplate.fit(episodes(scroller()) * 19)) == {}


def test_balabit_impostor_sessions_are_never_taken_for_the_user(tmp_path):
    from fidus_lab.reading_eval import balabit_features

    head = "record timestamp,client timestamp,button,state,x,y\n"
    body = "".join(f"0,{i},Scroll,Down,0,0\n" for i in range(20))
    d = tmp_path / "test_files" / "u1"
    d.mkdir(parents=True)
    for name in ("s_legal", "s_illegal", "s_unlabelled"):
        (d / name).write_text(head + body)
    (tmp_path / "public_labels.csv").write_text("filename,is_illegal\ns_legal,0\ns_illegal,1\n")
    assert len(balabit_features(str(tmp_path), "test")["u1"]) == 1
