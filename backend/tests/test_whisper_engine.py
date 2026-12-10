from types import SimpleNamespace

import numpy as np
import pytest

from app.services.stream_b import factory
from app.services.stream_b.base import BaseASREngine, to_float32
from app.services.stream_b.whisper_engine import FasterWhisperEngine, WhisperEngine


class FakeModel:
    def __init__(self, words=None, no_speech_prob=0.1, avg_logprob=-0.2):
        self.calls = []
        self.words = words or [(" ehm,", 0.1, 0.4, 0.8), (" saya", 0.5, 0.8, 0.9)]
        self.no_speech_prob = no_speech_prob
        self.avg_logprob = avg_logprob

    def transcribe(self, audio, **options):
        self.calls.append(options)
        words = [SimpleNamespace(word=w, start=s, end=e, probability=p) for w, s, e, p in self.words]
        segment = SimpleNamespace(words=words, no_speech_prob=self.no_speech_prob,
                                  avg_logprob=self.avg_logprob)
        return iter([segment]), None


def tone(seconds=1.0):
    t = np.arange(int(16000 * seconds)) / 16000
    return (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def make(model=None, **kwargs):
    return WhisperEngine(model=model or FakeModel(), **kwargs)


def test_result_matches_team_contract():
    result = make().transcribe(tone(), 16000, "Ceritakan diri Anda")
    assert set(result) == {"text", "words", "latency_ms", "inference_time_ms"}
    assert result["latency_ms"] == result["inference_time_ms"]
    assert result["text"] == "ehm, saya"
    assert result["words"][0] == {"word": "ehm,", "start": 0.1, "end": 0.4, "confidence": 0.8}


def test_alias_name_used_by_stream_b2():
    assert FasterWhisperEngine is WhisperEngine
    assert issubclass(WhisperEngine, BaseASREngine)


def test_wrong_sample_rate_rejected():
    with pytest.raises(ValueError):
        make().transcribe(tone(), 8000)


def test_prd_parameters_sent_to_model():
    fake = FakeModel()
    make(fake).transcribe(tone(), 16000, "Apa itu Race Condition?")
    options = fake.calls[0]
    assert options["suppress_tokens"] == []
    assert options["word_timestamps"] is True
    assert options["language"] == "id"
    assert options["condition_on_previous_text"] is False
    assert "Race Condition" in options["initial_prompt"]
    assert "ehm" in options["initial_prompt"]


def test_prompt_without_question_still_has_filler_example():
    assert make().build_prompt("") == WhisperEngine.DEFAULT_FILLER_EXAMPLE


def test_prompt_can_be_disabled():
    fake = FakeModel()
    make(fake, use_prompt=False).transcribe(tone(), 16000, "x")
    assert fake.calls[0]["initial_prompt"] is None


def test_default_suppress_tokens_can_be_restored_for_experiment():
    fake = FakeModel()
    make(fake, suppress_tokens=[-1]).transcribe(tone())
    assert fake.calls[0]["suppress_tokens"] == [-1]


def test_silence_short_and_empty_are_skipped():
    fake = FakeModel()
    engine = make(fake)
    for audio in [np.zeros(16000, dtype=np.float32), tone(0.1), b"", np.array([], dtype=np.float32)]:
        result = engine.transcribe(audio)
        assert result["words"] == [] and result["text"] == ""
    assert fake.calls == []


def test_hallucinated_segment_dropped():
    engine = make(FakeModel(no_speech_prob=0.9, avg_logprob=-1.5))
    assert engine.transcribe(tone())["text"] == ""


def test_prompt_echo_dropped_but_short_real_speech_kept():
    example_words = WhisperEngine.DEFAULT_FILLER_EXAMPLE.replace(",", "").replace(".", "").split()
    echo = [(" " + w, i * 0.3, i * 0.3 + 0.2, 0.5) for i, w in enumerate(example_words)]
    assert make(FakeModel(words=echo)).transcribe(tone())["text"] == ""

    real = [(" umm", 0.0, 0.3, 0.9), (" jadi", 0.4, 0.6, 0.9), (" ehm", 0.7, 0.9, 0.9), (" saya", 1.0, 1.2, 0.9)]
    assert make(FakeModel(words=real)).transcribe(tone())["text"] == "umm jadi ehm saya"


def test_audio_conversion():
    pcm = np.array([0, 16384, -32768], dtype=np.int16)
    assert to_float32(pcm).tolist() == [0.0, 0.5, -1.0]
    assert to_float32(pcm.tobytes() + b"\x01").tolist() == [0.0, 0.5, -1.0]
    assert to_float32(np.ones((4, 2))).shape == (4,)


def test_gpu_failure_falls_back_to_cpu_only_in_auto_mode(monkeypatch):
    attempts = []

    def fake_create(self, device, compute_type):
        attempts.append((device, compute_type))
        if device == "cuda":
            raise RuntimeError("Could not load library libcudnn_ops.so")
        return FakeModel()

    monkeypatch.setattr(WhisperEngine, "_create_model", fake_create)
    monkeypatch.setattr(WhisperEngine, "_resolve_device", lambda self: "cuda")
    engine = WhisperEngine(device="auto")
    assert attempts == [("cuda", "int8_float16"), ("cpu", "int8")]
    assert engine.device == "cpu"

    with pytest.raises(RuntimeError):
        WhisperEngine(device="cuda")


class _DummyEngine(BaseASREngine):
    released = 0

    def __init__(self, tag="a"):
        self.tag = tag

    def transcribe(self, audio, sample_rate=16000, initial_prompt=""):
        return {}

    def release(self):
        type(self).released += 1


def test_factory_unknown_and_unimplemented_names():
    with pytest.raises(ValueError, match="tidak dikenal"):
        factory.get_asr_engine("gpt-asr")
    with pytest.raises(NotImplementedError, match="VoskEngine"):
        factory.get_asr_engine("vosk")
    factory.release_active_engine()


def test_role1_asr_adapter_and_set_context_wiring(monkeypatch):
    from app.core.asr_adapter import ASRRegistry

    fake = FakeModel()
    engine = WhisperEngine(model=fake)
    assert factory.create_engine is factory.get_asr_engine

    monkeypatch.setattr(factory, "create_engine", lambda name: engine)
    registry = ASRRegistry(allow_mock=False)
    loaded, _lock = registry.get("faster-whisper")
    assert loaded is engine

    # Idempotent load_model + Role 1 set_context() forwarded into initial_prompt
    loaded.load_model()
    loaded.set_context("Ceritakan proyek terbesar Anda")
    res = loaded.transcribe(tone())
    assert res["text"] == "ehm, saya"
    assert "proyek terbesar" in fake.calls[0]["initial_prompt"]


def test_stream_b2_engines_integrated_in_package():
    from app.services.stream_b.sherpa_engine import SherpaOnnxEngine
    from app.services.stream_b.wav2vec2_engine import Wav2Vec2Engine

    assert issubclass(Wav2Vec2Engine, BaseASREngine)
    assert issubclass(SherpaOnnxEngine, BaseASREngine)

    # Verify SherpaOnnxEngine token grouping & ASRResult contract with fake recognizer
    class _FakeSherpaRecognizer:
        def create_stream(self):
            return object()

        def is_ready(self, stream):
            return False

        def decode_stream(self, stream):
            pass

        def get_result_all(self, stream):
            return SimpleNamespace(
                text="saya pernah",
                tokens=["\u2581sa", "ya", "\u2581per", "nah"],
                timestamps=[0.1, 0.2, 0.5, 0.6],
            )

    class _Stream:
        def accept_waveform(self, sr, samples):
            pass

        def input_finished(self):
            pass

    rec = _FakeSherpaRecognizer()
    rec.create_stream = lambda: _Stream()
    sherpa = SherpaOnnxEngine(recognizer=rec)
    out = sherpa.transcribe(tone())
    assert out["text"] == "saya pernah"
    assert [w["word"] for w in out["words"]] == ["saya", "pernah"]
    assert set(out) == {"text", "words", "latency_ms", "inference_time_ms"}

    # Verify sherpa-onnx v2.0 leading-space & standalone-space boundary tokens
    space_words = sherpa._words_from_tokens(
        [" PER", "KAN", " ", "Y", "O", " SAYA"],
        [0.1, 0.2, 0.3, 0.34, 0.4, 0.7],
        1.0,
    )
    assert [w["word"] for w in space_words] == ["perkan", "yo", "saya"]


def test_factory_caches_and_releases_on_switch(monkeypatch):
    monkeypatch.setitem(factory._ENGINES, "dummy", ("dummy_mod", "_DummyEngine"))
    monkeypatch.setattr(factory, "_build", lambda key, **kw: _DummyEngine(**kw))
    _DummyEngine.released = 0
    first = factory.get_asr_engine("dummy", tag="a")
    assert factory.get_asr_engine("dummy", tag="a") is first
    assert _DummyEngine.released == 0
    second = factory.get_asr_engine("dummy", tag="b")
    assert second is not first and _DummyEngine.released == 1
    factory.release_active_engine()
    assert _DummyEngine.released == 2
