"""
run_benchmark.py -- Stream B2 (Rhetorica AI)

Menghitung WER (%), Filler Precision/Recall/F1 (%), Latency (ms), dan RTF
secara seragam untuk semua engine pada dataset uji (D1/D2/D3).

Format dataset_uji/ground_truth.json (dibuat tim, satu entri per klip):
[
  {"file": "d1_01.wav", "category": "D1_Baseline",
   "transcript": "saya memiliki pengalaman ...",
   "fillers": []},                       # opsional; jika tidak ada, diekstrak dari transcript
  {"file": "d2_01.wav", "category": "D2_Fast_Anxious",
   "transcript": "jadi ehm proyek ... kayak microservices",
   "fillers": ["jadi", "ehm", "kayak"]}
]
"""
import argparse
import json
import os
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

import jiwer
import librosa
import numpy as np
import pandas as pd

from asr_engine import TARGET_SR, get_asr_engine

NAN = float("nan")


# ---------------------------------------------------------------------
# Normalisasi (HARUS sama untuk semua engine agar WER adil)
# ---------------------------------------------------------------------
def normalize_text(text: str) -> str:
    """Huruf kecil, hapus tanda baca, rapikan spasi. Kata filler dipertahankan."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------
# WER
# ---------------------------------------------------------------------
def word_errors(gt: str, pred: str) -> Tuple[int, int]:
    """Return (jumlah error S+D+I, jumlah kata referensi). Aman untuk teks kosong."""
    n_ref = len(gt.split())
    if n_ref == 0:
        return 0, 0
    if not pred.strip():
        return n_ref, n_ref  # semua kata terhapus
    return round(jiwer.wer(gt, pred) * n_ref), n_ref


# ---------------------------------------------------------------------
# Filler
# ---------------------------------------------------------------------
class FillerLexicon:
    """
    Pembaca fillers_id.json. Mendukung dua format:
      - format TIM (v1.1.0): kunci non_lexical_fillers / lexical_fillers + normalization
      - format sederhana PRD 6.1: kunci non_lexical / lexical (cadangan)
    Memakai aturan normalisasi dan kanonikalisasi yang SAMA dengan aggregator.py, jadi hitungan
    Filler F1 konsisten dengan pipeline. Aturan konteks (safe_patterns, jeda) sengaja tidak
    dipakai: benchmark ini mengukur kemampuan ASR MENANGKAP kata, bukan akurasi deteksi filler.
    """

    def __init__(self, data: dict):
        if "non_lexical_fillers" in data or "lexical_fillers" in data:
            norm = data.get("normalization", {})
            entries = list(data.get("non_lexical_fillers", [])) + list(data.get("lexical_fillers", []))
            self.fmt = "tim v" + str(data.get("version", "?"))
        else:
            norm = {
                "elongated_vocal_collapse": {"enabled": True, "pattern": r"(.)\1{2,}", "replacement": r"\1\1"},
                "canonical_variants": {},
            }
            entries = [
                {"canonical": f, "variants": [f], "regex_patterns": []}
                for f in list(data.get("non_lexical", [])) + list(data.get("lexical", []))
            ]
            self.fmt = "sederhana"

        self._steps = []
        for key in ("elongated_vocal_collapse", "general_repeated_chars"):
            cfg = norm.get(key, {})
            if cfg.get("enabled", True) and cfg.get("pattern"):
                self._steps.append((re.compile(cfg["pattern"]), cfg.get("replacement", r"\1")))
        self._canon_map = {k.lower(): v for k, v in norm.get("canonical_variants", {}).items()}

        self._single = []  # (canonical, set_varian, [regex])
        self._multi = []   # (canonical, [regex frasa])
        for e in entries:
            canonical = str(e.get("canonical", "")).lower()
            variants = [str(v).lower() for v in e.get("variants", [canonical])] or [canonical]
            pats = list(e.get("regex_patterns", []))
            multi_pats = [p for p in pats if "\\s" in p or " " in p]
            single_pats = [p for p in pats if p not in multi_pats]
            single_vars = {v for v in variants if " " not in v}
            multi_vars = [v for v in variants if " " in v]
            if " " not in canonical:
                single_vars.add(canonical)
            if single_vars or single_pats:
                self._single.append((canonical, single_vars, [re.compile(p, re.I) for p in single_pats]))
            if multi_vars or multi_pats or " " in canonical:
                regs = [re.compile(r"\b" + re.escape(v).replace(r"\ ", r"\s+") + r"\b") for v in multi_vars]
                regs += [re.compile(p, re.I) for p in multi_pats]
                self._multi.append((canonical, regs))

    def normalize_token(self, token: str) -> str:
        t = re.sub(r"^[^\w]+|[^\w]+$", "", token.strip().lower())
        for pattern, repl in self._steps:
            t = pattern.sub(repl, t)
        return t

    def _single_canonical(self, norm_tok: str) -> Optional[str]:
        for canonical, variants, regs in self._single:
            if norm_tok in variants or any(r.fullmatch(norm_tok) for r in regs):
                return self._canon_map.get(norm_tok, canonical)
        return None

    def extract(self, text: str) -> List[str]:
        """Daftar filler (bentuk kanonik) dari teks. Frasa multi-kata dicocokkan lebih dulu."""
        tokens = [self.normalize_token(t) for t in normalize_text(text).split()]
        tokens = [t for t in tokens if t]
        joined = " " + " ".join(tokens) + " "
        found: List[str] = []
        for canonical, regs in self._multi:
            for r in regs:
                for m in list(r.finditer(joined)):
                    phrase = m.group(0).strip()
                    found.append(self._canon_map.get(phrase, canonical))
                joined = r.sub(" \x00 ", joined)  # tutup agar kata penyusunnya tidak terhitung lagi
        for tok in joined.split():
            if tok == "\x00":
                continue
            c = self._single_canonical(tok)
            if c is not None:
                found.append(c)
        return found

    def canonicalize(self, fillers: List[str]) -> List[str]:
        """Samakan anotasi filler manual (ground truth) dengan bentuk kanonik yang sama."""
        out: List[str] = []
        for f in fillers:
            norm = " ".join(t for t in (self.normalize_token(x) for x in f.split()) if t)
            c = self._canon_map.get(norm) if " " in norm else self._single_canonical(norm)
            out.append(c if c is not None else norm)
        return out


def filler_counts(gt: List[str], pred: List[str]) -> Tuple[int, int, int]:
    """Return (true_positive, jumlah_prediksi, jumlah_ground_truth) berbasis multiset."""
    g, p = Counter(gt), Counter(pred)
    return sum((g & p).values()), sum(p.values()), sum(g.values())


def prf1(tp: int, n_pred: int, n_gt: int) -> Tuple[float, float, float]:
    """P/R/F1 dalam %. NaN jika tidak ada filler sama sekali (tidak bisa dinilai)."""
    if n_pred == 0 and n_gt == 0:
        return NAN, NAN, NAN
    precision = tp / n_pred * 100.0 if n_pred else 0.0
    recall = tp / n_gt * 100.0 if n_gt else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return round(precision, 2), round(recall, 2), round(f1, 2)


# ---------------------------------------------------------------------
# Ringkasan (WER & Filler dihitung gabungan/micro, bukan rata-rata per klip)
# ---------------------------------------------------------------------
def summarize(df: pd.DataFrame) -> pd.DataFrame:
    def agg(g: pd.DataFrame) -> pd.Series:
        errors, n_ref = g["wer_errors"].sum(), g["n_ref_words"].sum()
        p, r, f = prf1(int(g["filler_tp"].sum()), int(g["filler_pred"].sum()), int(g["filler_gt"].sum()))
        return pd.Series(
            {
                "n_clips": len(g),
                "wer_percent": round(errors / n_ref * 100.0, 2) if n_ref else NAN,
                "filler_precision": p,
                "filler_recall": r,
                "filler_f1": f,
                "latency_ms": round(g["latency_ms"].mean(), 2),
                "rtf": round(g["rtf"].mean(), 4),
            }
        )

    per_cat = df.groupby(["engine", "category"]).apply(agg)
    overall = df.groupby("engine").apply(agg)
    overall.index = pd.MultiIndex.from_tuples([(e, "ALL") for e in overall.index], names=["engine", "category"])
    return pd.concat([per_cat, overall]).sort_index()


# ---------------------------------------------------------------------
# Main benchmark
# ---------------------------------------------------------------------
def build_engine_kwargs(
    engine_name: str, models_root: str, device: Optional[str], num_threads: int
) -> dict:
    if engine_name == "wav2vec2":
        kw = {"model_path": os.path.join(models_root, "wav2vec2-id")}
        if device:
            kw["device"] = device
        return kw
    if engine_name in ("sherpa", "sherpa-onnx", "zipformer"):
        return {
            "model_path": os.path.join(models_root, "sherpa-zipformer-id"),
            "num_threads": num_threads,
        }
    return {}  # faster-whisper dll: konfigurasi milik Stream B1


def run_benchmark(
    engines: List[str],
    dataset_dir: str,
    fillers_path: str,
    models_root: str,
    output_csv: str,
    summary_csv: str,
    device: Optional[str],
    num_threads: int = 2,
) -> None:
    gt_path = os.path.join(dataset_dir, "ground_truth.json")
    if not os.path.exists(gt_path):
        raise FileNotFoundError(
            f"{gt_path} tidak ditemukan. Minta ground truth 30 klip dari tim "
            "(format ada di docstring file ini)."
        )
    with open(gt_path, encoding="utf-8") as f:
        dataset = json.load(f)
    with open(fillers_path, encoding="utf-8") as f:
        lexicon = FillerLexicon(json.load(f))
    print(f"[INFO] Leksikon filler: format {lexicon.fmt}")

    records = []
    for engine_name in engines:
        print(f"\n=== Menguji engine: {engine_name.upper()} ===")
        try:
            engine = get_asr_engine(
                engine_name, **build_engine_kwargs(engine_name, models_root, device, num_threads)
            )
        except Exception as e:  # noqa: BLE001
            print(f"[SKIP] Gagal memuat {engine_name}: {e}")
            continue

        engine.transcribe(np.zeros(TARGET_SR, dtype=np.float32), TARGET_SR)  # warm-up

        for item in dataset:
            wav_path = os.path.join(dataset_dir, item["file"])
            if not os.path.exists(wav_path):
                print(f"[WARN] File audio tidak ada, dilewati: {wav_path}")
                continue

            audio, _ = librosa.load(wav_path, sr=TARGET_SR, mono=True)
            duration = len(audio) / TARGET_SR
            res = engine.transcribe(audio, TARGET_SR)

            gt_clean = normalize_text(item["transcript"])
            pred_clean = normalize_text(res["text"])
            errors, n_ref = word_errors(gt_clean, pred_clean)

            gt_fillers = (
                lexicon.canonicalize(item["fillers"])
                if "fillers" in item
                else lexicon.extract(item["transcript"])
            )
            pred_fillers = lexicon.extract(res["text"])
            tp, n_pred, n_gt = filler_counts(gt_fillers, pred_fillers)
            p, r, f1 = prf1(tp, n_pred, n_gt)

            records.append(
                {
                    "engine": engine_name,
                    "category": item.get("category", "General"),
                    "file": item["file"],
                    "duration_sec": round(duration, 2),
                    "wer_percent": round(errors / n_ref * 100.0, 2) if n_ref else NAN,
                    "wer_errors": errors,
                    "n_ref_words": n_ref,
                    "filler_precision": p,
                    "filler_recall": r,
                    "filler_f1": f1,
                    "filler_tp": tp,
                    "filler_pred": n_pred,
                    "filler_gt": n_gt,
                    "latency_ms": res["latency_ms"],
                    "rtf": round((res["latency_ms"] / 1000.0) / duration, 4) if duration > 0 else NAN,
                    "gt_transcript": gt_clean,
                    "pred_transcript": pred_clean,
                }
            )

        engine.release()

    if not records:
        print("\n[!] Tidak ada hasil. Periksa model, dataset, dan path.")
        return

    df = pd.DataFrame(records)
    df.to_csv(output_csv, index=False)
    summary = summarize(df)
    summary.to_csv(summary_csv)

    print(f"\nDetail per klip : {output_csv}")
    print(f"Ringkasan       : {summary_csv}")
    print("\n=== RINGKASAN (WER & Filler = gabungan seluruh klip) ===")
    print(summary.to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Benchmark Multi-Model ASR - Rhetorica AI (Stream B2)")
    ap.add_argument("--engines", nargs="+", default=["wav2vec2", "sherpa"],
                    help="contoh: wav2vec2 sherpa faster-whisper")
    ap.add_argument("--dataset_dir", default="dataset_uji")
    ap.add_argument("--fillers_path", default="fillers_id.json")
    ap.add_argument("--models_root", default="models")
    ap.add_argument("--output_csv", default="benchmark_results.csv")
    ap.add_argument("--summary_csv", default="benchmark_summary.csv")
    ap.add_argument("--device", default=None, choices=[None, "cpu", "cuda"],
                    help="paksa device Wav2Vec2 (Sherpa-ONNX selalu CPU). Pakai 'cpu' agar RTF adil.")
    ap.add_argument("--num_threads", type=int, default=2,
                    help="jumlah thread CPU untuk Sherpa-ONNX (catat nilainya di laporan)")
    a = ap.parse_args()

    run_benchmark(a.engines, a.dataset_dir, a.fillers_path, a.models_root,
                  a.output_csv, a.summary_csv, a.device, a.num_threads)
