# Rhetorica.Ai — Ringkasan Progress Frontend, Design System & Bank Soal

- **Owner Role:** Role 2 (Frontend & Web Audio Engineer)
- **Branch Git:** `feature/role2-frontend`
- **Status:** Selesai dibangun & terverifikasi (`npm run check:contracts` & `npm run build` PASS)
- **Mata Kuliah:** COMP6822001 — Speech Recognition

---

## 1. Ringkasan Progress Implementasi

| Modul / Area | Lokasi File | Status | Ringkasan Fitur |
| :--- | :--- | :---: | :--- |
| **Bank 40 Soal ID** | `data/questions_id.json` | Selesai | 20 soal `hr_behavioral` + 20 soal `tech_interview` Bahasa Indonesia lengkap dengan `tips`. |
| **Konfigurasi Vite & Tailwind v4** | `frontend/vite.config.js`, `frontend/package.json`, `frontend/index.html`, `frontend/src/index.css` | Selesai | React 18, Vite 6, Tailwind CSS v4, Recharts, Lucide Icons, akses import `../data/questions_id.json`, `@media print` untuk Export PDF. |
| **Komponen UI & Ambient Canvas** | `frontend/src/components/ui/primitives.jsx`, `frontend/src/components/AmbientAcousticCanvas.jsx` | Selesai | `Button`, `Badge`, `BrandMark` (ikon `lucide-react`) dan 1 komponen reusable `AmbientAcousticCanvas` (pola gelombang akustik & titik `#FFF4DE` interaktif terhadap kursor, hormati `prefers-reduced-motion`). |
| **Web Audio 16 kHz PCM** | `frontend/public/audio-processor.worklet.js` | Selesai | `AudioWorkletProcessor` di audio thread terpisah; linear-interpolation downsampling (48/44.1/16 kHz & stereo→mono) ke **16.000 Hz, 16-bit Signed Int PCM (`<i2`), Mono**, mengeluarkan tepat **4.000 sampel (250 ms = 8.000 bytes)** per frame — cocok 100% dengan `Stream A/acoustic_analyzer.py`. |
| **WebSocket Dual-Format & Mock Engine** | `frontend/src/services/wsClient.js` | Selesai | 1 koneksi WebSocket per sesi (`ws://localhost:8000/ws/interview`), kontrak keluar sinkron 100% dengan Role 1 (`start_session` dengan `session_id` & engine ASR otomatis, binary frame 8.000 bytes, `end_answer` + `endQuestionAndWaitForReport(5000)`), penanganan `session_ready`, `error`, `rhetoric_update` (`words[]` + `partial_transcript`), unwrap `final_report.report`, serta **Built-in Simulation/Mock Mode**. |
| **Scoring Role 3 & Persistence** | `frontend/src/lib/rhetoricMetrics.js` | Selesai | Context-aware tokenizer (`words[]` prioritas bebas false-positive pola aman seperti *"jadi ketua"*, fallback regex), rumus **Skor Retorika Role 3 (0–100)** berbasis penalti `35/25/20/20`, penanganan `no_speech: true` (`rhetoric_score: null`), 5 fungsi interpretasi otomatis Bahasa Indonesia, konsumsi penuh `build_final_report()`, dan persistensi `sessionStorage`. |
| **Halaman 1 — Landing Page** | `frontend/src/components/LandingPage.jsx` | Selesai | Editorial Minimalism (`Cerulean #5B91A3` + `Ice Mint #CFEAE0` + `Deep Navy #131B2B`), Hero penuh `100dvh` tanpa bocoran section berikutnya, floating glass navbar, 4 kartu pratinjau metrik, carousel interaktif 3 langkah, perbandingan 2 kolom, akordeon FAQ `<details>`, CTA Deep Navy, dan footer. |
| **Halaman 2 — Setup Panel** | `frontend/src/components/SetupPanel.jsx` | Selesai | Tata letak satu layar `100dvh` dengan 3 kartu kategori (`HR Behavioral`, `Tech Interview`, `Input Soal Sendiri` + upload `.txt`/`.json`), pemilih jumlah soal (`3/5/10`) + acak urutan + **modal pratinjau "Lihat Soal"** (`max-h-[85dvh]`), dan kartu **Uji Mikrofon** minimalis (meter 12-bar dBFS nyata, tanpa pemilih model ASR manual). |
| **Halaman 3 — Live Interview** | `frontend/src/components/LiveInterview.jsx` | Selesai | Studio Console `100dvh` dengan **Panel Kanan Collapsible** (*Performa Langsung*: 4 kartu metrik inti + *Active Warnings* saat terpicu), transkrip verbatim scrollable (`words[]` context-aware + `partial_transcript` redup/italic), **Floating Bottom Control Dock** (`Lanjut Soal` \| tombol Mic tengah + *pulse ring* \| `Akhiri Sesi`), banner `asr_is_mock`, jeda async *"Menyusun rapor..."* hingga 5 detik, dan tombol fallback ke Mode Simulasi saat backend offline. |
| **Halaman 4 — Post-Session Report** | `frontend/src/components/PostSessionReport.jsx` | Selesai | First Fold `100dvh` (Radial Gauge Skor 0–100 atau `"--"` saat `no_speech: true` + ringkasan 4 KPI + indikator scroll), lalu Bento Grid: Distribusi Filler, Analisis Tempo (`Rolling` vs `Overall WPM`), Rasio Jeda + log kronologis `pause_summary.events`, grafik Recharts Intonasi σ F0, rubrik penalti `35/25/20/20`, 5 interpretasi Role 3, akordeon transkrip evaluatif, serta **Unduh Rapor PDF**, **Export JSON**, dan **Latihan Ulang**. |
| **Verifikasi Kontrak Otomatis** | `frontend/scripts/verify-contracts.mjs` | Selesai | Uji otomatis 40 soal, downsampling AudioWorklet (8.000 bytes `<i2`), kontrak Role 1 (`start_session`, `end_answer`, `session_ready`, `error`, `LiveUpdate` + `partial_transcript`, unwrap `final_report.report`, dan `no_speech: true`), context-aware `words[]`, benchmark skor Role 3 (`78`), dan Mock WS Client. |

---

## 2. Design System & Styling Tokens (Stitch Editorial Minimalism)

Seluruh 4 halaman aplikasi mengikuti sistem desain Stitch **Strict 3-Color Palette + Semantic Accents** yang diterapkan di `frontend/src/index.css` & `frontend/index.html`.

### 2.1 Palet Warna

| Token | Hex | Peran & Penggunaan Utama |
| :--- | :---: | :--- |
| `background` / `cerulean-accent` | `#5B91A3` | Latar kanvas utama seluruh halaman. |
| `surface` / `ice-mint` | `#CFEAE0` | Permukaan kartu, floating navbar, floating control dock, modal, dan teks di atas `primary`. |
| `primary` / `deep-navy` / `on-surface` | `#131B2B` | Seluruh teks utama, headline, batas tegas, tombol CTA prioritas tinggi, dan CTA penutup. |
| `warm-cream` | `#FFF4DE` | Pola gelombang akustik & titik interaktif `AmbientAcousticCanvas` serta garis pemisah antar section. |
| `accent-emerald` | `#0E4D42` | Indikator status ideal (WPM 130–160, intonasi dinamis, mikrofon optimal, skor ≥80). |
| `accent-amber` | `#7C3F00` | Sorotan jeda ragu (`>0,6d`), peringatan intonasi monoton, dan status menyusun rapor. |
| `accent-crimson` | `#9B221B` | Sorotan kata pengisi (filler words), status merekam live, tombol Akhiri Sesi, dan peringatan tempo terlalu cepat (`>165 WPM`). |

### 2.2 Tipografi

- **Font Tunggal Konsisten:** `Libre Baskerville` (`400`, `700`, dan *italic*) digunakan secara seragam pada *display*, *headline*, *body*, *label*, dan angka metrik (`tabular-nums`).

### 2.3 Layout `100dvh`, Radius, Ikon & Motion

- **True `100dvh` Viewport Fit:** Hero Landing Page, Setup Panel, Live Interview (`lg:h-[100dvh]` dengan area transkrip scrollable internal), dan First Fold Hasil Evaluasi masing-masing mengisi satu layar penuh `100dvh` tanpa bocoran konten dan tetap aman scroll di layar pendek/mobile.
- **Border Radius:** `6px` (`<mark>` filler/jeda), `14px` (sub-panel metrik & input), `20px` (kartu utama), `28px` (modal, carousel, scorecard), `9999px` (tombol CTA, floating navbar & bottom dock, badge).
- **Ikon:** `lucide-react` lokal secara konsisten di seluruh 4 halaman.
- **Media Cetak (PDF):** `@media print` di `src/index.css` menyembunyikan ambient canvas & tombol aksi (`.no-print`), membuka semua akordeon transkrip (`.print-expand`), dan merapikan halaman A4 putih bersih.

---

## 3. Kontrak Web Audio, WebSocket Role 1 & Rubrik Role 3

- **Endpoint:** `ws://localhost:8000/ws/interview` (1 koneksi per sesi, digunakan lintas soal).
- **Audio Stream:** `16.000 Hz`, `16-bit Signed Integer Little-Endian PCM (<i2)`, Mono, tepat `4.000 sampel` = `250 ms` = `8.000 bytes` per Binary Frame (sinkron 100% dengan `backend/app/main.py` & `Stream A/acoustic_analyzer.py`).
- **Pesan Keluar:** `{"type": "start_session", "session_id": "...", "question_index": 1, "question_text": "..."}` (`asr_model` dikosongkan agar backend otomatis memakai model terbaik hasil benchmark: Faster-Whisper / Wav2Vec 2.0 ID / Sherpa-ONNX) → Binary Audio Frames (250 ms) → `{"type": "end_answer"}`.
- **Pesan Masuk Real-Time (Role 1 `ws_payload.py` + Fallback Role 3 / Master Prompt):**
  - `type: "session_ready"` → `{ session_id, asr_model, asr_is_mock }`
  - `type: "rhetoric_update"` → `{ session_id, question_index, timestamp_window, is_final_segment, transcript, partial_transcript, words[], metrics: { rolling_wpm, cadence_status, pitch_std_hz, pitch_status, latency_ms, stream_a_ms, silence_duration_sec }, fillers_detected[], pauses_detected[], active_warnings[] }`
  - `type: "final_report"` → `{ session_id, question_index, report: { ...build_final_report(), no_speech? } }` (di-unwrap otomatis; jika `no_speech: true`, skor tampil `"--"` bukan `100`).
  - `type: "error"` → `{ code, message }`
- **Rumus Penalti Skor Retorika (0–100):** `100 - min(35, fillers × 3.5) - min(25, stumble_pauses × 5) - min(20, monotone_frame_ratio × 35) - min(20, max(0, avg_wpm - 165) × 0.5)`.
- **Zona Warna Live WPM & VAD:** `130–160 WPM` hijau (ideal), `<130` & `161–165` amber, `>165` / `is_fast_wpm` terracotta/merah peringatan; badge VAD menampilkan `VAD · Suara Aktif` / `Hening X.Xd` / `Buffer Commit (≥0.7d)`.

---

## 4. Daftar Lengkap 40 Bank Soal Wawancara (`data/questions_id.json`)

### 4.1 Kategori HR Behavioral (20 Soal)

| ID | Pertanyaan Wawancara | Tips Jawaban |
| :---: | :--- | :--- |
| `hr_01` | Ceritakan tentang diri Anda dan latar belakang pendidikan atau proyek yang paling relevan dengan posisi ini! | Gunakan struktur Masa Kini -> Pengalaman Utama -> Tujuan Masa Depan dalam 60-90 detik. |
| `hr_02` | Ceritakan pengalaman ketika Anda harus bekerja dalam tim yang memiliki perbedaan pendapat cukup tajam. Bagaimana Anda menyelesaikannya? | Gunakan metode STAR (Situation, Task, Action, Result) dan fokus pada solusi kolaboratif. |
| `hr_03` | Apa pencapaian terbesar yang paling Anda banggakan selama kuliah, organisasi, atau pengalaman kerja sebelumnya? | Sertakan dampak terukur (angka, efisiensi waktu, atau hasil konkret) dari kontribusi Anda. |
| `hr_04` | Ceritakan situasi saat Anda menghadapi kegagalan atau kesalahan besar dalam sebuah proyek. Apa pelajaran yang Anda ambil? | Tunjukkan akuntabilitas tanpa menyalahkan pihak lain, lalu tekankan langkah perbaikan yang dilakukan. |
| `hr_05` | Bagaimana cara Anda mengelola waktu dan memprioritaskan tugas ketika dihadapkan pada beberapa tenggat waktu yang bersamaan? | Berikan contoh nyata teknik prioritas (misalnya matriks urgensi-dampak) dan komunikasi ekspektasi. |
| `hr_06` | Ceritakan momen ketika Anda harus mengambil inisiatif memimpin tim atau menyelesaikan masalah tanpa diminta terlebih dahulu. | Jelaskan celah yang Anda identifikasi, tindakan proaktif Anda, dan dampaknya terhadap tim. |
| `hr_07` | Bagaimana Anda merespons kritik atau masukan yang cukup keras dari atasan, dosen, atau rekan satu tim? | Tunjukkan keterbukaan belajar, cara memproses feedback secara objektif, dan bukti perubahan. |
| `hr_08` | Ceritakan pengalaman saat Anda harus beradaptasi cepat dengan perubahan kebutuhan atau kondisi yang tidak terduga. | Soroti fleksibilitas, ketenangan di bawah tekanan, dan langkah konkret menjaga target tetap tercapai. |
| `hr_09` | Apa kekuatan utama Anda yang membedakan Anda dari kandidat lain, dan bagaimana kekuatan itu membantu pekerjaan Anda? | Pilih 2 kekuatan yang relevan dengan posisi dan buktikan masing-masing dengan satu contoh singkat. |
| `hr_10` | Apa kelemahan terbesar Anda saat ini, dan langkah konkret apa yang sedang Anda lakukan untuk mengatasinya? | Hindari jawaban klise seperti 'terlalu perfeksionis'; sebutkan area perbaikan nyata beserta progresnya. |
| `hr_11` | Ceritakan pengalaman ketika salah satu anggota tim tidak menjalankan tanggung jawabnya menjelang deadline. | Fokus pada komunikasi empatik, pembagian ulang tugas yang realistis, dan penyelesaian tepat waktu. |
| `hr_12` | Mengapa Anda tertarik melamar posisi ini dan apa yang membuat Anda ingin bergabung dengan perusahaan kami? | Hubungkan nilai/produk perusahaan dengan keterampilan serta aspirasi karier jangka menengah Anda. |
| `hr_13` | Ceritakan situasi saat Anda harus menjelaskan konsep yang rumit kepada orang yang tidak memiliki latar belakang teknis. | Jelaskan analogi atau visualisasi yang Anda pakai dan bagaimana Anda memastikan audiens paham. |
| `hr_14` | Bagaimana Anda menjaga motivasi dan fokus ketika mengerjakan tugas yang berulang atau terasa monoton? | Tekankan disiplin, pencarian peluang otomasi/perbaikan proses, dan keterkaitan tugas dengan tujuan besar. |
| `hr_15` | Ceritakan keputusan sulit yang pernah Anda ambil dengan informasi yang terbatas. Bagaimana hasilnya? | Uraikan asumsi yang Anda validasi, mitigasi risiko yang disiapkan, dan evaluasi setelah keputusan diambil. |
| `hr_16` | Bagaimana Anda biasanya bekerja di lingkungan dengan tekanan tinggi dan target yang ketat? | Gunakan contoh nyata bagaimana Anda memecah masalah besar menjadi langkah terukur tanpa panik. |
| `hr_17` | Ceritakan pengalaman ketika Anda berhasil meyakinkan tim atau stakeholder untuk menyetujui ide yang Anda ajukan. | Tunjukkan bagaimana Anda menyiapkan data, memahami sudut pandang lawan bicara, dan mencapai kesepakatan. |
| `hr_18` | Bagaimana cara Anda mempelajari keterampilan atau teknologi baru dalam waktu singkat untuk kebutuhan proyek? | Jelaskan alur belajar Anda (dokumentasi, prototipe kecil, validasi) dengan contoh studi kasus nyata. |
| `hr_19` | Lingkungan kerja dan gaya kepemimpinan seperti apa yang paling membuat Anda berkembang secara optimal? | Jawab dengan jujur namun adaptif; tekankan komunikasi yang jelas, rasa kepemilikan, dan ruang bertumbuh. |
| `hr_20` | Bagaimana Anda melihat perkembangan karier dan kontribusi Anda dalam tiga hingga lima tahun ke depan? | Tunjukkan ambisi yang realistis, keinginan memperdalam keahlian, dan keselarasan dengan pertumbuhan tim. |

### 4.2 Kategori Tech / Software Engineering Interview (20 Soal)

| ID | Pertanyaan Wawancara | Tips Jawaban |
| :---: | :--- | :--- |
| `tech_01` | Ceritakan proyek perangkat lunak paling kompleks yang pernah Anda bangun, termasuk arsitektur dan tantangan teknis utamanya! | Jelaskan konteks masalah, diagram alur komponen utama, trade-off keputusan desain, dan hasil akhirnya. |
| `tech_02` | Jelaskan perbedaan antara komunikasi REST API, GraphQL, dan WebSocket, serta kapan Anda memilih masing-masing teknologi tersebut. | Bandingkan pola request-response vs real-time full-duplex serta pertimbangan latensi dan fleksibilitas payload. |
| `tech_03` | Bagaimana Anda mendiagnosis dan mengatasi bug performa atau memory leak pada aplikasi web yang sudah berjalan di produksi? | Sebutkan langkah sistematis: reproduksi, profiling (DevTools/profiler), isolasi bottleneck, perbaikan, dan verifikasi. |
| `tech_04` | Jelaskan perbedaan database relasional (SQL) dan NoSQL. Kapan Anda memilih PostgreSQL dibanding MongoDB atau Redis? | Bahas struktur skema, konsistensi ACID, pola query relasional, skalabilitas horizontal, dan kasus caching. |
| `tech_05` | Bagaimana cara kerja indexing pada database dan apa dampak negatifnya jika kita menambahkan terlalu banyak index? | Jelaskan B-Tree lookup untuk mempercepat READ vs overhead storage dan perlambatan operasi WRITE (INSERT/UPDATE). |
| `tech_06` | Jelaskan konsep asynchronous programming, concurrency, dan parallelism. Bagaimana contoh penerapannya di backend atau frontend? | Bedakan I/O-bound (async/event loop) dengan CPU-bound (multiprocessing/worker threads) secara jelas. |
| `tech_07` | Jika sebuah endpoint API tiba-tiba mengalami lonjakan trafik sepuluh kali lipat dan latensi meningkat tajam, langkah apa yang Anda lakukan? | Urutkan dari observabilitas (log/metrics), mitigasi cepat (rate limit, cache, scaling), hingga perbaikan akar masalah. |
| `tech_08` | Jelaskan cara Anda merancang sistem autentikasi dan otorisasi yang aman pada aplikasi web modern (JWT, Session, OAuth2). | Bahas penyimpanan token yang aman (HttpOnly cookie), refresh token rotation, proteksi CSRF/XSS, dan RBAC. |
| `tech_09` | Apa itu prinsip SOLID dalam rekayasa perangkat lunak, dan berikan contoh nyata bagaimana Anda menerapkannya tanpa over-engineering? | Pilih 2-3 prinsip yang paling sering dipakai (misal Single Responsibility & Dependency Inversion) dengan contoh konkret. |
| `tech_10` | Bagaimana strategi caching yang baik (seperti Cache-Aside atau Write-Through) dan bagaimana Anda menangani cache invalidation? | Sertakan pembahasan TTL, event-driven invalidation, dan pencegahan cache stampede. |
| `tech_11` | Ceritakan pengalaman Anda melakukan code review. Hal apa saja yang menjadi prioritas utama Anda saat meninjau pull request rekan tim? | Tekankan kebenaran logika, edge cases, keamanan, keterbacaan kode, dan penyampaian komentar yang konstruktif. |
| `tech_12` | Bagaimana pendekatan Anda dalam menulis automated testing (unit test, integration test, dan end-to-end test) pada proyek dengan deadline ketat? | Jelaskan piramida testing dan prioritas menguji jalur kritis (business logic & contract boundaries). |
| `tech_13` | Jelaskan perbedaan arsitektur Monolith dan Microservices. Kapan sebuah tim sebaiknya tetap bertahan di Modular Monolith? | Bandingkan kompleksitas operasional, network latency, deployment independen, serta ukuran dan kematangan tim. |
| `tech_14` | Apa saja celah keamanan web paling umum seperti SQL Injection, XSS, dan CSRF, serta bagaimana cara mencegahnya di level kode? | Sebutkan parameterized queries, output escaping/CSP, SameSite cookies, dan validasi input di server. |
| `tech_15` | Bagaimana proses yang terjadi di balik layar sejak pengguna mengetik URL di browser hingga halaman web tampil sempurna? | Uraikan DNS lookup, TCP/TLS handshake, HTTP request-response, parsing HTML/CSS/JS, hingga rendering DOM. |
| `tech_16` | Bagaimana Anda merancang pipeline pemrosesan data atau audio secara real-time dengan target latensi di bawah satu detik? | Bahas streaming chunk kecil, pemisahan jalur cepat vs berat (async/dual-stream), buffering, dan backpressure. |
| `tech_17` | Jelaskan peran containerization seperti Docker dan pipeline CI/CD dalam menjaga konsistensi pengembangan hingga rilis produksi. | Bahas reproduktibilitas environment, automated build-test-deploy, serta strategi rollback yang aman. |
| `tech_18` | Ceritakan situasi ketika Anda harus mengelola technical debt di sebuah repositori sambil tetap merilis fitur baru tepat waktu. | Jelaskan cara mengukur dampak tech debt, negosiasi prioritas, dan refactoring bertahap agar tidak menghambat rilis. |
| `tech_19` | Bagaimana cara Anda memilih struktur data yang tepat (Array, Hash Map, Tree, Graph, Queue) saat menyelesaikan masalah pemrosesan data? | Kaitkan dengan kompleksitas waktu dan ruang (Big-O) untuk pola operasi baca, tulis, dan pencarian. |
| `tech_20` | Jika Anda diminta merancang ulang bagian frontend sebuah aplikasi agar tetap responsif saat menerima update data frekuensi tinggi, apa strategi Anda? | Bahas pemisahan audio/worker thread, throttling/batching state render, Canvas API untuk visualisasi, dan memoization. |

---

## 5. Penataan Folder Residu

File referensi/desain mentah yang tidak dibutuhkan saat runtime telah dikumpulkan di luar repositori Git pada folder `../unimportant/`:
- `image.png`
- `image copy.png`
- `rhetorica.ai_landing_page.html`
- `Finpro Speech (1).md`
- `hero-studio.png`

Aset aktif yang digunakan aplikasi berada di `frontend/public/audio-processor.worklet.js`.
