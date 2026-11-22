"""
Owner Role: Role 4 (Stream B Primary ASR)
Purpose: Kontrak abstract BaseASREngine yang wajib diimplementasikan oleh seluruh engine ASR (Faster-Whisper, Wav2Vec 2.0, Vosk) agar interchangeable.

Input / Output Contract:
Input: Segmen audio NumPy float32 16kHz (dari SlidingWindowBuffer).
Output: Struktur hasil standar ASRResult berisi text (str), words (list dict berisi word, start, end, confidence), dan latency_ms (float).

TODO Checklist:
- [ ] Definisikan abstract base class BaseASREngine dengan metode load_model(), transcribe(audio_chunk), dan reset().
- [ ] Definisikan tipe data/kontrak output standar (text, words+timestamp, latency_ms).
- [ ] Dokumentasikan aturan verbatim (tidak boleh menghapus filler atau disfluensi secara otomatis).
"""
