"""
Owner Role: Role 4 (Stream B Primary ASR)
Purpose: Implementasi engine ASR utama menggunakan Faster-Whisper Small (kuantisasi INT8) mode verbatim bahasa Indonesia dengan suppress_tokens=[] dan initial_prompt khusus filler.

Input / Output Contract:
Input: Segmen audio NumPy float32 16kHz.
Output: Hasil standar BaseASREngine (text verbatim, word-level timestamps, latency_ms).

TODO Checklist:
- [ ] Muat model Faster-Whisper Small INT8 (CPU/GPU sesuai konfigurasi).
- [ ] Konfigurasikan parameter verbatim: language='id', suppress_tokens=[], word_timestamps=True.
- [ ] Rancang initial_prompt bahasa Indonesia yang memancing transkripsi filler (eee, emm, hmm, kayak, gitu).
- [ ] Ukur latency_ms inferensi dan kembalikan format sesuai kontrak BaseASREngine.
"""
