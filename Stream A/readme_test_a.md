# Panduan & Kontrak Integrasi — Stream A (Acoustic/DSP) & Aggregator

**Proyek:** Rhetorica AI (Real-Time Speech & Delivery Coach)

**Modul:** `acoustic_analyzer.py`, `aggregator.py`, `fillers_id.json`, `test.py`

**Status Saat Ini:** Core Engine & Unit Testing Lokal **Selesai & Lolos Uji** (Siap Integrasi Pipeline)

---

## 1. Ringkasan Apa yang Sudah Dikerjakan

Modul **Stream A** dan **Aggregator** telah dibangun dan diuji secara mandiri menggunakan skrip pengujian (`test.py`) dengan file audio lokal (`.wav`):

1. **`acoustic_analyzer.py` (Stream A — Acoustic & Prosody Engine):**
   - Deteksi aktivitas suara vs hening (_Voice Activity Detection_ berbasis Silero VAD / fallback energi) pada audio standar **16 kHz, 16-bit PCM Mono** per _chunk_ **250 ms**.
   - **Silence State Machine:** Melacak durasi hening berjalan dan memicu sinyal `vad_triggered_commit = True` saat hening melewati ambang **0.7 detik** (digunakan untuk _reset_ _sliding window buffer_ Stream B).
   - **Ekstraksi Prosodi (Praat-Parselmouth):** Menghitung frekuensi fundamental ($F_0$ dalam Hz) dan intensitas (dB), serta mendeteksi intonasi monoton jika standar deviasi $\sigma(F_0) < 15\text{ Hz}$ dalam jendela evaluasi 5 detik.

2. **`fillers_id.json` (Leksikon & Aturan Filter Filler Bahasa Indonesia):**
   - Daftar kata pengisi _non-lexical_ (`ehm`, `umm`, `eh`, `ah`, `hm`, `aa`, dll.) dan _lexical_ (`jadi`, `kayak`, `anu`, `gitu`, `apa namanya`, dll.).
   - Aturan normalisasi _regex_ (memangkas huruf vokal/konsonan yang dipanjangkan seperti `"ummmmm"` $\rightarrow$ `"umm"`) dan pola kalimat aman (_safe patterns_) agar kata ambigu seperti _"jadi ketua HIMTI"_ tidak terkena _false positive_.

3. **`aggregator.py` (Heuristic & Rhetorical Aggregator):**
   - Menggabungkan _output_ akustik/jeda dari Stream A dengan daftar kata ber-_timestamp_ dari Stream B.
   - Menghitung **Rolling WPM** (jendela 10 detik terakhir $\times 6$) dan memicu peringatan jika kecepatan $> 165\text{ WPM}$ bertahan selama $\ge 3\text{ detik}$.
   - Mengklasifikasikan jeda menjadi **`stumble_pause`** ($> 0.6\text{ detik}$ di tengah frasa atau berdekatan dengan _filler_) vs **`rhetorical_pause`** (jeda alami di batas klausa/kalimat), serta mengabaikan hening pembuka sebelum pembicara mengucapkan kata pertama.
   - Menghasilkan _payload_ JSON _real-time_ (`AggregatorUpdate.to_dict()`) dan rekap evaluasi akhir (`build_final_report()`) lengkap dengan skor retorika (0–100), daftar rentang detik kejadian _pause_, serta interpretasi otomatis untuk setiap metrik.

4. **`test.py` (Unit Test & End-to-End WAV Demo):**
   - Suite pengujian mandiri untuk memverifikasi seluruh logika Stream A dan Aggregator secara terisolasi sebelum terhubung ke server FastAPI maupun model ASR Stream B.

---

## 2. Kebutuhan Integrasi ke Modul Tim Lain

Saat ini, seluruh alur Stream A + Aggregator berjalan lancar di pengujian lokal, **namun masih membutuhkan 3 koneksi/tahapan berikut** agar berjalan _end-to-end_ di aplikasi utama:

### A. Butuh Data Kata Ber-Timestamp dari Stream B (ASR — Anggota 4 & 5)

- **Kondisi sekarang:** Pada pengujian lokal (`test.py`), daftar kata masih memakai data simulasi manual (`simulated_words`).
- **Yang dibutuhkan dari Stream B:** Output transkripsi dari `Faster-Whisper` / `Wav2Vec 2.0` / `Vosk` harus mengirimkan daftar token kata beserta waktu mulai dan selesai (`start` dan `end` dalam detik) ke `RhetoricAggregator.step(..., new_words=...)`.
- **Catatan penting:** Pastikan fitur penghapus gumaman dimatikan (`suppress_tokens=[]` pada Whisper) agar kata seperti `"ehm"` atau `"umm"` tetap terkirim ke Aggregator.

### B. Butuh Koneksi ke Backend Core & Sliding Window Buffer (Anggota 1)

- **Aliran Audio Masuk:** Server FastAPI (`main.py` / `buffer_manager.py`) perlu meneruskan setiap _binary audio chunk_ (16 kHz, 16-bit PCM mono, 250 ms) secara non-blocking ke `AcousticAnalyzer.process_chunk(chunk, timestamp_sec)`.
- **Sinyal Reset Buffer:** Gunakan nilai `frame.vad_triggered_commit` (`True` saat diam $> 0.7\text{s}$) dari keluaran `AcousticAnalyzer` untuk memberi sinyal ke _sliding window buffer_ Stream B agar melakukan _commit_ dan _reset_ jendela audio.
- **Sinkronisasi Langkah:** Panggil `agg.step(acoustic_frame=frame, new_words=asr_words)` setiap ada _update_ dari Stream A maupun Stream B.

### C. Butuh Koneksi ke Frontend & Web Audio UI (Anggota 2)

- **Live Interview (Halaman 2):** Backend mengirim hasil `update.to_dict()` lewat WebSocket ke _frontend_ untuk menampilkan:
  - Transkrip _real-time_ dengan _highlight_ kata _filler_ (`words[].is_filler == True`).
  - Indikator `rolling_wpm`, status intonasi (`is_monotone`), dan `active_warnings`.
- **Rapor Evaluasi Akhir (Halaman 3):** Saat tombol **Selesai Menjawab** ditekan, _backend_ memanggil `agg.build_final_report()` dan mengirim JSON hasilnya ke _frontend_ untuk ditampilkan sebagai skor retorika, grafik distribusi _filler_, statistik WPM/prosodi, serta daftar waktu jeda (`pause_summary.events`).

### D. Masih Memerlukan Kalibrasi Threshold Bersama

Nilai ambang batas (_thresholds_) yang dipakai saat ini masih berupa nilai awal (_baseline_) dan perlu dikalibrasi ulang saat diuji menggunakan **30 klip dataset uji (D1–D3)** dan **user testing**:

- Ambang _Rolling WPM_ cepat (`> 165 WPM` selama $\ge 3\text{s}$) serta rentang kategori WPM lambat/ideal/cepat di rapor akhir.
- Ambang durasi _stumble pause_ (`> 0.6s`) dan _VAD commit_ (`> 0.7s`) terhadap variasi _timestamp_ model ASR nyata.
- Ambang standar deviasi intonasi monoton ($\sigma(F_0) < 15\text{ Hz}$) pada lingkungan dengan variasi mikrofon dan _noise_ ruangan.
- Bobot pengurangan skor pada perhitungan `rhetoric_score` (0–100).

---

## 3. Kontrak Data (Input & Output JSON)

### 3.1. Input dari Stream B (ASR) ke Aggregator

Format `new_words` yang diterima oleh `agg.step(new_words=...)`:

```json
[
  {
    "word": "Ehm,",
    "start": 8.6,
    "end": 9.05,
    "confidence": 0.91
  },
  {
    "word": "jadi",
    "start": 9.35,
    "end": 9.7,
    "confidence": 0.95
  }
]
```

### 3.2. Output Real-Time dari Aggregator ke Frontend (`update.to_dict()`)

Dikirim secara berkala melalui WebSocket selama sesi berlangsung:

```json
{
  "type": "rhetoric_update",
  "timestamp_sec": 9.75,
  "metrics": {
    "rolling_wpm": 126.0,
    "is_fast_wpm": false,
    "is_monotone": false,
    "f0_std_5s_hz": 24.5,
    "silence_duration_sec": 0.0,
    "vad_triggered_commit": false
  },
  "active_warnings": [
    "Terdeteksi 1 Stumble Pause (>0.6s)",
    "Terdeteksi 2 Filler Word"
  ],
  "fillers": [
    {
      "raw_word": "Ehm,",
      "normalized_word": "ehm",
      "canonical": "ehm",
      "category": "non_lexical",
      "start_sec": 8.6,
      "end_sec": 9.05,
      "is_filler": true,
      "reason": "non_lexical_filler",
      "severity": "medium"
    }
  ],
  "pauses": [
    {
      "start_sec": 8.0,
      "end_sec": 9.5,
      "duration_sec": 1.5,
      "pause_type": "stumble_pause",
      "committed_by_vad": true,
      "reason": "long_pause_with_filler_or_mid_phrase"
    }
  ],
  "words": [
    {
      "word": "Ehm,",
      "start_sec": 8.6,
      "end_sec": 9.05,
      "is_filler": true,
      "filler_canonical": "ehm",
      "filler_category": "non_lexical"
    }
  ],
  "processing_time_ms": 1.42
}
```

### 3.3. Output Rapor Akhir ke Frontend (`agg.build_final_report()`)

Dikirim satu kali saat sesi wawancara selesai:

```json
{
  "rhetoric_score": 78,
  "rhetoric_score_interpretation": "Cukup baik: penyampaian sudah jelas, masih ada sedikit filler atau jeda ragu yang bisa dirapikan.",
  "duration_sec": 18.41,
  "total_words": 29,
  "overall_wpm": 94.5,
  "average_rolling_wpm": 64.4,
  "wpm_interpretation": "Cenderung lambat (< 110 WPM): penyampaian cukup hati-hati, bisa terasa kurang mengalir bila terlalu pelan.",
  "filler_summary": {
    "total_confirmed": 2,
    "distribution": {
      "ehm": 1,
      "jadi": 1
    },
    "interpretation": "Sesekali muncul (1-3 filler): masih cukup wajar untuk bicara spontan, perhatikan momen kemunculannya."
  },
  "pause_summary": {
    "stumble_pause_count": 2,
    "rhetorical_pause_count": 0,
    "stumble_to_rhetorical_ratio": 2.0,
    "interpretation": "Jeda ragu dominan (rasio > 1.0): lebih banyak jeda ragu daripada jeda retoris; indikasi sering ragu menyusun kalimat.",
    "events": [
      {
        "pause_type": "stumble_pause",
        "start_sec": 8.0,
        "end_sec": 9.5,
        "duration_sec": 1.5,
        "reason": "long_pause_with_filler_or_mid_phrase"
      }
    ]
  },
  "prosody_summary": {
    "monotone_frame_ratio": 0.149,
    "interpretation": "Intonasi bervariasi (< 0.15): variasi nada suara cukup hidup dan tidak datar."
  },
  "transcript": "Perkenalkan, nama saya Yosuke. ..."
}
```

---

## 4. Penjelasan Pengujian Lokal (`test.py`) & Skrip Demo Suara (`.wav`)

File `test.py` digunakan untuk memastikan seluruh modul Stream A dan Aggregator berjalan akurat sebelum digabungkan ke pipeline tim:

1. **`test_silence_state_machine_and_vad_commit`:** Menguji akumulasi durasi hening per _chunk_ 250 ms dan memastikan sinyal `vad_triggered_commit` menyala tepat saat diam mencapai $\ge 0.7\text{ detik}$ tanpa pemicuan ganda.
2. **`test_monotone_vs_expressive_pitch`:** Menguji ekstraksi $F_0$ Praat-Parselmouth pada sinyal nada konstan ($\sigma(F_0) < 15\text{ Hz} \rightarrow$ `is_monotone = True`) dibanding nada bervariasi (`is_monotone = False`).
3. **`test_context_aware_filler_and_normalization`:** Menguji normalisasi vokal panjang (`"aaaaaaaaaa"` $\rightarrow$ `"aa"`), pencocokan frasa multi-kata (`"apa namanya"`), dan pengecualian konteks aman (_"Saya jadi ketua panitia"_ tidak dianggap _filler_).
4. **`test_rolling_wpm_and_pause_classification`:** Menguji deteksi peringatan bicara cepat ($> 165\text{ WPM}$ selama $\ge 3\text{s}$) serta klasifikasi `stumble_pause` vs `rhetorical_pause`.
5. **`run_wav_e2e_demo`:** Simulasi _end-to-end_ yang memotong file audio `tes_suara.wav` per 250 ms (`16 kHz` mono), menjalankannya ke `AcousticAnalyzer`, menyuntikkan daftar kata ber-_timestamp_ (`simulated_words`), lalu mencetak `FINAL REPORT`.

---

## 5. Ringkasan Tugas Lanjutan per Anggota Saat Integrasi

- **Anggota 1 (Backend/Buffer):** Sambungkan `AcousticAnalyzer.process_chunk()` dan `RhetoricAggregator.step()` ke _loop_ WebSocket FastAPI, serta manfaatkan `vad_triggered_commit` untuk _reset_ _buffer_.
- **Anggota 2 (Frontend):** Konsumsi JSON `rhetoric_update` untuk UI _live interview_ dan `build_final_report()` untuk halaman rapor akhir.
- **Anggota 4 & 5 (Stream B ASR):** Pastikan keluaran `BaseASREngine` menyediakan list `words` dengan format `{"word", "start", "end"}` yang akurat agar selaras dengan logika jeda dan _filler_ di Aggregator.
- **Seluruh Tim (Tahap Eksperimen):** Lakukan kalibrasi _threshold_ bersama setelah 30 klip audio uji (D1–D3) siap dijalankan.
