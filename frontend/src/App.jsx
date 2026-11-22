/*
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * Purpose: Komponen root React untuk mengelola state global sesi dan navigasi antar 3 halaman utama (SetupPanel -> LiveInterview -> PostSessionReport).
 *
 * Input / Output Contract:
 * Input: State perpindahan halaman, konfigurasi sesi, dan data hasil akhir sesi.
Output: Render halaman aktif sesuai fase simulasi interview.
 *
 * TODO Checklist:
 * - [ ] Definisikan state fase aplikasi ('setup', 'live', 'report').
 * - [ ] Hubungkan callback dari SetupPanel, LiveInterview, dan PostSessionReport dengan wsClient.
 */
