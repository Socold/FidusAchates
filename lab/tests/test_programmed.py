"""Programmed buttons are described, and never counted."""

from fidus_lab.programmed import observe, presses
from fidus_lab.segment import Segment
from fidus_lab.trace import Event, EventKind, KeyClass, Record, ShortcutClass

MIN = 60_000_000


def _key(t, down, cls, shortcut=ShortcutClass.NONE, virtual=True, device=30):
    return Record(t, device, virtual, Event(kind=EventKind.KEY_DOWN if down else EventKind.KEY_UP,
                                            key_class=cls, shortcut=shortcut if down else ShortcutClass.NONE))


def _shortcut(t, shortcut=ShortcutClass.OTHER, **kw):
    return [_key(t, True, KeyClass.MODIFIER, **kw), _key(t + 100, True, KeyClass.LETTER, shortcut, **kw),
            _key(t + 200, False, KeyClass.LETTER, **kw), _key(t + 300, False, KeyClass.MODIFIER, **kw)]


def _segment(start, records, category=1):
    move = [Record(start + i * 10_000, 11, False, Event(kind=EventKind.MOTION, dx=3)) for i in range(5)]
    recs = sorted(move + records, key=lambda r: r.time_us)
    return Segment(start_us=start, end_us=start + 20_000_000, records=recs, category=category)


def test_a_press_is_named_by_what_it_sends():
    alone = [_key(3_000_000, True, KeyClass.MODIFIER), _key(3_000_100, False, KeyClass.MODIFIER)]
    s = _segment(0, _shortcut(1_000_000) + _shortcut(2_000_000, ShortcutClass.COPY) + alone)
    assert [p.button for p in presses(s)] == ["other", "copy", "modifier alone"]


def test_my_own_shortcuts_and_a_program_that_types_are_not_presses():
    mine = _shortcut(1_000_000, virtual=False, device=4)
    typed = [_key(2_000_000 + i * 1000, i % 2 == 0, KeyClass.LETTER) for i in range(20)]
    slow = [_key(5_000_000 + i * 200_000, i % 2 == 0, KeyClass.LETTER) for i in range(10)]
    assert presses(_segment(0, mine + typed + slow)) == []


def _days(n, per_day=2, sent=ShortcutClass.OTHER):
    segs = [_segment(d * 1000 * MIN + k * MIN, _shortcut(d * 1000 * MIN + k * MIN + 1_000_000, sent))
            for d in range(n) for k in range(per_day)]
    return segs, [d for d in range(n) for _ in range(per_day)]


def test_a_button_is_judged_from_the_days_before_only():
    segs, days = _days(5)
    o = observe(segs, days)
    assert o["counted"] is False and o["presses"] == 10 and o["days_used"] == 5
    # Known after three days: only the last two could have been confirmed.
    assert (o["my_sessions"], o["my_sessions_with_a_known_button"]) == (2, 2)
    assert observe(*_days(2))["my_sessions"] == 0


def test_a_guest_is_compared_with_my_buttons():
    segs, days = _days(5)
    same = [_segment(0, _shortcut(1_000_000))]
    without, another = [_segment(0, [])], [_segment(0, _shortcut(1_000_000, ShortcutClass.COPY))]
    o = observe(segs, days, [same, without, another, []])
    assert (o["guest_sessions"], o["guest_sessions_with_a_known_button"]) == (3, 1)


def test_nothing_recorded_is_said_as_such():
    o = observe([], [])
    assert o["presses"] == 0 and o["buttons"] == [] and o["per_active_hour"] is None
