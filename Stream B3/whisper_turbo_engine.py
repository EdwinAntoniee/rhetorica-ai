"""
Stream B3 - Faster-Whisper Large-v3-Turbo Engine (Experiment & Benchmark)
Cleanly reuses backend BaseASREngine & WhisperEngine without duplicating core logic.

Default profile (Kecepatan Maksimal):
  - model_size: "large-v3-turbo"
  - beam_size: 1 (greedy decoding)
  - device: "auto" -> CUDA int8_float16 (RTX 4060) with safe fallback to CPU int8
  - verbatim Indonesian filler prompting + suppress_tokens=[]
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

_STREAM_B3_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _STREAM_B3_DIR.parent
_BACKEND_DIR = _REPO_ROOT / "backend"

if not _BACKEND_DIR.is_dir():
    raise ImportError(f"Folder backend tidak ditemukan di {_BACKEND_DIR}.")
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))


def _ensure_cuda_dll_paths() -> None:
    """Register pip-installed NVIDIA CUDA 12 DLL dirs on Windows so ctranslate2 finds cublas/cudnn."""
    if os.name != "nt":
        return
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    site_candidates = [
        _BACKEND_DIR / ".venv" / "Lib" / "site-packages",
        Path(sys.prefix) / "Lib" / "site-packages",
    ]
    for site in site_candidates:
        for rel in ("nvidia/cublas/bin", "nvidia/cudnn/bin", "nvidia/cuda_nvrtc/bin"):
            dll_dir = site / rel
            if dll_dir.is_dir():
                dll_str = str(dll_dir)
                if dll_str not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = dll_str + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(dll_str)
                    except OSError:
                        pass


_ensure_cuda_dll_paths()

from app.services.stream_b.base import ASRResult, ASRWord, BaseASREngine, TARGET_SR  # noqa: E402
from app.services.stream_b.whisper_engine import WhisperEngine  # noqa: E402


class WhisperLargeTurboEngine(WhisperEngine):
    """
    Faster-Whisper Large-v3-Turbo tuned for low-latency Indonesian verbatim interviews.
    Inherits anti-hallucination, anti-prompt-echo, set_context(), and GPU->CPU fallback
    from WhisperEngine.
    """

    name = "faster-whisper-turbo"
    DEFAULT_MODEL_SIZE = "large-v3-turbo"
    DEFAULT_BEAM_SIZE = 1
    DEFAULT_COMPRESSION_RATIO_THRESHOLD = 2.4
    DEFAULT_NO_REPEAT_NGRAM_SIZE = 3

    def __init__(
        self,
        model_size: str = DEFAULT_MODEL_SIZE,
        device: str = "auto",
        compute_type: Optional[str] = None,
        beam_size: int = DEFAULT_BEAM_SIZE,
        language: str = "id",
        use_prompt: bool = True,
        filler_example: Optional[str] = None,
        suppress_tokens=None,
        vad_filter: bool = False,
        compression_ratio_threshold: float = DEFAULT_COMPRESSION_RATIO_THRESHOLD,
        no_repeat_ngram_size: int = DEFAULT_NO_REPEAT_NGRAM_SIZE,
        download_root: Optional[str] = None,
        model=None,
    ):
        self.compression_ratio_threshold = compression_ratio_threshold
        self.no_repeat_ngram_size = no_repeat_ngram_size
        super().__init__(
            model_size=model_size,
            device=device,
            compute_type=compute_type,
            beam_size=beam_size,
            language=language,
            use_prompt=use_prompt,
            filler_example=filler_example,
            suppress_tokens=suppress_tokens,
            vad_filter=vad_filter,
            download_root=download_root,
            model=model,
        )

    def _recognize(self, samples, prompt):
        """Override with anti-repetition guards (no_repeat_ngram_size & compression_ratio filter)."""
        words = []
        with self._lock:
            segments, _ = self.model.transcribe(
                samples,
                language=self.language,
                task="transcribe",
                beam_size=self.beam_size,
                temperature=0.0,
                condition_on_previous_text=False,
                initial_prompt=prompt,
                suppress_tokens=list(self.suppress_tokens),
                word_timestamps=True,
                vad_filter=self.vad_filter,
                no_repeat_ngram_size=self.no_repeat_ngram_size,
                compression_ratio_threshold=self.compression_ratio_threshold,
            )
            for segment in segments:
                if segment.no_speech_prob > 0.6 and segment.avg_logprob < -1.0:
                    continue
                if getattr(segment, "compression_ratio", 0.0) > self.compression_ratio_threshold:
                    continue
                for item in segment.words or []:
                    text = item.word.strip()
                    if text == "":
                        continue
                    words.append(
                        {
                            "word": text,
                            "start": round(float(item.start), 3),
                            "end": round(float(item.end), 3),
                            "confidence": round(float(item.probability), 3),
                        }
                    )
        return words


__all__ = [
    "ASRResult",
    "ASRWord",
    "BaseASREngine",
    "TARGET_SR",
    "WhisperLargeTurboEngine",
]
