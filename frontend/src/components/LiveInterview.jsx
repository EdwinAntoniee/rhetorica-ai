import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Captions,
  Cpu,
  Mic,
  MicOff,
  PanelRightClose,
  PanelRightOpen,
  PhoneOff,
  RefreshCw,
  SkipForward,
  Sparkles,
  WifiOff,
} from 'lucide-react';
import { BrandMark, Button } from '@/components/ui/primitives';
import {
  buildDisplayTokens,
  buildPostSessionReport,
  classifyPitchStatus,
  classifyWpmStatus,
} from '@/lib/rhetoricMetrics';
import { DEFAULT_WS_URL, DEMO_SCENARIOS, RhetoricaWSClient } from '@/services/wsClient';
import { cn } from '@/lib/utils';

function formatClock(totalSeconds) {
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function renderAnnotatedTokens({
  words = [],
  text = '',
  fillers = [],
  pauses = [],
  isPartial = false,
}) {
  const tokens = buildDisplayTokens({ words, transcript: text, fillersDetected: fillers });
  const visiblePauses = pauses.filter((p) => {
    const pType = p.pause_type || p.type;
    return pType === 'stumble_pause' || pType === 'rhetorical_pause';
  });
  const stumblePauses = visiblePauses.filter((p) => (p.pause_type || p.type) === 'stumble_pause');
  const rhetoricalPauses = visiblePauses.filter(
    (p) => (p.pause_type || p.type) === 'rhetorical_pause'
  );

  return (
    <span className={cn(isPartial && 'opacity-75 italic')}>
      {tokens.map((token, idx) => {
        if (token.type === 'filler') {
          return (
            <mark
              key={idx}
              title={`Kata pengisi terkonfirmasi (${token.category})`}
              className="mx-0.5 inline-flex items-center rounded-[6px] bg-accent-crimson text-on-accent-crimson px-2 py-0.5 font-label text-[12px] font-bold align-baseline"
            >
              {token.text}
            </mark>
          );
        }
        return <React.Fragment key={idx}>{token.text}</React.Fragment>;
      })}

      {stumblePauses.map((p, idx) => (
        <span
          key={`stumble_${idx}`}
          className="ml-1.5 inline-flex items-center rounded-[6px] bg-accent-amber text-on-accent-amber px-2 py-0.5 font-mono text-[12px] font-bold align-baseline tabular-nums"
          title={`Jeda ragu (>0,6 detik) • ${p.reason || ''}`}
        >
          [Jeda {Number(p.duration_sec || 0).toFixed(1)}d]
        </span>
      ))}

      {rhetoricalPauses.map((p, idx) => (
        <span
          key={`rhet_${idx}`}
          className="ml-1.5 inline-flex items-center rounded-[6px] bg-background/30 border border-primary/20 text-primary px-2 py-0.5 font-mono text-[11px] font-bold align-baseline tabular-nums"
          title={`Jeda retoris alami • ${p.reason || ''}`}
        >
          [Napas {Number(p.duration_sec || 0).toFixed(1)}d]
        </span>
      ))}
    </span>
  );
}

const INITIAL_METRICS = {
  rolling_wpm: 0,
  is_fast_wpm: false,
  cadence_status: 'idle',
  pitch_std_hz: null,
  is_monotone: false,
  pitch_status: 'unknown',
  silence_duration_sec: 0,
  vad_triggered_commit: false,
  latency_ms: null,
  stream_a_ms: 0,
};

export default function LiveInterview({ config, onBackToSetup, onCompleteSession }) {
  const questions = config?.questions || [];

  const [mode, setMode] = useState(config?.mode || 'live');
  const [activeAsrModel, setActiveAsrModel] = useState(config?.modelType || 'auto');
  const [backendAsrIsMock, setBackendAsrIsMock] = useState(false);
  const [demoScenario, setDemoScenario] = useState(config?.demoScenario || 'fast_fillers');
  const [panelOpen, setPanelOpen] = useState(true);

  const [currentIndex, setCurrentIndex] = useState(0);
  const [isAnswering, setIsAnswering] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [isFinalizingReport, setIsFinalizingReport] = useState(false);

  const [wsError, setWsError] = useState('');
  const [micNotice, setMicNotice] = useState('');

  // Dual-Format transcript state
  const [isCumulativeStream, setIsCumulativeStream] = useState(false);
  const [cumulativeWords, setCumulativeWords] = useState([]);
  const [cumulativePartialText, setCumulativePartialText] = useState('');
  const [cumulativeFillers, setCumulativeFillers] = useState([]);
  const [cumulativePauses, setCumulativePauses] = useState([]);

  const [committedSegments, setCommittedSegments] = useState([]);
  const [activePartial, setActivePartial] = useState(null);

  const [metrics, setMetrics] = useState(INITIAL_METRICS);
  const [activeWarnings, setActiveWarnings] = useState([]);
  const [questionElapsedSec, setQuestionElapsedSec] = useState(0);

  const sessionStartedAtRef = useRef(new Date().toISOString());
  const questionStartMsRef = useRef(0);
  const wsClientRef = useRef(null);
  const sessionBackendSummaryRef = useRef(null);
  const activeQuestionBackendReportRef = useRef(null);
  const completedRecordsRef = useRef([]);

  const isCumulativeRef = useRef(false);
  const cumulativeWordsRef = useRef([]);
  const cumulativePartialRef = useRef('');
  const cumulativeFillersRef = useRef([]);
  const cumulativePausesRef = useRef([]);
  const committedRef = useRef([]);
  const activePartialRef = useRef(null);
  const metricTimelineRef = useRef([]);
  const warningsHistoryRef = useRef([]);

  const audioCtxRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const workletNodeRef = useRef(null);
  const transcriptEndRef = useRef(null);
  const isAnsweringRef = useRef(false);

  const currentQuestion = questions[currentIndex] || {
    id: 'fallback_1',
    category: 'hr_behavioral',
    question_text: 'Ceritakan tentang proyek paling menantang yang pernah Anda kerjakan.',
    tips: 'Tarik napas sejenak sebelum menjawab kalimat teknis agar kata pengisi berkurang.',
  };

  const isLastQuestion = currentIndex >= questions.length - 1;

  useEffect(() => {
    isAnsweringRef.current = isAnswering;
  }, [isAnswering]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [committedSegments, activePartial, cumulativeWords, cumulativePartialText]);

  useEffect(() => {
    const timer = setInterval(() => {
      if (isAnsweringRef.current) {
        setQuestionElapsedSec((prev) => prev + 1);
      }
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const stopAudioCapture = useCallback(() => {
    if (workletNodeRef.current) {
      try {
        workletNodeRef.current.port.postMessage({ type: 'reset' });
        workletNodeRef.current.disconnect();
      } catch {
        // Ignore
      }
      workletNodeRef.current = null;
    }

    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }

    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  const handleIncomingPayload = useCallback((payload) => {
    if (!payload || typeof payload !== 'object') return;

    const incomingMetrics = payload.metrics || {};
    const nextMetrics = {
      rolling_wpm: Number(incomingMetrics.rolling_wpm) || 0,
      is_fast_wpm: Boolean(incomingMetrics.is_fast_wpm),
      cadence_status: incomingMetrics.cadence_status || 'normal',
      pitch_std_hz:
        incomingMetrics.pitch_std_hz === null || incomingMetrics.pitch_std_hz === undefined
          ? null
          : Number(incomingMetrics.pitch_std_hz),
      is_monotone: Boolean(incomingMetrics.is_monotone),
      pitch_status: incomingMetrics.pitch_status || 'unknown',
      silence_duration_sec: Number(incomingMetrics.silence_duration_sec) || 0,
      vad_triggered_commit: Boolean(incomingMetrics.vad_triggered_commit),
      latency_ms:
        incomingMetrics.latency_ms === null || incomingMetrics.latency_ms === undefined
          ? null
          : Number(incomingMetrics.latency_ms),
      stream_a_ms: Number(incomingMetrics.stream_a_ms) || 0,
    };

    setMetrics(nextMetrics);

    const warnings = Array.isArray(payload.active_warnings) ? payload.active_warnings : [];
    setActiveWarnings(warnings);
    if (warnings.length > 0) {
      warningsHistoryRef.current.push(...warnings);
    }

    const timeSec =
      payload.timestamp_sec > 0
        ? payload.timestamp_sec
        : questionStartMsRef.current
          ? Math.max(1, (Date.now() - questionStartMsRef.current) / 1000)
          : 1;

    if (payload.isCumulative) {
      isCumulativeRef.current = true;
      setIsCumulativeStream(true);

      const words = Array.isArray(payload.words) ? payload.words : [];
      const partialText = String(payload.partial_transcript || '').trim();
      const fillers = Array.isArray(payload.fillers_detected) ? payload.fillers_detected : [];
      const pauses = Array.isArray(payload.pauses_detected) ? payload.pauses_detected : [];

      cumulativeWordsRef.current = words;
      cumulativePartialRef.current = partialText;
      cumulativeFillersRef.current = fillers;
      cumulativePausesRef.current = pauses;

      setCumulativeWords(words);
      setCumulativePartialText(partialText);
      setCumulativeFillers(fillers);
      setCumulativePauses(pauses);

      metricTimelineRef.current.push({ timeSec, ...nextMetrics });
      return;
    }

    const segObject = {
      id: `${payload.question_index || 1}_${payload.timestamp_window?.[0] ?? Date.now()}_${committedRef.current.length}`,
      text: String(payload.transcript || '').trim(),
      words: Array.isArray(payload.words) ? payload.words : [],
      fillers: Array.isArray(payload.fillers_detected) ? payload.fillers_detected : [],
      pauses: Array.isArray(payload.pauses_detected) ? payload.pauses_detected : [],
      timestampWindow: Array.isArray(payload.timestamp_window) ? payload.timestamp_window : [0, 0],
    };

    if (payload.is_final_segment) {
      if (segObject.text) {
        committedRef.current = [...committedRef.current, segObject];
        setCommittedSegments(committedRef.current);
      }
      activePartialRef.current = null;
      setActivePartial(null);
      metricTimelineRef.current.push({ timeSec, ...nextMetrics });
    } else {
      activePartialRef.current = segObject;
      setActivePartial(segObject);
      if (
        metricTimelineRef.current.length === 0 ||
        timeSec - metricTimelineRef.current[metricTimelineRef.current.length - 1].timeSec >= 2.2
      ) {
        metricTimelineRef.current.push({ timeSec, ...nextMetrics });
      }
    }
  }, []);

  useEffect(() => {
    const client = new RhetoricaWSClient({
      url: DEFAULT_WS_URL,
      onPayload: handleIncomingPayload,
      onSessionReady: (info) => {
        if (info?.asr_model) setActiveAsrModel(info.asr_model);
        setBackendAsrIsMock(Boolean(info?.asr_is_mock));
      },
      onSummary: (summary) => {
        activeQuestionBackendReportRef.current = summary;
        sessionBackendSummaryRef.current = summary;
      },
      onStatusChange: (status, detail) => {
        if (status === 'error' && detail) {
          setWsError(detail);
        } else if (status === 'connected' || status === 'mock') {
          setWsError('');
        }
      },
      onError: (msg) => {
        setWsError(msg);
      },
    });

    wsClientRef.current = client;
    client.connect({ mode, demoScenario }).catch(() => {});

    return () => {
      stopAudioCapture();
      client.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startAudioCapture = async (activeMode) => {
    stopAudioCapture();
    setMicNotice('');

    if (activeMode === 'mock') {
      return { ok: true };
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      setMicNotice('Browser tidak mendukung mikrofon / Web Audio API untuk streaming live.');
      return { ok: false };
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const audioCtx = new AudioCtx();
      if (audioCtx.state === 'suspended') {
        await audioCtx.resume();
      }

      await audioCtx.audioWorklet.addModule('/audio-processor.worklet.js');

      const source = audioCtx.createMediaStreamSource(stream);
      const workletNode = new AudioWorkletNode(audioCtx, 'rhetorica-pcm-processor', {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        channelCount: 1,
      });

      const silentGain = audioCtx.createGain();
      silentGain.gain.value = 0;

      source.connect(workletNode);
      workletNode.connect(silentGain);
      silentGain.connect(audioCtx.destination);

      workletNode.port.onmessage = (event) => {
        if (event.data instanceof ArrayBuffer) {
          wsClientRef.current?.sendAudioChunk(event.data);
        }
      };

      mediaStreamRef.current = stream;
      audioCtxRef.current = audioCtx;
      workletNodeRef.current = workletNode;
      return { ok: true };
    } catch (err) {
      stopAudioCapture();
      setMicNotice(
        err?.name === 'NotAllowedError'
          ? 'Izin mikrofon ditolak. Aktifkan izin mikrofon di browser atau beralih ke Mode Simulasi.'
          : `Gagal membuka mikrofon: ${err?.message || 'Perangkat tidak tersedia'}`
      );
      return { ok: false };
    }
  };

  const resetActiveQuestionState = () => {
    isCumulativeRef.current = false;
    cumulativeWordsRef.current = [];
    cumulativePartialRef.current = '';
    cumulativeFillersRef.current = [];
    cumulativePausesRef.current = [];
    committedRef.current = [];
    activePartialRef.current = null;
    metricTimelineRef.current = [];
    warningsHistoryRef.current = [];
    activeQuestionBackendReportRef.current = null;

    setIsCumulativeStream(false);
    setCumulativeWords([]);
    setCumulativePartialText('');
    setCumulativeFillers([]);
    setCumulativePauses([]);
    setCommittedSegments([]);
    setActivePartial(null);
    setMetrics(INITIAL_METRICS);
    setActiveWarnings([]);
    setQuestionElapsedSec(0);
  };

  const snapshotCurrentQuestionRecord = () => {
    const durationSec = questionStartMsRef.current
      ? Math.max(1, Math.round((Date.now() - questionStartMsRef.current) / 1000))
      : Math.max(1, questionElapsedSec);

    if (isCumulativeRef.current) {
      const words = [...cumulativeWordsRef.current];
      const combinedText = [words.map((w) => w.word).join(' ').trim(), cumulativePartialRef.current]
        .filter(Boolean)
        .join(' ')
        .trim();
      return {
        question: currentQuestion,
        durationSec,
        fullTranscript: combinedText,
        words,
        segments: [],
        fillers: [...cumulativeFillersRef.current],
        pauses: [...cumulativePausesRef.current],
        metricTimeline: [...metricTimelineRef.current],
        warningsHistory: [...warningsHistoryRef.current],
        backendReport: activeQuestionBackendReportRef.current,
      };
    }

    const segments = [...committedRef.current];
    if (activePartialRef.current?.text) {
      segments.push(activePartialRef.current);
    }

    const fullTranscript = segments
      .map((s) => s.text)
      .filter(Boolean)
      .join(' ')
      .trim();

    return {
      question: currentQuestion,
      durationSec,
      fullTranscript,
      words: [],
      segments,
      fillers: segments.flatMap((s) => s.fillers || []),
      pauses: segments.flatMap((s) => s.pauses || []),
      metricTimeline: [...metricTimelineRef.current],
      warningsHistory: [...warningsHistoryRef.current],
      backendReport: activeQuestionBackendReportRef.current,
    };
  };

  const handleStartAnswering = async () => {
    if (isAnswering || isStarting || isFinalizingReport) return;
    setIsStarting(true);
    setWsError('');

    const client = wsClientRef.current;
    const conn = await client.connect({ mode, demoScenario });

    if (!conn.connected) {
      setIsStarting(false);
      return;
    }

    const audioResult = await startAudioCapture(mode);
    if (!audioResult.ok) {
      setIsStarting(false);
      return;
    }

    questionStartMsRef.current = Date.now();
    setIsAnswering(true);
    setIsStarting(false);

    client.startQuestion({
      questionIndex: currentIndex + 1,
      questionText: currentQuestion.question_text,
      questionCategory: currentQuestion.category,
    });
  };

  const finalizeActiveAnswer = async () => {
    if (!isAnswering) return;
    stopAudioCapture();
    setIsAnswering(false);
    setIsFinalizingReport(true);
    try {
      const report = await wsClientRef.current?.endQuestionAndWaitForReport(5000);
      if (report) {
        activeQuestionBackendReportRef.current = report;
        sessionBackendSummaryRef.current = report;
      }
    } finally {
      setIsFinalizingReport(false);
    }
  };

  const handleToggleMainMic = async () => {
    if (isFinalizingReport || isStarting) return;
    if (isAnswering) {
      await finalizeActiveAnswer();
    } else {
      await handleStartAnswering();
    }
  };

  const handleFinishQuestionOrAdvance = async () => {
    if (isFinalizingReport) return;
    await finalizeActiveAnswer();

    const record = snapshotCurrentQuestionRecord();
    completedRecordsRef.current = [
      ...completedRecordsRef.current.filter((r) => r.question?.id !== record.question?.id),
      record,
    ];

    if (!isLastQuestion) {
      resetActiveQuestionState();
      setCurrentIndex((prev) => prev + 1);
      return;
    }

    wsClientRef.current?.disconnect();
    const report = buildPostSessionReport({
      sessionId: wsClientRef.current?.sessionId,
      modelType: activeAsrModel,
      mode,
      categoryLabel: config?.categoryLabel || 'Simulasi Wawancara',
      startedAt: sessionStartedAtRef.current,
      endedAt: new Date().toISOString(),
      questionRecords: completedRecordsRef.current,
      backendSummary:
        completedRecordsRef.current.length === 1 ? sessionBackendSummaryRef.current : null,
    });
    onCompleteSession(report);
  };

  const handleEndSessionEarly = async () => {
    if (isFinalizingReport) return;
    await finalizeActiveAnswer();

    const hasContent =
      cumulativeWordsRef.current.length > 0 ||
      Boolean(cumulativePartialRef.current) ||
      committedRef.current.length > 0 ||
      Boolean(activePartialRef.current?.text) ||
      Boolean(activeQuestionBackendReportRef.current);

    if (hasContent || completedRecordsRef.current.length === 0) {
      const record = snapshotCurrentQuestionRecord();
      completedRecordsRef.current = [
        ...completedRecordsRef.current.filter((r) => r.question?.id !== record.question?.id),
        record,
      ];
    }

    wsClientRef.current?.disconnect();
    const report = buildPostSessionReport({
      sessionId: wsClientRef.current?.sessionId,
      modelType: activeAsrModel,
      mode,
      categoryLabel: config?.categoryLabel || 'Simulasi Wawancara',
      startedAt: sessionStartedAtRef.current,
      endedAt: new Date().toISOString(),
      questionRecords: completedRecordsRef.current,
      backendSummary:
        completedRecordsRef.current.length === 1 ? sessionBackendSummaryRef.current : null,
    });
    onCompleteSession(report);
  };

  const handleSwitchMode = async (nextMode) => {
    if (isAnswering) {
      wsClientRef.current?.endQuestion();
      stopAudioCapture();
      setIsAnswering(false);
    }
    setMode(nextMode);
    setBackendAsrIsMock(false);
    setWsError('');
    setMicNotice('');
    await wsClientRef.current?.connect({ mode: nextMode, demoScenario });
  };

  const fillerSummary = useMemo(() => {
    const allFillers = isCumulativeStream
      ? cumulativeFillers
      : [
          ...committedSegments.flatMap((s) => s.fillers || []),
          ...(activePartial?.fillers || []),
        ];
    const uniqueWords = [];
    for (const f of allFillers) {
      const w = String(f.canonical || f.word || '').trim().toLowerCase();
      if (w && !uniqueWords.includes(w)) uniqueWords.push(w);
    }
    return {
      total: allFillers.length,
      preview: uniqueWords.slice(0, 3).map((w) => `“${w}”`).join(', '),
    };
  }, [isCumulativeStream, cumulativeFillers, committedSegments, activePartial]);

  const pauseSummary = useMemo(() => {
    const allPauses = isCumulativeStream
      ? cumulativePauses
      : [
          ...committedSegments.flatMap((s) => s.pauses || []),
          ...(activePartial?.pauses || []),
        ];
    const stumbles = allPauses.filter((p) => (p.pause_type || p.type) === 'stumble_pause');
    const rhetoricals = allPauses.filter((p) => (p.pause_type || p.type) === 'rhetorical_pause');
    const lastStumble = stumbles[stumbles.length - 1];
    return {
      stumbleCount: stumbles.length,
      rhetoricalCount: rhetoricals.length,
      lastDuration: lastStumble ? Number(lastStumble.duration_sec || 0).toFixed(1) : null,
    };
  }, [isCumulativeStream, cumulativePauses, committedSegments, activePartial]);

  const wpmState = classifyWpmStatus(metrics.rolling_wpm, metrics.is_fast_wpm);
  const pitchState = classifyPitchStatus(
    metrics.pitch_std_hz,
    metrics.pitch_status,
    metrics.is_monotone
  );

  const hasTranscriptContent =
    cumulativeWords.length > 0 ||
    Boolean(cumulativePartialText) ||
    committedSegments.length > 0 ||
    Boolean(activePartial?.text);

  const categoryTag =
    currentQuestion.category === 'tech_interview'
      ? 'Tech Interview • Studi Kasus'
      : currentQuestion.category === 'custom'
        ? 'Pertanyaan Kustom'
        : 'HR Behavioral • Metode STAR';

  const footerSilenceHint = !isAnswering
    ? 'Klik mikrofon di bawah untuk mulai'
    : metrics.vad_triggered_commit
      ? 'Buffer commit (≥0,7d)'
      : metrics.silence_duration_sec >= 0.2
        ? `Hening ${metrics.silence_duration_sec.toFixed(1)} detik`
        : 'Deteksi langsung detik ini';

  return (
    <div className="relative z-10 min-h-[100dvh] lg:h-[100dvh] w-full flex flex-col px-4 sm:px-6 pt-4 pb-24 max-w-7xl mx-auto gap-4">
      {/* Top Studio Status Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              stopAudioCapture();
              wsClientRef.current?.disconnect();
              onBackToSetup();
            }}
            aria-label="Kembali ke pilih soal"
            className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-surface/95 border border-primary/25 text-primary hover:bg-surface transition-colors cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          </button>
          <div className="inline-flex items-center rounded-full bg-surface/95 border border-primary/25 px-4 py-1.5">
            <BrandMark compact />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex items-center gap-2 rounded-full bg-surface/95 border border-primary/25 px-4 py-1.5"
            role="status"
          >
            <span
              className={cn(
                'inline-block w-2.5 h-2.5 rounded-full',
                isFinalizingReport
                  ? 'bg-accent-amber animate-pulse'
                  : isAnswering
                    ? 'bg-accent-crimson animate-pulse'
                    : 'bg-accent-emerald'
              )}
              aria-hidden="true"
            />
            <span className="font-label text-[12px] font-bold text-primary">
              {isFinalizingReport
                ? 'Menyusun rapor...'
                : isAnswering
                  ? mode === 'mock'
                    ? 'Simulasi'
                    : 'Merekam'
                  : 'Siaga'}
            </span>
            <span className="font-mono text-[12px] font-bold text-primary tabular-nums pl-2 border-l border-primary/20">
              {formatClock(questionElapsedSec)}
            </span>
          </div>

          <button
            type="button"
            aria-expanded={panelOpen}
            onClick={() => setPanelOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-full bg-surface/95 border border-primary/25 px-4 py-1.5 font-label text-[12px] font-bold text-primary hover:bg-surface transition-colors cursor-pointer"
          >
            {panelOpen ? (
              <PanelRightClose className="w-4 h-4" aria-hidden="true" />
            ) : (
              <PanelRightOpen className="w-4 h-4" aria-hidden="true" />
            )}
            <span>{panelOpen ? 'Tutup Panel' : 'Buka Panel'}</span>
          </button>
        </div>
      </header>

      {/* Compact Conditional Notices (Offline fallback / Mock preset / asr_is_mock) */}
      {mode === 'live' && wsError && (
        <div className="shrink-0 flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-[16px] bg-surface border-2 border-accent-crimson px-4 py-3 text-[13px]">
          <div className="flex items-start gap-2.5 text-primary">
            <WifiOff className="w-4 h-4 text-accent-crimson shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <span className="font-bold">Backend Lokal Belum Terjangkau — </span>
              <span className="opacity-85">{wsError}</span>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Button
              variant="subtle"
              size="sm"
              onClick={() => wsClientRef.current?.connect({ mode: 'live' })}
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Coba Lagi</span>
            </Button>
            <Button variant="primary" size="sm" onClick={() => handleSwitchMode('mock')}>
              <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Mode Simulasi</span>
            </Button>
          </div>
        </div>
      )}

      {mode === 'live' && backendAsrIsMock && !wsError && (
        <div className="shrink-0 flex flex-wrap items-center justify-between gap-2 rounded-[16px] bg-surface/95 border border-primary/30 px-4 py-2.5 text-[12px] text-primary">
          <div className="flex items-center gap-2">
            <Cpu className="w-4 h-4 text-accent-amber shrink-0" aria-hidden="true" />
            <span>
              <strong>Backend memakai MockASREngine</strong> (<code>asr_is_mock: true</code>) —
              Stream A akustik berjalan nyata, transkrip sementara menampilkan token{' '}
              <code>[mock]</code>.
            </span>
          </div>
        </div>
      )}

      {mode === 'mock' && (
        <div className="shrink-0 flex flex-wrap items-center justify-between gap-2 rounded-[16px] bg-surface/95 border border-primary/25 px-4 py-2 text-[12px]">
          <div className="flex flex-wrap items-center gap-2">
            <Sparkles className="w-4 h-4 text-accent-emerald" aria-hidden="true" />
            <span className="font-bold text-primary">Mode Simulasi:</span>
            {DEMO_SCENARIOS.map((sc) => (
              <button
                key={sc.id}
                type="button"
                disabled={isAnswering}
                onClick={() => {
                  setDemoScenario(sc.id);
                  if (wsClientRef.current) wsClientRef.current.demoScenario = sc.id;
                }}
                className={cn(
                  'rounded-full px-3 py-1 font-label text-[11px] font-bold transition-colors cursor-pointer disabled:opacity-50',
                  demoScenario === sc.id
                    ? 'bg-primary text-on-primary'
                    : 'bg-background/25 text-primary border border-primary/25 hover:bg-background/40'
                )}
              >
                {sc.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => handleSwitchMode('live')}
            className="font-label text-[12px] font-bold text-primary underline underline-offset-4 cursor-pointer"
          >
            Kembali ke Live Backend
          </button>
        </div>
      )}

      {micNotice && (
        <div className="shrink-0 rounded-[14px] bg-surface border border-accent-crimson/50 px-4 py-2 text-[12px] font-bold text-accent-crimson">
          {micNotice}
        </div>
      )}

      {/* Center Stage + Collapsible Right Panel (Fills Remaining 100dvh Cleanly) */}
      <main className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        {/* Center Stage */}
        <section
          className={cn(
            'flex flex-col gap-4 min-h-0',
            panelOpen ? 'lg:col-span-8' : 'lg:col-span-12'
          )}
        >
          {/* Active Question Card */}
          <article className="shrink-0 rounded-[20px] bg-surface border-2 border-primary/30 p-5 md:p-6 flex flex-col gap-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center rounded-full bg-primary text-on-primary px-3 py-1 font-mono text-[12px] font-bold tabular-nums">
                Pertanyaan {currentIndex + 1} dari {questions.length}
              </span>
              <span className="font-label text-[12px] font-bold text-on-surface/75">
                {categoryTag}
              </span>
            </div>
            <h1 className="font-display text-[20px] leading-[28px] md:text-[24px] md:leading-[32px] font-bold text-primary text-balance">
              “{currentQuestion.question_text}”
            </h1>
          </article>

          {/* Live Verbatim Transcript Card (Internally Scrollable inside 100dvh) */}
          <article className="flex-1 min-h-[240px] rounded-[20px] bg-surface border border-primary/25 p-5 md:p-6 flex flex-col justify-between gap-4 overflow-hidden">
            <header className="flex items-center justify-between gap-3 border-b border-primary/15 pb-3 shrink-0">
              <div className="flex items-center gap-2">
                <Captions className="w-5 h-5 text-primary shrink-0" aria-hidden="true" />
                <h2 className="font-headline text-[18px] leading-[26px] font-bold text-on-surface">
                  Transkrip Verbatim Langsung
                </h2>
              </div>
              <span className="font-label text-[12px] font-bold text-accent-emerald">
                {mode === 'mock'
                  ? 'Mode Simulasi'
                  : `ASR Aktif • ${activeAsrModel === 'auto' ? 'Otomatis' : activeAsrModel}`}
              </span>
            </header>

            <div className="flex-1 min-h-0 overflow-y-auto pr-1 font-body text-[16px] md:text-[17px] leading-[30px] text-primary text-pretty">
              {!hasTranscriptContent ? (
                <div className="h-full min-h-[140px] flex flex-col items-center justify-center text-center text-on-surface/75 gap-2">
                  <Mic className="w-6 h-6 text-primary/60" aria-hidden="true" />
                  <p className="text-[14px] max-w-md">
                    {isAnswering
                      ? 'Mendengarkan suara Anda... Transkrip verbatim dan sorotan kata pengisi akan tampil di sini.'
                      : 'Tekan tombol mikrofon di bawah untuk mulai menjawab pertanyaan ini.'}
                  </p>
                </div>
              ) : isCumulativeStream ? (
                <div>
                  <p>
                    {renderAnnotatedTokens({
                      words: cumulativeWords,
                      fillers: cumulativeFillers,
                      pauses: cumulativePauses,
                      isPartial: false,
                    })}
                    {cumulativePartialText && (
                      <span className="ml-1.5 italic text-primary/65">
                        {cumulativePartialText}
                      </span>
                    )}
                    {isAnswering && (
                      <span className="ml-1.5 inline-block h-4 w-1.5 animate-pulse bg-primary align-middle" />
                    )}
                  </p>
                  <div ref={transcriptEndRef} />
                </div>
              ) : (
                <div className="space-y-3">
                  {committedSegments.map((seg) => (
                    <p key={seg.id}>
                      {renderAnnotatedTokens({
                        words: seg.words,
                        text: seg.text,
                        fillers: seg.fillers,
                        pauses: seg.pauses,
                        isPartial: false,
                      })}
                    </p>
                  ))}
                  {activePartial?.text && (
                    <p className="italic text-primary/70">
                      {renderAnnotatedTokens({
                        words: activePartial.words,
                        text: activePartial.text,
                        fillers: activePartial.fillers,
                        pauses: activePartial.pauses,
                        isPartial: true,
                      })}
                      <span className="ml-1.5 inline-block h-4 w-1.5 animate-pulse bg-primary align-middle" />
                    </p>
                  )}
                  <div ref={transcriptEndRef} />
                </div>
              )}
            </div>

            <footer className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-primary/15 shrink-0">
              <div className="flex flex-wrap items-center gap-4">
                <span className="inline-flex items-center gap-1.5 font-body text-[12px] text-on-surface/80">
                  <span className="w-2.5 h-2.5 rounded-[4px] bg-accent-crimson inline-block" />
                  Kata pengisi (filler)
                </span>
                <span className="inline-flex items-center gap-1.5 font-body text-[12px] text-on-surface/80">
                  <span className="w-2.5 h-2.5 rounded-[4px] bg-accent-amber inline-block" />
                  Jeda ragu (&gt; 0,6d)
                </span>
              </div>
              <span className="font-label text-[12px] font-bold text-on-surface/75 tabular-nums">
                {footerSilenceHint}
              </span>
            </footer>
          </article>
        </section>

        {/* Collapsible Right Panel: Performa Langsung (Exact 4 Cards + Active Warnings when triggered) */}
        {panelOpen && (
          <aside
            aria-label="Panel Performa Langsung"
            className="lg:col-span-4 rounded-[20px] bg-surface border border-primary/25 p-5 flex flex-col justify-between gap-4 min-h-0 overflow-y-auto"
          >
            <div className="flex flex-col gap-3.5">
              <header className="flex items-center justify-between gap-2 border-b border-primary/15 pb-3">
                <h2 className="font-headline text-[18px] leading-[26px] font-bold text-on-surface">
                  Performa Langsung
                </h2>
                <Activity className="w-5 h-5 text-primary shrink-0" aria-hidden="true" />
              </header>

              {/* Active Warnings (only appears when triggered) */}
              {activeWarnings.length > 0 && (
                <div className="rounded-[14px] bg-primary text-on-primary p-3 flex flex-col gap-1.5">
                  {activeWarnings.slice(0, 2).map((w, idx) => (
                    <div key={`${w}_${idx}`} className="flex items-start gap-2 text-[12px] leading-[18px]">
                      <AlertTriangle
                        className="w-3.5 h-3.5 text-warm-cream shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                      <span>{w}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="grid grid-cols-2 lg:grid-cols-1 gap-3">
                {/* 1. Rolling WPM */}
                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3.5 flex flex-col gap-1">
                  <span className="font-label text-[12px] font-bold text-on-surface/80">
                    Tempo Bicara (Rolling WPM)
                  </span>
                  <div className="flex items-center justify-between gap-2 min-w-0">
                    <span className="font-mono text-[22px] leading-[28px] font-bold text-primary tabular-nums">
                      {metrics.rolling_wpm > 0 ? `${Math.round(metrics.rolling_wpm)} WPM` : '-- WPM'}
                    </span>
                    <span
                      className={cn(
                        'font-label text-[12px] font-bold truncate',
                        wpmState.tone === 'emerald'
                          ? 'text-accent-emerald'
                          : wpmState.tone === 'rose'
                            ? 'text-accent-crimson'
                            : wpmState.tone === 'amber'
                              ? 'text-accent-amber'
                              : 'text-on-surface/70'
                      )}
                    >
                      {wpmState.label}
                    </span>
                  </div>
                </div>

                {/* 2. Filler Words */}
                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3.5 flex flex-col gap-1">
                  <span className="font-label text-[12px] font-bold text-on-surface/80">
                    Kata Pengisi (Filler Words)
                  </span>
                  <div className="flex items-center justify-between gap-2 min-w-0">
                    <span
                      className={cn(
                        'font-mono text-[22px] leading-[28px] font-bold tabular-nums',
                        fillerSummary.total > 0 ? 'text-accent-crimson' : 'text-accent-emerald'
                      )}
                    >
                      {fillerSummary.total} kata
                    </span>
                    <span className="font-body text-[12px] text-on-surface/80 truncate">
                      {fillerSummary.preview || 'Bersih'}
                    </span>
                  </div>
                </div>

                {/* 3. Status Jeda */}
                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3.5 flex flex-col gap-1">
                  <span className="font-label text-[12px] font-bold text-on-surface/80">
                    Status Jeda (Pause)
                  </span>
                  <div className="flex items-center justify-between gap-2 min-w-0">
                    <span
                      className={cn(
                        'font-mono text-[22px] leading-[28px] font-bold tabular-nums',
                        pauseSummary.stumbleCount > 0 ? 'text-accent-amber' : 'text-primary'
                      )}
                    >
                      {pauseSummary.stumbleCount} Jeda
                    </span>
                    <span className="font-body text-[12px] text-on-surface/80 truncate tabular-nums">
                      {pauseSummary.lastDuration
                        ? `${pauseSummary.lastDuration} detik`
                        : `${pauseSummary.rhetoricalCount} retoris`}
                    </span>
                  </div>
                </div>

                {/* 4. Dinamika Intonasi */}
                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3.5 flex flex-col gap-1">
                  <span className="font-label text-[12px] font-bold text-on-surface/80">
                    Dinamika Intonasi (Tone)
                  </span>
                  <div className="flex items-center justify-between gap-2 min-w-0">
                    <span
                      className={cn(
                        'font-headline text-[18px] leading-[26px] font-bold truncate',
                        pitchState.isMonotone
                          ? 'text-accent-amber'
                          : pitchState.tone === 'emerald'
                            ? 'text-accent-emerald'
                            : 'text-primary'
                      )}
                    >
                      {pitchState.label}
                    </span>
                    <span className="font-body text-[12px] text-on-surface/80 tabular-nums shrink-0">
                      {metrics.pitch_std_hz !== null && metrics.pitch_std_hz > 0
                        ? `σ ${metrics.pitch_std_hz.toFixed(1)} Hz`
                        : 'Variasi F0'}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            <p className="font-body text-[12px] leading-[19px] text-on-surface/80 pt-3 border-t border-primary/15 text-pretty">
              <strong>Tips:</strong>{' '}
              {currentQuestion.tips ||
                'Tarik napas sejenak sebelum menjawab kalimat teknis agar kata pengisi berkurang.'}
            </p>
          </aside>
        )}
      </main>

      {/* Floating Bottom Control Dock */}
      <div className="fixed bottom-4 inset-x-0 z-40 px-4 flex justify-center pointer-events-none">
        <nav
          aria-label="Kontrol Perekaman"
          className="pointer-events-auto rounded-full bg-surface/95 border-2 border-primary/30 backdrop-blur-md px-4 md:px-6 py-2 flex items-center gap-3 md:gap-6"
        >
          {/* Left: Lanjut Soal / Selesai */}
          <button
            type="button"
            disabled={isFinalizingReport}
            onClick={handleFinishQuestionOrAdvance}
            className="inline-flex items-center gap-2 rounded-full bg-background/25 border border-primary/25 px-4 py-2.5 font-label text-[12px] md:text-[14px] font-bold text-primary hover:bg-background/40 transition-colors cursor-pointer disabled:opacity-45"
          >
            <SkipForward className="w-4 h-4" aria-hidden="true" />
            <span>
              {isFinalizingReport
                ? 'Menyusun...'
                : isLastQuestion
                  ? 'Lihat Rapor'
                  : 'Lanjut Soal'}
            </span>
          </button>

          {/* Center: Main Mic Button with Pulse Ring */}
          <div className="relative flex items-center justify-center">
            {isAnswering && (
              <span
                className="mic-ring absolute inset-0 rounded-full border-2 border-primary pointer-events-none"
                aria-hidden="true"
              />
            )}
            <button
              type="button"
              onClick={handleToggleMainMic}
              disabled={isStarting || isFinalizingReport}
              aria-label={isAnswering ? 'Berhenti merekam jawaban' : 'Mulai merekam jawaban'}
              aria-pressed={isAnswering}
              className={cn(
                'relative inline-flex items-center justify-center w-14 h-14 rounded-full transition-colors duration-150 active:scale-95 cursor-pointer disabled:opacity-50',
                isAnswering
                  ? 'bg-primary text-on-primary hover:bg-primary/90'
                  : 'bg-primary text-on-primary hover:bg-primary/90'
              )}
            >
              {isAnswering ? (
                <Mic className="w-6 h-6" aria-hidden="true" />
              ) : (
                <MicOff className="w-6 h-6 opacity-90" aria-hidden="true" />
              )}
            </button>
          </div>

          {/* Right: Akhiri Sesi */}
          <button
            type="button"
            disabled={isFinalizingReport}
            onClick={handleEndSessionEarly}
            className="inline-flex items-center gap-2 rounded-full bg-accent-crimson text-on-accent-crimson px-4 py-2.5 font-label text-[12px] md:text-[14px] font-bold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-45"
          >
            <PhoneOff className="w-4 h-4" aria-hidden="true" />
            <span>Akhiri Sesi</span>
          </button>
        </nav>
      </div>
    </div>
  );
}
