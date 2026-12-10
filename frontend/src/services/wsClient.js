/**
 * Owner Role: Role 2 (Frontend & Web Audio)
 * Strict WebSocket Client for Rhetorica AI (/ws/interview)
 * Aligned with Role 1 (`backend/app/main.py` & `ws_payload.py`) + Role 3 (`Stream A/aggregator.py`).
 *
 * Outgoing Contract (Frontend -> Role 1 Backend):
 * 1. Start Question (JSON Text Frame):
 *    { "type": "start_session", "session_id": "...", "question_index": 1, "question_text": "..." }
 *    (`asr_model` omitted by default so Role 1 uses its configured best production model)
 * 2. Continuous Audio Stream (Binary Frame every 250 ms):
 *    ArrayBuffer (8,000 bytes = 4,000 samples Int16 Little-Endian PCM 16 kHz Mono)
 * 3. End Answer (JSON Text Frame):
 *    { "type": "end_answer" }
 *
 * Incoming Contract (Role 1 Backend -> Frontend JSON):
 * - `type: "session_ready"` -> { session_id, asr_model, asr_is_mock }
 * - `type: "rhetoric_update"` -> Role 1 `LiveUpdate` (or raw Role 3 `AggregatorUpdate` / Master Prompt fallback)
 * - `type: "final_report"` -> { session_id, question_index, report: { ...build_final_report(), no_speech? } }
 * - `type: "error"` -> { code, message }
 */

import {
  computeRhetoricScore,
  interpretFillers,
  interpretMonotone,
  interpretPauses,
  interpretRhetoricScore,
  interpretWpm,
} from '../lib/rhetoricMetrics.js';

export const DEFAULT_WS_URL =
  (typeof import.meta !== 'undefined' && import.meta.env?.VITE_WS_URL) ||
  'ws://localhost:8000/ws/interview';

export const PCM_CHUNK_BYTES = 8000; // 4,000 samples * 2 bytes (Int16 Little-Endian)

export const DEMO_SCENARIOS = [
  {
    id: 'balanced',
    label: 'Stabil & Terstruktur',
    shortDesc: 'Tempo 138–152 WPM, kalimat aman "jadi ketua" tidak false positive, jeda retoris sehat.',
  },
  {
    id: 'fast_fillers',
    label: 'Cepat & Banyak Filler',
    shortDesc: 'Tempo >168 WPM (is_fast_wpm), filler ehm/kayak/gitu, dan stumble pause >0,6d.',
  },
  {
    id: 'monotone_hesitant',
    label: 'Monoton & Jeda Gugup',
    shortDesc: 'Variasi σ F0 <15 Hz (is_monotone), VAD commit >=0,7d, dan jeda gugup berulang.',
  },
];

const MODEL_BASE_LATENCY = {
  auto: 480,
  'faster-whisper': 490,
  whisper: 490,
  wav2vec2: 610,
  'sherpa-onnx': 280,
};

export function createStartSessionPayload({
  sessionId,
  questionIndex = 1,
  questionText = '',
  asrModel = null,
}) {
  const payload = {
    type: 'start_session',
    session_id: String(sessionId || `sess_${Date.now().toString(36)}`),
    question_index: Number(questionIndex) || 1,
    question_text: String(questionText || ''),
  };
  // Omit `asr_model` when unset/auto so Role 1 uses its configured best model (`settings.active_asr_model`)
  if (asrModel && asrModel !== 'auto') {
    payload.asr_model = String(asrModel);
  }
  return payload;
}

export function createEndAnswerPayload() {
  return {
    type: 'end_answer',
  };
}

// Backwards-compatible export alias
export const createEndQuestionPayload = createEndAnswerPayload;

export function isSessionReadyPayload(raw) {
  return Boolean(raw && typeof raw === 'object' && raw.type === 'session_ready');
}

export function isErrorPayload(raw) {
  return Boolean(raw && typeof raw === 'object' && raw.type === 'error' && raw.code);
}

export function isFinalReportPayload(raw) {
  if (!raw || typeof raw !== 'object') return false;
  return (
    raw.type === 'final_report' ||
    raw.type === 'session_summary' ||
    Boolean(raw.report && typeof raw.report === 'object') ||
    typeof raw.rhetoric_score === 'number' ||
    raw.no_speech === true ||
    Boolean(raw.filler_summary && raw.pause_summary)
  );
}

/**
 * Unwraps Role 1's `{ type: "final_report", session_id, question_index, report: {...} }`
 * while also accepting a raw Role 3 `build_final_report()` object directly.
 */
export function extractFinalReport(raw) {
  if (!raw || typeof raw !== 'object') return null;
  if (raw.report && typeof raw.report === 'object') {
    return {
      ...raw.report,
      _session_id: raw.session_id || null,
      _question_index: raw.question_index ?? null,
    };
  }
  return raw;
}

/**
 * Dual-Format Normalizer: seamlessly translates Role 1 `LiveUpdate` (`type: "rhetoric_update"`),
 * raw Role 3 `AggregatorUpdate`, AND Master Prompt JSON into a single clean shape for LiveInterview.jsx.
 */
export function normalizeRealtimePayload(
  raw,
  { fallbackSessionId = 'sess_live', fallbackQuestionIndex = 1 } = {}
) {
  if (!raw || typeof raw !== 'object') return null;
  if (isSessionReadyPayload(raw) || isErrorPayload(raw) || isFinalReportPayload(raw)) {
    return null;
  }

  const isRole3Format =
    raw.type === 'rhetoric_update' ||
    Array.isArray(raw.words) ||
    Array.isArray(raw.fillers) ||
    Array.isArray(raw.pauses);

  const m = raw.metrics || {};

  const rollingWpm = Number(m.rolling_wpm) || 0;
  const isFastWpm =
    typeof m.is_fast_wpm === 'boolean'
      ? m.is_fast_wpm
      : m.cadence_status === 'too_fast' || rollingWpm > 165;

  const pitchStdRaw = m.f0_std_5s_hz !== undefined ? m.f0_std_5s_hz : m.pitch_std_hz;
  const pitchStdHz = pitchStdRaw === null || pitchStdRaw === undefined ? null : Number(pitchStdRaw);

  const isMonotone =
    typeof m.is_monotone === 'boolean'
      ? m.is_monotone
      : m.pitch_status === 'monotone' || (pitchStdHz !== null && pitchStdHz > 0 && pitchStdHz < 15);

  const rawLatency = m.latency_ms !== undefined ? m.latency_ms : raw.processing_time_ms;
  const latencyMs = rawLatency === null || rawLatency === undefined ? null : Number(rawLatency);
  const streamAMs = Number(m.stream_a_ms ?? 0);

  const silenceDurationSec = Number(m.silence_duration_sec ?? 0);
  const vadTriggeredCommit =
    typeof m.vad_triggered_commit === 'boolean'
      ? m.vad_triggered_commit
      : silenceDurationSec >= 0.7;

  const words = Array.isArray(raw.words)
    ? raw.words.map((w) => ({
        word: String(w.word || ''),
        start_sec: Number(w.start_sec ?? w.start ?? 0),
        end_sec: Number(w.end_sec ?? w.end ?? 0),
        is_filler: Boolean(w.is_filler),
        filler_canonical: w.filler_canonical ?? null,
        filler_category: w.filler_category ?? null,
      }))
    : [];

  const transcript =
    typeof raw.transcript === 'string' && raw.transcript.length > 0
      ? raw.transcript
      : words.map((w) => w.word).join(' ').trim();

  const partialTranscript =
    typeof raw.partial_transcript === 'string' ? raw.partial_transcript.trim() : '';

  const rawFillers = Array.isArray(raw.fillers)
    ? raw.fillers
    : Array.isArray(raw.fillers_detected)
      ? raw.fillers_detected
      : [];

  const fillersDetected = rawFillers
    .filter((f) => f && f.is_filler !== false)
    .map((f) => ({
      word: String(f.raw_word || f.word || f.canonical || ''),
      canonical: String(f.canonical || f.normalized_word || f.word || '').toLowerCase(),
      category: f.category === 'lexical' ? 'lexical' : 'non_lexical',
      start: Number(f.start_sec ?? f.start ?? 0),
      end: Number(f.end_sec ?? f.end ?? 0),
      reason: f.reason || '',
      severity: f.severity || 'medium',
    }));

  const rawPauses = Array.isArray(raw.pauses)
    ? raw.pauses
    : Array.isArray(raw.pauses_detected)
      ? raw.pauses_detected
      : [];

  const pausesDetected = rawPauses.map((p) => {
    const pType = p.pause_type || p.type || 'rhetorical_pause';
    return {
      start: Number(p.start_sec ?? p.start ?? 0),
      end: Number(p.end_sec ?? p.end ?? 0),
      start_sec: Number(p.start_sec ?? p.start ?? 0),
      end_sec: Number(p.end_sec ?? p.end ?? 0),
      duration_sec: Number(p.duration_sec ?? 0),
      type: pType,
      pause_type: pType,
      committed_by_vad: Boolean(p.committed_by_vad),
      reason: p.reason || '',
    };
  });

  const tsEnd = Number(raw.timestamp_sec ?? raw.timestamp_window?.[1] ?? 0);
  const tsStart = Number(raw.timestamp_window?.[0] ?? Math.max(0, tsEnd - 2.5));

  return {
    sourceFormat: isRole3Format ? 'role3_rhetoric_update' : 'master_prompt',
    isCumulative: isRole3Format,
    session_id: raw.session_id || fallbackSessionId,
    question_index: Number(raw.question_index) || fallbackQuestionIndex,
    timestamp_sec: tsEnd,
    timestamp_window: [tsStart, tsEnd],
    is_final_segment:
      typeof raw.is_final_segment === 'boolean' ? raw.is_final_segment : vadTriggeredCommit,
    transcript,
    partial_transcript: partialTranscript,
    words,
    metrics: {
      rolling_wpm: Number(rollingWpm.toFixed(1)),
      is_fast_wpm: isFastWpm,
      cadence_status:
        m.cadence_status ||
        (isFastWpm || rollingWpm > 165 ? 'too_fast' : rollingWpm < 130 ? 'slow' : 'normal'),
      pitch_std_hz: pitchStdHz,
      is_monotone: isMonotone,
      pitch_status:
        m.pitch_status ||
        (isMonotone ? 'monotone' : pitchStdHz !== null ? 'dynamic' : 'unknown'),
      silence_duration_sec: Number(silenceDurationSec.toFixed(2)),
      vad_triggered_commit: vadTriggeredCommit,
      latency_ms: latencyMs === null ? null : Number(latencyMs.toFixed(1)),
      stream_a_ms: Number(streamAMs.toFixed(2)),
    },
    fillers_detected: fillersDetected,
    pauses_detected: pausesDetected,
    active_warnings: Array.isArray(raw.active_warnings) ? raw.active_warnings : [],
  };
}

// =========================================================================
// Realistic Role 3 Mock Scripts (including safe-pattern context showcase!)
// =========================================================================

function tokenizeMockStep(wordDefs, baseStartSec) {
  let cursor = baseStartSec;
  return wordDefs.map((def) => {
    const start = Number(cursor.toFixed(2));
    const dur = def.dur ?? 0.28;
    const end = Number((start + dur).toFixed(2));
    cursor = end + (def.gapAfter ?? 0.06);
    return {
      word: def.w,
      start_sec: start,
      end_sec: end,
      is_filler: Boolean(def.filler),
      filler_canonical: def.canonical ?? null,
      filler_category: def.category ?? null,
    };
  });
}

const MOCK_SCENARIO_STEPS = {
  balanced: {
    hr: [
      {
        words: [
          { w: 'Saya' },
          { w: 'pernah' },
          // Context-aware safe pattern from fillers_id.json ("jadi ketua" -> NOT a filler!)
          { w: 'jadi' },
          { w: 'ketua' },
          { w: 'tim' },
          { w: 'pengembang' },
          { w: 'aplikasi' },
          { w: 'kampus.' },
        ],
        wpm: 144,
        f0Std: 27.2,
        silenceSec: 0.42,
        vadCommit: false,
        pause: { pause_type: 'rhetorical_pause', duration_sec: 0.42, reason: 'clause_boundary_or_deliberate_pause' },
      },
      {
        words: [
          { w: 'Saat' },
          { w: 'muncul' },
          { w: 'perbedaan' },
          { w: 'desain' },
          { w: 'API,' },
          { w: 'ehm,', filler: true, canonical: 'ehm', category: 'non_lexical' },
          { w: 'kami' },
          { w: 'menyusun' },
          { w: 'kontrak' },
          { w: 'JSON' },
          { w: 'bersama.' },
        ],
        wpm: 150,
        f0Std: 29.4,
        silenceSec: 0.72,
        vadCommit: true,
        pause: { pause_type: 'rhetorical_pause', duration_sec: 0.48, reason: 'clause_boundary_or_deliberate_pause' },
      },
      {
        words: [
          { w: 'Hasilnya' },
          { w: 'integrasi' },
          { w: 'selesai' },
          { w: 'dua' },
          { w: 'hari' },
          { w: 'lebih' },
          { w: 'cepat' },
          { w: 'tanpa' },
          { w: 'konflik' },
          { w: 'skema.' },
        ],
        wpm: 146,
        f0Std: 28.1,
        silenceSec: 0.0,
        vadCommit: false,
      },
    ],
    tech: [
      {
        words: [
          { w: 'Saya' },
          { w: 'pernah' },
          { w: 'jadi' },
          { w: 'developer' },
          { w: 'utama' },
          { w: 'pada' },
          { w: 'pipeline' },
          { w: 'audio' },
          { w: 'real-time.' },
        ],
        wpm: 142,
        f0Std: 26.8,
        silenceSec: 0.4,
        vadCommit: false,
        pause: { pause_type: 'rhetorical_pause', duration_sec: 0.4, reason: 'clause_boundary_or_deliberate_pause' },
      },
      {
        words: [
          { w: 'Kami' },
          { w: 'memisahkan' },
          { w: 'jalur' },
          { w: 'VAD' },
          { w: 'dan' },
          { w: 'ASR' },
          { w: 'secara' },
          { w: 'asinkron' },
          { w: 'agar' },
          { w: 'latensi' },
          { w: 'tetap' },
          { w: 'rendah.' },
        ],
        wpm: 151,
        f0Std: 30.1,
        silenceSec: 0.75,
        vadCommit: true,
      },
    ],
  },
  fast_fillers: {
    tech: [
      {
        words: [
          { w: 'Jadi', filler: true, canonical: 'jadi', category: 'lexical' },
          { w: 'ehm,', filler: true, canonical: 'ehm', category: 'non_lexical' },
          { w: 'proyek' },
          { w: 'paling' },
          { w: 'kompleks' },
          { w: 'yang' },
          { w: 'saya' },
          { w: 'bangun' },
          { w: 'itu' },
          { w: 'kayak', filler: true, canonical: 'kayak', category: 'lexical' },
          { w: 'microservices.' },
        ],
        wpm: 171,
        isFast: true,
        f0Std: 24.5,
        silenceSec: 0.78,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.78, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
      {
        words: [
          { w: 'Waktu' },
          { w: 'trafik' },
          { w: 'naik' },
          { w: 'tuh,', filler: true, canonical: 'tuh', category: 'lexical' },
          { w: 'umm,', filler: true, canonical: 'um', category: 'non_lexical' },
          { w: 'latensi' },
          { w: 'database' },
          { w: 'melonjak' },
          { w: 'karena' },
          { w: 'apa', filler: true, canonical: 'apa namanya', category: 'lexical' },
          { w: 'namanya', filler: true, canonical: 'apa namanya', category: 'lexical' },
          { w: 'belum' },
          { w: 'ada' },
          { w: 'index' },
          { w: 'gitu.', filler: true, canonical: 'gitu', category: 'lexical' },
        ],
        wpm: 179,
        isFast: true,
        f0Std: 23.2,
        silenceSec: 0.86,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.86, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
      {
        words: [
          { w: 'Akhirnya' },
          { w: 'kami' },
          { w: 'pasang' },
          { w: 'Redis' },
          { w: 'cache' },
          { w: 'sehingga' },
          { w: 'respon' },
          { w: 'API' },
          { w: 'turun' },
          { w: 'drastis.' },
        ],
        wpm: 168,
        isFast: true,
        f0Std: 26.4,
        silenceSec: 0.42,
        vadCommit: false,
        pause: { pause_type: 'rhetorical_pause', duration_sec: 0.42, reason: 'clause_boundary_or_deliberate_pause' },
      },
    ],
    hr: [
      {
        words: [
          { w: 'Ehm,', filler: true, canonical: 'ehm', category: 'non_lexical' },
          { w: 'jadi', filler: true, canonical: 'jadi', category: 'lexical' },
          { w: 'waktu' },
          { w: 'itu' },
          { w: 'di' },
          { w: 'proyek' },
          { w: 'tuh', filler: true, canonical: 'tuh', category: 'lexical' },
          { w: 'kami' },
          { w: 'kayak', filler: true, canonical: 'kayak', category: 'lexical' },
          { w: 'beda' },
          { w: 'pendapat.' },
        ],
        wpm: 172,
        isFast: true,
        f0Std: 25.1,
        silenceSec: 0.76,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.76, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
      {
        words: [
          { w: 'Terus', filler: true, canonical: 'terus', category: 'lexical' },
          { w: 'saya' },
          { w: 'umm', filler: true, canonical: 'um', category: 'non_lexical' },
          { w: 'ajak' },
          { w: 'diskusi' },
          { w: 'ulang' },
          { w: 'gitu', filler: true, canonical: 'gitu', category: 'lexical' },
          { w: 'agar' },
          { w: 'deadline' },
          { w: 'tetap' },
          { w: 'tercapai.' },
        ],
        wpm: 180,
        isFast: true,
        f0Std: 23.8,
        silenceSec: 0.82,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.82, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
    ],
  },
  monotone_hesitant: {
    hr: [
      {
        words: [
          { w: 'Ketika' },
          { w: 'mendapat' },
          { w: 'kritik' },
          { w: 'dari' },
          { w: 'tim,' },
          { w: 'eh,', filler: true, canonical: 'eh', category: 'non_lexical' },
          { w: 'saya' },
          { w: 'mendengarkan' },
          { w: 'dulu' },
          { w: 'masukannya.' },
        ],
        wpm: 118,
        f0Std: 11.4,
        isMonotone: true,
        silenceSec: 0.92,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.92, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
      {
        words: [
          { w: 'Setelah' },
          { w: 'itu' },
          { w: 'hmm', filler: true, canonical: 'hm', category: 'non_lexical' },
          { w: 'saya' },
          { w: 'mencatat' },
          { w: 'poin' },
          { w: 'yang' },
          { w: 'anu', filler: true, canonical: 'anu', category: 'lexical' },
          { w: 'bisa' },
          { w: 'langsung' },
          { w: 'diperbaiki.' },
        ],
        wpm: 114,
        f0Std: 10.2,
        isMonotone: true,
        silenceSec: 1.05,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 1.05, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
    ],
    tech: [
      {
        words: [
          { w: 'Untuk' },
          { w: 'mencegah' },
          { w: 'SQL' },
          { w: 'injection,' },
          { w: 'eh,', filler: true, canonical: 'eh', category: 'non_lexical' },
          { w: 'saya' },
          { w: 'memakai' },
          { w: 'parameterized' },
          { w: 'query.' },
        ],
        wpm: 120,
        f0Std: 11.8,
        isMonotone: true,
        silenceSec: 0.88,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.88, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
      {
        words: [
          { w: 'Selain' },
          { w: 'itu' },
          { w: 'anu', filler: true, canonical: 'anu', category: 'lexical' },
          { w: 'token' },
          { w: 'disimpan' },
          { w: 'di' },
          { w: 'HttpOnly' },
          { w: 'cookie.' },
        ],
        wpm: 116,
        f0Std: 10.6,
        isMonotone: true,
        silenceSec: 0.96,
        vadCommit: true,
        pause: { pause_type: 'stumble_pause', duration_sec: 0.96, reason: 'long_pause_with_filler_or_mid_phrase' },
      },
    ],
  },
};

export class RhetoricaWSClient {
  constructor({
    url = DEFAULT_WS_URL,
    onPayload,
    onSummary,
    onSessionReady,
    onStatusChange,
    onError,
  } = {}) {
    this.url = url;
    this.onPayload = onPayload;
    this.onSummary = onSummary;
    this.onSessionReady = onSessionReady;
    this.onStatusChange = onStatusChange;
    this.onError = onError;

    this.ws = null;
    this.mode = 'live'; // 'live' | 'mock'
    this.demoScenario = 'balanced';
    this.status = 'idle'; // 'idle' | 'connecting' | 'connected' | 'mock' | 'error' | 'closed'
    this.sessionId = `sess_${Date.now().toString(36).slice(-5)}`;
    this.activeQuestionIndex = 1;
    this.activeAsrModel = 'auto';
    this.asrIsMock = false;
    this.chunksSent = 0;

    // Async waiter for Role 1 `final_report` after sending `end_answer`
    this._pendingReportResolver = null;
    this._pendingReportTimer = null;

    // Mock engine state
    this._mockTimers = [];
    this._mockState = null;
  }

  _resolvePendingReport(report) {
    if (this._pendingReportTimer) {
      clearTimeout(this._pendingReportTimer);
      this._pendingReportTimer = null;
    }
    if (this._pendingReportResolver) {
      const resolve = this._pendingReportResolver;
      this._pendingReportResolver = null;
      resolve(report);
    }
  }

  _setStatus(nextStatus, detail = '') {
    this.status = nextStatus;
    this.onStatusChange?.(nextStatus, detail);
  }

  async connect({ mode = 'live', demoScenario = 'balanced', timeoutMs = 4000 } = {}) {
    this.mode = mode;
    this.demoScenario = demoScenario;
    this._clearMockTimers();

    if (mode === 'mock') {
      this._closeSocketOnly();
      this._setStatus('mock', 'Mode Simulasi aktif (tanpa backend lokal)');
      return { connected: true, mode: 'mock' };
    }

    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this._setStatus('connected', 'Terhubung ke backend lokal');
      return { connected: true, mode: 'live' };
    }

    this._closeSocketOnly();
    this._setStatus('connecting', `Menghubungkan ke ${this.url}...`);

    return new Promise((resolve) => {
      let settled = false;
      const timer = setTimeout(() => {
        if (settled) return;
        settled = true;
        this._closeSocketOnly();
        const message = `Backend WebSocket (${this.url}) tidak merespons dalam ${timeoutMs / 1000} detik.`;
        this._setStatus('error', message);
        this.onError?.(message);
        resolve({ connected: false, mode: 'live', error: message });
      }, timeoutMs);

      try {
        const socket = new WebSocket(this.url);
        socket.binaryType = 'arraybuffer';
        this.ws = socket;

        socket.onopen = () => {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          this._setStatus('connected', 'LIVE • 16kHz PCM');
          resolve({ connected: true, mode: 'live' });
        };

        socket.onmessage = (event) => {
          if (typeof event.data !== 'string') return;
          try {
            const raw = JSON.parse(event.data);
            if (isSessionReadyPayload(raw)) {
              if (raw.session_id) this.sessionId = raw.session_id;
              this.activeAsrModel = raw.asr_model || 'auto';
              this.asrIsMock = Boolean(raw.asr_is_mock);
              this.onSessionReady?.(raw);
              return;
            }
            if (isErrorPayload(raw)) {
              const msg = `[${raw.code}] ${raw.message || 'Kesalahan server backend'}`;
              this.onError?.(msg, raw);
              if (raw.code === 'no_session') {
                this._resolvePendingReport(null);
              }
              return;
            }
            if (isFinalReportPayload(raw)) {
              const report = extractFinalReport(raw);
              this.onSummary?.(report);
              this._resolvePendingReport(report);
              return;
            }
            if (raw?.session_id) {
              this.sessionId = raw.session_id;
            }
            const normalized = normalizeRealtimePayload(raw, {
              fallbackSessionId: this.sessionId,
              fallbackQuestionIndex: this.activeQuestionIndex,
            });
            if (normalized) {
              this.onPayload?.(normalized);
            }
          } catch (err) {
            this.onError?.(`Gagal membaca payload JSON dari backend: ${err.message}`);
          }
        };

        socket.onerror = () => {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          const message = `Tidak dapat terhubung ke server lokal ${this.url}. Pastikan FastAPI backend sudah berjalan atau beralih ke Mode Simulasi.`;
          this._setStatus('error', message);
          this.onError?.(message);
          resolve({ connected: false, mode: 'live', error: message });
        };

        socket.onclose = () => {
          this._resolvePendingReport(null);
          if (this.mode === 'live' && this.status === 'connected') {
            this._setStatus('closed', 'Koneksi WebSocket terputus');
          }
        };
      } catch (err) {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          const message = `Inisialisasi WebSocket gagal: ${err.message}`;
          this._setStatus('error', message);
          this.onError?.(message);
          resolve({ connected: false, mode: 'live', error: message });
        }
      }
    });
  }

  startQuestion({
    asrModel = null,
    questionIndex = 1,
    questionText = '',
    questionCategory = 'hr_behavioral',
  }) {
    this.activeQuestionIndex = Number(questionIndex) || 1;
    this._resolvePendingReport(null);

    const startPayload = createStartSessionPayload({
      sessionId: this.sessionId,
      questionIndex: this.activeQuestionIndex,
      questionText,
      asrModel,
    });

    if (this.mode === 'mock') {
      this.activeAsrModel = 'auto (simulasi)';
      this.asrIsMock = false;
      this.onSessionReady?.({
        type: 'session_ready',
        session_id: this.sessionId,
        asr_model: this.activeAsrModel,
        asr_is_mock: false,
      });
      this._startMockRole3Stream({
        asrModel: startPayload.asr_model || 'auto',
        questionIndex: startPayload.question_index,
        questionCategory,
      });
      return true;
    }

    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(startPayload));
      return true;
    }
    return false;
  }

  sendAudioChunk(arrayBuffer) {
    if (!(arrayBuffer instanceof ArrayBuffer) || arrayBuffer.byteLength !== PCM_CHUNK_BYTES) {
      return false;
    }

    this.chunksSent += 1;

    if (this.mode === 'mock') {
      return true;
    }

    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(arrayBuffer);
      return true;
    }
    return false;
  }

  endQuestion() {
    if (this.mode === 'mock') {
      this._clearMockTimers();
      if (this._mockState && this._mockState.words.length > 0) {
        return this._emitMockFinalReport(this._mockState);
      }
      return null;
    }

    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(createEndAnswerPayload()));
      return true;
    }
    return false;
  }

  /**
   * Sends `end_answer` and awaits Role 1's `final_report` (up to `timeoutMs`, default 5000ms),
   * resolving to the unwrapped report object or `null` on timeout/fallback.
   */
  endQuestionAndWaitForReport(timeoutMs = 5000) {
    if (this.mode === 'mock') {
      const report = this.endQuestion();
      return Promise.resolve(report);
    }

    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return Promise.resolve(null);
    }

    this._resolvePendingReport(null);
    return new Promise((resolve) => {
      this._pendingReportResolver = resolve;
      this._pendingReportTimer = setTimeout(() => {
        this._resolvePendingReport(null);
      }, timeoutMs);
      this.ws.send(JSON.stringify(createEndAnswerPayload()));
    });
  }

  disconnect() {
    this._resolvePendingReport(null);
    this._clearMockTimers();
    this._closeSocketOnly();
    this._setStatus('idle', '');
  }

  _closeSocketOnly() {
    if (this.ws) {
      try {
        this.ws.onopen = null;
        this.ws.onmessage = null;
        this.ws.onerror = null;
        this.ws.onclose = null;
        if (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING) {
          this.ws.close();
        }
      } catch {
        // Ignore
      }
      this.ws = null;
    }
  }

  _clearMockTimers() {
    for (const id of this._mockTimers) {
      clearTimeout(id);
    }
    this._mockTimers = [];
  }

  _startMockRole3Stream({ asrModel, questionIndex, questionCategory }) {
    this._clearMockTimers();

    const scenarioSet = MOCK_SCENARIO_STEPS[this.demoScenario] || MOCK_SCENARIO_STEPS.balanced;
    const trackKey = questionCategory === 'tech_interview' ? 'tech' : 'hr';
    const steps = scenarioSet[trackKey] || scenarioSet.hr;
    const baseLatency = MODEL_BASE_LATENCY[asrModel] || 480;

    const state = {
      words: [],
      fillers: [],
      pauses: [],
      wpmHistory: [],
      monotoneCount: 0,
      totalFrames: 0,
      lastTs: 0,
    };
    this._mockState = state;

    let delayMs = 650;
    let timeCursor = 0.4;

    steps.forEach((step) => {
      const tokenized = tokenizeMockStep(step.words, timeCursor);
      const midSplit = Math.max(2, Math.floor(tokenized.length / 2));
      const subBatches = [tokenized.slice(0, midSplit), tokenized.slice(midSplit)];

      subBatches.forEach((batch, batchIdx) => {
        const isStepEnd = batchIdx === subBatches.length - 1;
        const scheduledDelay = delayMs;
        delayMs += isStepEnd ? 1200 : 850;

        const timerId = setTimeout(() => {
          state.words = [...state.words, ...batch];
          const lastWordEnd = batch[batch.length - 1]?.end_sec || state.lastTs + 1.5;
          state.lastTs = lastWordEnd;

          // Build confirmed fillers from newly added tokens (deduplicating multi-word "apa namanya")
          for (let i = 0; i < batch.length; i++) {
            const tok = batch[i];
            if (!tok.is_filler) continue;
            const prevFiller = state.fillers[state.fillers.length - 1];
            if (
              prevFiller &&
              prevFiller.canonical === tok.filler_canonical &&
              tok.start_sec - prevFiller.end_sec < 0.25
            ) {
              prevFiller.raw_word = `${prevFiller.raw_word} ${tok.word}`;
              prevFiller.end_sec = tok.end_sec;
              continue;
            }
            state.fillers.push({
              raw_word: tok.word,
              normalized_word: tok.word.toLowerCase().replace(/^[^\w]+|[^\w]+$/g, ''),
              canonical: tok.filler_canonical || tok.word.toLowerCase(),
              category: tok.filler_category || 'non_lexical',
              start_sec: tok.start_sec,
              end_sec: tok.end_sec,
              is_filler: true,
              reason:
                tok.filler_category === 'lexical'
                  ? 'lexical_filler:pause_or_adjacent'
                  : 'non_lexical_filler',
              severity: tok.filler_canonical === 'anu' ? 'high' : 'medium',
            });
          }

          if (isStepEnd && step.pause) {
            state.pauses.push({
              start_sec: Number(lastWordEnd.toFixed(2)),
              end_sec: Number((lastWordEnd + step.pause.duration_sec).toFixed(2)),
              duration_sec: step.pause.duration_sec,
              pause_type: step.pause.pause_type,
              committed_by_vad: Boolean(step.vadCommit),
              reason: step.pause.reason,
            });
          }

          const rollingWpm = Number(
            Math.max(95, step.wpm + (isStepEnd ? 0 : Math.round((Math.random() - 0.5) * 6))).toFixed(1)
          );
          const f0Std = Number(
            Math.max(8, step.f0Std + (isStepEnd ? 0 : (Math.random() - 0.5) * 1.2)).toFixed(2)
          );
          const isFast = Boolean(step.isFast) || rollingWpm > 165;
          const isMonotone = Boolean(step.isMonotone) || f0Std < 15;
          const latencyMs = Number(
            Math.max(120, baseLatency + (Math.random() - 0.5) * 80).toFixed(1)
          );

          state.wpmHistory.push(rollingWpm);
          state.totalFrames += 1;
          if (isMonotone) state.monotoneCount += 1;

          const stumbleCount = state.pauses.filter((p) => p.pause_type === 'stumble_pause').length;
          const activeWarnings = [];
          if (isFast) activeWarnings.push('Tempo Bicara Terlalu Cepat (>165 WPM selama >=3s)');
          if (isMonotone) activeWarnings.push('Intonasi Cenderung Monoton (std F0 < 15 Hz)');
          if (stumbleCount > 0) {
            activeWarnings.push(`Terdeteksi ${stumbleCount} Stumble Pause (>0.6s)`);
          }
          if (state.fillers.length > 0) {
            activeWarnings.push(`Terdeteksi ${state.fillers.length} Filler Word`);
          }

          // Emit exact Role 1 `LiveUpdate` (compatible with Role 3 `AggregatorUpdate`)
          const nextBatchPreview = !isStepEnd
            ? subBatches[batchIdx + 1]
                .slice(0, 3)
                .map((w) => w.word)
                .join(' ')
            : '';

          const rawRole1Payload = {
            type: 'rhetoric_update',
            session_id: this.sessionId,
            question_index: questionIndex,
            timestamp_sec: Number(lastWordEnd.toFixed(3)),
            timestamp_window: [Number(Math.max(0, lastWordEnd - 3.0).toFixed(3)), Number(lastWordEnd.toFixed(3))],
            is_final_segment: isStepEnd,
            transcript: state.words.map((w) => w.word).join(' '),
            partial_transcript: nextBatchPreview,
            metrics: {
              rolling_wpm: rollingWpm,
              cadence_status: isFast ? 'too_fast' : 'normal',
              is_fast_wpm: isFast,
              is_monotone: isMonotone,
              pitch_std_hz: f0Std,
              f0_std_5s_hz: f0Std,
              pitch_status: isMonotone ? 'monotone' : 'dynamic',
              silence_duration_sec: isStepEnd ? Number((step.silenceSec || 0).toFixed(3)) : 0.0,
              vad_triggered_commit: isStepEnd ? Boolean(step.vadCommit) : false,
              latency_ms: latencyMs,
              stream_a_ms: 14.2,
            },
            active_warnings: activeWarnings,
            fillers: [...state.fillers],
            pauses: [...state.pauses],
            words: [...state.words],
            processing_time_ms: latencyMs,
          };

          const normalized = normalizeRealtimePayload(rawRole1Payload, {
            fallbackSessionId: this.sessionId,
            fallbackQuestionIndex: questionIndex,
          });
          this.onPayload?.(normalized);
        }, scheduledDelay);

        this._mockTimers.push(timerId);
      });

      const lastEnd = tokenized[tokenized.length - 1]?.end_sec || timeCursor + 2.5;
      timeCursor = lastEnd + (step.pause?.duration_sec || 0.45);
    });
  }

  _emitMockFinalReport(state) {
    const durationSec = Math.max(state.lastTs, 1);
    const totalWords = state.words.length;
    const avgWpm =
      state.wpmHistory.length > 0
        ? state.wpmHistory.reduce((a, b) => a + b, 0) / state.wpmHistory.length
        : 0;
    const overallWpm = (totalWords / durationSec) * 60;
    const monotoneRatio = state.totalFrames > 0 ? state.monotoneCount / state.totalFrames : 0;

    const fillerDist = {};
    for (const f of state.fillers) {
      fillerDist[f.canonical] = (fillerDist[f.canonical] || 0) + 1;
    }

    const stumblePauses = state.pauses.filter((p) => p.pause_type === 'stumble_pause');
    const rhetoricalPauses = state.pauses.filter((p) => p.pause_type === 'rhetorical_pause');
    const ratio =
      rhetoricalPauses.length > 0
        ? Number((stumblePauses.length / rhetoricalPauses.length).toFixed(2))
        : Number(stumblePauses.length);

    const scored = computeRhetoricScore({
      avgWpm,
      totalFillers: state.fillers.length,
      stumblePauseCount: stumblePauses.length,
      rhetoricalPauseCount: rhetoricalPauses.length,
      monotoneFrameRatio: monotoneRatio,
    });

    const report = {
      rhetoric_score: scored.total,
      rhetoric_score_interpretation: interpretRhetoricScore(scored.total),
      duration_sec: Number(durationSec.toFixed(2)),
      total_words: totalWords,
      overall_wpm: Number(overallWpm.toFixed(1)),
      average_rolling_wpm: Number(avgWpm.toFixed(1)),
      wpm_interpretation: interpretWpm(avgWpm),
      filler_summary: {
        total_confirmed: state.fillers.length,
        distribution: fillerDist,
        interpretation: interpretFillers(state.fillers.length),
      },
      pause_summary: {
        stumble_pause_count: stumblePauses.length,
        rhetorical_pause_count: rhetoricalPauses.length,
        stumble_to_rhetorical_ratio: ratio,
        interpretation: interpretPauses(stumblePauses.length, ratio),
        events: state.pauses.map((p) => ({
          pause_type: p.pause_type,
          start_sec: p.start_sec,
          end_sec: p.end_sec,
          duration_sec: p.duration_sec,
          reason: p.reason,
        })),
      },
      prosody_summary: {
        monotone_frame_ratio: Number(monotoneRatio.toFixed(3)),
        interpretation: interpretMonotone(monotoneRatio),
      },
      transcript: state.words.map((w) => w.word).join(' '),
    };

    const envelope = {
      type: 'final_report',
      session_id: this.sessionId,
      question_index: this.activeQuestionIndex,
      report,
    };
    const unwrapped = extractFinalReport(envelope);
    this.onSummary?.(unwrapped);
    return unwrapped;
  }
}
