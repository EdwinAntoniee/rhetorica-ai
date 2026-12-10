"""
Owner Role: Role 1 (Backend Core)
Purpose: Jembatan antara pipeline dan engine ASR milik Role 4/5.

Kontrak yang diharapkan dari tim Stream B:
  app/services/stream_b/factory.py  ->  create_engine(name) -> engine
  engine.load_model()
  engine.transcribe(np.float32 16 kHz) -> {"text", "words": [{"word","start","end"}]}
      (dict ATAU objek dengan atribut yang sama; timestamp relatif terhadap segmen)
  engine.set_context(question_text)   (opsional, untuk initial_prompt)

Selama factory belum ada, dipakai MockASREngine (BUKAN transkripsi asli).
"""
from __future__ import annotations

import logging
import threading
from typing import Any, Dict, List, Tuple

import numpy as np

log = logging.getLogger("rhetorica.asr")


class MockASREngine:
    """Menghasilkan kata palsu '[mock]' untuk tiap 0.4 s audio yang tidak hening."""

    is_mock = True

    def load_model(self) -> None:
        pass

    def transcribe(self, audio: np.ndarray) -> Dict[str, Any]:
        sr, slot = 16000, 6400
        words = []
        for i in range(0, audio.size - slot + 1, slot):
            if float(np.sqrt(np.mean(audio[i : i + slot] ** 2))) > 0.01:
                words.append({"word": "[mock]", "start": i / sr, "end": (i + slot - 800) / sr})
        return {"text": " ".join(w["word"] for w in words), "words": words}


def normalize_words(result: Any) -> List[Dict[str, Any]]:
    get = result.get if isinstance(result, dict) else lambda k, d=None: getattr(result, k, d)
    words = []
    for w in get("words", []) or []:
        words.append(dict(w) if isinstance(w, dict) else dict(vars(w)))
    return words


class ASRRegistry:
    """Satu instance model per nama, dipakai bersama semua sesi (load model mahal)."""

    def __init__(self, allow_mock: bool) -> None:
        self.allow_mock = allow_mock
        self._engines: Dict[str, Tuple[Any, threading.Lock]] = {}
        self._load_lock = threading.Lock()

    def get(self, name: str) -> Tuple[Any, threading.Lock]:
        with self._load_lock:
            if name not in self._engines:
                self._engines[name] = (self._create(name), threading.Lock())
            return self._engines[name]

    def _create(self, name: str) -> Any:
        try:
            from app.services.stream_b import factory

            create = getattr(factory, "create_engine", None) or getattr(factory, "get_asr_engine", None)
            if create is None:
                raise NotImplementedError("factory.create_engine belum dibuat (Role 4/5)")
            engine = create(name)
            engine.load_model()
            return engine
        except Exception as exc:
            if not self.allow_mock:
                raise
            log.warning("ASR '%s' tidak tersedia (%s). Memakai MockASREngine.", name, exc)
            return MockASREngine()
