"""
Owner Role: Role 3 (Stream A & Aggregator)
Purpose: Modul Stream A untuk deteksi aktivitas suara menggunakan Silero VAD (ONNX <10ms), Silence State Machine, dan ekstraksi fundamental frequency (F0 / pitch) menggunakan Parselmouth.

Input / Output Contract:
Input: Chunk audio NumPy float32 16kHz (250ms).
Output: Dictionary / objek metrik akustik real-time (speech_prob, is_speech, silence_duration_ms, silence_state, pitch_f0_hz).

TODO Checklist:
- [ ] Muat model Silero VAD versi ONNX untuk inferensi <10ms per chunk.
- [ ] Implementasikan Silence State Machine (SPEECH, SHORT_PAUSE, LONG_PAUSE / HESITATION, RESET_TRIGGER > 0.7s).
- [ ] Implementasikan ekstraksi F0 (pitch dalam Hz) dengan Parselmouth (Praat) pada segmen berucap.
- [ ] Tangani frame unvoiced / hening agar tidak menghasilkan nilai pitch anomali.
"""
