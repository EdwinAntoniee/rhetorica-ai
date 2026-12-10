"""
Owner Role: Role 5 (Stream B2 Alternative ASR) — diintegrasikan ke backend/app/services/stream_b/
Purpose: Implementasi Wav2Vec2Engine (HuggingFace CTC, indonesian-nlp/wav2vec2-large-xlsr-indonesian)
mengikuti kontrak BaseASREngine.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .base import ASRWord, BaseASREngine, TARGET_SR, check_sample_rate, to_float32

_DEFAULT_MODEL_DIR = str(
    Path(__file__).resolve().parents[3] / "models_weights" / "wav2vec2-id"
)


class Wav2Vec2Engine(BaseASREngine):
    """
    Model pembanding CTC: indonesian-nlp/wav2vec2-large-xlsr-indonesian
    (dimuat dari folder lokal, tanpa API eksternal).
    `initial_prompt` diabaikan karena CTC tidak mendukung prompt.
    """

    name = "wav2vec2"

    def __init__(
        self,
        model_path: Optional[str] = None,
        device: Optional[str] = None,
        model=None,
        processor=None,
    ):
        self.model_path = model_path or os.getenv("WAV2VEC2_MODEL_PATH", _DEFAULT_MODEL_DIR)
        self.requested_device = device
        self.device: Optional[str] = device
        self.model = model
        self.processor = processor
        self._torch = None
        if self.model is None or self.processor is None:
            self.load_model()

    def load_model(self) -> None:
        if self.model is not None and self.processor is not None:
            return
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

        if not os.path.isdir(self.model_path):
            raise FileNotFoundError(f"Folder model Wav2Vec2 tidak ditemukan: {self.model_path}")

        self._torch = torch
        self.device = self.requested_device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.processor = Wav2Vec2Processor.from_pretrained(self.model_path, local_files_only=True)
        self.model = Wav2Vec2ForCTC.from_pretrained(
            self.model_path, local_files_only=True
        ).to(self.device)
        self.model.eval()

    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int = TARGET_SR,
        initial_prompt: str = "",
    ) -> Dict[str, Any]:
        check_sample_rate(sample_rate)
        started_at = time.perf_counter()
        audio_f = to_float32(audio)
        if audio_f.size == 0:
            return self.make_result([], started_at)

        if self._torch is None:
            import torch

            self._torch = torch
        torch = self._torch
        device = self.device or "cpu"

        inputs = self.processor(audio_f, sampling_rate=sample_rate, return_tensors="pt")
        input_values = inputs.input_values.to(device)

        with torch.inference_mode():
            logits = self.model(input_values).logits
        predicted_ids = torch.argmax(logits, dim=-1)

        decoded = self.processor.decode(predicted_ids[0], output_word_offsets=True)
        sec_per_frame = self.model.config.inputs_to_logits_ratio / float(sample_rate)
        words: List[ASRWord] = [
            {
                "word": o["word"].lower(),
                "start": round(o["start_offset"] * sec_per_frame, 3),
                "end": round(o["end_offset"] * sec_per_frame, 3),
            }
            for o in (getattr(decoded, "word_offsets", None) or [])
            if str(o.get("word", "")).strip()
        ]

        if str(device).startswith("cuda") and torch.cuda.is_available():
            torch.cuda.synchronize()

        return self.make_result(words, started_at)

    def release(self) -> None:
        self.model = None
        self.processor = None
        super().release()
