# Rhetorica AI

**Real-Time AI Speech & Delivery Coach** untuk simulasi wawancara kerja Bahasa Indonesia (*HR Behavioral*, *Tech Interview*, & *Custom Questions*) yang berjalan **100% lokal** tanpa akun dan tanpa External Speech API.

---

## Arsitektur Dual-Stream

```text
Browser (AudioWorklet 16 kHz Int16 PCM, 250 ms = 8.000 bytes)
   │  WebSocket /ws/interview
   ▼
Backend FastAPI (Role 1 — InterviewSession)
   ├── Stream A (Cepat, tiap 250 ms) ──► Silero VAD + Praat F0 (Role 3)
   └── Stream B (Asinkron, Sliding Window) ──► ASR Engine (Role 4 / Role 5 / Stream B3)
         │
         ▼
   Rhetoric Aggregator (Role 3) ──► JSON `rhetoric_update` & `final_report` (Skor 0–100)
```

---

## Struktur Direktori & Pembagian Role

| Role | Fokus | Direktori Utama |
| :--- | :--- | :--- |
| **Role 1** | Backend FastAPI, WebSocket `/ws/interview`, Sliding Window Buffer | `backend/app/main.py`, `backend/app/core/`, `backend/app/schemas/` |
| **Role 2** | Frontend React + Vite + Tailwind v4 (`100dvh` UI), AudioWorklet 16 kHz PCM, 40 Soal ID | `frontend/`, `data/questions_id.json`, `docs/frontend_summary.md` |
| **Role 3** | Stream A Akustik (Silero VAD, Praat F0) & Rhetoric Aggregator (`35/25/20/20`) | `Stream A/` |
| **Role 4** | Stream B1 — Faster-Whisper (`small`), `BaseASREngine`, `factory.py` | `backend/app/services/stream_b/`, `Stream B1/` |
| **Role 5** | Stream B2 — Wav2Vec 2.0 ID, Sherpa-ONNX Zipformer2 ID, Benchmark WER/F1 | `Stream B2/`, `backend/app/services/stream_b/{wav2vec2,sherpa}_engine.py` |
| **Eksperimen B3** | Stream B3 — Faster-Whisper `large-v3-turbo` (`beam=1`, anti-repetisi) & Ablasi Sliding Window | `Stream B3/` |

---

## Cara Menjalankan Secara Lokal

### 1. Backend (FastAPI + Python 3.10+)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
- Konfigurasi opsional melalui `backend/.env` (lihat `backend/.env.example`): `ACTIVE_ASR_MODEL=faster-whisper` (atau `sherpa-onnx` / `wav2vec2`), `WINDOW_SEC`, `OVERLAP_SEC`.

### 2. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev -- --host --port 5173
```
Buka `http://localhost:5173/`. Jika backend belum aktif, aplikasi menyediakan tombol fallback 1-klik ke **Mode Simulasi**.

---

## Verifikasi & Evaluasi

```powershell
# Backend unit tests (Role 1 + Role 4 + Stream B2 wiring)
backend\.venv\Scripts\pytest.exe backend\tests -v

# Stream B3 unit tests & benchmark (head-to-head + ablasi window)
backend\.venv\Scripts\pytest.exe "Stream B3\test_whisper_turbo.py" -v
backend\.venv\Scripts\python.exe "Stream B3\evaluate_turbo.py"
backend\.venv\Scripts\python.exe "Stream B3\evaluate_window.py"

# Frontend contract checks & production build
cd frontend && npm run check:contracts && npm run build
```
