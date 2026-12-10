from abc import ABC, abstractmethod
import gc
import time
from typing import Any, Dict, List, TypedDict

import numpy as np

TARGET_SR = 16000


class ASRWord(TypedDict, total=False):
    word: str
    start: float
    end: float
    confidence: float


class ASRResult(TypedDict):
    text: str
    words: List[ASRWord]
    latency_ms: float
    inference_time_ms: float


def to_float32(audio) -> np.ndarray:
    if isinstance(audio, (bytes, bytearray, memoryview)):
        data = bytes(audio)
        if len(data) % 2 != 0:
            data = data[:-1]
        return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0

    array = np.asarray(audio)
    if array.ndim > 1:
        array = array.mean(axis=1)
    if array.dtype == np.int16:
        return array.astype(np.float32) / 32768.0
    return array.astype(np.float32)


def check_sample_rate(sample_rate: int) -> None:
    if sample_rate != TARGET_SR:
        raise ValueError(
            f"Sample rate harus {TARGET_SR} Hz (PRD: 16 kHz mono), diterima {sample_rate}."
        )


class BaseASREngine(ABC):
    name = "base"

    def load_model(self) -> None:
        pass

    def set_context(self, question_text: str = "") -> None:
        self._context_prompt = (question_text or "").strip()

    @abstractmethod
    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int = TARGET_SR,
        initial_prompt: str = "",
    ) -> Dict[str, Any]:
        pass

    def reset(self) -> None:
        pass

    def release(self) -> None:
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass

    @staticmethod
    def make_result(words: List[ASRWord], started_at: float) -> ASRResult:
        text = " ".join(item["word"] for item in words)
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
        return {
            "text": text,
            "words": words,
            "latency_ms": latency_ms,
            "inference_time_ms": latency_ms,
        }
