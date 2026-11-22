"""
Owner Role: Role 5 (Stream B Alternative ASR & Eval)
Purpose: Skrip evaluasi otomatis untuk membandingkan 3 model ASR (Faster-Whisper Small INT8, Wav2Vec 2.0 Indonesian, Vosk) pada dataset D1, D2, dan D3 menggunakan metrik WER (jiwer), Filler F1-Score, Latency (ms), dan Real-Time Factor (RTF).

Input / Output Contract:
Input: Dataset audio + _ref.txt + _meta.json dari evaluation/dataset/{D1_baseline,D2_fast_anxious,D3_noisy}.
Output: Ringkasan tabel terminal dan file CSV/JSON di evaluation/results/.

TODO Checklist:
- [ ] Iterasi seluruh klip audio pada D1_baseline, D2_fast_anxious, dan D3_noisy.
- [ ] Jalankan inferensi menggunakan factory.py untuk 3 model ASR secara bergantian.
- [ ] Hitung WER dengan jiwer, Filler F1-Score bersama logika aggregator, Latency (ms), dan RTF.
- [ ] Ekspor hasil benchmark ke evaluation/results/ dalam format CSV.
"""
