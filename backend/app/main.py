"""
Owner Role: Role 1 (Backend Core & WebSocket)
Purpose: Entrypoint aplikasi FastAPI dan endpoint WebSocket (/ws/interview) yang menerima chunk audio 250ms serta mengorkestrasi Dual-Stream (Stream A + Stream B) dan Aggregator.

Input / Output Contract:
Input: WebSocket binary audio chunks (250ms, PCM 16-bit mono 16kHz) dan JSON setup/control payload dari frontend.
Output: WebSocket JSON payload real-time (sesuai kontrak ws_payload.py) berisi hasil VAD, pitch, transkrip verbatim, filler, WPM, dan summary pasca-sesi.

TODO Checklist:
- [ ] Inisialisasi FastAPI app, CORS middleware, dan lifecycle startup/shutdown model.
- [ ] Implementasikan endpoint WebSocket /ws/interview untuk menerima pesan config setup & binary audio chunk 250ms.
- [ ] Hubungkan audio_utils, SlidingWindowBuffer, Stream A (acoustic_analyzer), Stream B (factory), dan Aggregator.
- [ ] Tangani event akhir sesi untuk mengirim rangkuman skor retorika ke frontend.
"""
