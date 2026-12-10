import re
import threading
import time
from typing import Any, Dict, List, Optional

import numpy as np

from .base import ASRWord, BaseASREngine, TARGET_SR, check_sample_rate, to_float32


def _normalize(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return " ".join(text.split())


class WhisperEngine(BaseASREngine):
    name = "faster-whisper"

    DEFAULT_FILLER_EXAMPLE = (
        "Umm, jadi, ehm, saya itu kayak, eee, apa namanya, anu, gitu. "
        "Hmm, terus semacam eh begitu."
    )
    MIN_DURATION_S = 0.3
    SILENCE_RMS = 0.003

    def __init__(
        self,
        model_size: str = "small",
        device: str = "auto",
        compute_type: Optional[str] = None,
        beam_size: int = 1,
        language: str = "id",
        use_prompt: bool = True,
        filler_example: Optional[str] = None,
        suppress_tokens: Optional[List[int]] = None,
        vad_filter: bool = False,
        download_root: Optional[str] = None,
        model=None,
    ):
        self.model_size = model_size
        self.requested_device = device
        self.compute_type = compute_type
        self.beam_size = beam_size
        self.language = language
        self.use_prompt = use_prompt
        self.filler_example = filler_example or self.DEFAULT_FILLER_EXAMPLE
        self.suppress_tokens = [] if suppress_tokens is None else list(suppress_tokens)
        self.vad_filter = vad_filter
        self.download_root = download_root
        self.device = None
        self.model = model
        self._lock = threading.Lock()
        if self.model is None:
            self.load_model()

    def _resolve_device(self) -> str:
        if self.requested_device != "auto":
            return self.requested_device
        try:
            import ctranslate2

            return "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            return "cpu"

    def _create_model(self, device: str, compute_type: str):
        from faster_whisper import WhisperModel

        return WhisperModel(
            self.model_size,
            device=device,
            compute_type=compute_type,
            download_root=self.download_root,
        )

    def _warm_up(self) -> None:
        silence = np.zeros(TARGET_SR, dtype=np.float32)
        segments, _ = self.model.transcribe(silence, language=self.language, beam_size=1)
        list(segments)

    def _load_on(self, device: str) -> None:
        compute_type = self.compute_type or ("int8_float16" if device == "cuda" else "int8")
        self.model = self._create_model(device, compute_type)
        self.device = device
        self.compute_type = compute_type
        self._warm_up()

    def load_model(self) -> None:
        if self.model is not None:
            return
        device = self._resolve_device()
        try:
            self._load_on(device)
        except Exception as error:
            if device == "cuda" and self.requested_device == "auto":
                print(f"[WARN] GPU gagal dipakai ({error}). Beralih ke CPU INT8.")
                self.compute_type = None
                self._load_on("cpu")
            else:
                raise

    def build_prompt(self, question: str = "") -> Optional[str]:
        if not self.use_prompt:
            return None
        question = (question or "").strip()
        if question:
            return f"Pertanyaan wawancara: {question} Jawaban: {self.filler_example}"
        return self.filler_example

    def _is_silent(self, samples: np.ndarray) -> bool:
        if len(samples) < int(self.MIN_DURATION_S * TARGET_SR):
            return True
        rms = float(np.sqrt(np.mean(samples ** 2)))
        return rms < self.SILENCE_RMS

    def _is_prompt_echo(self, words: List[ASRWord]) -> bool:
        example = _normalize(self.filler_example)
        minimum = max(6, int(0.8 * len(example.split())))
        if len(words) < minimum:
            return False
        spoken = _normalize(" ".join(item["word"] for item in words))
        return spoken in example

    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int = TARGET_SR,
        initial_prompt: str = "",
    ) -> Dict[str, Any]:
        check_sample_rate(sample_rate)
        started_at = time.perf_counter()
        samples = to_float32(audio)

        words: List[ASRWord] = []
        if not self._is_silent(samples):
            question = initial_prompt or getattr(self, "_context_prompt", "")
            words = self._recognize(samples, self.build_prompt(question))
            if self._is_prompt_echo(words):
                words = []
        return self.make_result(words, started_at)

    def _recognize(self, samples: np.ndarray, prompt: Optional[str]) -> List[ASRWord]:
        words: List[ASRWord] = []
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
            )
            for segment in segments:
                if segment.no_speech_prob > 0.6 and segment.avg_logprob < -1.0:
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

    def release(self) -> None:
        self.model = None
        super().release()


FasterWhisperEngine = WhisperEngine
