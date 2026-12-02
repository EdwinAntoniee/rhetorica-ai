from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
import sys
import time
from typing import Any, Deque, List, Optional, Tuple, Union

import numpy as np

try:
    import parselmouth

    _HAS_PARSELMOUTH = True
except ImportError:
    _HAS_PARSELMOUTH = False

try:
    from silero_vad import load_silero_vad

    _HAS_SILERO_VAD = True
except ImportError:
    _HAS_SILERO_VAD = False

try:
    import soundfile as sf

    _HAS_SOUNDFILE = True
except ImportError:
    _HAS_SOUNDFILE = False


@dataclass
class AcousticConfig:
    sample_rate: int = 16000
    vad_threshold: float = 0.5
    vad_frame_samples: int = 512  # 32 ms @ 16 kHz (standar Silero VAD)
    vad_commit_silence_sec: float = 0.7  # memicu VAD-triggered commit
    min_recorded_pause_sec: float = 0.15  # jeda >= 0.15s dicatat ke riwayat jeda
    pitch_window_sec: float = 5.0  # jendela analisis pitch F0
    f0_floor_hz: float = 65.0
    f0_ceiling_hz: float = 500.0
    monotone_f0_std_threshold_hz: float = 15.0  # sigma(F0) < 15 Hz -> monoton
    min_voiced_frames_for_monotone: int = 8


@dataclass
class PauseSegment:
    start_sec: float
    end_sec: float
    duration_sec: float
    committed_by_vad: bool = False


@dataclass
class AcousticFrameResult:
    timestamp_sec: float
    chunk_duration_sec: float
    is_speech: bool
    speech_probability: float
    silence_duration_sec: float
    speech_duration_sec: float
    vad_triggered_commit: bool
    pitch_f0_hz: Optional[float]
    f0_std_5s_hz: Optional[float]
    intensity_db: Optional[float]
    is_monotone: bool
    completed_pauses: List[PauseSegment] = field(default_factory=list)
    processing_time_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_sec": round(self.timestamp_sec, 4),
            "chunk_duration_sec": round(self.chunk_duration_sec, 4),
            "is_speech": self.is_speech,
            "speech_probability": round(self.speech_probability, 4),
            "silence_duration_sec": round(self.silence_duration_sec, 4),
            "speech_duration_sec": round(self.speech_duration_sec, 4),
            "vad_triggered_commit": self.vad_triggered_commit,
            "pitch_f0_hz": round(self.pitch_f0_hz, 2) if self.pitch_f0_hz is not None else None,
            "f0_std_5s_hz": round(self.f0_std_5s_hz, 2) if self.f0_std_5s_hz is not None else None,
            "intensity_db": round(self.intensity_db, 2) if self.intensity_db is not None else None,
            "is_monotone": self.is_monotone,
            "completed_pauses": [
                {
                    "start_sec": round(p.start_sec, 4),
                    "end_sec": round(p.end_sec, 4),
                    "duration_sec": round(p.duration_sec, 4),
                    "committed_by_vad": p.committed_by_vad,
                }
                for p in self.completed_pauses
            ],
            "processing_time_ms": round(self.processing_time_ms, 2),
        }


class AcousticAnalyzer:
    """
    Stream A: Acoustic & Prosody Engine.
    - Deteksi suara vs hening memakai Silero VAD (dengan fallback energi bila modul opsional absen)
    - Silence State Machine untuk durasi jeda & sinyal VAD-triggered commit (> 0.7s)
    - Ekstraksi pitch (F0) & intensitas memakai Praat-Parselmouth untuk deteksi monoton
    """

    def __init__(self, config: Optional[AcousticConfig] = None) -> None:
        self.config = config or AcousticConfig()
        self._vad_model = None
        self._using_silero = False

        if _HAS_SILERO_VAD:
            try:
                self._vad_model = load_silero_vad(onnx=True)
                self._using_silero = True
            except Exception:
                try:
                    self._vad_model = load_silero_vad(onnx=False)
                    self._using_silero = True
                except Exception:
                    self._vad_model = None
                    self._using_silero = False

        self.reset()

    def reset(self) -> None:
        """Mereset state sesi analisis akustik."""
        self._cursor_sec: float = 0.0
        self._in_silence: bool = False
        self._silence_start_sec: Optional[float] = None
        self._silence_duration_sec: float = 0.0
        self._speech_duration_sec: float = 0.0
        self._commit_emitted_for_current_silence: bool = False

        self._pause_history: List[PauseSegment] = []
        self._pitch_history: Deque[Tuple[float, float]] = deque()
        max_audio_samples = int(self.config.pitch_window_sec * self.config.sample_rate)
        self._audio_history: Deque[Tuple[float, np.ndarray]] = deque()
        self._audio_history_samples: int = 0
        self._max_audio_samples: int = max(max_audio_samples, self.config.sample_rate)

    @property
    def pause_history(self) -> List[PauseSegment]:
        return list(self._pause_history)

    def _decode_audio_to_float32(
        self, audio_chunk: Union[bytes, bytearray, np.ndarray]
    ) -> np.ndarray:
        """Mengonversi chunk 16-bit PCM mono (bytes/ndarray) menjadi float32 ternormalisasi [-1.0, 1.0]."""
        if isinstance(audio_chunk, (bytes, bytearray)):
            pcm_int16 = np.frombuffer(audio_chunk, dtype="<i2")
            return pcm_int16.astype(np.float32) / 32768.0

        arr = np.asarray(audio_chunk)
        if arr.ndim > 1:
            arr = np.mean(arr, axis=-1)

        if np.issubdtype(arr.dtype, np.integer):
            max_val = float(np.iinfo(arr.dtype).max)
            return arr.astype(np.float32) / max_val

        return arr.astype(np.float32)

    def _predict_speech_prob(self, samples: np.ndarray) -> float:
        """Menghitung probabilitas suara (0.0 - 1.0) untuk chunk audio."""
        if samples.size == 0:
            return 0.0

        if self._using_silero and self._vad_model is not None:
            frame_sz = self.config.vad_frame_samples
            probs: List[float] = []

            for start in range(0, samples.size, frame_sz):
                frame = samples[start : start + frame_sz]
                if frame.size < frame_sz:
                    frame = np.pad(frame, (0, frame_sz - frame.size), mode="constant")

                inp = frame.reshape(1, -1).astype(np.float32)
                try:
                    import torch

                    out = self._vad_model(torch.from_numpy(inp), self.config.sample_rate)
                    prob = float(out.item())
                except Exception:
                    out = self._vad_model(inp, self.config.sample_rate)
                    prob = float(np.asarray(out).squeeze())
                probs.append(prob)

            return float(np.mean(probs)) if probs else 0.0

        rms = float(np.sqrt(np.mean(np.square(samples))))
        return min(1.0, max(0.0, (rms - 0.01) / 0.05))

    def _append_audio_window(self, end_ts: float, samples: np.ndarray) -> np.ndarray:
        """Menyimpan jendela audio terbaru (default 5 detik) dan mengembalikan array 1D."""
        self._audio_history.append((end_ts, samples))
        self._audio_history_samples += int(samples.size)

        while self._audio_history_samples > self._max_audio_samples and len(self._audio_history) > 1:
            _, old_chunk = self._audio_history.popleft()
            self._audio_history_samples -= int(old_chunk.size)

        if not self._audio_history:
            return samples
        return np.concatenate([chunk for _, chunk in self._audio_history])

    def _extract_prosody(
        self, chunk_samples: np.ndarray, window_samples: np.ndarray, timestamp_sec: float
    ) -> Tuple[Optional[float], Optional[float], Optional[float], bool]:
        """
        Mengekstrak pitch F0 (Hz), standar deviasi F0 dalam 5 detik, dan intensitas (dB)
        menggunakan Praat-Parselmouth.
        """
        if not _HAS_PARSELMOUTH or window_samples.size < int(0.1 * self.config.sample_rate):
            return None, None, None, False

        sr = self.config.sample_rate
        pitch_hz: Optional[float] = None
        intensity_db: Optional[float] = None

        try:
            chunk_snd = parselmouth.Sound(chunk_samples.astype(np.float64), sampling_frequency=sr)
            intensity = chunk_snd.to_intensity(minimum_pitch=self.config.f0_floor_hz)
            if intensity.values.size > 0:
                valid_db = intensity.values[np.isfinite(intensity.values)]
                if valid_db.size > 0:
                    val_db = float(np.mean(valid_db))
                    # Abaikan nilai floor hening ekstrem (-300 dB) saat tidak ada energi suara
                    intensity_db = val_db if val_db > -100.0 else None

            win_snd = parselmouth.Sound(window_samples.astype(np.float64), sampling_frequency=sr)
            pitch = win_snd.to_pitch(
                pitch_floor=self.config.f0_floor_hz,
                pitch_ceiling=self.config.f0_ceiling_hz,
            )
            f0_values = pitch.selected_array["frequency"]
            voiced_f0 = f0_values[
                (f0_values >= self.config.f0_floor_hz) & (f0_values <= self.config.f0_ceiling_hz)
            ]

            if voiced_f0.size > 0 and intensity_db is not None:
                pitch_hz = float(voiced_f0[-1])
                self._pitch_history.append((timestamp_sec, pitch_hz))
        except Exception:
            return None, None, intensity_db, False

        cutoff = timestamp_sec - self.config.pitch_window_sec
        while self._pitch_history and self._pitch_history[0][0] < cutoff:
            self._pitch_history.popleft()

        f0_std_5s: Optional[float] = None
        is_monotone = False

        if len(self._pitch_history) >= self.config.min_voiced_frames_for_monotone:
            recent_f0 = np.array([val for _, val in self._pitch_history], dtype=np.float64)
            f0_std_5s = float(np.std(recent_f0))
            if f0_std_5s < self.config.monotone_f0_std_threshold_hz:
                is_monotone = True

        return pitch_hz, f0_std_5s, intensity_db, is_monotone

    def process_chunk(
        self,
        audio_chunk: Union[bytes, bytearray, np.ndarray],
        timestamp_sec: Optional[float] = None,
    ) -> AcousticFrameResult:
        """
        Memproses satu chunk audio (misalnya 250 ms, 16 kHz, 16-bit PCM mono)
        dan mengembalikan hasil deteksi suara/hening, state jeda, serta prosodi.
        """
        t0 = time.perf_counter()
        samples = self._decode_audio_to_float32(audio_chunk)
        chunk_dur = float(samples.size) / float(self.config.sample_rate)

        if timestamp_sec is None:
            start_ts = self._cursor_sec
            end_ts = start_ts + chunk_dur
        else:
            end_ts = float(timestamp_sec)
            start_ts = max(0.0, end_ts - chunk_dur)

        self._cursor_sec = end_ts

        speech_prob = self._predict_speech_prob(samples)
        is_speech = speech_prob >= self.config.vad_threshold

        completed_pauses: List[PauseSegment] = []
        vad_triggered_commit = False

        if is_speech:
            if self._in_silence and self._silence_start_sec is not None:
                pause_dur = max(0.0, start_ts - self._silence_start_sec)
                if pause_dur >= self.config.min_recorded_pause_sec:
                    seg = PauseSegment(
                        start_sec=self._silence_start_sec,
                        end_sec=start_ts,
                        duration_sec=pause_dur,
                        committed_by_vad=self._commit_emitted_for_current_silence,
                    )
                    completed_pauses.append(seg)
                    self._pause_history.append(seg)

            self._in_silence = False
            self._silence_start_sec = None
            self._silence_duration_sec = 0.0
            self._commit_emitted_for_current_silence = False
            self._speech_duration_sec += chunk_dur
        else:
            if not self._in_silence:
                self._in_silence = True
                self._silence_start_sec = start_ts
                self._commit_emitted_for_current_silence = False

            self._speech_duration_sec = 0.0
            silence_start = self._silence_start_sec if self._silence_start_sec is not None else start_ts
            self._silence_duration_sec = max(0.0, end_ts - silence_start)

            if (
                self._silence_duration_sec >= self.config.vad_commit_silence_sec
                and not self._commit_emitted_for_current_silence
            ):
                vad_triggered_commit = True
                self._commit_emitted_for_current_silence = True

        window_samples = self._append_audio_window(end_ts, samples)
        pitch_hz, f0_std_5s, intensity_db, is_monotone = self._extract_prosody(
            chunk_samples=samples,
            window_samples=window_samples,
            timestamp_sec=end_ts,
        )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return AcousticFrameResult(
            timestamp_sec=end_ts,
            chunk_duration_sec=chunk_dur,
            is_speech=is_speech,
            speech_probability=speech_prob,
            silence_duration_sec=self._silence_duration_sec,
            speech_duration_sec=self._speech_duration_sec,
            vad_triggered_commit=vad_triggered_commit,
            pitch_f0_hz=pitch_hz,
            f0_std_5s_hz=f0_std_5s,
            intensity_db=intensity_db,
            is_monotone=is_monotone,
            completed_pauses=completed_pauses,
            processing_time_ms=elapsed_ms,
        )


def _run_wav_test(wav_path: Path) -> None:
    if not _HAS_SOUNDFILE:
        print("soundfile belum terpasang; install dengan: pip install soundfile")
        return

    data, sr = sf.read(str(wav_path), dtype="float32")
    if data.ndim > 1:
        data = np.mean(data, axis=-1)

    if sr != 16000:
        from scipy.signal import resample

        target_len = int(round(len(data) * 16000 / sr))
        data = resample(data, target_len).astype(np.float32)
        sr = 16000

    analyzer = AcousticAnalyzer(AcousticConfig(sample_rate=sr))
    chunk_sz = int(0.25 * sr)

    for idx in range(0, len(data), chunk_sz):
        chunk = data[idx : idx + chunk_sz]
        ts = min(len(data), idx + chunk.size) / float(sr)
        res = analyzer.process_chunk(chunk, timestamp_sec=ts)
        print(f"@{res.timestamp_sec:5.2f}s:", res.to_dict())


def _run_synthetic_test() -> None:
    sr = 16000
    chunk_samples = int(0.25 * sr)
    analyzer = AcousticAnalyzer()

    # Fase 1: hening 1.0s (4 chunk) -> memicu vad_triggered_commit pada >= 0.70s
    silent_bytes = np.zeros(chunk_samples, dtype="<i2").tobytes()
    for step in range(1, 5):
        ts = step * 0.25
        res = analyzer.process_chunk(silent_bytes, timestamp_sec=ts)
        print(f"Silence @{res.timestamp_sec:.2f}s:", res.to_dict())

    # Fase 2: masuk sinyal bernada -> menutup jeda hening dan mencatat completed_pauses
    t = np.arange(chunk_samples) / sr
    for step, freq in enumerate([145.0, 185.0], start=5):
        ts = step * 0.25
        wave = 0.25 * np.sin(2 * np.pi * freq * t)
        pcm_bytes = (wave * 32767).astype("<i2").tobytes()
        res = analyzer.process_chunk(pcm_bytes, timestamp_sec=ts)
        print(f"Tone    @{res.timestamp_sec:.2f}s:", res.to_dict())


if __name__ == "__main__":
    if len(sys.argv) > 1:
        _run_wav_test(Path(sys.argv[1]))
    else:
        _run_synthetic_test()