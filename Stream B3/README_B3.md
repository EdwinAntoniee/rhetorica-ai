# Stream B3 — Faster-Whisper `large-v3-turbo` (Eksperimen & Evaluasi)

Eksperimen model ASR tambahan berbasis **`Systran/faster-whisper-large-v3-turbo`** dengan profil **Kecepatan Maksimal** (`beam_size=1`, `int8_float16` di GPU CUDA dengan fallback otomatis ke CPU `int8`), mengikuti kontrak `BaseASREngine` tanpa menyentuh `backend/app/services/stream_b/` sebelum model pemenang ditetapkan.

## Struktur File
- `whisper_turbo_engine.py` — `WhisperLargeTurboEngine` (mewarisi `WhisperEngine` tanpa duplikasi kode, auto-registrasi DLL CUDA 12 di Windows).
- `evaluate_turbo.py` — Evaluasi head-to-head (**Full-Clip** & **Simulasi Streaming** `WINDOW=3.0s`, `OVERLAP=0.5s`, `HOP=2.5s` sesuai Role 1) membandingkan `large-v3-turbo` vs `whisper-small` vs `sherpa-onnx` untuk metrik **WER (%)**, **Filler Precision/Recall/F1 (%)**, **Latency (ms)**, **p95 Latency**, dan **RTF**.
- `evaluate_window.py` — Eksperimen ablasi ukuran sliding window (`3.0s/0.5s`, `4.0s/0.75s`, `4.5s/0.8s`, `5.0s/1.0s`, `6.0s/1.0s`) untuk mengukur trade-off **Stream WER vs Latency** lintas engine.
- `test_whisper_turbo.py` — Unit test cepat (tanpa unduh bobot) untuk kontrak engine & kalkulator metrik.
- `results/` — Output otomatis `benchmark_summary.csv`, `benchmark_report.md`, `window_ablation.csv`, dan `window_ablation.md`.

## Cara Menjalankan (dari folder `rhetorica-ai/`)

### 1. Jalankan Unit Test
```powershell
backend\.venv\Scripts\pytest.exe "Stream B3\test_whisper_turbo.py" -v
```

### 2. Evaluasi Head-to-Head pada `Stream A/tes_suara.wav` (Default)
```powershell
backend\.venv\Scripts\python.exe "Stream B3\evaluate_turbo.py"
```

### 3. Eksperimen Ablasi Ukuran Sliding Window (`3.0s` – `6.0s`)
```powershell
backend\.venv\Scripts\python.exe "Stream B3\evaluate_window.py"
```

### 4. Evaluasi pada Dataset Uji Tim (`dataset_uji/ground_truth.json`)
```powershell
backend\.venv\Scripts\python.exe "Stream B3\evaluate_turbo.py" --dataset_dir evaluation/dataset
backend\.venv\Scripts\python.exe "Stream B3\evaluate_window.py" --dataset_dir evaluation/dataset
```

## Promosi ke Production Backend (Jika Menang Benchmark)
Jika `large-v3-turbo` terpilih sebagai model pemenang:
1. Tambahkan opsi `model_size` (atau daftarkan `"faster-whisper-turbo"`) pada `backend/app/services/stream_b/factory.py`.
2. Set `ACTIVE_ASR_MODEL=faster-whisper-turbo` di `backend/.env`.
