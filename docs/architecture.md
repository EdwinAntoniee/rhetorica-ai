# Arsitektur Dual-Stream Rhetorica AI

- **Owner Role:** Semua Role
- **Purpose:** Dokumentasi ringkas diagram arsitektur Dual-Stream (Stream A Akustik/VAD <10ms & Stream B ASR Verbatim + Aggregator) beserta contoh payload WebSocket JSON.

## Input / Output Contract
Input: Spesifikasi desain sistem dari seluruh role.
Output: Referensi arsitektur dan contoh JSON payload Client <-> Server bagi seluruh tim.

## TODO Checklist
- [ ] Tambahkan diagram alur Dual-Stream (AudioWorklet -> FastAPI WS -> SlidingWindowBuffer -> Stream A & Stream B -> Aggregator).
- [ ] Dokumentasikan contoh JSON payload untuk setup sesi, live metrics, dan post-session report.
- [ ] Jelaskan pembagian tanggung jawab kontrak antar Role 1 sampai Role 5.
