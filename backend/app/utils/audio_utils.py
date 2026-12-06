"""
Owner Role: Role 1 (Backend Core)
Purpose: Utilitas konversi binary audio PCM 16-bit mono (little-endian) dari WebSocket menjadi array NumPy float32 ternormalisasi [-1.0, 1.0] pada 16kHz.

Input / Output Contract:
Input: Raw bytes PCM 16-bit signed integer mono 16kHz.
Output: NumPy ndarray dtype float32 (1D) ternormalisasi pada rentang [-1.0, 1.0].

TODO Checklist:
- [ ] Implementasikan fungsi pcm16_bytes_to_float32(raw_bytes) menggunakan int16 -> float32 / 32768.0.
- [ ] Tambahkan validasi panjang byte genap dan penanganan buffer kosong.
- [ ] Tambahkan helper konversi balik float32 ke PCM16 bytes jika dibutuhkan oleh Vosk engine.
"""
