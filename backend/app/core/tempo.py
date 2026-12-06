"""
Owner Role: Role 1 (Backend Core)
Purpose: Rolling WPM "live" yang ikut menghitung kata PARSIAL.

Aggregator (Role 3) hanya menghitung kata yang sudah final, jadi WPM telat
sekitar 2-3 detik. Kelas ini memakai rumus dan ambang yang sama
(kata dalam 10 detik x 6; > 165 WPM bertahan >= 3 detik), tapi dengan input
kata final + kata parsial.
"""
from __future__ import annotations

from typing import Iterable, Optional, Tuple


class LiveTempo:
    def __init__(self, window_sec: float = 10.0, fast_wpm: float = 165.0, hold_sec: float = 3.0):
        self.window_sec = window_sec
        self.fast_wpm = fast_wpm
        self.hold_sec = hold_sec
        self.reset()

    def reset(self) -> None:
        self._fast_since: Optional[float] = None

    def update(self, now: float, word_end_times: Iterable[float]) -> Tuple[float, bool]:
        count = sum(1 for e in word_end_times if e >= now - self.window_sec)
        wpm = count * 60.0 / self.window_sec
        if wpm > self.fast_wpm:
            if self._fast_since is None:
                self._fast_since = now
        else:
            self._fast_since = None
        too_fast = self._fast_since is not None and now - self._fast_since >= self.hold_sec
        return wpm, too_fast
