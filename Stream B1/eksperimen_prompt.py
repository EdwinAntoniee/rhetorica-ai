import argparse
import csv
import json
import os
import sys

import librosa

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "Stream B2"))
import run_benchmark as rb

from faster_whisper_engine import TARGET_SR, FasterWhisperEngine

CONFIGS = [
    ("A bawaan Whisper", False, [-1]),
    ("B suppress_tokens=[]", False, []),
    ("C initial_prompt saja", True, [-1]),
    ("D prompt + suppress=[] (PRD)", True, []),
]


def new_total():
    return {"n": 0, "errors": 0, "n_ref": 0, "tp": 0, "n_pred": 0, "n_gt": 0, "ms": 0.0, "sec": 0.0}


def add(total, clip):
    for key in total:
        total[key] += clip[key]


def to_row(label, category, total):
    precision, recall, f1 = rb.prf1(total["tp"], total["n_pred"], total["n_gt"])
    wer = round(total["errors"] / total["n_ref"] * 100.0, 2) if total["n_ref"] else float("nan")
    rtf = round(total["ms"] / 1000.0 / total["sec"], 4) if total["sec"] else float("nan")
    return {
        "konfigurasi": label, "kategori": category, "n_klip": total["n"], "wer_persen": wer,
        "filler_precision": precision, "filler_recall": recall, "filler_f1": f1,
        "latency_ms_rata2": round(total["ms"] / total["n"], 1) if total["n"] else float("nan"),
        "rtf": rtf,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_dir", default="dataset_uji")
    parser.add_argument("--fillers_path", default=os.path.join(HERE, "..", "Stream A", "fillers_id.json"))
    parser.add_argument("--output_csv", default="hasil_eksperimen.csv")
    args = parser.parse_args()

    with open(os.path.join(args.dataset_dir, "ground_truth.json"), encoding="utf-8") as f:
        dataset = json.load(f)
    with open(args.fillers_path, encoding="utf-8") as f:
        lexicon = rb.FillerLexicon(json.load(f))

    engine = FasterWhisperEngine()
    print("Device:", engine.device, "/", engine.compute_type)
    engine.transcribe(librosa.load(os.path.join(args.dataset_dir, dataset[0]["file"]), sr=TARGET_SR)[0][:TARGET_SR])

    rows = []
    for label, use_prompt, suppress in CONFIGS:
        engine.use_prompt = use_prompt
        engine.suppress_tokens = suppress
        totals = {}
        for item in dataset:
            path = os.path.join(args.dataset_dir, item["file"])
            if not os.path.exists(path):
                print("[WARN] audio tidak ada, dilewati:", path)
                continue
            audio, _ = librosa.load(path, sr=TARGET_SR, mono=True)
            result = engine.transcribe(audio, TARGET_SR, item.get("question", ""))

            reference = rb.normalize_text(item["transcript"])
            hypothesis = rb.normalize_text(result["text"])
            errors, n_ref = rb.word_errors(reference, hypothesis)
            if "fillers" in item:
                gt_fillers = lexicon.canonicalize(item["fillers"])
            else:
                gt_fillers = lexicon.extract(item["transcript"])
            tp, n_pred, n_gt = rb.filler_counts(gt_fillers, lexicon.extract(result["text"]))
            clip = {"n": 1, "errors": errors, "n_ref": n_ref, "tp": tp, "n_pred": n_pred, "n_gt": n_gt,
                    "ms": result["latency_ms"], "sec": len(audio) / TARGET_SR}

            category = item.get("category", "General")
            for name in (category, "ALL"):
                if name not in totals:
                    totals[name] = new_total()
                add(totals[name], clip)
        for category in sorted(totals):
            rows.append(to_row(label, category, totals[category]))
            print(rows[-1])

    if len(rows) == 0:
        sys.exit("Tidak ada hasil. Periksa dataset_dir dan ground_truth.json.")
    with open(args.output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("Tersimpan:", args.output_csv)


if __name__ == "__main__":
    main()
