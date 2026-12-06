"""
Owner Role: Role 1 (Backend Core)
Purpose: Unit test LiveTempo (WPM live dengan kata parsial).
"""
from app.core.tempo import LiveTempo


def test_wpm_formula_matches_prd():
    t = LiveTempo()
    wpm, fast = t.update(10.0, [float(i) for i in range(1, 11)])  # 10 kata / 10 s
    assert wpm == 60.0 and not fast


def test_old_words_leave_window():
    wpm, _ = LiveTempo().update(30.0, [1.0, 2.0, 25.0])
    assert wpm == 6.0


def test_too_fast_only_after_3_seconds():
    t = LiveTempo()
    ends = [i * 0.3 for i in range(1, 40)]  # ~200 WPM
    _, f1 = t.update(5.0, ends)
    _, f2 = t.update(7.9, ends)
    _, f3 = t.update(8.1, ends)
    assert (f1, f2, f3) == (False, False, True)


def test_recovers_when_speed_drops():
    t = LiveTempo()
    fast = [i * 0.3 for i in range(1, 40)]
    t.update(5.0, fast); t.update(8.5, fast)
    _, f = t.update(30.0, [29.0])
    assert f is False
