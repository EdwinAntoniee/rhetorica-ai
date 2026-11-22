/*
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * Purpose: Halaman 3 aplikasi web: Laporan evaluasi pasca-sesi berisi skor retorika keseluruhan (0-100), grafik frekuensi filler, serta statistik tren WPM dan pitch (F0).
 *
 * Input / Output Contract:
 * Input: Objek PostSessionSummary JSON dari backend saat sesi berakhir.
Output: Dashboard grafik interaktif dan tombol ulangi simulasi.
 *
 * TODO Checklist:
 * - [ ] Tampilkan gauge/kartu Skor Retorika (0-100) beserta ringkasan poin perbaikan.
 * - [ ] Buat grafik distribusi filler (non-lexical vs lexical) menggunakan Chart.js / Recharts.
 * - [ ] Buat grafik garis tren WPM dan kestabilan pitch (Hz) sepanjang sesi.
 * - [ ] Tambahkan tombol Mulai Sesi Baru kembali ke SetupPanel.
 */
