from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from acoustic_analyzer import AcousticAnalyzer, AcousticConfig, AcousticFrameResult, PauseSegment
from aggregator import AggregatorConfig, RhetoricAggregator


def _make_pcm_tone(freq_hz: float, duration_sec: float = 0.25, sr: int = 16000) -> bytes:
    t = np.arange(int(duration_sec * sr)) / float(sr)
    wave = 0.25 * np.sin(2.0 * np.pi * freq_hz * t)
    return (wave * 32767.0).astype("<i2").tobytes()


def _make_pcm_silence(duration_sec: float = 0.25, sr: int = 16000) -> bytes:
    return np.zeros(int(duration_sec * sr), dtype="<i2").tobytes()


def test_silence_state_machine_and_vad_commit() -> None:
    """Menguji akumulasi durasi diam, trigger commit >= 0.7s, dan penutupan jeda."""
    analyzer = AcousticAnalyzer(AcousticConfig(vad_commit_silence_sec=0.7))
    silence_chunk = _make_pcm_silence(0.25)

    r1 = analyzer.process_chunk(silence_chunk, timestamp_sec=0.25)
    assert not r1.is_speech
    assert r1.silence_duration_sec == 0.25
    assert not r1.vad_triggered_commit

    r2 = analyzer.process_chunk(silence_chunk, timestamp_sec=0.50)
    assert r2.silence_duration_sec == 0.50
    assert not r2.vad_triggered_commit

    r3 = analyzer.process_chunk(silence_chunk, timestamp_sec=0.75)
    assert r3.silence_duration_sec == 0.75
    assert r3.vad_triggered_commit is True

    # Chunk hening berikutnya tidak memicu commit ganda di segmen diam yang sama
    r4 = analyzer.process_chunk(silence_chunk, timestamp_sec=1.00)
    assert r4.silence_duration_sec == 1.00
    assert r4.vad_triggered_commit is False


def test_monotone_vs_expressive_pitch() -> None:
    """Menguji deteksi intonasi monoton (std F0 < 15 Hz) vs bervariasi."""
    # 1. Nada datar (150 Hz terus-menerus)
    mono_analyzer = AcousticAnalyzer()
    last_mono = None
    for step in range(1, 13):  # 3.0 detik (12 chunk @ 250 ms)
        last_mono = mono_analyzer.process_chunk(
            _make_pcm_tone(150.0, 0.25), timestamp_sec=step * 0.25
        )
    assert last_mono is not None
    assert last_mono.f0_std_5s_hz is not None
    assert last_mono.f0_std_5s_hz < 15.0
    assert last_mono.is_monotone is True

    # 2. Nada bervariasi (120 Hz -> 210 Hz)
    expr_analyzer = AcousticAnalyzer()
    freqs = [120.0, 185.0, 135.0, 210.0] * 3
    last_expr = None
    for step, f in enumerate(freqs, start=1):
        last_expr = expr_analyzer.process_chunk(
            _make_pcm_tone(f, 0.25), timestamp_sec=step * 0.25
        )
    assert last_expr is not None
    assert last_expr.f0_std_5s_hz is not None
    assert last_expr.f0_std_5s_hz >= 15.0
    assert last_expr.is_monotone is False


def test_context_aware_filler_and_normalization() -> None:
    """Menguji pengecualian kalimat aman vs filler non-lexical, lexical, dan vokal panjang."""
    agg = RhetoricAggregator(AggregatorConfig(fillers_path="fillers_id.json"))

    words: List[Dict[str, Any]] = [
        # Kalimat aman (tidak boleh terdeteksi sebagai filler)
        {"word": "Saya", "start": 0.10, "end": 0.30},
        {"word": "jadi", "start": 0.32, "end": 0.55},
        {"word": "ketua", "start": 0.57, "end": 0.85},
        {"word": "panitia.", "start": 0.88, "end": 1.25},
        # Jeda panjang + gumaman + filler lexical ragu
        {"word": "aaaaaaaaaa", "start": 2.00, "end": 2.45},
        {"word": "jadi", "start": 2.50, "end": 2.75},
        {"word": "kayaaaaak", "start": 2.80, "end": 3.20},
        {"word": "apa", "start": 3.25, "end": 3.45},
        {"word": "namanya", "start": 3.47, "end": 3.85},
        {"word": "anu.", "start": 3.90, "end": 4.20},
    ]

    frame = AcousticFrameResult(
        timestamp_sec=4.25,
        chunk_duration_sec=0.25,
        is_speech=False,
        speech_probability=0.01,
        silence_duration_sec=0.05,
        speech_duration_sec=0.0,
        vad_triggered_commit=False,
        pitch_f0_hz=150.0,
        f0_std_5s_hz=22.0,
        intensity_db=65.0,
        is_monotone=False,
        completed_pauses=[
            PauseSegment(start_sec=1.25, end_sec=2.00, duration_sec=0.75, committed_by_vad=True)
        ],
    )

    update = agg.step(acoustic_frame=frame, new_words=words)
    payload = update.to_dict()

    # Kata "jadi" pertama (@0.32s) harus aman (is_filler == False)
    first_jadi = next(w for w in payload["words"] if w["start_sec"] == 0.32)
    assert first_jadi["is_filler"] is False

    # Filler terkonfirmasi harus mencakup: aa, jadi (@2.50s), kayak, apa namanya, anu
    canonicals = [f["canonical"] for f in payload["fillers"]]
    assert "aa" in canonicals
    assert "jadi" in canonicals
    assert "kayak" in canonicals
    assert "apa namanya" in canonicals
    assert "anu" in canonicals
    assert len(payload["fillers"]) == 5


def test_rolling_wpm_and_pause_classification() -> None:
    """Menguji peringatan Rolling WPM (>165 WPM >= 3s) dan klasifikasi stumble vs rhetorical pause."""
    agg = RhetoricAggregator(AggregatorConfig(fillers_path="fillers_id.json"))

    # 30 kata rapat (~0.22s per kata) dari 0.5s sampai ~7.0s -> Rolling WPM = 180.0 (> 165)
    fast_words = [
        {"word": f"kata{i}", "start": 0.5 + i * 0.22, "end": 0.68 + i * 0.22}
        for i in range(30)
    ]
    fast_words[14]["word"] = "selesai."

    # Jeda 0.75s tepat setelah kata ke-14 ("selesai.") -> rhetorical_pause
    rhetorical_start = fast_words[14]["end"]
    rhetorical_end = rhetorical_start + 0.75

    # Jeda 0.80s di tengah kalimat (kata ke-22) -> stumble_pause
    stumble_start = fast_words[22]["end"]
    stumble_end = stumble_start + 0.80

    # Jalan per 0.5s dari 6.0s sampai 10.0s (durasi 4.0s > 3.0s)
    timestamps = [6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 10.5]
    update = None

    for idx, ts in enumerate(timestamps):
        pauses = []
        if idx == 0:
            pauses.append(
                PauseSegment(
                    start_sec=rhetorical_start,
                    end_sec=rhetorical_end,
                    duration_sec=0.75,
                    committed_by_vad=True,
                )
            )
            pauses.append(
                PauseSegment(
                    start_sec=stumble_start,
                    end_sec=stumble_end,
                    duration_sec=0.80,
                    committed_by_vad=True,
                )
            )

        frame = AcousticFrameResult(
            timestamp_sec=ts,
            chunk_duration_sec=0.25,
            is_speech=True,
            speech_probability=0.95,
            silence_duration_sec=0.0,
            speech_duration_sec=0.5,
            vad_triggered_commit=False,
            pitch_f0_hz=160.0,
            f0_std_5s_hz=25.0,
            intensity_db=70.0,
            is_monotone=False,
            completed_pauses=pauses,
        )
        update = agg.step(
            acoustic_frame=frame,
            new_words=fast_words if idx == 0 else None,
        )

    assert update is not None
    assert update.rolling_wpm > 165.0
    assert update.is_fast_wpm is True
    assert any("165 WPM" in w for w in update.active_warnings)

    pause_types = [p.pause_type for p in update.recent_pauses]
    assert "stumble_pause" in pause_types


def run_wav_e2e_demo(wav_filename: str = "tes_suara.wav") -> None:
    """Demo gabungan Stream A + Aggregator memakai file .wav lokal jika tersedia."""
    wav_path = Path(wav_filename)
    if not wav_path.exists():
        print(f"[SKIP] File '{wav_filename}' tidak ditemukan di folder kerja.")
        return

    import soundfile as sf

    data, sr = sf.read(str(wav_path), dtype="float32")
    if data.ndim > 1:
        data = np.mean(data, axis=-1)
    if sr != 16000:
        from scipy.signal import resample

        data = resample(data, int(round(len(data) * 16000 / sr))).astype(np.float32)
        sr = 16000

    analyzer = AcousticAnalyzer(AcousticConfig(sample_rate=sr))
    agg = RhetoricAggregator(AggregatorConfig(fillers_path="fillers_id.json"))

    simulated_words: List[Dict[str, Any]] = [
        {"word": "Perkenalkan,", "start": 2.00, "end": 2.65},
        {"word": "nama", "start": 2.75, "end": 3.05},
        {"word": "saya", "start": 3.10, "end": 3.40},
        {"word": "Yosuke.", "start": 3.45, "end": 4.15},

        {"word": "Saya", "start": 4.65, "end": 5.00},
        {"word": "terbiasa", "start": 5.05, "end": 5.60},
        {"word": "membangun", "start": 5.65, "end": 6.15},
        {"word": "sistem", "start": 6.20, "end": 6.60},
        {"word": "backend", "start": 6.65, "end": 7.20},
        {"word": "dan", "start": 7.25, "end": 7.45},
        {"word": "pengolahan", "start": 7.50, "end": 8.10},
        {"word": "sinyal", "start": 8.15, "end": 8.55},
        {"word": "audio.", "start": 8.60, "end": 9.20},

        {"word": "Ehm,", "start": 9.85, "end": 10.30},
        {"word": "jadi", "start": 10.60, "end": 10.95},
        {"word": "kemarin", "start": 11.00, "end": 11.45},
        {"word": "saya", "start": 11.50, "end": 11.75},
        {"word": "mengerjakan", "start": 11.80, "end": 12.40},
        {"word": "proyek", "start": 12.45, "end": 12.85},
        {"word": "speech", "start": 12.90, "end": 13.25},
        {"word": "recognition.", "start": 13.30, "end": 14.10},

        {"word": "Lalu", "start": 14.65, "end": 15.00},
        {"word": "mengekstrak", "start": 15.05, "end": 15.70},
        {"word": "fitur", "start": 15.75, "end": 16.10},
        {"word": "suara", "start": 16.15, "end": 16.50},
        {"word": "dan", "start": 16.55, "end": 16.75},
        {"word": "jeda", "start": 16.80, "end": 17.15},
        {"word": "secara", "start": 17.20, "end": 17.60},
        {"word": "real-time.", "start": 17.65, "end": 18.25},
    ]

    chunk_sz = int(0.25 * sr)
    word_cursor = 0
    for idx in range(0, len(data), chunk_sz):
        chunk = data[idx : idx + chunk_sz]
        ts = min(len(data), idx + chunk.size) / float(sr)
        frame = analyzer.process_chunk(chunk, timestamp_sec=ts)

        batch_words = []
        while word_cursor < len(simulated_words) and simulated_words[word_cursor]["end"] <= ts:
            batch_words.append(simulated_words[word_cursor])
            word_cursor += 1

        agg.step(acoustic_frame=frame, new_words=batch_words or None)

    print("\n=== E2E WAV DEMO FINAL REPORT ===")
    print(json.dumps(agg.build_final_report(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    test_silence_state_machine_and_vad_commit()
    print("[PASS] test_silence_state_machine_and_vad_commit")

    test_monotone_vs_expressive_pitch()
    print("[PASS] test_monotone_vs_expressive_pitch")

    test_context_aware_filler_and_normalization()
    print("[PASS] test_context_aware_filler_and_normalization")

    test_rolling_wpm_and_pause_classification()
    print("[PASS] test_rolling_wpm_and_pause_classification")

    run_wav_e2e_demo("tes_suara.wav")