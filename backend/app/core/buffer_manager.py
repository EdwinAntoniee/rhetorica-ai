"""
Owner Role: Role 1 (Backend Core)
Purpose: SlidingWindowBuffer (jendela 3.0 s, overlap 0.5 s) dengan commit + reset
otomatis saat hening VAD mencapai 0.7 s.

Input: Chunk float32 16 kHz dan flag is_speech dari Stream A.
Output: AudioSegment untuk Stream B. is_final=False berarti transkrip masih parsial.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np


@dataclass
class AudioSegment:
    audio: np.ndarray
    start_sec: float  # posisi absolut sejak awal jawaban
    end_sec: float
    is_final: bool
    reason: str  # "partial" | "window_full" | "vad_commit" | "flush"
    # Kata dengan titik tengah < commit_until_sec boleh dikunci dari segmen ini
    commit_until_sec: float


class SlidingWindowBuffer:
    def __init__(
        self,
        sample_rate: int = 16000,
        window_sec: float = 3.0,
        overlap_sec: float = 0.5,
        partial_step_sec: float = 0.5,
        silence_reset_sec: float = 0.7,
        pre_roll_sec: float = 0.5,
    ) -> None:
        if not 0 <= overlap_sec < window_sec:
            raise ValueError("overlap harus >= 0 dan lebih kecil dari window")
        self.sample_rate = sample_rate
        self.window = int(window_sec * sample_rate)
        self.overlap = int(overlap_sec * sample_rate)
        self.step = int(partial_step_sec * sample_rate)
        self.silence_reset = int(silence_reset_sec * sample_rate)
        self.pre_roll = int(pre_roll_sec * sample_rate)
        self.reset()

    def reset(self) -> None:
        self._data = np.empty(0, dtype=np.float32)
        self._start = 0  # indeks sampel absolut dari self._data[0]
        self._silence = 0
        self._since_emit = 0
        self._has_new_speech = False  # ada suara yang belum difinalkan?

    @property
    def duration_sec(self) -> float:
        return self._data.size / self.sample_rate

    @property
    def silence_sec(self) -> float:
        return self._silence / self.sample_rate

    def push(self, chunk: np.ndarray, is_speech: bool) -> List[AudioSegment]:
        chunk = np.asarray(chunk, dtype=np.float32)
        if chunk.size == 0:
            return []
        self._data = np.concatenate([self._data, chunk])
        self._since_emit += chunk.size

        if is_speech:
            self._silence = 0
            self._has_new_speech = True
        else:
            self._silence += chunk.size

        # Belum ada suara baru: simpan pre-roll pendek saja, ASR tidak dipanggil
        # (menghemat komputasi dan mencegah halusinasi pada audio hening).
        if not self._has_new_speech:
            self._drop_front(self._data.size - self.pre_roll)
            self._since_emit = 0
            return []

        # VAD-triggered commit: finalkan semua, lalu mulai bersih
        if self._silence >= self.silence_reset:
            return self._finalize_all("vad_commit")

        segments: List[AudioSegment] = []
        while self._data.size >= self.window:
            end = self._start + self.window
            segments.append(
                self._segment(
                    self.window,
                    is_final=True,
                    reason="window_full",
                    # Batas commit di tengah overlap supaya kata tidak dobel
                    commit_until=end - self.overlap // 2,
                )
            )
            self._drop_front(self.window - self.overlap)
            self._since_emit = 0

        if not segments and self._since_emit >= self.step:
            segments.append(
                self._segment(self._data.size, False, "partial", commit_until=self._start)
            )
            self._since_emit = 0
        return segments

    def flush(self) -> List[AudioSegment]:
        """Dipanggil saat user menekan 'Selesai Menjawab'."""
        if not self._has_new_speech or self._data.size == 0:
            self._drop_front(self._data.size)
            return []
        return self._finalize_all("flush")

    def _finalize_all(self, reason: str) -> List[AudioSegment]:
        n = self._data.size
        segment = self._segment(n, True, reason, commit_until=self._start + n)
        self._drop_front(n)
        self._silence = 0
        self._since_emit = 0
        self._has_new_speech = False
        return [segment]

    def _segment(self, n: int, is_final: bool, reason: str, commit_until: int) -> AudioSegment:
        sr = self.sample_rate
        return AudioSegment(
            audio=self._data[:n].copy(),
            start_sec=self._start / sr,
            end_sec=(self._start + n) / sr,
            is_final=is_final,
            reason=reason,
            commit_until_sec=commit_until / sr,
        )

    def _drop_front(self, n: int) -> None:
        if n <= 0:
            return
        self._data = self._data[n:]
        self._start += n
