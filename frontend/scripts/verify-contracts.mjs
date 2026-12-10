import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

import {
  buildDisplayTokens,
  buildHighlightedTokens,
  buildPostSessionReport,
  computeRhetoricScore,
} from '../src/lib/rhetoricMetrics.js';
import {
  PCM_CHUNK_BYTES,
  RhetoricaWSClient,
  createEndAnswerPayload,
  createStartSessionPayload,
  extractFinalReport,
  isErrorPayload,
  isFinalReportPayload,
  isSessionReadyPayload,
  normalizeRealtimePayload,
} from '../src/services/wsClient.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(__dirname, '..');
const repoRoot = path.resolve(frontendDir, '..');

// 1. Verify data/questions_id.json (20 HR + 20 Tech)
const questionsPath = path.join(repoRoot, 'data', 'questions_id.json');
const questionsJson = JSON.parse(fs.readFileSync(questionsPath, 'utf8'));
assert.equal(questionsJson.hr_behavioral.length, 20, 'Expected exactly 20 HR Behavioral questions');
assert.equal(questionsJson.tech_interview.length, 20, 'Expected exactly 20 Tech Interview questions');
for (const q of [...questionsJson.hr_behavioral, ...questionsJson.tech_interview]) {
  assert.ok(q.id && q.category && q.question_text && q.tips, `Incomplete question: ${JSON.stringify(q)}`);
}
console.log('[PASS] Bank soal: 20 HR Behavioral + 20 Tech Interview tervalidasi.');

// 2. Verify AudioWorklet downsampling & exact 8,000-byte (4,000 samples Int16 LE) 250ms PCM chunks
const workletCode = fs.readFileSync(
  path.join(frontendDir, 'public', 'audio-processor.worklet.js'),
  'utf8'
);

function testWorkletAtRate(inputSampleRate, channels = 1) {
  let ProcessorClass = null;
  const emitted = [];

  class FakeAudioWorkletProcessor {
    constructor() {
      this.port = {
        onmessage: null,
        postMessage: (buf) => emitted.push(buf),
      };
    }
  }

  const sandbox = {
    AudioWorkletProcessor: FakeAudioWorkletProcessor,
    registerProcessor: (name, cls) => {
      assert.equal(name, 'rhetorica-pcm-processor');
      ProcessorClass = cls;
    },
    sampleRate: inputSampleRate,
    Int16Array,
    Float32Array,
    Math,
  };

  vm.runInNewContext(workletCode, sandbox);
  assert.ok(ProcessorClass, 'Worklet processor must register itself');

  const processor = new ProcessorClass();
  const totalFrames = Math.ceil(inputSampleRate * 1.02);
  let sampleIdx = 0;

  while (sampleIdx < totalFrames) {
    const blockLen = Math.min(128, totalFrames - sampleIdx);
    const channelBuffers = [];
    for (let ch = 0; ch < channels; ch++) {
      const buf = new Float32Array(blockLen);
      for (let i = 0; i < blockLen; i++) {
        buf[i] = 0.6 * Math.sin((2 * Math.PI * 440 * (sampleIdx + i)) / inputSampleRate);
      }
      channelBuffers.push(buf);
    }
    processor.process([channelBuffers]);
    sampleIdx += blockLen;
  }

  assert.equal(emitted.length, 4, `Expected 4 chunks (1.0s) for ${inputSampleRate}Hz input, got ${emitted.length}`);
  for (const buf of emitted) {
    assert.ok(buf instanceof ArrayBuffer, 'Chunk must be ArrayBuffer');
    assert.equal(buf.byteLength, PCM_CHUNK_BYTES, 'Chunk must be exactly 8,000 bytes (4,000 Int16 samples)');
    const pcm = new Int16Array(buf);
    assert.equal(pcm.length, 4000);
    const peak = Math.max(...Array.from(pcm, (v) => Math.abs(v)));
    assert.ok(peak > 15000 && peak <= 32767, `Unexpected PCM peak amplitude: ${peak}`);
  }
}

testWorkletAtRate(48000, 1);
testWorkletAtRate(44100, 1);
testWorkletAtRate(16000, 1);
testWorkletAtRate(48000, 2);
console.log('[PASS] AudioWorklet: downsampling 48kHz/44.1kHz/16kHz + stereo->mono = tepat 8.000 bytes (<i2 PCM).');

// 3. Verify strict Role 1 WebSocket outgoing contract (`ws_payload.py` StartSession & EndAnswer)
const startMsg = createStartSessionPayload({
  sessionId: 'sess_role1_test',
  questionIndex: 1,
  questionText: 'Ceritakan tentang diri Anda!',
});
assert.deepEqual(Object.keys(startMsg).sort(), [
  'question_index',
  'question_text',
  'session_id',
  'type',
]);
assert.equal(startMsg.type, 'start_session');
assert.equal(startMsg.session_id, 'sess_role1_test');
assert.equal('asr_model' in startMsg, false, 'asr_model must be omitted by default so Role 1 uses its configured best model');
assert.deepEqual(createEndAnswerPayload(), { type: 'end_answer' });

assert.equal(isSessionReadyPayload({ type: 'session_ready', session_id: 's', asr_model: 'faster-whisper', asr_is_mock: true }), true);
assert.equal(isErrorPayload({ type: 'error', code: 'bad_chunk', message: 'Chunk terlalu besar' }), true);
console.log('[PASS] Kontrak Outgoing Role 1: start_session (session_id + auto best ASR) & end_answer valid.');

// 4. Verify Role 1 `LiveUpdate` + Role 3 `rhetoric_update` + Master Prompt Dual-Format Adapter
const role1LiveRaw = {
  type: 'rhetoric_update',
  session_id: 'sess_r1',
  question_index: 1,
  timestamp_window: [0.0, 3.0],
  is_final_segment: false,
  transcript: 'Ehm, saya pernah jadi ketua HIMTI.',
  partial_transcript: 'dan saat ini sedang',
  words: [
    { word: 'Ehm,', start_sec: 1.0, end_sec: 1.3, is_filler: true, filler_canonical: 'ehm', filler_category: 'non_lexical' },
    { word: 'saya', start_sec: 1.4, end_sec: 1.6, is_filler: false, filler_canonical: null, filler_category: null },
    { word: 'pernah', start_sec: 1.7, end_sec: 1.9, is_filler: false, filler_canonical: null, filler_category: null },
    { word: 'jadi', start_sec: 2.0, end_sec: 2.2, is_filler: false, filler_canonical: null, filler_category: null },
    { word: 'ketua', start_sec: 2.3, end_sec: 2.6, is_filler: false, filler_canonical: null, filler_category: null },
    { word: 'HIMTI.', start_sec: 2.7, end_sec: 3.1, is_filler: false, filler_canonical: null, filler_category: null },
  ],
  metrics: {
    rolling_wpm: 172.4,
    cadence_status: 'too_fast',
    pitch_std_hz: 24.8,
    pitch_status: 'dynamic',
    latency_ms: null,
    stream_a_ms: 13.5,
    silence_duration_sec: 0.72,
  },
  fillers_detected: [
    { word: 'Ehm,', start: 1.0, end: 1.3, category: 'non_lexical' },
  ],
  pauses_detected: [
    { start: 1.3, end: 2.0, duration_sec: 0.7, type: 'stumble_pause' },
  ],
  active_warnings: ['Tempo Bicara Terlalu Cepat (>165 WPM selama >=3s)'],
};

const normRole1 = normalizeRealtimePayload(role1LiveRaw);
assert.equal(normRole1.sourceFormat, 'role3_rhetoric_update');
assert.equal(normRole1.isCumulative, true);
assert.equal(normRole1.partial_transcript, 'dan saat ini sedang');
assert.equal(normRole1.metrics.pitch_std_hz, 24.8);
assert.equal(normRole1.metrics.latency_ms, null);
assert.equal(normRole1.metrics.stream_a_ms, 13.5);
assert.equal(normRole1.metrics.is_fast_wpm, true);
assert.equal(normRole1.metrics.silence_duration_sec, 0.72);
assert.equal(normRole1.metrics.vad_triggered_commit, true, 'silence_duration_sec >= 0.7 must trigger VAD commit state');
assert.equal(normRole1.fillers_detected.length, 1);
assert.equal(normRole1.pauses_detected[0].type, 'stumble_pause');

const masterRaw = {
  session_id: 'sess_mp',
  question_index: 2,
  timestamp_window: [0.0, 2.5],
  is_final_segment: true,
  transcript: 'Jadi ehm sistem ini stabil',
  metrics: {
    rolling_wpm: 148,
    cadence_status: 'optimal',
    pitch_std_hz: 26.1,
    pitch_status: 'dynamic',
    latency_ms: 510,
  },
  fillers_detected: [{ word: 'ehm', start: 0.4, end: 0.7, category: 'non_lexical' }],
  pauses_detected: [{ start: 1.5, end: 1.9, duration_sec: 0.4, type: 'rhetorical_pause' }],
  active_warnings: [],
};

const normMaster = normalizeRealtimePayload(masterRaw);
assert.equal(normMaster.sourceFormat, 'master_prompt');
assert.equal(normMaster.isCumulative, false);
assert.equal(normMaster.is_final_segment, true);
assert.equal(normMaster.metrics.latency_ms, 510);
console.log('[PASS] Dual-Format Adapter: Role 1 `LiveUpdate` (partial_transcript + stream_a_ms) & Master Prompt ternormalisasi.');

// 5. Verify Context-Aware `buildDisplayTokens()` (`words[]` priority + regex fallback)
const contextTokens = buildDisplayTokens({
  words: role1LiveRaw.words,
  transcript: normRole1.transcript,
  fillersDetected: normRole1.fillers_detected,
});
const contextFillers = contextTokens.filter((t) => t.type === 'filler');
assert.equal(contextFillers.length, 1, 'Safe pattern "jadi ketua" must NOT be highlighted');
assert.equal(contextFillers[0].text, 'Ehm,');

const fallbackTokens = buildHighlightedTokens(
  'Jadi ehm proyek ini kayak apa namanya cukup kompleks',
  [
    { word: 'ehm', category: 'non_lexical' },
    { word: 'kayak', category: 'lexical' },
    { word: 'apa namanya', category: 'lexical' },
  ]
);
assert.equal(fallbackTokens.filter((t) => t.type === 'filler').length, 3);
console.log('[PASS] Context-Aware Highlighting: pola aman "jadi ketua" bebas false-positive + fallback regex aman.');

// 6. Verify Exact Role 3 Scoring Formula (35/25/20/20), Role 1 `final_report` Unwrap, & `no_speech`
const readmeBenchmark = computeRhetoricScore({
  avgWpm: 64.4,
  totalFillers: 2,
  stumblePauseCount: 2,
  rhetoricalPauseCount: 0,
  monotoneFrameRatio: 0.149,
});
assert.equal(readmeBenchmark.total, 78, `Expected Role 3 README benchmark score 78, got ${readmeBenchmark.total}`);
assert.equal(readmeBenchmark.breakdown.reduce((acc, b) => acc + b.weightPct, 0), 100);

const role1FinalEnvelope = {
  type: 'final_report',
  session_id: 'sess_r1',
  question_index: 1,
  report: {
    rhetoric_score: 78,
    rhetoric_score_interpretation: 'Cukup baik: penyampaian sudah jelas.',
    duration_sec: 16.0,
    total_words: 19,
    overall_wpm: 71.2,
    average_rolling_wpm: 64.4,
    wpm_interpretation: 'Cenderung lambat (< 110 WPM).',
    filler_summary: {
      total_confirmed: 2,
      distribution: { ehm: 1, kayak: 1 },
      interpretation: 'Sesekali muncul (1-3 filler).',
    },
    pause_summary: {
      stumble_pause_count: 2,
      rhetorical_pause_count: 0,
      stumble_to_rhetorical_ratio: 2.0,
      interpretation: 'Jeda ragu dominan (rasio > 1.0).',
      events: [
        { pause_type: 'stumble_pause', start_sec: 1.5, end_sec: 2.4, duration_sec: 0.9, reason: 'long_pause_exceeding_0.6s' },
      ],
    },
    prosody_summary: {
      monotone_frame_ratio: 0.149,
      interpretation: 'Intonasi bervariasi (< 0.15).',
    },
    transcript: 'Ehm saya pernah jadi ketua HIMTI.',
  },
};
assert.equal(isFinalReportPayload(role1FinalEnvelope), true);
const unwrappedReport = extractFinalReport(role1FinalEnvelope);
assert.equal(unwrappedReport.rhetoric_score, 78);

const report = buildPostSessionReport({
  sessionId: 'sess_r1',
  modelType: 'faster-whisper',
  mode: 'live',
  categoryLabel: 'Tech / Software Engineering',
  questionRecords: [
    {
      question: questionsJson.tech_interview[0],
      durationSec: 16,
      fullTranscript: unwrappedReport.transcript,
      words: role1LiveRaw.words,
      fillers: role1LiveRaw.fillers_detected,
      pauses: unwrappedReport.pause_summary.events,
      metricTimeline: [{ timeSec: 5, rolling_wpm: 64.4, pitch_std_hz: 24.8, is_monotone: false, latency_ms: 412 }],
      backendReport: unwrappedReport,
    },
  ],
});
assert.equal(report.noSpeech, false);
assert.equal(report.rhetoricScore, 78);
assert.equal(report.scoreSource, 'backend_aggregator');
assert.equal(report.pauseEvents.length, 1);

// Verify `no_speech: true` & `rhetoric_score: null` case (from Role 1 commit cf8a11b)
const noSpeechEnvelope = {
  type: 'final_report',
  session_id: 'kosong',
  question_index: 1,
  report: {
    no_speech: true,
    rhetoric_score: null,
    rhetoric_score_interpretation: 'Tidak ada ucapan terdeteksi. Coba jawab lagi dengan suara lebih jelas.',
    total_words: 0,
    duration_sec: 2.0,
    overall_wpm: 0,
    average_rolling_wpm: 0,
    transcript: '',
  },
};
const unwrappedNoSpeech = extractFinalReport(noSpeechEnvelope);
const noSpeechReport = buildPostSessionReport({
  sessionId: 'kosong',
  modelType: 'auto',
  mode: 'live',
  categoryLabel: 'HR Behavioral',
  questionRecords: [
    {
      question: questionsJson.hr_behavioral[0],
      durationSec: 2,
      fullTranscript: '',
      words: [],
      fillers: [],
      pauses: [],
      metricTimeline: [],
      backendReport: unwrappedNoSpeech,
    },
  ],
});
assert.equal(noSpeechReport.noSpeech, true);
assert.equal(noSpeechReport.rhetoricScore, null, 'no_speech must produce null score, NOT 100');
assert.equal(noSpeechReport.gradeInfo.grade, 'Tidak Ada Ucapan');
console.log('[PASS] Scoring Role 3, Unwrap `final_report` Role 1, & Kasus `no_speech: true` (skor null) tervalidasi.');

// 7. Verify Mock Mode Role 1/3 Flow (`session_ready` -> `rhetoric_update` w/ partial -> `endQuestionAndWaitForReport`)
const receivedPayloads = [];
let readyInfo = null;
const mockClient = new RhetoricaWSClient({
  onPayload: (p) => receivedPayloads.push(p),
  onSessionReady: (info) => {
    readyInfo = info;
  },
});
await mockClient.connect({ mode: 'mock', demoScenario: 'balanced' });
mockClient.startQuestion({
  questionIndex: 1,
  questionText: questionsJson.hr_behavioral[0].question_text,
  questionCategory: 'hr_behavioral',
});
assert.ok(readyInfo && readyInfo.type === 'session_ready', 'Mock startQuestion must emit session_ready');

await new Promise((resolve) => setTimeout(resolve, 1900));
const awaitedReport = await mockClient.endQuestionAndWaitForReport(3000);
mockClient.disconnect();

assert.ok(receivedPayloads.length >= 2, `Expected >=2 mock payloads, got ${receivedPayloads.length}`);
assert.ok(receivedPayloads.some((p) => p.partial_transcript.length > 0), 'Mock stream should emit partial_transcript preview');
assert.ok(awaitedReport && typeof awaitedReport.rhetoric_score === 'number', 'endQuestionAndWaitForReport must resolve unwrapped final_report');
console.log('[PASS] Mock WebSocket Client: `session_ready` -> `rhetoric_update` + `partial_transcript` -> `final_report` 100% lulus.');
