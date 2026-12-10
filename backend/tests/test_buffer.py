"""
Owner Role: Role 1 (Backend Core)
Purpose: Unit test SlidingWindowBuffer dan TranscriptCommitter.
"""
import numpy as np
import pytest

from app.core.buffer_manager import SlidingWindowBuffer
from app.core.transcript import TranscriptCommitter
from app.utils.audio_utils import float32_to_pcm16_bytes, pcm16_bytes_to_float32

CHUNK = 4000  # 250 ms


def chunk(value=0.1):
    return np.full(CHUNK, value, dtype=np.float32)


def push_n(buf, n, speech=True):
    out = []
    for _ in range(n):
        out += buf.push(chunk(), speech)
    return out


def test_partial_every_half_second_then_window_full():
    segs = push_n(SlidingWindowBuffer(), 12)  # 3.0 s
    assert [s.is_final for s in segs] == [False] * 5 + [True]
    assert segs[-1].reason == "window_full"
    assert segs[-1].audio.size == 48000
    assert segs[-1].commit_until_sec == pytest.approx(2.75)


def test_overlap_is_preserved():
    buf = SlidingWindowBuffer()
    data = np.arange(22 * CHUNK, dtype=np.float32)
    finals = []
    for i in range(22):
        finals += [s for s in buf.push(data[i * CHUNK:(i + 1) * CHUNK], True) if s.is_final]
    a, b = finals[:2]
    assert b.start_sec == pytest.approx(a.end_sec - 0.5)
    np.testing.assert_array_equal(a.audio[-8000:], b.audio[:8000])


def test_vad_commit_resets_after_silence():
    buf = SlidingWindowBuffer()
    push_n(buf, 4)
    assert not any(s.is_final for s in push_n(buf, 2, speech=False))  # 0.5 s
    (seg,) = push_n(buf, 1, speech=False)  # 0.75 s
    assert seg.reason == "vad_commit" and seg.is_final
    assert buf.duration_sec == 0


def test_pure_silence_never_calls_asr_and_stays_small():
    buf = SlidingWindowBuffer()
    assert push_n(buf, 100, speech=False) == []
    assert buf.duration_sec <= 0.5
    seg = push_n(buf, 2)[0]
    assert seg.start_sec == pytest.approx(24.5)  # waktu absolut tetap benar


def test_flush():
    buf = SlidingWindowBuffer()
    assert buf.flush() == []
    push_n(buf, 3)
    (seg,) = buf.flush()
    assert seg.is_final and seg.audio.size == 3 * CHUNK
    assert buf.flush() == []


def test_committer_no_duplicate_across_overlap():
    buf = SlidingWindowBuffer()
    committer = TranscriptCommitter()
    first = push_n(buf, 12)[-1]
    committer.apply(first, [
        {"word": "satu", "start": 1.0, "end": 1.4},
        {"word": "dua", "start": 2.5, "end": 2.8},   # mid 2.65 < 2.75
        {"word": "tiga", "start": 2.8, "end": 3.0},  # di tepi, tunggu jendela berikut
    ])
    assert committer.committed_text == "satu dua"
    assert committer.partial_text == "tiga"
    (second,) = [s for s in push_n(buf, 10) if s.is_final]
    committer.apply(second, [  # relatif terhadap start 2.5
        {"word": "dua", "start": 0.0, "end": 0.3},
        {"word": "tiga", "start": 0.3, "end": 0.55},
    ])
    assert committer.committed_text == "satu dua tiga"


def test_pcm_roundtrip_and_validation():
    x = np.array([-1.0, 0.0, 0.5], dtype=np.float32)
    np.testing.assert_allclose(pcm16_bytes_to_float32(float32_to_pcm16_bytes(x)), x, atol=1e-4)
    with pytest.raises(ValueError):
        pcm16_bytes_to_float32(b"\x00")
