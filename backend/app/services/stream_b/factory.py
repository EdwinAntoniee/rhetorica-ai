"""
Owner Role: Role 4 & Role 5 (Stream B ASR)
Purpose: Model switcher (Factory Pattern) untuk memilih dan menginisialisasi engine ASR (faster-whisper, wav2vec2, atau vosk) berdasarkan pilihan user pada SetupPanel.

Input / Output Contract:
Input: Nama/ID model ASR dari setup sesi WebSocket dan konfigurasi global.
Output: Instance concrete class turunan BaseASREngine.

TODO Checklist:
- [ ] Daftarkan mapping nama model ('faster-whisper', 'wav2vec2', 'vosk') ke kelas engine masing-masing.
- [ ] Validasi nama model dan berikan error yang jelas jika model tidak dikenali.
- [ ] Pertimbangkan caching/lazy-loading model agar pergantian sesi tetap cepat.
"""
