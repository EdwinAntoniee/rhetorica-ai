/*
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * Purpose: Halaman 2 aplikasi web: Tampilan simulasi interview real-time berisi soal aktif, live verbatim transcript dengan highlight filler, serta warning badges (bicara terlalu cepat >165 WPM, jeda gugup, dll).
 *
 * Input / Output Contract:
 * Input: Payload JSON real-time dari wsClient.js (verbatim_text, highlighted_fillers, rolling_wpm, pitch_hz, warning_badges).
Output: Visualisasi live feedback retorika dan trigger tombol Selesai untuk masuk ke PostSessionReport.
 *
 * TODO Checklist:
 * - [ ] Tampilkan kartu soal interview aktif beserta tombol navigasi soal berikutnya.
 * - [ ] Tampilkan live verbatim transcript dengan pewarnaan/highlight khusus kata filler.
 * - [ ] Tampilkan indikator real-time WPM, pitch, status VAD, dan warning badges.
 * - [ ] Tambahkan kontrol rekam/jeda mikrofon dan tombol Akhiri Sesi.
 */
