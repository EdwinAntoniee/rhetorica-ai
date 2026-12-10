import argparse

import librosa

from faster_whisper_engine import TARGET_SR, FasterWhisperEngine

parser = argparse.ArgumentParser()
parser.add_argument("wav")
parser.add_argument("--question", default="")
args = parser.parse_args()

audio, _ = librosa.load(args.wav, sr=TARGET_SR, mono=True)
duration = len(audio) / TARGET_SR

engine = FasterWhisperEngine()
engine.transcribe(audio[:TARGET_SR], TARGET_SR)
result = engine.transcribe(audio, TARGET_SR, args.question)

print("Device      :", engine.device, "/", engine.compute_type)
print("Durasi audio:", round(duration, 2), "detik")
print("Transkrip   :", result["text"])
for item in result["words"]:
    print(f'  {item["start"]:7.2f} - {item["end"]:7.2f}  conf={item["confidence"]:.2f}  {item["word"]}')
print("Latensi (ms):", result["latency_ms"])
print("RTF         :", round(result["latency_ms"] / 1000 / duration, 3), "(target PRD < 0.5)")
