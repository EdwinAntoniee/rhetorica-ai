/*
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * Purpose: Halaman 1 aplikasi web: Konfigurasi sesi simulasi interview (pilih paket soal HR Behavioral / Tech Interview, upload/input custom soal, dan pilih model ASR Stream B).
 *
 * Input / Output Contract:
 * Input: Daftar soal dari data/questions_id.json dan aksi pilihan user.
Output: Konfigurasi sesi (selectedQuestion, customQuestions, selectedAsrModel) untuk memulai koneksi WebSocket dan berpindah ke LiveInterview.
 *
 * TODO Checklist:
 * - [ ] Buat UI pemilihan kategori paket soal (HR Behavioral vs Tech Interview).
 * - [ ] Buat fitur tambah/upload custom soal interview.
 * - [ ] Buat dropdown/radio pemilihan model ASR (Faster-Whisper, Wav2Vec 2.0, Vosk).
 * - [ ] Tambahkan tombol Mulai Simulasi dan pengecekan izin mikrofon.
 */
