import argparse

import librosa

from faster_whisper_engine import TARGET_SR, FasterWhisperEngine

parser = argparse.ArgumentParser()
parser.add_argument("wav")
parser.add_argument("--question", default="")
parser.add_argument("--window", type=float, default=3.0)
parser.add_argument("--overlap", type=float, default=0.5)
args = parser.parse_args()

audio, _ = librosa.load(args.wav, sr=TARGET_SR, mono=True)
window_size = int(args.window * TARGET_SR)
step = int((args.window - args.overlap) * TARGET_SR)

engine = FasterWhisperEngine()
engine.transcribe(audio[:window_size], TARGET_SR, args.question)

latencies = []
empty_windows = 0
start = 0
while True:
    chunk = audio[start : start + window_size]
    result = engine.transcribe(chunk, TARGET_SR, args.question)
    print(f'[{start / TARGET_SR:5.1f}s] {result["latency_ms"]:7.1f} ms | {result["text"]}')
    if len(result["words"]) > 0:
        latencies.append(result["latency_ms"])
    else:
        empty_windows += 1
    if start + window_size >= len(audio):
        break
    start += step

if len(latencies) == 0:
    print("Tidak ada jendela yang berisi ucapan.")
else:
    ordered = sorted(latencies)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    total = 0.0
    for value in latencies:
        total += value
    mean = total / len(latencies)
    print(f"\nJendela berisi ucapan : {len(latencies)} (tanpa kata: {empty_windows})")
    print(f"Latensi rata-rata     : {mean:.1f} ms")
    print(f"Latensi p95 / terburuk: {p95:.1f} / {ordered[-1]:.1f} ms")
    print(f"Beban terhadap hop    : {mean / 1000 / (args.window - args.overlap):.2f}  (harus < 1 agar tidak menumpuk)")
    print("Target PRD            : latensi di bawah 800 ms ->", "LULUS" if mean < 800 else "BELUM")
