"""
Owner Role: Role 5 (Stream B Alternative ASR & Eval)
Purpose: Implementasi engine ASR pembanding menggunakan Vosk (vosk-model-id) mode native streaming yang mengikuti kontrak BaseASREngine.

Input / Output Contract:
Input: Segmen audio NumPy float32 16kHz (dikonversi ke PCM 16-bit bytes untuk KaldiRecognizer Vosk).
Output: Hasil standar BaseASREngine (text verbatim, word timestamps dari Vosk JSON result, latency_ms).

TODO Checklist:
- [ ] Muat bobot model lokal vosk-model-id dari folder models_weights.
- [ ] Implementasikan KaldiRecognizer dengan SetWords(True) untuk memperoleh word timestamps.
- [ ] Tangani partial result vs final result agar sesuai dengan kontrak BaseASREngine.
- [ ] Ukur latency_ms dan implementasikan reset() recognizer.
"""
