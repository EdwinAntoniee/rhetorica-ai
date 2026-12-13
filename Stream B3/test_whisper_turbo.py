"""Unit tests for Stream B3 (WhisperLargeTurboEngine & evaluation metrics)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from evaluate_turbo import FillerLexicon, compute_wer_pct, filler_prf1, word_errors
from whisper_turbo_engine import BaseASREngine, WhisperLargeTurboEngine


class _FakeModel:
    def __init__(self, compression_ratio: float = 1.2):
        self.calls = []
        self.compression_ratio = compression_ratio

    def transcribe(self, audio, **options):
        self.calls.append(options)
        words = [
            SimpleNamespace(word=" Ehm,", start=0.1, end=0.4, probability=0.85),
            SimpleNamespace(word=" jadi", start=0.5, end=0.8, probability=0.92),
            SimpleNamespace(word=" backend", start=0.9, end=1.3, probability=0.96),
        ]
        seg = SimpleNamespace(
            words=words,
            no_speech_prob=0.05,
            avg_logprob=-0.15,
            compression_ratio=self.compression_ratio,
        )
        return iter([seg]), None


def _tone(seconds: float = 1.0) -> np.ndarray:
    t = np.arange(int(16000 * seconds)) / 16000.0
    return (0.2 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)


def test_turbo_defaults_and_contract():
    fake = _FakeModel()
    engine = WhisperLargeTurboEngine(model=fake)
    assert issubclass(WhisperLargeTurboEngine, BaseASREngine)
    assert engine.name == "faster-whisper-turbo"
    assert engine.model_size == "large-v3-turbo"
    assert engine.beam_size == 1
    assert engine.suppress_tokens == []

    engine.set_context("Jelaskan sistem backend")
    res = engine.transcribe(_tone(), 16000)
    assert set(res) == {"text", "words", "latency_ms", "inference_time_ms"}
    assert res["text"] == "Ehm, jadi backend"
    assert fake.calls[0]["beam_size"] == 1
    assert fake.calls[0]["suppress_tokens"] == []
    assert fake.calls[0]["no_repeat_ngram_size"] == 3
    assert fake.calls[0]["compression_ratio_threshold"] == 2.4
    assert "sistem backend" in fake.calls[0]["initial_prompt"]


def test_repetition_hallucination_segment_dropped():
    loop_model = _FakeModel(compression_ratio=3.5)
    engine = WhisperLargeTurboEngine(model=loop_model)
    res = engine.transcribe(_tone(), 16000)
    assert res["words"] == []
    assert res["text"] == ""


def test_wer_and_filler_metrics():
    err, n_ref = word_errors("Perkenalkan, nama saya Yosuke.", "perkenalkan nama saya yusuke")
    assert (err, n_ref) == (1, 4)
    assert compute_wer_pct(err, n_ref) == 25.0

    fillers_path = Path(__file__).resolve().parent.parent / "Stream A" / "fillers_id.json"
    lexicon = FillerLexicon(json.loads(fillers_path.read_text(encoding="utf-8")))
    gt = lexicon.canonicalize(["ehm", "jadi"])
    pred = lexicon.extract("Ehm, jadi kemarin saya mengerjakan proyek.")
    prec, rec, f1, tp, n_pred, n_gt = filler_prf1(gt, pred)
    assert (tp, n_pred, n_gt) == (2, 2, 2)
    assert (prec, rec, f1) == (100.0, 100.0, 100.0)
