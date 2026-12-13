"""
Stream B3 - Eksperimen Ablasi Ukuran Sliding Window (WINDOW_SEC & OVERLAP_SEC).

Membandingkan pengaruh ukuran jendela geser Role 1 terhadap:
  - Stream WER (%) & pengurangan kata terpotong di tepi segmen
  - Streaming Filler Precision / Recall / F1 (%)
  - Mean Latency (ms), p95 Latency (ms), dan Load vs Hop (target < 1.0 & < 800 ms)

Mendukung default `Stream A/tes_suara.wav` maupun `--dataset_dir` (`ground_truth.json`).
Output tersimpan otomatis di `Stream B3/results/window_ablation.csv` dan `window_ablation.md`.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from evaluate_turbo import (
    DEFAULT_FILLERS,
    DEFAULT_RESULTS_DIR,
    DEFAULT_TES_SUARA_GT,
    FillerLexicon,
    build_engine,
    compute_wer_pct,
    filler_prf1,
    format_num,
    load_wav_16k,
    simulate_streaming,
    word_errors,
)

# Daftar konfigurasi (label, window_sec, overlap_sec) yang diuji
WINDOW_CONFIGS: List[Tuple[str, float, float]] = [
    ("W3.0 / O0.5 (Default Role 1)", 3.0, 0.5),
    ("W4.0 / O0.75", 4.0, 0.75),
    ("W4.5 / O0.8", 4.5, 0.8),
    ("W5.0 / O1.0", 5.0, 1.0),
    ("W6.0 / O1.0", 6.0, 1.0),
]


def run_window_ablation(
    items: List[Dict[str, Any]],
    engine_keys: List[str],
    fillers_path: Path,
    results_dir: Path,
) -> List[Dict[str, Any]]:
    lexicon = FillerLexicon(json.loads(fillers_path.read_text(encoding="utf-8")))
    rows: List[Dict[str, Any]] = []

    for engine_key in engine_keys:
        print(f"\n=== Ablasi Sliding Window: {engine_key} ===")
        try:
            engine, hw_info = build_engine(engine_key)
        except Exception as exc:
            print(f"[SKIP] Gagal memuat {engine_key}: {exc}")
            continue

        try:
            # Warm-up 1 detik sekali per engine
            first_audio = load_wav_16k(Path(items[0]["file"]))
            engine.transcribe(first_audio[:16000], 16000)

            for label, win_sec, ov_sec in WINDOW_CONFIGS:
                hop_sec = round(win_sec - ov_sec, 3)
                stream_err = stream_ref = 0
                gt_all: List[str] = []
                pred_all: List[str] = []
                means: List[float] = []
                p95s: List[float] = []
                total_windows = 0
                last_text = ""

                for item in items:
                    audio = load_wav_16k(Path(item["file"]))
                    question = item.get("question", "")
                    st = simulate_streaming(
                        engine,
                        audio,
                        question=question,
                        window_sec=win_sec,
                        overlap_sec=ov_sec,
                    )
                    err, n_ref = word_errors(item["transcript"], st["stitched_text"])
                    stream_err += err
                    stream_ref += n_ref
                    means.append(st["mean_latency_ms"])
                    p95s.append(st["p95_latency_ms"])
                    total_windows += st["windows"]
                    last_text = st["stitched_text"]

                    gt_fillers = (
                        lexicon.canonicalize(item["fillers"])
                        if "fillers" in item
                        else lexicon.extract(item["transcript"])
                    )
                    gt_all.extend(gt_fillers)
                    pred_all.extend(lexicon.extract(st["stitched_text"]))

                prec, rec, f1, tp, n_pred, n_gt = filler_prf1(gt_all, pred_all)
                mean_ms = round(sum(means) / len(means), 1)
                p95_ms = round(max(p95s), 1)
                load_vs_hop = round((mean_ms / 1000.0) / hop_sec, 3) if hop_sec > 0 else 0.0

                row = {
                    "engine": engine_key,
                    "hardware": hw_info,
                    "config": label,
                    "window_sec": win_sec,
                    "overlap_sec": ov_sec,
                    "hop_sec": hop_sec,
                    "windows": total_windows,
                    "stream_wer_pct": compute_wer_pct(stream_err, stream_ref),
                    "filler_f1_pct": f1,
                    "filler_hits": f"{tp}/{n_gt} (pred {n_pred})",
                    "mean_latency_ms": mean_ms,
                    "p95_latency_ms": p95_ms,
                    "load_vs_hop": load_vs_hop,
                    "target_under_800ms": "PASS" if mean_ms < 800.0 else "FAIL",
                    "sample_stream_transcript": last_text,
                }
                rows.append(row)
                print(
                    f"  [{label:<28}] WER={row['stream_wer_pct']:5.2f}% | "
                    f"Mean={mean_ms:5.1f} ms (p95 {p95_ms:5.1f} ms) | "
                    f"Load/Hop={load_vs_hop:.3f} | {row['target_under_800ms']}"
                )
                print(f"     -> {last_text}")
        finally:
            engine.release()

    if rows:
        results_dir.mkdir(parents=True, exist_ok=True)
        csv_path = results_dir / "window_ablation.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

        md_lines = [
            "# Eksperimen Ablasi Sliding Window (`WINDOW_SEC` & `OVERLAP_SEC`)",
            "",
            f"- **Jumlah klip uji:** {len(items)}",
            f"- **Engine diuji:** {', '.join(f'`{e}`' for e in engine_keys)}",
            "",
            "| Engine | Konfigurasi | Hop | Jml Jendela | **Stream WER** | Filler F1 | Mean / p95 Latency | Load/Hop | Target <800ms |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for r in rows:
            md_lines.append(
                f"| `{r['engine']}` | {r['config']} | {r['hop_sec']}s | {r['windows']} | "
                f"**{format_num(r['stream_wer_pct'], '%')}** | {format_num(r['filler_f1_pct'], '%')} ({r['filler_hits']}) | "
                f"**{r['mean_latency_ms']} ms** / {r['p95_latency_ms']} ms | {r['load_vs_hop']} | "
                f"**{r['target_under_800ms']}** |"
            )

        md_lines.extend(["", "## Perbandingan Transkrip Streaming", ""])
        md_lines.append(f"- **Ground Truth:** {items[-1]['transcript']}")
        for r in rows:
            md_lines.append(f"- **`{r['engine']}` ({r['config']}):** {r['sample_stream_transcript']}")

        md_path = results_dir / "window_ablation.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        print(f"\nTersimpan: {csv_path}\nTersimpan: {md_path}")

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Ablasi ukuran sliding window Stream B3")
    parser.add_argument("--dataset_dir", default="", help="Folder berisi ground_truth.json & file .wav")
    parser.add_argument(
        "--engines",
        nargs="+",
        default=["large-v3-turbo", "whisper-small", "sherpa-onnx"],
        help="Engine yang diuji lintas ukuran window",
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

    run_window_ablation(items, args.engines, Path(args.fillers_path), Path(args.results_dir))


if __name__ == "__main__":
    main()
