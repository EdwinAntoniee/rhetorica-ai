"""
Stream B3 - Evaluasi Head-to-Head Faster-Whisper `large-v3-turbo` vs `whisper-small` vs `sherpa-onnx`.

Fitur:
- Default: evaluasi pada `Stream A/tes_suara.wav` (ground truth 29 kata dari `Stream A/test.py`)
  dalam dua mode:
    1) Full-Clip Evaluation: WER (%), Filler Precision/Recall/F1 (%), Latency (ms), RTF
    2) Streaming Simulation (WINDOW=3.0s, OVERLAP=0.5s, HOP=2.5s + TranscriptCommitter Role 1):
       Mean Latency (ms), p95 Latency (ms), Load vs Hop, Target <800 ms, Stitched WER (%)
- Dataset Mode (`--dataset_dir`): mendukung `ground_truth.json` (format sama dengan Stream B2)
  untuk evaluasi lintas kategori D1_Baseline / D2_Fast_Anxious / D3_Noisy.
- Ekspor otomatis ke `Stream B3/results/benchmark_summary.csv` & `benchmark_report.md`.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf

from whisper_turbo_engine import TARGET_SR, WhisperLargeTurboEngine

from app.core.buffer_manager import AudioSegment
from app.core.transcript import TranscriptCommitter
from app.services.stream_b.sherpa_engine import SherpaOnnxEngine
from app.services.stream_b.whisper_engine import WhisperEngine

STREAM_B3_DIR = Path(__file__).resolve().parent
REPO_ROOT = STREAM_B3_DIR.parent
DEFAULT_WAV = REPO_ROOT / "Stream A" / "tes_suara.wav"
DEFAULT_FILLERS = REPO_ROOT / "Stream A" / "fillers_id.json"
DEFAULT_RESULTS_DIR = STREAM_B3_DIR / "results"

# Transkrip referensi resmi 29 kata untuk Stream A/tes_suara.wav (dari Stream A/test.py)
DEFAULT_TES_SUARA_GT = {
    "file": str(DEFAULT_WAV),
    "category": "StreamA_Demo",
    "question": "Perkenalkan diri Anda dan ceritakan pengalaman membangun sistem audio atau backend.",
    "transcript": (
        "Perkenalkan, nama saya Yosuke. "
        "Saya terbiasa membangun sistem backend dan pengolahan sinyal audio. "
        "Ehm, jadi kemarin saya mengerjakan proyek speech recognition. "
        "Lalu mengekstrak fitur suara dan jeda secara real-time."
    ),
    "fillers": ["ehm", "jadi"],
}


def normalize_text(text: str) -> str:
    """Normalisasi seragam (huruf kecil, tanpa tanda baca, filler dipertahankan)."""
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return " ".join(cleaned.split())


def word_errors(reference: str, hypothesis: str) -> Tuple[int, int]:
    """Hitung (S+D+I, N_ref) persis dengan Levenshtein WER."""
    ref = normalize_text(reference).split()
    hyp = normalize_text(hypothesis).split()
    n_ref = len(ref)
    if n_ref == 0:
        return 0, 0
    if not hyp:
        return n_ref, n_ref

    prev = list(range(len(hyp) + 1))
    for i, r_word in enumerate(ref, start=1):
        curr = [i] + [0] * len(hyp)
        for j, h_word in enumerate(hyp, start=1):
            cost = 0 if r_word == h_word else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1], n_ref


def compute_wer_pct(errors: int, n_ref: int) -> float:
    return round((errors / n_ref) * 100.0, 2) if n_ref > 0 else float("nan")


class FillerLexicon:
    """Pembaca `Stream A/fillers_id.json` untuk evaluasi Filler Precision/Recall/F1."""

    def __init__(self, data: Dict[str, Any]) -> None:
        norm = data.get("normalization", {})
        entries = list(data.get("non_lexical_fillers", [])) + list(data.get("lexical_fillers", []))
        self._steps = []
        for key in ("elongated_vocal_collapse", "general_repeated_chars"):
            cfg = norm.get(key, {})
            if cfg.get("enabled", True) and cfg.get("pattern"):
                self._steps.append((re.compile(cfg["pattern"]), cfg.get("replacement", r"\1")))
        self._canon_map = {k.lower(): v for k, v in norm.get("canonical_variants", {}).items()}

        self._single = []
        self._multi = []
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
        tokens = [self.normalize_token(t) for t in normalize_text(text).split()]
        tokens = [t for t in tokens if t]
        joined = " " + " ".join(tokens) + " "
        found: List[str] = []
        for canonical, regs in self._multi:
            for r in regs:
                for m in list(r.finditer(joined)):
                    phrase = m.group(0).strip()
                    found.append(self._canon_map.get(phrase, canonical))
                joined = r.sub(" \x00 ", joined)
        for tok in joined.split():
            if tok == "\x00":
                continue
            c = self._single_canonical(tok)
            if c is not None:
                found.append(c)
        return found

    def canonicalize(self, fillers: List[str]) -> List[str]:
        out: List[str] = []
        for f in fillers:
            norm = " ".join(t for t in (self.normalize_token(x) for x in f.split()) if t)
            c = self._canon_map.get(norm) if " " in norm else self._single_canonical(norm)
            out.append(c if c is not None else norm)
        return out


def filler_prf1(gt: List[str], pred: List[str]) -> Tuple[float, float, float, int, int, int]:
    g, p = Counter(gt), Counter(pred)
    tp = sum((g & p).values())
    n_pred = sum(p.values())
    n_gt = sum(g.values())
    if n_gt == 0 and n_pred == 0:
        return float("nan"), float("nan"), float("nan"), tp, n_pred, n_gt
    prec = (tp / n_pred * 100.0) if n_pred > 0 else 0.0
    rec = (tp / n_gt * 100.0) if n_gt > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return round(prec, 2), round(rec, 2), round(f1, 2), tp, n_pred, n_gt


def load_wav_16k(path: Path) -> np.ndarray:
    audio, sr = sf.read(str(path), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=-1)
    if sr != TARGET_SR:
        from scipy.signal import resample

        audio = resample(audio, int(round(len(audio) * TARGET_SR / sr))).astype(np.float32)
    return np.asarray(audio, dtype=np.float32)


def simulate_streaming(
    engine: Any,
    audio: np.ndarray,
    question: str = "",
    window_sec: float = 3.0,
    overlap_sec: float = 0.5,
) -> Dict[str, Any]:
    """Simulasikan jendela geser persis Role 1 (window=3.0s, overlap=0.5s, hop=2.5s)."""
    hop_sec = window_sec - overlap_sec
    win_samples = int(window_sec * TARGET_SR)
    hop_samples = int(hop_sec * TARGET_SR)
    committer = TranscriptCommitter()
    latencies: List[float] = []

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
        latencies.append(float(res.get("latency_ms", 0.0)))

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

    mean_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, int(math.ceil(0.95 * len(sorted_lat))) - 1) if sorted_lat else 0
    p95_ms = round(sorted_lat[p95_idx], 1) if sorted_lat else 0.0
    load_vs_hop = round((mean_ms / 1000.0) / hop_sec, 3) if hop_sec > 0 else 0.0

    return {
        "windows": len(latencies),
        "mean_latency_ms": mean_ms,
        "p95_latency_ms": p95_ms,
        "load_vs_hop": load_vs_hop,
        "under_800ms": mean_ms < 800.0,
        "stitched_text": committer.committed_text,
    }


def build_engine(engine_key: str) -> Tuple[Any, str]:
    if engine_key == "large-v3-turbo":
        eng = WhisperLargeTurboEngine(beam_size=1)
        return eng, f"{eng.device}/{eng.compute_type} (beam=1)"
    if engine_key == "whisper-small":
        eng = WhisperEngine(model_size="small", beam_size=1)
        return eng, f"{eng.device}/{eng.compute_type} (beam=1)"
    if engine_key == "sherpa-onnx":
        eng = SherpaOnnxEngine()
        return eng, "cpu/onnx-int8"
    raise ValueError(f"Engine tidak dikenal: {engine_key}")


def format_num(val: float, suffix: str = "") -> str:
    if isinstance(val, float) and math.isnan(val):
        return "-"
    return f"{val}{suffix}"


def run_benchmark(
    items: List[Dict[str, Any]],
    engine_keys: List[str],
    fillers_path: Path,
    results_dir: Path,
) -> List[Dict[str, Any]]:
    lexicon = FillerLexicon(json.loads(fillers_path.read_text(encoding="utf-8")))
    rows: List[Dict[str, Any]] = []

    for engine_key in engine_keys:
        print(f"\n=== Memuat engine: {engine_key} ===")
        try:
            engine, hw_info = build_engine(engine_key)
        except Exception as exc:
            print(f"[SKIP] Gagal memuat {engine_key}: {exc}")
            continue

        try:
            # Warm-up 1 detik
            first_audio = load_wav_16k(Path(items[0]["file"]))
            engine.transcribe(first_audio[:TARGET_SR], TARGET_SR)

            total_err = total_ref = 0
            stream_err = stream_ref = 0
            gt_all: List[str] = []
            pred_all: List[str] = []
            total_ms = 0.0
            total_sec = 0.0
            stream_means: List[float] = []
            stream_p95s: List[float] = []
            last_full_text = ""
            last_stream_text = ""

            for item in items:
                audio = load_wav_16k(Path(item["file"]))
                dur_sec = len(audio) / float(TARGET_SR)
                question = item.get("question", "")

                full_res = engine.transcribe(audio, TARGET_SR, question)
                err, n_ref = word_errors(item["transcript"], full_res["text"])
                total_err += err
                total_ref += n_ref
                total_ms += float(full_res["latency_ms"])
                total_sec += dur_sec
                last_full_text = full_res["text"]

                gt_fillers = (
                    lexicon.canonicalize(item["fillers"])
                    if "fillers" in item
                    else lexicon.extract(item["transcript"])
                )
                pred_fillers = lexicon.extract(full_res["text"])
                gt_all.extend(gt_fillers)
                pred_all.extend(pred_fillers)

                st = simulate_streaming(engine, audio, question=question, window_sec=3.0, overlap_sec=0.5)
                s_err, s_ref = word_errors(item["transcript"], st["stitched_text"])
                stream_err += s_err
                stream_ref += s_ref
                stream_means.append(st["mean_latency_ms"])
                stream_p95s.append(st["p95_latency_ms"])
                last_stream_text = st["stitched_text"]

            prec, rec, f1, tp, n_pred, n_gt = filler_prf1(gt_all, pred_all)
            mean_stream_ms = round(sum(stream_means) / len(stream_means), 1)
            max_p95_ms = round(max(stream_p95s), 1)
            row = {
                "engine": engine_key,
                "hardware": hw_info,
                "clips": len(items),
                "full_wer_pct": compute_wer_pct(total_err, total_ref),
                "stream_wer_pct": compute_wer_pct(stream_err, stream_ref),
                "filler_precision_pct": prec,
                "filler_recall_pct": rec,
                "filler_f1_pct": f1,
                "filler_hits": f"{tp}/{n_gt} (pred {n_pred})",
                "full_latency_ms": round(total_ms / len(items), 1),
                "full_rtf": round((total_ms / 1000.0) / total_sec, 4) if total_sec > 0 else 0.0,
                "stream_mean_ms": mean_stream_ms,
                "stream_p95_ms": max_p95_ms,
                "stream_load_vs_hop": round((mean_stream_ms / 1000.0) / 2.5, 3),
                "target_under_800ms": "PASS" if mean_stream_ms < 800.0 else "FAIL",
                "sample_full_transcript": last_full_text,
                "sample_stream_transcript": last_stream_text,
            }
            rows.append(row)
            print(
                f"[DONE] {engine_key} ({hw_info}) | Full WER={row['full_wer_pct']}% | "
                f"Stream WER={row['stream_wer_pct']}% | Filler F1={row['filler_f1_pct']}% | "
                f"Stream Mean={row['stream_mean_ms']} ms (p95 {row['stream_p95_ms']} ms) | RTF={row['full_rtf']}"
            )
            print(f"       Full  : {last_full_text}")
            print(f"       Stream: {last_stream_text}")
        finally:
            engine.release()

    if rows:
        results_dir.mkdir(parents=True, exist_ok=True)
        csv_path = results_dir / "benchmark_summary.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

        md_lines = [
            "# Hasil Benchmark Head-to-Head Stream B3 (`large-v3-turbo`)",
            "",
            f"- **Jumlah klip uji:** {len(items)}",
            "- **Konfigurasi streaming Role 1:** `WINDOW_SEC = 3.0s`, `OVERLAP_SEC = 0.5s`, `HOP = 2.5s`, `beam_size = 1`",
            "",
            "| Engine | Hardware | Full WER | Stream WER | Filler F1 (Hits) | Full Latency / RTF | Stream Mean / p95 | Target <800ms |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for r in rows:
            md_lines.append(
                f"| `{r['engine']}` | {r['hardware']} | **{format_num(r['full_wer_pct'], '%')}** | "
                f"{format_num(r['stream_wer_pct'], '%')} | {format_num(r['filler_f1_pct'], '%')} ({r['filler_hits']}) | "
                f"{r['full_latency_ms']} ms / {r['full_rtf']} | **{r['stream_mean_ms']} ms** / {r['stream_p95_ms']} ms | "
                f"**{r['target_under_800ms']}** |"
            )
        md_lines.extend(["", "## Perbandingan Transkrip Sampel", ""])
        md_lines.append(f"- **Ground Truth:** {items[-1]['transcript']}")
        for r in rows:
            md_lines.append(f"- **`{r['engine']}` (Full):** {r['sample_full_transcript']}")
            md_lines.append(f"- **`{r['engine']}` (Stream 3.0s):** {r['sample_stream_transcript']}")

        md_path = results_dir / "benchmark_report.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        print(f"\nTersimpan: {csv_path}\nTersimpan: {md_path}")

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark head-to-head Stream B3 (large-v3-turbo)")
    parser.add_argument("--dataset_dir", default="", help="Folder berisi ground_truth.json & file .wav")
    parser.add_argument(
        "--engines",
        nargs="+",
        default=["large-v3-turbo", "whisper-small", "sherpa-onnx"],
        help="Daftar engine yang dibandingkan",
    )
    parser.add_argument("--fillers_path", default=str(DEFAULT_FILLERS))
    parser.add_argument("--results_dir", default=str(DEFAULT_RESULTS_DIR))
    args = parser.parse_args()

    if args.dataset_dir:
        ds_dir = Path(args.dataset_dir)
        gt_raw = json.loads((ds_dir / "ground_truth.json").read_text(encoding="utf-8"))
        items = [
            {**entry, "file": str(ds_dir / entry["file"])}
            for entry in gt_raw
            if (ds_dir / entry["file"]).is_file()
        ]
        if not items:
            raise SystemExit(f"Tidak ada file audio valid di {ds_dir}.")
    else:
        items = [DEFAULT_TES_SUARA_GT]

    run_benchmark(items, args.engines, Path(args.fillers_path), Path(args.results_dir))


if __name__ == "__main__":
    main()
