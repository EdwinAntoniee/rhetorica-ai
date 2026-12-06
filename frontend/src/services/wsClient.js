/*
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * Purpose: Pengelola koneksi WebSocket (/ws/interview) antara browser dan FastAPI backend, termasuk pengiriman pesan JSON kontrol serta streaming binary audio chunks 250ms.
 *
 * Input / Output Contract:
 * Input: Konfigurasi sesi JSON dan ArrayBuffer PCM 16-bit dari AudioWorklet.
Output: Event/callback ke komponen React saat menerima payload analisis real-time atau laporan akhir sesi dari server.
 *
 * TODO Checklist:
 * - [ ] Implementasikan fungsi connect(url, sessionConfig), sendAudioChunk(arrayBuffer), dan disconnect().
 * - [ ] Tangani parsing JSON message masuk dari server dan teruskan ke state listener.
 * - [ ] Tambahkan penanganan error koneksi, status reconnect, dan cleanup saat sesi selesai.
 */
