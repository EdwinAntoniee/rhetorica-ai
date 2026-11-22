"""
Owner Role: Role 1 (Backend Core)
Purpose: Unit test untuk memverifikasi perilaku SlidingWindowBuffer (durasi window 2.5-3.0s, overlap 0.5s) dan mekanisme VAD-triggered commit saat jeda hening > 0.7s.

Input / Output Contract:
Input: Array NumPy float32 dummy (chunk 250ms = 4000 sampel pada 16kHz) dan sinyal status VAD simulasi.
Output: Assertion pytest untuk panjang segmen output, overlap antar window, dan reset buffer pasca-jeda > 0.7s.

TODO Checklist:
- [ ] Uji akumulasi chunk 250ms hingga mencapai ukuran window 2.5-3.0 detik.
- [ ] Uji besar overlap 0.5 detik tetap terjaga antar jendela berjalan.
- [ ] Uji trigger commit & reset buffer ketika durasi hening VAD melebihi 0.7 detik.
- [ ] Uji perilaku flush() pada sisa buffer di akhir sesi.
"""
