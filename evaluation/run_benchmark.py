"""
Owner Role: Role 6 (Dataset Kurasi D1-D3, Benchmark Multi-Model ASR, & Rekomendasi Model)
Purpose: Skrip evaluasi komprehensif untuk membandingkan 4 model ASR lokal:
  1. faster-whisper       (Faster-Whisper small)
  2. faster-whisper-turbo (Faster-Whisper large-v3-turbo, Stream B3)
  3. sherpa-onnx          (Sherpa-ONNX Zipformer2 ID, Stream B2)
  4. wav2vec2             (indonesian-nlp/wav2vec2-large-xlsr-indonesian, Stream B2)

Metrik yang diukur (mode Full Audio & simulasi Sliding Window Role 1):
  - WER (%) via `jiwer` (huruf kecil, tanpa tanda baca, filler dipertahankan)
  - Filler Precision, Recall, & F1-Score (%) — Total, Non-Lexical, dan Lexical terpisah
  - Evaluasi Safe-Pattern / False-Positive (frasa jebakan aman dari `fillers_id.json`)
  - Latency (ms) — full & rata-rata/p95 per window streaming
  - RTF (Real-Time Factor = waktu_inferensi / durasi_audio)

Input:
  - evaluation/dataset/ground_truth.json + file WAV 16 kHz Mono PCM (D1_baseline, D2_fast_anxious, D3_noisy)
  - Stream A/fillers_id.json

Output:
  - evaluation/results/benchmark_d1_d3.csv
  - evaluation/results/benchmark_summary.csv
  - evaluation/results/benchmark_transcripts.json
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import jiwer
import numpy as np
import pandas as pd
import soundfile as sf

# ---------------------------------------------------------------------------
# Path setup & Windows CUDA 12 DLL registration
# ---------------------------------------------------------------------------
EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
STREAM_A_DIR = REPO_ROOT / "Stream A"
STREAM_B3_DIR = REPO_ROOT / "Stream B3"

for p in (str(BACKEND_DIR), str(STREAM_B3_DIR), str(STREAM_A_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")


def _register_windows_cuda_dlls() -> None:
    if os.name != "nt":
        return
    site_dirs = [
        BACKEND_DIR / ".venv" / "Lib" / "site-packages",
        Path(sys.prefix) / "Lib" / "site-packages",
    ]
    for site in site_dirs:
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


_register_windows_cuda_dlls()

from app.core.buffer_manager import AudioSegment  # noqa: E402
from app.core.transcript import TranscriptCommitter  # noqa: E402
from app.services.stream_b.base import TARGET_SR  # noqa: E402
from app.services.stream_b.sherpa_engine import SherpaOnnxEngine  # noqa: E402
from app.services.stream_b.wav2vec2_engine import Wav2Vec2Engine  # noqa: E402
from app.services.stream_b.whisper_engine import WhisperEngine  # noqa: E402
from whisper_turbo_engine import WhisperLargeTurboEngine  # noqa: E402

DEFAULT_DATASET_DIR = EVAL_DIR / "dataset"
DEFAULT_FILLERS_PATH = STREAM_A_DIR / "fillers_id.json"
DEFAULT_MODELS_ROOT = BACKEND_DIR / "models_weights"
DEFAULT_RESULTS_DIR = EVAL_DIR / "results"
ALL_ENGINES = ["faster-whisper", "faster-whisper-turbo", "sherpa-onnx", "wav2vec2"]

NAN = float("nan")


# ---------------------------------------------------------------------------
# Normalisasi teks & WER (jiwer)
# ---------------------------------------------------------------------------
def normalize_text(text: str) -> str:
    """Huruf kecil, hapus tanda baca, rapikan spasi. Kata filler dipertahankan."""
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return " ".join(cleaned.split())


def compute_word_errors(reference: str, hypothesis: str) -> Tuple[int, int, float]:
    """Hitung (errors=S+D+I, n_ref_words, wer_pct) memakai jiwer."""
    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)
    n_ref = len(ref.split())
    if n_ref == 0:
        return 0, 0, NAN
    if not hyp:
        return n_ref, n_ref, 100.0
    out = jiwer.process_words(ref, hyp)
    errors = int(out.substitutions + out.deletions + out.insertions)
    wer_pct = round((errors / n_ref) * 100.0, 2)
    return errors, n_ref, wer_pct


# ---------------------------------------------------------------------------
# Filler Lexicon (Non-Lexical vs Lexical + Safe-Pattern Guard)
# ---------------------------------------------------------------------------
class FillerLexicon:
    """
    Pembaca `Stream A/fillers_id.json` dengan dukungan:
      - Pemisahan kategori `non_lexical` vs `lexical`
      - Masking `safe_patterns` (mis. 'jadi ketua', 'terus terang', 'terus menerus',
        'kayak biasanya', 'jadi bagian', 'jadi solusi', 'jadi developer', 'jadi engineer',
        'begitu') agar transkrip akurat pada frasa aman tidak dihitung sebagai false positive.
    """

    def __init__(self, data: Dict[str, Any]) -> None:
        norm = data.get("normalization", {})
        self._steps: List[Tuple[re.Pattern, str]] = []
        for key in ("elongated_vocal_collapse", "general_repeated_chars"):
            cfg = norm.get(key, {})
            if cfg.get("enabled", True) and cfg.get("pattern"):
                self._steps.append((re.compile(cfg["pattern"]), cfg.get("replacement", r"\1")))
        self._canon_map: Dict[str, str] = {
            k.lower(): v.lower() for k, v in norm.get("canonical_variants", {}).items()
        }

        self._safe_regexes: List[re.Pattern] = []
        self._single: List[Tuple[str, str, set, List[re.Pattern]]] = []
        self._multi: List[Tuple[str, str, List[re.Pattern]]] = []
        self.canonical_category: Dict[str, str] = {}

        for cat_key, cat_name in (("non_lexical_fillers", "non_lexical"), ("lexical_fillers", "lexical")):
            for entry in data.get(cat_key, []):
                canonical = str(entry.get("canonical", "")).lower()
                mapped_canon = self._canon_map.get(canonical, canonical)
                self.canonical_category[canonical] = cat_name
                self.canonical_category[mapped_canon] = cat_name

                variants = [str(v).lower() for v in entry.get("variants", [canonical])] or [canonical]
                for v in variants:
                    mv = self._canon_map.get(v, v)
                    self.canonical_category[mv] = cat_name

                for sp in entry.get("safe_patterns", []):
                    self._safe_regexes.append(re.compile(sp, re.I))

                pats = list(entry.get("regex_patterns", []))
                multi_pats = [p for p in pats if "\\s" in p or " " in p]
                single_pats = [p for p in pats if p not in multi_pats]
                single_vars = {v for v in variants if " " not in v}
                multi_vars = [v for v in variants if " " in v]
                if " " not in canonical:
                    single_vars.add(canonical)
                if single_vars or single_pats:
                    self._single.append(
                        (canonical, cat_name, single_vars, [re.compile(p, re.I) for p in single_pats])
                    )
                if multi_vars or multi_pats or " " in canonical:
                    regs = [
                        re.compile(r"\b" + re.escape(v).replace(r"\ ", r"\s+") + r"\b", re.I)
                        for v in multi_vars
                    ]
                    regs += [re.compile(p, re.I) for p in multi_pats]
                    self._multi.append((canonical, cat_name, regs))

    def normalize_token(self, token: str) -> str:
        t = re.sub(r"^[^\w]+|[^\w]+$", "", (token or "").strip().lower())
        for pattern, repl in self._steps:
            t = pattern.sub(repl, t)
        return t

    def _single_canonical(self, norm_tok: str) -> Optional[Tuple[str, str]]:
        for canonical, cat_name, variants, regs in self._single:
            if norm_tok in variants or any(r.fullmatch(norm_tok) for r in regs):
                return self._canon_map.get(norm_tok, canonical), cat_name
        return None

    def extract_typed(self, text: str, apply_safe_patterns: bool = True) -> Tuple[List[str], List[str]]:
        """Return (non_lexical_fillers, lexical_fillers) dalam bentuk kanonik."""
        tokens = [self.normalize_token(t) for t in normalize_text(text).split()]
        tokens = [t for t in tokens if t]
        joined = " " + " ".join(tokens) + " "

        if apply_safe_patterns:
            for sreg in self._safe_regexes:
                joined = sreg.sub(" \x01 ", joined)

        non_lex: List[str] = []
        lex: List[str] = []

        for canonical, cat_name, regs in self._multi:
            for r in regs:
                for m in list(r.finditer(joined)):
                    phrase = m.group(0).strip()
                    c = self._canon_map.get(phrase, canonical)
                    (non_lex if cat_name == "non_lexical" else lex).append(c)
                joined = r.sub(" \x00 ", joined)

        for tok in joined.split():
            if tok in ("\x00", "\x01"):
                continue
            hit = self._single_canonical(tok)
            if hit is not None:
                c, cat_name = hit
                (non_lex if cat_name == "non_lexical" else lex).append(c)

        return non_lex, lex

    def canonicalize_typed(self, fillers: List[str]) -> Tuple[List[str], List[str]]:
        """Pisahkan anotasi ground truth menjadi (non_lexical, lexical) kanonik."""
        non_lex: List[str] = []
        lex: List[str] = []
        for f in fillers:
            norm = " ".join(t for t in (self.normalize_token(x) for x in f.split()) if t)
            if not norm:
                continue
            if " " in norm:
                c = self._canon_map.get(norm, norm)
                cat = self.canonical_category.get(c, "lexical")
            else:
                hit = self._single_canonical(norm)
                if hit is not None:
                    c, cat = hit
                else:
                    c = self._canon_map.get(norm, norm)
                    cat = self.canonical_category.get(c, "lexical")
            (non_lex if cat == "non_lexical" else lex).append(c)
        return non_lex, lex

    def check_safe_phrases_preserved(self, pred_text: str, safe_phrases: List[str]) -> Tuple[int, int]:
        """Hitung berapa frasa jebakan aman yang muncul utuh di transkrip ASR dan lolos filter safe_patterns."""
        if not safe_phrases:
            return 0, 0
        norm_pred = " " + normalize_text(pred_text) + " "
        found_in_pred = 0
        for sp in safe_phrases:
            sp_norm = normalize_text(sp)
            if sp_norm and f" {sp_norm} " in norm_pred:
                found_in_pred += 1
        return found_in_pred, len(safe_phrases)


def filler_counts(gt: List[str], pred: List[str]) -> Tuple[int, int, int]:
    """Return (tp, n_pred, n_gt) berbasis multiset."""
    g, p = Counter(gt), Counter(pred)
    return sum((g & p).values()), sum(p.values()), sum(g.values())


def prf1(tp: int, n_pred: int, n_gt: int) -> Tuple[float, float, float]:
    """Precision, Recall, F1 dalam % (NaN jika gt=0 dan pred=0)."""
    if n_gt == 0 and n_pred == 0:
        return NAN, NAN, NAN
    precision = (tp / n_pred * 100.0) if n_pred > 0 else 0.0
    recall = (tp / n_gt * 100.0) if n_gt > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return round(precision, 2), round(recall, 2), round(f1, 2)


# ---------------------------------------------------------------------------
# Audio loading & Streaming simulation (Role 1 Sliding Window)
# ---------------------------------------------------------------------------
def load_wav_16k(path: Path) -> Tuple[np.ndarray, float]:
    audio, sr = sf.read(str(path), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=-1)
    if sr != TARGET_SR:
        from scipy.signal import resample

        audio = resample(audio, int(round(len(audio) * TARGET_SR / sr))).astype(np.float32)
    audio = np.asarray(audio, dtype=np.float32)
    return audio, float(len(audio) / TARGET_SR)


def simulate_streaming(
    engine: Any,
    audio: np.ndarray,
    question: str = "",
    window_sec: float = 3.0,
    overlap_sec: float = 0.5,
) -> Dict[str, Any]:
    """Simulasikan Sliding Window persis Role 1 (default window=3.0s, overlap=0.5s, hop=2.5s)."""
    hop_sec = window_sec - overlap_sec
    win_samples = int(window_sec * TARGET_SR)
    hop_samples = int(hop_sec * TARGET_SR)
    committer = TranscriptCommitter()
    latencies: List[float] = []
    chunk_durations: List[float] = []

    offset = 0
    total = len(audio)
    while offset < total:
        end = min(offset + win_samples, total)
        chunk = audio[offset:end]
        if len(chunk) < int(0.3 * TARGET_SR):
            break
        start_sec = offset / float(TARGET_SR)
        end_sec = end / float(TARGET_SR)
        is_tail = end >= total
        commit_until = end_sec if is_tail else max(start_sec, end_sec - overlap_sec)

        res = engine.transcribe(chunk, TARGET_SR, question)
        lat_ms = float(res.get("latency_ms", 0.0))
        latencies.append(lat_ms)
        chunk_durations.append(len(chunk) / float(TARGET_SR))

        seg = AudioSegment(
            audio=chunk,
            start_sec=start_sec,
            end_sec=end_sec,
            commit_until_sec=commit_until,
            is_final=True,
            reason="flush" if is_tail else "window_full",
        )
        committer.apply(seg, res.get("words", []))
        if is_tail:
            break
        offset += hop_samples

    mean_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, int(math.ceil(0.95 * len(sorted_lat))) - 1) if sorted_lat else 0
    p95_ms = round(sorted_lat[p95_idx], 2) if sorted_lat else 0.0
    total_stream_ms = sum(latencies)
    total_chunk_sec = sum(chunk_durations)
    stream_rtf = round((total_stream_ms / 1000.0) / total_chunk_sec, 4) if total_chunk_sec > 0 else 0.0
    load_vs_hop = round((mean_ms / 1000.0) / hop_sec, 4) if hop_sec > 0 else 0.0

    return {
        "windows": len(latencies),
        "mean_latency_ms": mean_ms,
        "p95_latency_ms": p95_ms,
        "stream_rtf": stream_rtf,
        "load_vs_hop": load_vs_hop,
        "under_800ms": mean_ms < 800.0,
        "stitched_text": committer.committed_text,
    }


# ---------------------------------------------------------------------------
# Engine factory untuk 4 model + opsional CPU comparison
# ---------------------------------------------------------------------------
def build_engine(
    engine_key: str,
    models_root: Path,
    device_override: Optional[str] = None,
    num_threads: int = 4,
) -> Tuple[Any, str]:
    if engine_key == "faster-whisper":
        dev = device_override or "auto"
        compute = "int8" if dev == "cpu" else None
        eng = WhisperEngine(model_size="small", device=dev, compute_type=compute, beam_size=1)
        hw = f"{eng.device}/{eng.compute_type} (beam=1)"
        return eng, hw

    if engine_key == "faster-whisper-turbo":
        dev = device_override or "auto"
        compute = "int8" if dev == "cpu" else None
        eng = WhisperLargeTurboEngine(device=dev, compute_type=compute, beam_size=1)
        hw = f"{eng.device}/{eng.compute_type} (beam=1)"
        return eng, hw

    if engine_key == "sherpa-onnx":
        model_dir = models_root / "sherpa-zipformer-id"
        eng = SherpaOnnxEngine(model_path=str(model_dir), num_threads=num_threads)
        return eng, f"cpu/onnx-int8 ({num_threads}T)"

    if engine_key == "wav2vec2":
        model_dir = models_root / "wav2vec2-id"
        eng = Wav2Vec2Engine(model_path=str(model_dir), device=device_override)
        return eng, f"{eng.device}/ctc-fp32"

    raise ValueError(f"Engine tidak dikenal: {engine_key}")


def release_engine(engine: Any) -> None:
    try:
        engine.release()
    except Exception:
        pass
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Summary aggregation (micro-averaged WER & Filler F1)
# ---------------------------------------------------------------------------
def summarize_results(df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []

    def build_row(engine_label: str, hardware: str, category: str, g: pd.DataFrame) -> Dict[str, Any]:
        n_ref = int(g["n_ref_words"].sum())
        full_err = int(g["full_wer_errors"].sum())
        stream_err = int(g["stream_wer_errors"].sum())

        f_p, f_r, f_f1 = prf1(int(g["full_filler_tp"].sum()), int(g["full_filler_pred"].sum()), int(g["filler_gt_total"].sum()))
        fn_p, fn_r, fn_f1 = prf1(int(g["full_nonlex_tp"].sum()), int(g["full_nonlex_pred"].sum()), int(g["filler_gt_nonlex"].sum()))
        fl_p, fl_r, fl_f1 = prf1(int(g["full_lex_tp"].sum()), int(g["full_lex_pred"].sum()), int(g["filler_gt_lex"].sum()))

        sf_p, sf_r, sf_f1 = prf1(int(g["stream_filler_tp"].sum()), int(g["stream_filler_pred"].sum()), int(g["filler_gt_total"].sum()))
        sfn_p, sfn_r, sfn_f1 = prf1(int(g["stream_nonlex_tp"].sum()), int(g["stream_nonlex_pred"].sum()), int(g["filler_gt_nonlex"].sum()))
        sfl_p, sfl_r, sfl_f1 = prf1(int(g["stream_lex_tp"].sum()), int(g["stream_lex_pred"].sum()), int(g["filler_gt_lex"].sum()))

        return {
            "engine": engine_label,
            "hardware": hardware,
            "category": category,
            "n_clips": len(g),
            "total_duration_s": round(float(g["duration_s"].sum()), 2),
            "n_ref_words": n_ref,
            "full_wer_pct": round(full_err / n_ref * 100.0, 2) if n_ref else NAN,
            "stream_wer_pct": round(stream_err / n_ref * 100.0, 2) if n_ref else NAN,
            "full_filler_p": f_p,
            "full_filler_r": f_r,
            "full_filler_f1": f_f1,
            "full_nonlex_p": fn_p,
            "full_nonlex_r": fn_r,
            "full_nonlex_f1": fn_f1,
            "full_lex_p": fl_p,
            "full_lex_r": fl_r,
            "full_lex_f1": fl_f1,
            "stream_filler_p": sf_p,
            "stream_filler_r": sf_r,
            "stream_filler_f1": sf_f1,
            "stream_nonlex_p": sfn_p,
            "stream_nonlex_r": sfn_r,
            "stream_nonlex_f1": sfn_f1,
            "stream_lex_p": sfl_p,
            "stream_lex_r": sfl_r,
            "stream_lex_f1": sfl_f1,
            "full_latency_ms": round(float(g["full_latency_ms"].mean()), 2),
            "full_rtf": round(float(g["full_rtf"].mean()), 4),
            "stream_mean_latency_ms": round(float(g["stream_mean_latency_ms"].mean()), 2),
            "stream_p95_latency_ms": round(float(g["stream_p95_latency_ms"].mean()), 2),
            "stream_rtf": round(float(g["stream_rtf"].mean()), 4),
            "stream_load_vs_hop": round(float(g["stream_load_vs_hop"].mean()), 4),
            "safe_phrases_preserved": int(g["safe_phrases_preserved"].sum()),
            "safe_phrases_total": int(g["safe_phrases_total"].sum()),
        }

    for (eng, hw), eg in df.groupby(["engine", "hardware"], sort=False):
        for cat, cg in eg.groupby("category", sort=True):
            rows.append(build_row(eng, hw, cat, cg))
        rows.append(build_row(eng, hw, "ALL", eg))

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------
def run_benchmark(
    engine_specs: List[Tuple[str, Optional[str], str]],
    dataset_dir: Path,
    fillers_path: Path,
    models_root: Path,
    results_dir: Path,
    window_sec: float = 3.0,
    overlap_sec: float = 0.5,
    num_threads: int = 2,
    append: bool = False,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    gt_path = dataset_dir / "ground_truth.json"
    if not gt_path.is_file():
        raise FileNotFoundError(f"ground_truth.json tidak ditemukan di {gt_path}")
    dataset = json.loads(gt_path.read_text(encoding="utf-8"))
    lexicon = FillerLexicon(json.loads(fillers_path.read_text(encoding="utf-8")))

    results_dir.mkdir(parents=True, exist_ok=True)
    detail_csv = results_dir / "benchmark_d1_d3.csv"
    summary_csv = results_dir / "benchmark_summary.csv"
    transcripts_json = results_dir / "benchmark_transcripts.json"

    rows: List[Dict[str, Any]] = []
    transcripts_log: Dict[str, Dict[str, Any]] = {}
    if append and transcripts_json.is_file():
        try:
            transcripts_log = json.loads(transcripts_json.read_text(encoding="utf-8"))
        except Exception:
            transcripts_log = {}

    for engine_key, dev_override, label in engine_specs:
        print(f"\n{'=' * 72}", flush=True)
        print(f"[BENCHMARK] Memuat engine: {label} (key={engine_key}, device={dev_override or 'auto'})", flush=True)
        print(f"{'=' * 72}", flush=True)
        t0 = time.perf_counter()
        try:
            engine, hardware = build_engine(
                engine_key,
                models_root=models_root,
                device_override=dev_override,
                num_threads=num_threads,
            )
        except Exception as exc:
            print(f"[SKIP] Gagal memuat {label}: {exc}", flush=True)
            continue
        load_s = round(time.perf_counter() - t0, 2)
        print(f"[READY] {label} | hardware={hardware} | load_time={load_s}s", flush=True)
        transcripts_log[label] = {"hardware": hardware, "load_time_s": load_s, "clips": {}}

        for item in dataset:
            rel_file = item["file"]
            wav_path = dataset_dir / rel_file
            if not wav_path.is_file():
                print(f"  [WARN] Audio tidak ditemukan: {wav_path}")
                continue

            audio, duration_s = load_wav_16k(wav_path)
            question = item.get("question", "")
            category = item.get("category", "unknown")
            gt_text = item["transcript"]
            safe_phrases = list(item.get("safe_phrases", []))

            if "fillers" in item:
                gt_nonlex, gt_lex = lexicon.canonicalize_typed(item["fillers"])
            else:
                gt_nonlex, gt_lex = lexicon.extract_typed(gt_text, apply_safe_patterns=True)
            gt_all = gt_nonlex + gt_lex

            # --- Mode 1: Full Audio ---
            full_res = engine.transcribe(audio, TARGET_SR, question)
            full_text = str(full_res.get("text", "") or "")
            full_lat_ms = round(float(full_res.get("latency_ms", 0.0)), 2)
            full_rtf = round((full_lat_ms / 1000.0) / duration_s, 4) if duration_s > 0 else 0.0

            full_err, n_ref, full_wer = compute_word_errors(gt_text, full_text)
            f_pred_nonlex, f_pred_lex = lexicon.extract_typed(full_text, apply_safe_patterns=True)
            f_pred_all = f_pred_nonlex + f_pred_lex
            f_tp, f_np, f_ng = filler_counts(gt_all, f_pred_all)
            fn_tp, fn_np, fn_ng = filler_counts(gt_nonlex, f_pred_nonlex)
            fl_tp, fl_np, fl_ng = filler_counts(gt_lex, f_pred_lex)
            f_p, f_r, f_f1 = prf1(f_tp, f_np, f_ng)
            fn_p, fn_r, fn_f1 = prf1(fn_tp, fn_np, fn_ng)
            fl_p, fl_r, fl_f1 = prf1(fl_tp, fl_np, fl_ng)
            safe_preserved, safe_total = lexicon.check_safe_phrases_preserved(full_text, safe_phrases)

            # --- Mode 2: Streaming Sliding Window (Role 1) ---
            stream_res = simulate_streaming(
                engine,
                audio,
                question=question,
                window_sec=window_sec,
                overlap_sec=overlap_sec,
            )
            stream_text = str(stream_res["stitched_text"] or "")
            stream_err, _, stream_wer = compute_word_errors(gt_text, stream_text)
            s_pred_nonlex, s_pred_lex = lexicon.extract_typed(stream_text, apply_safe_patterns=True)
            s_pred_all = s_pred_nonlex + s_pred_lex
            sf_tp, sf_np, sf_ng = filler_counts(gt_all, s_pred_all)
            sfn_tp, sfn_np, sfn_ng = filler_counts(gt_nonlex, s_pred_nonlex)
            sfl_tp, sfl_np, sfl_ng = filler_counts(gt_lex, s_pred_lex)
            sf_p, sf_r, sf_f1 = prf1(sf_tp, sf_np, sf_ng)
            sfn_p, sfn_r, sfn_f1 = prf1(sfn_tp, sfn_np, sfn_ng)
            sfl_p, sfl_r, sfl_f1 = prf1(sfl_tp, sfl_np, sfl_ng)

            print(
                f"  {rel_file:28s} | Full WER={full_wer:5.1f}% RTF={full_rtf:.4f} F1={str(f_f1):>5s}% "
                f"(NL={str(fn_f1):>5s}%, L={str(fl_f1):>5s}%) | "
                f"Stream WER={stream_wer:5.1f}% Lat={stream_res['mean_latency_ms']:6.1f}ms",
                flush=True,
            )

            rows.append(
                {
                    "engine": label,
                    "hardware": hardware,
                    "file": rel_file,
                    "category": category,
                    "duration_s": round(duration_s, 2),
                    "n_ref_words": n_ref,
                    "full_wer_errors": full_err,
                    "full_wer_pct": full_wer,
                    "stream_wer_errors": stream_err,
                    "stream_wer_pct": stream_wer,
                    "filler_gt_total": f_ng,
                    "filler_gt_nonlex": fn_ng,
                    "filler_gt_lex": fl_ng,
                    "full_filler_tp": f_tp,
                    "full_filler_pred": f_np,
                    "full_filler_p": f_p,
                    "full_filler_r": f_r,
                    "full_filler_f1": f_f1,
                    "full_nonlex_tp": fn_tp,
                    "full_nonlex_pred": fn_np,
                    "full_nonlex_p": fn_p,
                    "full_nonlex_r": fn_r,
                    "full_nonlex_f1": fn_f1,
                    "full_lex_tp": fl_tp,
                    "full_lex_pred": fl_np,
                    "full_lex_p": fl_p,
                    "full_lex_r": fl_r,
                    "full_lex_f1": fl_f1,
                    "stream_filler_tp": sf_tp,
                    "stream_filler_pred": sf_np,
                    "stream_filler_p": sf_p,
                    "stream_filler_r": sf_r,
                    "stream_filler_f1": sf_f1,
                    "stream_nonlex_tp": sfn_tp,
                    "stream_nonlex_pred": sfn_np,
                    "stream_nonlex_p": sfn_p,
                    "stream_nonlex_r": sfn_r,
                    "stream_nonlex_f1": sfn_f1,
                    "stream_lex_tp": sfl_tp,
                    "stream_lex_pred": sfl_np,
                    "stream_lex_p": sfl_p,
                    "stream_lex_r": sfl_r,
                    "stream_lex_f1": sfl_f1,
                    "full_latency_ms": full_lat_ms,
                    "full_rtf": full_rtf,
                    "stream_windows": stream_res["windows"],
                    "stream_mean_latency_ms": stream_res["mean_latency_ms"],
                    "stream_p95_latency_ms": stream_res["p95_latency_ms"],
                    "stream_rtf": stream_res["stream_rtf"],
                    "stream_load_vs_hop": stream_res["load_vs_hop"],
                    "stream_under_800ms": stream_res["under_800ms"],
                    "safe_phrases_preserved": safe_preserved,
                    "safe_phrases_total": safe_total,
                }
            )

            transcripts_log[label]["clips"][rel_file] = {
                "category": category,
                "ground_truth": gt_text,
                "gt_fillers_nonlex": gt_nonlex,
                "gt_fillers_lex": gt_lex,
                "full_pred": full_text,
                "full_pred_nonlex": f_pred_nonlex,
                "full_pred_lex": f_pred_lex,
                "stream_pred": stream_text,
                "stream_pred_nonlex": s_pred_nonlex,
                "stream_pred_lex": s_pred_lex,
            }

        release_engine(engine)

    df_new = pd.DataFrame(rows)
    if df_new.empty:
        raise RuntimeError("Tidak ada engine yang berhasil dijalankan.")

    if append and detail_csv.is_file():
        df_old = pd.read_csv(detail_csv)
        new_engines = set(df_new["engine"].unique())
        df_old = df_old[~df_old["engine"].isin(new_engines)]
        df = pd.concat([df_old, df_new], ignore_index=True)
    else:
        df = df_new

    summary_df = summarize_results(df)

    df.to_csv(detail_csv, index=False)
    summary_df.to_csv(summary_csv, index=False)
    transcripts_json.write_text(json.dumps(transcripts_log, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 72)
    print("RINGKASAN HASIL BENCHMARK (D1 / D2 / D3 / ALL)")
    print("=" * 72)
    cols = [
        "engine",
        "hardware",
        "category",
        "full_wer_pct",
        "stream_wer_pct",
        "full_filler_f1",
        "full_nonlex_f1",
        "full_lex_f1",
        "full_rtf",
        "stream_mean_latency_ms",
    ]
    print(summary_df[cols].to_string(index=False))
    print(f"\n[SAVED] {detail_csv}")
    print(f"[SAVED] {summary_csv}")
    print(f"[SAVED] {transcripts_json}")
    return df, summary_df


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Benchmark 4 Model ASR Rhetorica AI pada Dataset D1-D3 (Role 6).")
    ap.add_argument("--engines", nargs="+", default=ALL_ENGINES, choices=ALL_ENGINES)
    ap.add_argument("--include-cpu-whisper", action="store_true", help="Tambahkan profil CPU INT8 untuk faster-whisper & faster-whisper-turbo guna analisis trade-off CPU vs GPU.")
    ap.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    ap.add_argument("--fillers", type=Path, default=DEFAULT_FILLERS_PATH)
    ap.add_argument("--models-root", type=Path, default=DEFAULT_MODELS_ROOT)
    ap.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    ap.add_argument("--window-sec", type=float, default=3.0)
    ap.add_argument("--overlap-sec", type=float, default=0.5)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--append", action="store_true", help="Gabungkan hasil ke benchmark_d1_d3.csv yang sudah ada (menimpa hanya engine yang baru dijalankan).")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    specs: List[Tuple[str, Optional[str], str]] = [(e, None, e) for e in args.engines]
    if args.include_cpu_whisper:
        if "faster-whisper" in args.engines:
            specs.append(("faster-whisper", "cpu", "faster-whisper (CPU)"))
        if "faster-whisper-turbo" in args.engines:
            specs.append(("faster-whisper-turbo", "cpu", "faster-whisper-turbo (CPU)"))

    run_benchmark(
        engine_specs=specs,
        dataset_dir=args.dataset_dir,
        fillers_path=args.fillers,
        models_root=args.models_root,
        results_dir=args.results_dir,
        window_sec=args.window_sec,
        overlap_sec=args.overlap_sec,
        num_threads=args.threads,
        append=args.append,
    )


if __name__ == "__main__":
    main()
