"""
asr_engine.py -- Rhetorica AI (COMP6822001 Speech Recognition)

Pembagian tanggung jawab di file ini:
  [BAGIAN BERSAMA]   BaseASREngine + get_asr_engine      -> kontrak tim (sinkronkan dengan Stream B1)
  [BAGIAN STREAM B2] Wav2Vec2Engine + SherpaOnnxEngine   -> tugas Anda (Anggota 5)
  FasterWhisperEngine                                    -> TIDAK di sini, milik Stream B1

SherpaOnnxEngine menggantikan VoskEngine (model Vosk Indonesia tidak tersedia).
Model: spacewave/sherpa-onnx-streaming-zipformer2-id (Streaming Transducer / RNN-T).

Jika B1 sudah punya BaseASREngine di repo tim, hapus bagian "BAGIAN BERSAMA"
di bawah dan ganti dengan: from <file_b1> import BaseASREngine
"""
import gc
import os
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import numpy as np

TARGET_SR = 16000


# =====================================================================
# [BAGIAN BERSAMA] Kontrak adapter -- jangan ubah signature tanpa
# berkoordinasi dengan tim (Aggregator & backend bergantung padanya).
# =====================================================================
class BaseASREngine(ABC):
    """Kontrak standar (Adapter Pattern) seluruh model ASR Rhetorica AI."""

    @abstractmethod
    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int = TARGET_SR,
        initial_prompt: str = "",
    ) -> Dict[str, Any]:
        """
        Audio 16 kHz mono -> teks verbatim + word timestamps.

        Returns:
            {
                "text": str,
                "words": [{"word": str, "start": float, "end": float}, ...],
                "latency_ms": float,
            }
        """

    def release(self) -> None:
        """Bebaskan memori/VRAM saat model diganti."""
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass


# =====================================================================
# [BAGIAN STREAM B2] Helper konversi audio
# =====================================================================
def _to_float32(audio: np.ndarray) -> np.ndarray:
    """Ke float32 [-1, 1] (format Wav2Vec2 dan sherpa-onnx)."""
    audio = np.asarray(audio)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if audio.dtype == np.int16:
        return audio.astype(np.float32) / 32768.0
    return audio.astype(np.float32)


def _check_sr(sample_rate: int) -> None:
    if sample_rate != TARGET_SR:
        raise ValueError(
            f"Sample rate harus {TARGET_SR} Hz (PRD: 16 kHz mono), diterima {sample_rate}."
        )


# =====================================================================
# [BAGIAN STREAM B2] Wav2Vec2Engine -- Self-Supervised CNN + CTC
# =====================================================================
class Wav2Vec2Engine(BaseASREngine):
    """
    Model pembanding CTC: indonesian-nlp/wav2vec2-large-xlsr-indonesian
    (dimuat dari folder lokal, tanpa API eksternal).
    `initial_prompt` diabaikan karena CTC tidak mendukung prompt.
    """

    def __init__(self, model_path: str = "models/wav2vec2-id", device: Optional[str] = None):
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

        if not os.path.isdir(model_path):
            raise FileNotFoundError(f"Folder model Wav2Vec2 tidak ditemukan: {model_path}")

        self._torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.processor = Wav2Vec2Processor.from_pretrained(model_path, local_files_only=True)
        self.model = Wav2Vec2ForCTC.from_pretrained(model_path, local_files_only=True).to(self.device)
        self.model.eval()

    def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int = TARGET_SR,
        initial_prompt: str = "",
    ) -> Dict[str, Any]:
        _check_sr(sample_rate)
        torch = self._torch
        audio_f = _to_float32(audio)
        if audio_f.size == 0:
            return {"text": "", "words": [], "latency_ms": 0.0}

        start = time.perf_counter()

        inputs = self.processor(audio_f, sampling_rate=sample_rate, return_tensors="pt")
        input_values = inputs.input_values.to(self.device)

        with torch.inference_mode():
            logits = self.model(input_values).logits
        predicted_ids = torch.argmax(logits, dim=-1)

        # Timestamp kata ASLI dari frame CTC (bukan estimasi proporsional huruf)
        decoded = self.processor.decode(predicted_ids[0], output_word_offsets=True)
        text = decoded.text.lower().strip()
        sec_per_frame = self.model.config.inputs_to_logits_ratio / float(sample_rate)
        words = [
            {
                "word": o["word"].lower(),
                "start": round(o["start_offset"] * sec_per_frame, 3),
                "end": round(o["end_offset"] * sec_per_frame, 3),
            }
            for o in decoded.word_offsets
        ]

        if self.device.startswith("cuda"):
            torch.cuda.synchronize()  # pastikan waktu GPU benar-benar selesai
        latency_ms = (time.perf_counter() - start) * 1000.0

        return {"text": text, "words": words, "latency_ms": round(latency_ms, 2)}

    def release(self) -> None:
        del self.model
        del self.processor
        super().release()


# =====================================================================
# [BAGIAN STREAM B2] SherpaOnnxEngine -- Streaming Transducer (RNN-T)
# =====================================================================
def _find_sherpa_files(model_dir: str) -> Dict[str, str]:
    """
    Cari encoder/decoder/joiner/tokens.txt di dalam folder model secara otomatis,
    sehingga tidak bergantung pada nama file persis di repo HuggingFace.
    Preferensi: encoder & joiner versi int8 (lebih ringan), decoder versi fp32.
    """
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
        if len(ordered) > 1:
            print(f"[INFO] {len(ordered)} kandidat '{keyword}', dipakai: {os.path.basename(ordered[0])}")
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
    (Zipformer2 encoder + stateless decoder + joiner = RNN-T), berjalan di CPU via
    ONNX Runtime, dimuat dari folder lokal. `initial_prompt` diabaikan.

    Audio disuapkan per chunk 250 ms (sama dengan chunk WebSocket PRD), jadi alurnya
    meniru streaming sungguhan.
    """

    CHUNK_SEC = 0.25
    TAIL_PAD_SEC = 0.66   # padding hening di akhir agar token terakhir keluar
    FRAME_SEC = 0.04      # resolusi frame encoder (setelah subsampling)
    WORD_MARK = "\u2581"  # penanda awal kata pada token BPE ("▁")

    def __init__(
        self,
        model_path: str = "models/sherpa-zipformer-id",
        num_threads: int = 2,
        model_type: str = "zipformer2",
        decoding_method: str = "greedy_search",
    ):
        import sherpa_onnx

        files = _find_sherpa_files(model_path)
        print("[INFO] Sherpa-ONNX memakai:", {k: os.path.basename(v) for k, v in files.items()})

        self.recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=files["tokens"],
            encoder=files["encoder"],
            decoder=files["decoder"],
            joiner=files["joiner"],
            num_threads=num_threads,
            sample_rate=TARGET_SR,
            feature_dim=80,
            decoding_method=decoding_method,
            model_type=model_type,  # jika gagal memuat, coba model_type="" (deteksi otomatis)
            enable_endpoint_detection=False,  # satu klip = satu ucapan utuh
        )

    def _words_from_tokens(
        self, tokens: List[str], stamps: List[float], duration: float
    ) -> List[Dict[str, Any]]:
        """
        Gabungkan token BPE menjadi kata. Timestamp transducer = waktu AWAL token,
        jadi `end` dibuat = start token terakhir + 1 frame (bukan awal kata berikutnya)
        agar jeda antar kata tidak tertelan (penting untuk deteksi stumble pause).
        """
        if not tokens or len(tokens) != len(stamps):
            return []
        if not any(self.WORD_MARK in t for t in tokens):
            return []  # vocab berbasis karakter -> tidak bisa dikelompokkan jadi kata

        groups: List[Dict[str, Any]] = []
        cur: Optional[Dict[str, Any]] = None
        for tok, ts in zip(tokens, stamps):
            if cur is None or tok.startswith(self.WORD_MARK):
                if cur is not None:
                    groups.append(cur)
                cur = {"word": tok.replace(self.WORD_MARK, ""), "start": ts, "last": ts}
            else:
                cur["word"] += tok
                cur["last"] = ts
        if cur is not None:
            groups.append(cur)
        groups = [g for g in groups if g["word"].strip()]

        words: List[Dict[str, Any]] = []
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
        _check_sr(sample_rate)
        audio_f = _to_float32(audio)
        if audio_f.size == 0:
            return {"text": "", "words": [], "latency_ms": 0.0}

        rec = self.recognizer
        duration = len(audio_f) / float(sample_rate)
        start = time.perf_counter()

        stream = rec.create_stream()
        step = int(self.CHUNK_SEC * sample_rate)
        for off in range(0, len(audio_f), step):
            stream.accept_waveform(sample_rate, audio_f[off : off + step])
            while rec.is_ready(stream):
                rec.decode_stream(stream)

        stream.accept_waveform(sample_rate, np.zeros(int(self.TAIL_PAD_SEC * sample_rate), dtype=np.float32))
        stream.input_finished()
        while rec.is_ready(stream):
            rec.decode_stream(stream)

        getter = getattr(rec, "get_result_all", None) or rec.get_result
        res = getter(stream)
        if isinstance(res, str):  # versi lama: hanya teks
            text, tokens, stamps = res, [], []
        else:
            text = getattr(res, "text", "")
            tokens = list(getattr(res, "tokens", []))
            stamps = list(getattr(res, "timestamps", []))

        latency_ms = (time.perf_counter() - start) * 1000.0

        return {
            "text": text.strip().lower(),
            "words": self._words_from_tokens(tokens, stamps, duration),
            "latency_ms": round(latency_ms, 2),
        }

    def release(self) -> None:
        del self.recognizer
        super().release()


# =====================================================================
# [BAGIAN BERSAMA] Factory / switcher untuk dropdown web
# =====================================================================
def get_asr_engine(engine_name: str, **kwargs) -> BaseASREngine:
    name = engine_name.lower().strip()
    if name == "wav2vec2":
        return Wav2Vec2Engine(
            model_path=kwargs.get("model_path", "models/wav2vec2-id"),
            device=kwargs.get("device"),
        )
    if name in ("sherpa", "sherpa-onnx", "zipformer"):
        return SherpaOnnxEngine(
            model_path=kwargs.get("model_path", "models/sherpa-zipformer-id"),
            num_threads=kwargs.get("num_threads", 2),
        )
    if name in ("faster-whisper", "whisper"):
        # Dimiliki Stream B1 -- disambung otomatis begitu kelasnya tersedia.
        from faster_whisper_engine import FasterWhisperEngine  # type: ignore

        return FasterWhisperEngine(**kwargs)
    raise ValueError(f"Engine ASR tidak dikenal: {engine_name}")
