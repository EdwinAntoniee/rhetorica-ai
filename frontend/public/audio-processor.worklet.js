/*
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * Purpose: AudioWorkletProcessor yang berjalan di audio thread terpisah untuk melakukan downsampling input mikrofon browser (biasanya 44.1kHz/48kHz) ke 16kHz 16-bit PCM mono dan mengirimnya per chunk 250ms.
 *
 * Input / Output Contract:
 * Input: Float32Array audio frames dari Web Audio API MediaStreamAudioSourceNode.
Output: ArrayBuffer (Int16Array PCM 16-bit mono 16kHz, 4000 sampel per 250ms) dikirim ke main thread via MessagePort.
 *
 * TODO Checklist:
 * - [ ] Implementasikan kelas turunan AudioWorkletProcessor dan daftarkan via registerProcessor().
 * - [ ] Implementasikan resampler/downsampler ke 16000 Hz dan konversi Float32 [-1, 1] ke Int16 PCM.
 * - [ ] Kumpulkan sampel hingga tepat 250ms (4000 sampel) sebelum postMessage() ke main thread.
 */
