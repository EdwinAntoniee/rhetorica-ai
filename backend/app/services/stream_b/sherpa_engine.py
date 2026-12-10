"""
Owner Role: Role 5 (Stream B2 Alternative ASR) — diintegrasikan ke backend/app/services/stream_b/
Purpose: Implementasi SherpaOnnxEngine (spacewave/sherpa-onnx-streaming-zipformer2-id)
pengganti VoskEngine (model Vosk Bahasa Indonesia tidak tersedia), mengikuti kontrak BaseASREngine.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .base import ASRWord, BaseASREngine, TARGET_SR, check_sample_rate, to_float32

_DEFAULT_MODEL_DIR = str(
    Path(__file__).resolve().parents[3] / "models_weights" / "sherpa-zipformer-id"
)


def _find_sherpa_files(model_dir: str) -> Dict[str, str]:
    """Cari encoder/decoder/joiner/tokens.txt secara otomatis di dalam folder model."""
    if not os.path.isdir(model_dir):
        raise FileNotFoundError(f"Folder model Sherpa-ONNX tidak ditemukan: {model_dir}")

    found: List[str] = []
    for root, _, names in os.walk(model_dir):
        found.extend(os.path.join(root, n) for n in names)
    listing = sorted(os.path.relpath(p, model_dir) for p in found)

    def pick(keyword: str, prefer_int8: bool) -> str:
        cands = [
            p for p in found
            if keyword in os.path.basename(p).lower() and p.lower().endswith(".onnx")
        ]
        if not cands:
            raise FileNotFoundError(
                f"File '*{keyword}*.onnx' tidak ditemukan di {model_dir}. Isi folder: {listing}"
            )
        int8 = sorted(p for p in cands if "int8" in os.path.basename(p).lower())
        fp32 = sorted(p for p in cands if "int8" not in os.path.basename(p).lower())
        ordered = (int8 + fp32) if prefer_int8 else (fp32 + int8)
        return ordered[0]

    tokens = sorted(p for p in found if os.path.basename(p).lower() == "tokens.txt")
    if not tokens:
        raise FileNotFoundError(f"tokens.txt tidak ditemukan di {model_dir}. Isi folder: {listing}")

    return {
        "encoder": pick("encoder", prefer_int8=True),
        "decoder": pick("decoder", prefer_int8=False),
        "joiner": pick("joiner", prefer_int8=True),
        "tokens": tokens[0],
    }


class SherpaOnnxEngine(BaseASREngine):
    """
    Model pembanding streaming ringan: spacewave/sherpa-onnx-streaming-zipformer2-id
    (Zipformer2 encoder + stateless decoder + joiner = RNN-T), berjalan di CPU via ONNX Runtime.
    """

    name = "sherpa"
    CHUNK_SEC = 0.25
    TAIL_PAD_SEC = 0.66
    FRAME_SEC = 0.04
    WORD_MARK = "\u2581"

    def __init__(
        self,
        model_path: Optional[str] = None,
        num_threads: int = 2,
        model_type: str = "zipformer2",
        decoding_method: str = "greedy_search",
        recognizer=None,
    ):
        self.model_path = model_path or os.getenv("SHERPA_MODEL_PATH", _DEFAULT_MODEL_DIR)
        self.num_threads = num_threads
        self.model_type = model_type
        self.decoding_method = decoding_method
        self.recognizer = recognizer
        if self.recognizer is None:
            self.load_model()

    def load_model(self) -> None:
        if self.recognizer is not None:
            return
        import sherpa_onnx

        files = _find_sherpa_files(self.model_path)
        self.recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=files["tokens"],
            encoder=files["encoder"],
            decoder=files["decoder"],
            joiner=files["joiner"],
            num_threads=self.num_threads,
            sample_rate=TARGET_SR,
            feature_dim=80,
            decoding_method=self.decoding_method,
            model_type=self.model_type,
            enable_endpoint_detection=False,
        )

    def _words_from_tokens(
        self, tokens: List[str], stamps: List[float], duration: float
    ) -> List[ASRWord]:
        if not tokens or len(tokens) != len(stamps):
            return []

        has_boundary = any(
            self.WORD_MARK in t or t.startswith(" ") for t in tokens
        )
        if not has_boundary:
            return []

        groups: List[Dict[str, Any]] = []
        cur: Optional[Dict[str, Any]] = None
        force_new = True

        for tok, ts in zip(tokens, stamps):
            starts_word = tok.startswith(self.WORD_MARK) or tok.startswith(" ")
            piece = tok.replace(self.WORD_MARK, "").strip()
            if not piece:
                if cur is not None:
                    groups.append(cur)
                    cur = None
                force_new = True
                continue

            if cur is None or starts_word or force_new:
                if cur is not None:
                    groups.append(cur)
                cur = {"word": piece, "start": ts, "last": ts}
                force_new = False
            else:
                cur["word"] += piece
                cur["last"] = ts

        if cur is not None:
            groups.append(cur)
        groups = [g for g in groups if g["word"].strip()]

        words: List[ASRWord] = []
        for i, g in enumerate(groups):
            end = g["last"] + self.FRAME_SEC
            limit = groups[i + 1]["start"] if i + 1 < len(groups) else duration
            end = max(g["start"], min(end, limit))
            words.append(
                {
                    "word": g["word"].lower(),
                    "start": round(float(g["start"]), 3),
                    "end": round(float(end), 3),
                }
            )
        return words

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

        rec = self.recognizer
        duration = len(audio_f) / float(sample_rate)
        stream = rec.create_stream()
        step = int(self.CHUNK_SEC * sample_rate)
        for off in range(0, len(audio_f), step):
            stream.accept_waveform(sample_rate, audio_f[off : off + step])
            while rec.is_ready(stream):
                rec.decode_stream(stream)

        stream.accept_waveform(
            sample_rate, np.zeros(int(self.TAIL_PAD_SEC * sample_rate), dtype=np.float32)
        )
        stream.input_finished()
        while rec.is_ready(stream):
            rec.decode_stream(stream)

        getter = getattr(rec, "get_result_all", None) or rec.get_result
        res = getter(stream)
        if isinstance(res, str):
            text, tokens, stamps = res, [], []
        else:
            text = getattr(res, "text", "")
            tokens = list(getattr(res, "tokens", []))
            stamps = list(getattr(res, "timestamps", []))

        words = self._words_from_tokens(tokens, stamps, duration)
        result = self.make_result(words, started_at)
        if not words and text.strip():
            result["text"] = text.strip().lower()
        return result

    def release(self) -> None:
        self.recognizer = None
        super().release()
