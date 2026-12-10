# Stream B1 - Faster-Whisper (Role 4)

## File
- `backend/app/services/stream_b/base.py`: BaseASREngine
- `backend/app/services/stream_b/whisper_engine.py`: WhisperEngine
- `backend/app/services/stream_b/factory.py`: pemilih model (get_asr_engine)
- `backend/tests/test_whisper_engine.py`: tes
- `Stream B1/`: skrip coba, simulasi streaming, eksperimen prompt, notebook Colab

## Format hasil
transcribe(audio, 16000, pertanyaan) mengembalikan:
text, words (word, start, end, confidence), latency_ms, inference_time_ms

## Jalankan di Colab
1. Buka Rhetorica_Role4.ipynb, pilih Runtime > Change runtime type > T4 GPU
2. Sel 1: upload rhetorica-ai-main.zip dan role4_update.zip
3. Sel 2 dan 3: pasang library dan jalankan tes (harus 14 passed)
4. Sel 4 dan 5: coba satu rekaman dan simulasi streaming
5. Sel 6: eksperimen prompt (butuh dataset_uji.zip berisi ground_truth.json dan file wav)

## Git
```
git checkout -b feature/role4-whisper-engine
cd backend && python -m pytest tests/test_whisper_engine.py -q
git add . && git commit -m "Role 4: BaseASREngine, WhisperEngine, factory"
git push -u origin feature/role4-whisper-engine
```

## Baris AI usage log
| Tanggal | Nama/Role | AI Tool | Tujuan | Output yang Digunakan | Verifikasi Manual |
|---|---|---|---|---|---|
| 2026-12-07 | David / Role 4 | Claude | Membuat modul Stream B1 sesuai PRD | base.py, whisper_engine.py, factory.py, tes, skrip eksperimen | (isi sendiri) |
