# Laporan Evaluasi & Benchmark Multi-Model ASR — Rhetorica AI (Role 6)

**Mata Kuliah:** COMP6822001 — Speech Recognition  
**Fokus Evaluasi:** Kurasi Dataset D1–D3, Benchmark 4 Model ASR Lokal (Full Audio & Sliding Window Streaming), Audit Context-Aware Filter Role 3, Analisis Error, & Rekomendasi Model Final  
**Lingkungan Uji:** Windows 11, Python 3.12.4, NVIDIA GeForce RTX 4050 Laptop GPU (6 GB VRAM, CUDA 12 `cublas`/`cudnn`), CPU x86_64

---

## 1. Ringkasan Dataset Uji (`evaluation/dataset/`)

Evaluasi sebelumnya (`Stream B3/results/benchmark_report.md`) hanya menggunakan **1 klip bersih** (`Stream A/tes_suara.wav`, 29 kata). Pada tahap Role 6 ini, dataset diperluas **37× lebih besar** menjadi **12 klip audio wawancara Bahasa Indonesia** (format seragam **WAV 16.000 Hz, Mono, 16-bit Signed PCM**) yang seluruh transkripnya diverifikasi secara **verbatim** langsung dari audio di `evaluation/dataset/ground_truth.json`.

| Kategori | Jumlah Klip | Total Durasi | Total Kata Ref | Filler Non-Leksikal | Filler Leksikal | Frasa Jebakan Aman (`safe_phrases`) | Karakteristik Rekaman |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`D1_baseline`** | 4 (`d1_01`–`d1_04`) | 194,14 dtk | 359 kata | 3 | 0 | 0 | Ruangan hening, artikulasi jelas, tempo stabil, minim filler (HR & Tech). |
| **`D2_fast_anxious`** | 4 (`d2_01`–`d2_04`) | 203,68 dtk | 382 kata | 29 | 29 | 8 | Banyak gumaman (`hmm`, `ehm`, `aa`), filler leksikal (`kayak`, `anu`, `gitu`, `jadi`, `terus`, `apa namanya`), jeda ragu, dan 8 frasa jebakan aman (`jadi ketua`, `terus terang`, `jadi bagian`, `jadi solusi`, `terus menerus`, `kayak biasanya`, `jadi developer`, `jadi engineer`). |
| **`D3_noisy`** | 4 (`d3_01`–`d3_04`) | 164,58 dtk | 353 kata | 6 | 3 | 1 (`begitu`) | *Background noise* kipas/ruangan cukup keras, jarak mic lebih jauh, padat *code-switching* istilah IT ID–EN (`FastAPI`, `WebSocket`, `GraphQL`, `PostgreSQL`, `Redis`, `Docker`, `CI/CD`, `microservices`, `latency`, `backpressure`). |
| **TOTAL** | **12 klip** | **562,40 dtk (9,37 mnt)** | **1.094 kata** | **38** | **32** | **9** | Total **70 filler teranotasi** & **9 frasa aman**. |

---

## 2. Perbandingan Utama 4 Model ASR (Dataset Lengkap D1–D3)

Seluruh model dijalankan dengan skrip `evaluation/run_benchmark.py` pada mode **Full Audio** dan simulasi **Sliding Window Streaming Role 1** (`WINDOW_SEC = 3.0s`, `OVERLAP_SEC = 0.5s`, `HOP = 2.5s`, `TranscriptCommitter`). WER dihitung secara mikro (`total_errors / total_ref_words`) via `jiwer` (huruf kecil, tanpa tanda baca, kata filler dipertahankan).

### 2.1 Ringkasan Keseluruhan (`ALL` — 12 Klip / 1.094 Kata)

| Model ASR | Hardware Uji | **Full WER** | **Stream WER** | **Filler F1 (Full)** | **Non-Lexical F1** | **Lexical F1** | **Full RTF** | **Stream Mean / p95** | **Target <800 ms** | **Frasa Aman Utuh** |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`faster-whisper-turbo`** (`large-v3-turbo`) | `cuda/int8_float16 (beam=1)` | **15,17%** | 34,64% | **75,00%** | **56,67%** | 93,33% | **0,0267** | 314,5 ms / 457,8 ms | **PASS** | **9 / 9** |
| **`sherpa-onnx`** (`zipformer2-id`) | `cpu/onnx-int8 (2T)` | 23,40% | **33,55%** | 58,00% | 0,00% | **93,55%** | 0,0453 | **131,6 ms / 146,6 ms** | **PASS** | 8 / 9 |
| **`faster-whisper`** (`small`) | `cuda/int8_float16 (beam=1)` | 25,59% | 73,49% | 63,25% | 40,00% | 83,87% | 0,0294 | 213,2 ms / 408,6 ms | **PASS** | 7 / 9 |
| **`wav2vec2`** (`xlsr-indonesian`) | `cpu/ctc-fp32` | 63,35% | 62,89% | 34,88% | 0,00% | 62,50% | 0,5196* | 1.506,8 ms / 1.796,2 ms | **FAIL** | 3 / 9 |

> *Catatan `wav2vec2`: Pada mode *idle* murni tanpa gangguan latar (lihat Bagian 4), `wav2vec2` bahkan mencatat `Full RTF 2,81` dan `Stream Mean 6.869,9 ms` — jauh di atas batas real-time (`RTF < 1.0`). Pada `D3_noisy`, outputnya nyaris kosong sehingga waktu decoding CTC menjadi pendek (`440 ms`), tetapi `WER` melonjak ke `96,32%`.

### 2.2 Rincian Akurasi WER & Deteksi Filler per Kategori (D1, D2, D3)

| Model ASR | Kategori | Full WER | Stream WER | Filler P / R / F1 (Full) | Non-Lexical P / R / F1 | Lexical P / R / F1 | Stream Filler F1 (NL / L) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`faster-whisper-turbo`** | `D1_baseline` | **7,24%** | 26,18% | 0,0 / 0,0 / 0,0%* | 0,0 / 0,0 / 0,0% | — | 0,0% (0,0 / 0,0) |
| | `D2_fast_anxious` | **14,40%** | **24,35%** | 89,1 / 70,7 / **78,85%** | 75,0 / 51,7 / **61,22%** | 100,0 / 89,7 / 94,55% | **75,21%** (59,0 / 92,9) |
| | `D3_noisy` | **24,08%** | 54,39% | 100,0 / 44,4 / **61,54%** | 100,0 / 33,3 / **50,00%** | 100,0 / 66,7 / **80,00%** | **40,00%** (40,0 / 40,0) |
| **`sherpa-onnx`** | `D1_baseline` | 10,31% | **19,50%** | 0,0 / 0,0 / 0,0%* | 0,0 / 0,0 / 0,0% | — | 0,0% (0,0 / —) |
| | `D2_fast_anxious` | 17,02% | 27,75% | 96,6 / 48,3 / 64,37% | 0,0 / 0,0 / **0,00%** | 96,6 / 96,6 / **96,55%** | 57,83% (0,0 / 88,9) |
| | `D3_noisy` | 43,63% | **54,11%** | 100,0 / 11,1 / 20,00% | 0,0 / 0,0 / **0,00%** | 100,0 / 33,3 / 50,00% | 16,67% (0,0 / 33,3) |
| **`faster-whisper` (`small`)** | `D1_baseline` | 15,60% | 72,98% | 0,0 / 0,0 / 0,0%* | 0,0 / 0,0 / 0,0% | 0,0 / 0,0 / 0,0% | 0,0% (0,0 / 0,0) |
| | `D2_fast_anxious` | 21,73% | 72,77% | 82,9 / 58,6 / 68,69% | 71,4 / 34,5 / 46,51% | 88,9 / 82,8 / 85,71% | 73,21% (58,8 / 85,3) |
| | `D3_noisy` | 39,94% | 74,79% | 60,0 / 33,3 / 42,86% | 33,3 / 16,7 / 22,22% | 100,0 / 66,7 / **80,00%** | 37,04% (33,3 / 40,0) |
| **`wav2vec2`** | `D1_baseline` | 38,16% | 42,62% | 0,0 / 0,0 / 0,0%* | 0,0 / 0,0 / 0,0% | — | 40,0% (40,0 / —) |
| | `D2_fast_anxious` | 56,54% | 54,71% | 93,8 / 25,9 / 40,54% | 0,0 / 0,0 / **0,00%** | 93,8 / 51,7 / 66,67% | 44,74% (0,0 / 73,9) |
| | `D3_noisy` | 96,32% | 92,35% | 0,0 / 0,0 / 0,00% | 0,0 / 0,0 / **0,00%** | 0,0 / 0,0 / 0,00% | 18,18% (0,0 / 50,0) |

> *Catatan `D1_baseline`: Hanya terdapat 3 gumaman vokal singkat `"aa"` spontan di seluruh 4 klip D1 (0 filler leksikal); tidak ada model yang menuliskannya pada mode full-clip.

---

## 3. Jawaban 4 Pertanyaan Kunci Evaluasi

### Pertanyaan 1 — Model Mana yang Paling Akurat (WER Terendah) di D1, D2, dan D3?
**`faster-whisper-turbo` (`large-v3-turbo`) menang telak di seluruh 3 kategori pada mode Full Audio**, dengan margin yang makin lebar saat kondisi audio makin menantang:
- **`D1_baseline`:** **7,24%** (bahkan mencapai **2,17%** pada `d1_03.wav`), mengungguli `sherpa-onnx` (10,31%), `faster-whisper small` (15,60%), dan `wav2vec2` (38,16%).
- **`D2_fast_anxious`:** **14,40%**, tetap lebih baik dari `sherpa-onnx` (17,02%) dan `faster-whisper small` (21,73%), sekaligus mencetak **Stream WER terendah di D2 (24,35%)**.
- **`D3_noisy` (Noise + Code-Switching IT):** **24,08%** — **hampir 2× lebih akurat** daripada `sherpa-onnx` (43,63%) dan jauh lebih tangguh daripada `faster-whisper small` (39,94%) maupun `wav2vec2` yang kolaps total (96,32%).
- **Catatan Mode Streaming (`WINDOW=3.0s`):** `sherpa-onnx` sedikit lebih unggul di `Stream WER` rata-rata (33,55% vs 34,64% milik `large-v3-turbo`), khususnya di `D1_baseline` (19,50% vs 26,18%), karena `sherpa-onnx` adalah arsitektur transducer *native streaming* yang tidak mengalami *prompt bleed* pada potongan 3 detik (lihat Analisis Error Bagian 5).

### Pertanyaan 2 — Model Mana yang Paling Sensitif Menangkap Filler?
**`faster-whisper-turbo` adalah yang paling unggul secara keseluruhan (Full Filler F1 = 75,00%, D2 = 78,85%, D3 = 61,54%)**, dan menjadi satu-satunya model yang seimbang di kedua tipe filler:
- **Filler Non-Leksikal (`hmm`, `ehm`, `aa`, `eee`):**
  - `faster-whisper-turbo`: **56,67% F1** (D2: **61,22%**, D3: **50,00%**).
  - `faster-whisper small`: **40,00% F1** (D2: 46,51%, D3: 22,22%).
  - `sherpa-onnx` & `wav2vec2`: **0,00% F1** — **gagal total menangkap satu pun dari 38 gumaman non-leksikal** di mode full-clip karena keduanya tidak mendukung `initial_prompt` verbatim dan dilatih pada korpus transkrip bersih.
  - *Catatan normalisasi ejaan:* Whisper sering menuliskan jeda vokal `"aa"` sebagai `"eee"`/`"ee"` (mis. pada `d2_04.wav`: `"antara aa"` → `"antara, eee,"`). Dalam penilaian token-kanonik ketat, ketidakcocokan `"aa"` vs `"ee"` menurunkan angka recall; namun di aplikasi nyata (`Stream A/aggregator.py`), keduanya sama-sama memicu deteksi filler non-leksikal secara akurat!
- **Filler Leksikal (`kayak`, `anu`, `gitu`, `jadi`, `terus`, `apa namanya`):**
  - `sherpa-onnx` (**93,55%**, D2: 96,55%) dan `faster-whisper-turbo` (**93,33%**, Precision **100%**, D2: 94,55%) sama-sama sangat akurat untuk kata leksikal — namun di kondisi berisik D3, `faster-whisper-turbo` unggul jauh (**80,00%** vs 50,00% milik `sherpa-onnx`).

### Pertanyaan 3 — Bagaimana *Trade-off* Kecepatan (Latency & RTF) di CPU vs GPU?
Pengujian terkontrol (kondisi mesin *idle*, 3 klip representatif `d1_01`, `d2_01`, `d3_01` dengan `WINDOW=3.0s, OVERLAP=0.5s`) menunjukkan **jurang performa yang sangat drastis antara CPU dan GPU**:

| Profil Model & Perangkat | Waktu Muat | Full Latency (Mean) | Full RTF | Stream Mean Latency | Stream p95 Latency | Target Real-Time (`<800 ms` & `RTF < 1.0`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`faster-whisper-turbo` [GPU CUDA RTX 4050]** | 4,14 dtk | **1.026,8 ms** | **0,0235** | **308,6 ms** | **496,0 ms** | **PASS (37×–42× lebih cepat dari real-time)** |
| `faster-whisper-turbo` [CPU INT8] | 10,20 dtk | 35.833,2 ms | 0,7620 | 25.453,8 ms | 37.545,3 ms | **FAIL (82× lebih lambat di streaming!)** |
| **`faster-whisper small` [GPU CUDA RTX 4050]** | 2,09 dtk | 1.423,3 ms | 0,0327 | **263,0 ms** | 682,0 ms | **PASS** |
| `faster-whisper small` [CPU INT8] | 2,76 dtk | 5.751,7 ms | 0,1315 | 2.393,6 ms | 5.693,2 ms | **FAIL (9× lebih lambat; melanggar batas 800 ms)** |
| **`sherpa-onnx` [CPU ONNX-INT8 2T]** | **1,72 dtk** | 1.830,8 ms | 0,0416 | **132,1 ms** | **142,3 ms** | **PASS (Satu-satunya yang real-time di CPU!)** |
| `wav2vec2` [CPU CTC-FP32] | 6,37 dtk | 126.075,1 ms | 2,8116 | 6.869,9 ms | 7.158,2 ms | **FAIL (RTF > 1,0 — tidak layak live)** |

**Kesimpulan *Trade-off* Perangkat Keras:**
1. **Pada laptop dengan GPU NVIDIA CUDA (RTX 4050/4060):** `faster-whisper-turbo` bukan hanya paling akurat, tetapi juga memiliki **Full RTF terbaik (0,0235)** dan **p95 Streaming lebih rendah (496 ms)** dibanding `faster-whisper small` (682 ms — karena `small` sering terjerumus loop repetisi yang memakan waktu decode lebih lama).
2. **Pada laptop tanpa GPU (CPU-only):** Kedua varian Whisper (`small` = 2,39 dtk/window; `large-v3-turbo` = 25,45 dtk/window) **gagal memenuhi target latensi `<800 ms`**. Satu-satunya model yang mampu berjalan *real-time* mulus di CPU murni adalah **`sherpa-onnx`** (`132,1 ms` rata-rata, `p95 142,3 ms`), meski dengan pengorbanan deteksi gumaman non-leksikal (`0%`) dan akurasi istilah IT berisik (`D3 WER 43,63%`).

### Pertanyaan 4 — Rekomendasi Final 1 Model Terbaik untuk Demo Produksi (`backend/.env`)

> **Rekomendasi Utama (Produksi Demo dengan GPU NVIDIA CUDA):**  
> **`faster-whisper-turbo`** (`Systran/faster-whisper-large-v3-turbo`, `beam_size=1`, `int8_float16`)
>
> **Alasan Utama:**
> 1. **Akurasi tertinggi di semua skenario:** Full WER `7,24%` (D1), `14,40%` (D2), dan `24,08%` (D3) — tangguh terhadap noise kipas dan *code-switching* istilah IT (`Docker`, `REST API`, `GraphQL`, `CI/CD`, `rollback`, `microservices`).
> 2. **Terbaik menangkap misi inti Rhetorica AI (Filler Verbatim):** Satu-satunya model dengan Filler F1 tinggi sekaligus mampu menangkap gumaman non-leksikal (`56,67%` F1; D2 `61,22%`) dan kata leksikal (`93,33%` F1, Precision `100%`) serta melestarikan **9/9 frasa jebakan aman**.
> 3. **Cepat & bebas loop repetisi di GPU:** Streaming mean `314,5 ms` (`p95 457,8 ms` — jauh di bawah target `800 ms`), `Full RTF 0,0267`, dan berkat `no_repeat_ngram_size=3` + `compression_ratio_threshold=2.4` terhindar dari bencana loop repetisi yang dialami `faster-whisper small` (`Stream WER 73,49%`).

**Langkah Promosi ke Produksi:**
1. Daftarkan `WhisperLargeTurboEngine` sebagai key `"faster-whisper-turbo"` pada `backend/app/services/stream_b/factory.py` (pastikan auto-registrasi DLL `nvidia-cublas-cu12`/`nvidia-cudnn-cu12` ikut dipanggil di Windows).
2. Atur `backend/.env`:
   ```env
   ACTIVE_ASR_MODEL=faster-whisper-turbo
   ALLOW_MOCK_ASR=false
   WINDOW_SEC=5.0
   OVERLAP_SEC=1.0
   ```
3. **Contingency / Fallback jika laptop demo tidak punya GPU NVIDIA:** Gunakan `ACTIVE_ASR_MODEL=sherpa-onnx` agar aplikasi tetap responsif (`~132 ms`) tanpa lag, sambil menyampaikan secara transparan di presentasi bahwa deteksi gumaman non-leksikal membutuhkan backend Whisper + GPU.

---

## 4. Analisis Error Mendalam & Audit Filter Role 3 (Temuan Kritis untuk Tim)

Berdasarkan inspeksi langsung pada `evaluation/results/benchmark_transcripts.json` dan pengujian `Stream A/aggregator.py`, ditemukan **4 pola error nyata** yang sangat bernilai untuk perbaikan sistem sebelum demo final:

### 4.1 Loop Repetisi pada `faster-whisper` (`small`) di Mode Streaming (`Stream WER 73,49%`)
Pada jendela geser 3,0 detik, `WhisperEngine` (`small`) berulang kali masuk ke *hallucination loop* karena belum memiliki parameter `no_repeat_ngram_size=3` dan `compression_ratio_threshold=2.4`:
- `d2_02.wav` (Stream): `"...kepanitian seminar, Ya, ya, ya, ya, ya, ya [~96×]..."` → `Stream WER = 125,7%`.
- `d2_03.wav` (Stream): `"...mepet banget, Pertanyaan saya, Pertanyaan saya [~33×]..."` → `Stream WER = 93,9%`.
- `d3_01.wav` (Stream): `"...Pertanyaan, Pertanyaan, Pertanyaan [~24×]..."` → `Stream WER = 95,3%`.
- **Rekomendasi:** Porting guard anti-repetisi dari `Stream B3/whisper_turbo_engine.py` langsung ke `backend/app/services/stream_b/whisper_engine.py`.

### 4.2 Kebocoran Prompt (*Prompt Bleed*) pada Jendela Pendek 3,0 Detik
Meski `faster-whisper-turbo` bebas dari loop panjang, pada jendela pendek 3,0 detik yang banyak jeda/noise (terutama di `D3_noisy`), teks `initial_prompt` (`"Pertanyaan wawancara: <soal> Jawaban: ..."`) dan halusinasi subtitle YouTube (`"Terima kasih."`, `"Sampai jumpa di video selanjutnya."`) masih kadang bocor ke hasil transkrip streaming:
- Contoh `d3_02.wav` (`large-v3-turbo` Stream): `"...Pertanyaan wawancara: Jelaskan perbedaan antara... Sampai jumpa di video selanjutnya."`
- **Akar masalah:** Fungsi `_is_prompt_echo()` di `whisper_engine.py` saat ini hanya mengecek kemiripan dengan `filler_example`, belum menyaring fragmen `"Pertanyaan wawancara:"`, teks `question`, maupun frasa *boilerplate* `"terima kasih"` / `"sampai jumpa"`.
- **Rekomendasi:** (a) Persingkat `initial_prompt` menjadi daftar kata kunci teknis + contoh filler saja tanpa awalan `"Pertanyaan wawancara:"`; (b) perluas filter `_is_prompt_echo()`; dan (c) naikkan `WINDOW_SEC=5.0, OVERLAP_SEC=1.0` (sejalan dengan hasil ablasi `Stream B3/results/window_ablation.md` yang menurunkan Stream WER secara signifikan dengan latensi tetap `<350 ms`).

### 4.3 Kegagalan *Code-Switching* IT pada Model Lokal Murni Indonesia (`sherpa-onnx` & `wav2vec2`)
- **`sherpa-onnx`** sangat baik pada kosakata Indonesia standar (`d1_03` WER hanya `4,35%`), tetapi salah memetakan hampir semua istilah IT berbahasa Inggris ke kata Indonesia terdekat secara fonetis:
  - `FastAPI` → `"festivi"`, `PostgreSQL` → `"posturie sql"` / `"petersi sql"`, `caching` → `"cacing"`, `NoSQL` → `"noise yul"`, `MongoDB` → `"menghudp"`, `Redis` → `"ready"`.
- **`wav2vec2`** (CTC FP32) sangat sensitif terhadap kebisingan latar D3 (`Full WER 96,32%`) dan menghasilkan banyak kesalahan ejaan karakter bahkan pada audio bersih D1 (`38,16%`).

### 4.4 Audit Context-Aware Safe-Pattern Filter Role 3 (`Stream A/aggregator.py`) pada D2
Seluruh 4 klip `D2_fast_anxious` dijalankan melalui pipeline lengkap `faster-whisper-turbo` + `AcousticAnalyzer` (Silero VAD + Praat F0) + `RhetoricAggregator` untuk menguji 8 frasa jebakan aman:

| Klip | Frasa Jebakan Aman | Utuh di ASR (`turbo`) | Status Filter Role 3 | Alasan Internal Role 3 |
| :--- | :--- | :---: | :---: | :--- |
| `d2_01` | `jadi ketua` | Ya | **AMAN (Tidak Diflag)** | `safe_context_without_hesitation` |
| `d2_01` | `terus terang` | Ya | **False Positive** | `lexical_filler:pause(0.75s/0.25s),adjacent_filler` |
| `d2_02` | `jadi bagian` | Ya | **AMAN (Tidak Diflag)** | `safe_context_without_hesitation` |
| `d2_02` | `jadi solusi` | Ya | **AMAN (Tidak Diflag)** | `safe_context_without_hesitation` |
| `d2_03` | `terus menerus` | Ya | **AMAN (Tidak Diflag)** | `safe_context_without_hesitation` |
| `d2_03` | `kayak biasanya` | Ya | **AMAN (Tidak Diflag)** | `safe_context_without_hesitation` |
| `d2_04` | `jadi developer` | Ya | **False Positive** | `lexical_filler:repeated_lexical` |
| `d2_04` | `jadi engineer` | Ya | **AMAN (Tidak Diflag)** | `safe_context_without_hesitation` |

- **Hasil Audit:** **6 dari 8 frasa jebakan aman (75%)** berhasil dilindungi secara akurat oleh filter *context-aware* Role 3.
- **2 *edge-case* ditemukan:** `"terus terang"` (`d2_01`) terpicu karena didahului jeda 0,75 dtk + `"hmm"`, sedangkan `"jadi developer"` (`d2_04`) terpicu aturan `repeated_lexical` karena awal kalimat sebelumnya menggunakan filler `"Jadi, hmm..."`. Disarankan agar Role 3 memprioritaskan `safe_patterns` frasa idiom/peran agar tidak mudah di-override oleh `repeated_lexical` atau jeda sebelum frasa.

---

## 5. Artefak Hasil Evaluasi

Seluruh data mentah dan bukti reproduksi tersimpan di folder `evaluation/`:
- `evaluation/dataset/{D1_baseline,D2_fast_anxious,D3_noisy}/*.wav` — 12 klip uji WAV 16 kHz Mono 16-bit PCM.
- `evaluation/dataset/ground_truth.json` — transkrip verbatim & anotasi filler/safe-phrase terverifikasi.
- `evaluation/run_benchmark.py` — skrip benchmark otomatis 4 model ASR (Full Audio & Sliding Window).
- `evaluation/results/benchmark_d1_d3.csv` — metrik rinci per klip (48 baris = 4 model × 12 klip).
- `evaluation/results/benchmark_summary.csv` — ringkasan mikro per kategori (`D1_baseline`, `D2_fast_anxious`, `D3_noisy`, `ALL`).
- `evaluation/results/benchmark_transcripts.json` — seluruh hasil transkrip full & streaming untuk audit error.
