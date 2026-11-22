"""
Owner Role: Role 1 (Backend Core)
Purpose: Implementasi SlidingWindowBuffer (durasi jendela 2.5-3.0 detik, overlap 0.5 detik) dengan mekanisme reset/commit otomatis saat jeda VAD > 0.7 detik.

Input / Output Contract:
Input: Chunk audio NumPy float32 16kHz (250ms per chunk) dan status VAD (is_speech / silence_duration) dari Stream A.
Output: Segmen audio float32 siap inferensi untuk Stream B beserta status apakah segmen sudah final (committed) atau masih parsial.

TODO Checklist:
- [ ] Implementasikan ring/sliding buffer dengan kapasitas window 2.5-3.0 detik dan overlap 0.5 detik.
- [ ] Tambahkan logika akumulasi durasi hening dari sinyal VAD Stream A.
- [ ] Implementasikan trigger commit & reset buffer ketika jeda hening VAD > 0.7 detik.
- [ ] Pastikan fungsi flush() tersedia saat sesi interview berakhir.
"""
