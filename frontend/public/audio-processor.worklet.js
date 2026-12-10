/**
 * Owner Role: Role 2 (Frontend & AudioWorklet)
 * AudioWorkletProcessor running on the dedicated Web Audio render thread.
 *
 * Strict Audio Contract:
 * - Input: Float32Array browser microphone stream (typically 44.1 kHz or 48 kHz)
 * - Output: Transferable ArrayBuffer containing Int16Array PCM
 *           16,000 Hz | 16-bit Signed Integer | Mono | 4,000 samples (250 ms = 8,000 bytes)
 */

const TARGET_SAMPLE_RATE = 16000;
const CHUNK_SAMPLES = 4000; // 250 ms @ 16 kHz -> 8,000 bytes (Int16)

class RhetoricaPCMProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._chunkBuffer = new Int16Array(CHUNK_SAMPLES);
    this._chunkOffset = 0;
    this._sourcePos = 0;
    this._lastSample = 0;
    this._hasPrevSample = false;

    this.port.onmessage = (event) => {
      if (event.data?.type === 'reset') {
        this._chunkOffset = 0;
        this._sourcePos = 0;
        this._lastSample = 0;
        this._hasPrevSample = false;
      }
    };
  }

  _pushInt16Sample(floatSample) {
    const clamped = floatSample < -1 ? -1 : floatSample > 1 ? 1 : floatSample;
    this._chunkBuffer[this._chunkOffset++] =
      clamped < 0 ? Math.round(clamped * 0x8000) : Math.round(clamped * 0x7fff);

    if (this._chunkOffset >= CHUNK_SAMPLES) {
      const completedBuffer = this._chunkBuffer.buffer;
      this.port.postMessage(completedBuffer, [completedBuffer]);
      this._chunkBuffer = new Int16Array(CHUNK_SAMPLES);
      this._chunkOffset = 0;
    }
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || input.length === 0 || !input[0] || input[0].length === 0) {
      return true;
    }

    const numChannels = input.length;
    const frameLength = input[0].length;

    // Downmix to mono Float32 if multi-channel input is provided
    let mono;
    if (numChannels === 1) {
      mono = input[0];
    } else {
      mono = new Float32Array(frameLength);
      for (let i = 0; i < frameLength; i++) {
        let sum = 0;
        for (let ch = 0; ch < numChannels; ch++) {
          sum += input[ch][i] || 0;
        }
        mono[i] = sum / numChannels;
      }
    }

    // Fast path when AudioContext already runs natively at 16 kHz
    if (sampleRate === TARGET_SAMPLE_RATE) {
      for (let i = 0; i < frameLength; i++) {
        this._pushInt16Sample(mono[i]);
      }
      return true;
    }

    // Linear interpolation fractional resampler (continuous phase across 128-frame quanta)
    const ratio = sampleRate / TARGET_SAMPLE_RATE;

    while (this._sourcePos < frameLength - 1) {
      if (this._sourcePos < 0) {
        // Interpolate between last sample of previous quantum and first sample of current quantum
        const frac = this._sourcePos + 1;
        const prev = this._hasPrevSample ? this._lastSample : mono[0];
        const sample = prev + (mono[0] - prev) * frac;
        this._pushInt16Sample(sample);
      } else {
        const idx = Math.floor(this._sourcePos);
        const frac = this._sourcePos - idx;
        const s0 = mono[idx];
        const s1 = mono[idx + 1];
        this._pushInt16Sample(s0 + (s1 - s0) * frac);
      }
      this._sourcePos += ratio;
    }

    this._lastSample = mono[frameLength - 1];
    this._hasPrevSample = true;
    this._sourcePos -= frameLength;

    return true;
  }
}

registerProcessor('rhetorica-pcm-processor', RhetoricaPCMProcessor);
