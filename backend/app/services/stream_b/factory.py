import importlib
import threading
from typing import Dict, Optional, Tuple

from .base import BaseASREngine

_ENGINES: Dict[str, Tuple[str, str]] = {
    "faster-whisper": ("whisper_engine", "WhisperEngine"),
    "wav2vec2": ("wav2vec2_engine", "Wav2Vec2Engine"),
    "vosk": ("vosk_engine", "VoskEngine"),
    "sherpa": ("sherpa_engine", "SherpaOnnxEngine"),
}
_ALIASES = {
    "whisper": "faster-whisper",
    "fasterwhisper": "faster-whisper",
    "wav2vec": "wav2vec2",
    "wav2vec 2.0": "wav2vec2",
    "sherpa-onnx": "sherpa",
    "zipformer": "sherpa",
}

_lock = threading.Lock()
_active_key: Optional[Tuple] = None
_active_engine: Optional[BaseASREngine] = None


def available_engines():
    return sorted(_ENGINES)


def register_engine(name: str, module: str, class_name: str) -> None:
    _ENGINES[name.lower().strip()] = (module, class_name)


def _canonical(name: str) -> str:
    key = (name or "").lower().strip()
    key = _ALIASES.get(key, key)
    if key not in _ENGINES:
        raise ValueError(
            f"Engine ASR tidak dikenal: '{name}'. Pilihan: {', '.join(available_engines())}."
        )
    return key


def _build(key: str, **kwargs) -> BaseASREngine:
    module_name, class_name = _ENGINES[key]
    package = __package__ or "app.services.stream_b"
    try:
        module = importlib.import_module(f"{package}.{module_name}")
    except ImportError as error:
        raise ImportError(
            f"Engine '{key}' butuh modul {module_name}.py dan library-nya terpasang: {error}"
        ) from error
    engine_class = getattr(module, class_name, None)
    if engine_class is None:
        raise NotImplementedError(
            f"Engine '{key}' belum diimplementasikan: kelas {class_name} tidak ada di {module_name}.py."
        )
    return engine_class(**kwargs)


def get_asr_engine(engine_name: str, **kwargs) -> BaseASREngine:
    global _active_key, _active_engine
    key = _canonical(engine_name)
    config = (key, tuple(sorted((k, repr(v)) for k, v in kwargs.items())))
    with _lock:
        if _active_engine is not None and _active_key == config:
            return _active_engine
        if _active_engine is not None:
            _active_engine.release()
            _active_engine, _active_key = None, None
        _active_engine = _build(key, **kwargs)
        _active_key = config
        return _active_engine


def release_active_engine() -> None:
    global _active_key, _active_engine
    with _lock:
        if _active_engine is not None:
            _active_engine.release()
        _active_engine, _active_key = None, None


# Alias kontrak untuk Role 1 (`backend/app/core/asr_adapter.py`)
create_engine = get_asr_engine
