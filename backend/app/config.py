"""
Owner Role: Role 1 (Backend Core)
Purpose: Konfigurasi global sistem Rhetorica AI (sample rate 16kHz, ukuran chunk 250ms, threshold WPM/VAD/Pitch, dan active ASR model).

Input / Output Contract:
Input: Environment variables dari file .env.
Output: Objek konfigurasi global yang di-import oleh modul backend (buffer, Stream A, Stream B, Aggregator).

TODO Checklist:
- [ ] Definisikan parameter audio standar (SAMPLE_RATE=16000, CHUNK_MS=250, CHANNELS=1).
- [ ] Definisikan parameter SlidingWindowBuffer (window 2.5-3.0s, overlap 0.5s, silence reset >0.7s).
- [ ] Definisikan threshold analisis retorika (WPM > 165, VAD threshold, pitch range).
- [ ] Definisikan konfigurasi path bobot model lokal dan pilihan default ASR model.
"""
