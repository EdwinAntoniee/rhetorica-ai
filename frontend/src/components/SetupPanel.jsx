import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  AudioLines,
  Check,
  Eye,
  Mic,
  MicOff,
  Paperclip,
  Play,
  Shuffle,
  Terminal,
  Upload,
  Users,
  X,
} from 'lucide-react';
import questionsBank from '../../../data/questions_id.json';
import { Badge, BrandMark, Button } from '@/components/ui/primitives';
import { cn } from '@/lib/utils';

const COUNT_OPTIONS = [
  { value: 3, label: '3 Soal', minutes: 5 },
  { value: 5, label: '5 Soal', minutes: 8 },
  { value: 10, label: '10 Soal', minutes: 15 },
];

const CATEGORIES = [
  {
    id: 'hr_behavioral',
    title: 'HR Behavioral',
    desc: 'Metode STAR untuk kepemimpinan, kolaborasi tim, dan penyelesaian konflik.',
    icon: Users,
  },
  {
    id: 'tech_interview',
    title: 'Tech Interview',
    desc: 'Penjelasan arsitektur sistem, optimasi performa, dan studi kasus teknis.',
    icon: Terminal,
  },
  {
    id: 'custom_only',
    title: 'Input Soal Sendiri',
    desc: 'Unggah berkas .txt / .json atau ketik daftar pertanyaan wawancara Anda sendiri.',
    icon: Upload,
  },
];

function parseUploadedQuestions(filename, rawText) {
  const lower = filename.toLowerCase();

  if (lower.endsWith('.json')) {
    const parsed = JSON.parse(rawText);
    let extracted = [];

    if (Array.isArray(parsed)) {
      extracted = parsed.map((item) =>
        typeof item === 'string' ? item : item?.question_text || item?.question || ''
      );
    } else if (parsed && typeof parsed === 'object') {
      const combined = [
        ...(Array.isArray(parsed.hr_behavioral) ? parsed.hr_behavioral : []),
        ...(Array.isArray(parsed.tech_interview) ? parsed.tech_interview : []),
        ...(Array.isArray(parsed.questions) ? parsed.questions : []),
      ];
      extracted = combined.map((item) =>
        typeof item === 'string' ? item : item?.question_text || item?.question || ''
      );
    }

    return extracted.map((t) => String(t).trim()).filter(Boolean);
  }

  return rawText
    .split(/\r?\n/)
    .map((line) => line.replace(/^\d+[\.\)]\s*/, '').trim())
    .filter(Boolean);
}

export default function SetupPanel({ initialConfig, onBack, onStartSession }) {
  const hrQuestions = questionsBank?.hr_behavioral || [];
  const techQuestions = questionsBank?.tech_interview || [];

  const [category, setCategory] = useState(initialConfig?.category || 'hr_behavioral');
  const [questionCount, setQuestionCount] = useState(
    COUNT_OPTIONS.some((o) => o.value === initialConfig?.questionCount)
      ? initialConfig.questionCount
      : 5
  );
  const [shuffleSeed, setShuffleSeed] = useState(0);
  const [customText, setCustomText] = useState(() =>
    (initialConfig?.customQuestions || []).map((q) => q.question_text || '').join('\n')
  );
  const [uploadNotice, setUploadNotice] = useState(null);
  const [previewOpen, setPreviewOpen] = useState(false);

  // Real Web Audio API Mic Check state
  const [micActive, setMicActive] = useState(false);
  const [micVerified, setMicVerified] = useState(false);
  const [micError, setMicError] = useState('');
  const [micDb, setMicDb] = useState(-60);
  const [activeBars, setActiveBars] = useState(0);

  const micStreamRef = useRef(null);
  const audioCtxRef = useRef(null);
  const rafRef = useRef(null);
  const fileInputRef = useRef(null);

  const customQuestions = useMemo(() => {
    const lines = customText
      .split(/\r?\n/)
      .map((line) => line.replace(/^\d+[\.\)]\s*/, '').trim())
      .filter(Boolean);
    return lines.map((text, idx) => ({
      id: `custom_${idx + 1}`,
      category: 'custom',
      question_text: text,
      tips: 'Jawab dengan struktur jelas (konteks, aksi konkret, dan hasil terukur).',
    }));
  }, [customText]);

  const activeBank = useMemo(() => {
    if (category === 'custom_only') return customQuestions;
    const base = category === 'tech_interview' ? [...techQuestions] : [...hrQuestions];
    if (shuffleSeed === 0) return base;
    const copy = [...base];
    let s = shuffleSeed * 9301 + 49297;
    for (let i = copy.length - 1; i > 0; i--) {
      s = (s * 9301 + 49297) % 233280;
      const j = s % (i + 1);
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  }, [category, customQuestions, hrQuestions, techQuestions, shuffleSeed]);

  const sessionQuestions = useMemo(() => {
    if (category === 'custom_only') {
      return customQuestions.slice(0, Math.max(questionCount, customQuestions.length));
    }
    return activeBank.slice(0, questionCount);
  }, [activeBank, category, customQuestions, questionCount]);

  const stopMicCheck = () => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((track) => track.stop());
      micStreamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    setMicActive(false);
    setActiveBars(0);
    setMicDb(-60);
  };

  useEffect(() => {
    return () => stopMicCheck();
  }, []);

  useEffect(() => {
    if (!previewOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') setPreviewOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [previewOpen]);

  const handleToggleMicCheck = async () => {
    if (micActive) {
      stopMicCheck();
      return;
    }
    setMicError('');

    if (!navigator.mediaDevices?.getUserMedia) {
      setMicError('Browser tidak mendukung getUserMedia untuk uji mikrofon.');
      return;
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
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.78;
      source.connect(analyser);

      micStreamRef.current = stream;
      audioCtxRef.current = audioCtx;
      setMicActive(true);

      const data = new Float32Array(analyser.fftSize);
      const updateMeter = () => {
        analyser.getFloatTimeDomainData(data);
        let sumSq = 0;
        for (let i = 0; i < data.length; i++) {
          sumSq += data[i] * data[i];
        }
        const rms = Math.sqrt(sumSq / data.length);
        const db = rms > 0.0001 ? Math.max(-60, Math.min(0, 20 * Math.log10(rms))) : -60;
        setMicDb(db);

        const normalized = Math.max(0, Math.min(1, (db + 54) / 48));
        const bars = Math.round(normalized * 12);
        setActiveBars(bars);
        if (db > -40) {
          setMicVerified(true);
        }
        rafRef.current = requestAnimationFrame(updateMeter);
      };

      rafRef.current = requestAnimationFrame(updateMeter);
    } catch (err) {
      stopMicCheck();
      setMicError(
        err?.name === 'NotAllowedError'
          ? 'Izin mikrofon ditolak browser. Aktifkan izin mikrofon lalu coba lagi.'
          : `Gagal mengakses mikrofon: ${err?.message || 'Perangkat tidak ditemukan'}`
      );
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const raw = await file.text();
      const parsed = parseUploadedQuestions(file.name, raw);
      if (parsed.length === 0) {
        setUploadNotice({ ok: false, text: 'Tidak ada pertanyaan valid yang ditemukan di berkas.' });
      } else {
        setCustomText((prev) => [prev.trim(), ...parsed].filter(Boolean).join('\n'));
        setUploadNotice({
          ok: true,
          text: `${parsed.length} pertanyaan berhasil dimuat dari ${file.name}.`,
        });
      }
    } catch {
      setUploadNotice({ ok: false, text: 'Format .txt atau .json tidak valid.' });
    } finally {
      e.target.value = '';
    }
  };

  const handleLaunch = () => {
    if (sessionQuestions.length === 0) return;
    stopMicCheck();

    const categoryLabel =
      category === 'hr_behavioral'
        ? 'HR Behavioral'
        : category === 'tech_interview'
          ? 'Tech Interview'
          : 'Input Soal Sendiri';

    onStartSession({
      category,
      categoryLabel,
      questionCount: sessionQuestions.length,
      customQuestions,
      questions: sessionQuestions,
      modelType: 'auto',
      mode: 'live',
      demoScenario: 'fast_fillers',
      autoWaveformInMock: false,
      micVerified,
    });
  };

  const estimatedMinutes =
    category === 'custom_only'
      ? Math.max(2, Math.round(sessionQuestions.length * 1.5))
      : COUNT_OPTIONS.find((o) => o.value === questionCount)?.minutes || 8;

  const micStatus = micError
    ? { text: micError, color: 'text-accent-crimson' }
    : micActive
      ? micDb > -5
        ? { text: 'Suara terlalu keras — sedikit menjauh dari mikrofon', color: 'text-accent-crimson' }
        : micDb >= -38
          ? { text: 'Suara terbaca jelas — siap digunakan', color: 'text-accent-emerald' }
          : { text: 'Mendengarkan... coba ucapkan satu kalimat pendek', color: 'text-accent-amber' }
      : micVerified
        ? { text: 'Mikrofon terverifikasi — siap digunakan', color: 'text-accent-emerald' }
        : { text: 'Klik “Uji Mikrofon” untuk memastikan level suara optimal', color: 'text-on-surface/80' };

  const activeCategoryLabel =
    CATEGORIES.find((c) => c.id === category)?.title || 'HR Behavioral';

  return (
    <div className="relative z-10 min-h-[100dvh] w-full flex flex-col justify-between px-4 sm:px-6 py-4 md:py-6 max-w-6xl mx-auto gap-4">
      {/* Compact Task Flow Header */}
      <header className="flex items-center justify-between gap-3">
        <Button
          variant="surface"
          size="sm"
          onClick={() => {
            stopMicCheck();
            onBack();
          }}
          className="bg-surface/95 px-4 py-2 text-[13px]"
        >
          <ArrowLeft className="w-4 h-4" aria-hidden="true" />
          <span>Kembali</span>
        </Button>

        <div className="inline-flex items-center rounded-full bg-surface/95 border border-primary/25 px-4 py-1.5">
          <BrandMark compact />
        </div>

        <Badge variant="neutral" className="hidden sm:inline-flex">
          Tanpa Login • Instan
        </Badge>
      </header>

      {/* Centered Single-Screen Setup Workspace */}
      <main className="my-auto py-1 flex flex-col gap-4 md:gap-5">
        <div className="text-center flex flex-col items-center gap-1.5">
          <h1 className="font-display text-[26px] leading-[34px] md:text-[36px] md:leading-[44px] font-bold tracking-[-0.5px] text-primary text-balance">
            Siapkan Sesi Wawancara Anda
          </h1>
          <p className="font-body text-[14px] md:text-[15px] leading-[23px] text-primary max-w-prose text-pretty">
            Pilih kategori pertanyaan, atur jumlah soal, dan pastikan mikrofon menangkap suara
            dengan jernih.
          </p>
        </div>

        {/* 1. Pemilihan Tipe Soal (3 Kartu Kategori) */}
        <section
          aria-label="Pemilihan Tipe Soal"
          className="grid grid-cols-1 md:grid-cols-3 gap-4 items-stretch"
        >
          {CATEGORIES.map((cat) => {
            const Icon = cat.icon;
            const active = category === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                aria-pressed={active}
                onClick={() => setCategory(cat.id)}
                className={cn(
                  'h-full text-left rounded-[20px] p-5 flex flex-col justify-between gap-4 transition-all duration-150 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary',
                  active
                    ? 'bg-surface border-2 border-primary'
                    : 'bg-surface/90 border border-primary/25 hover:bg-surface hover:border-primary/60'
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <span
                    className={cn(
                      'inline-flex items-center justify-center w-10 h-10 rounded-full transition-colors',
                      active
                        ? 'bg-primary text-on-primary'
                        : 'bg-background/30 text-primary'
                    )}
                  >
                    <Icon className="w-5 h-5" aria-hidden="true" />
                  </span>
                  {active && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-primary text-on-primary px-2.5 py-0.5 font-label text-[12px] font-bold">
                      <Check className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Dipilih</span>
                    </span>
                  )}
                </div>

                <div className="flex flex-col gap-1">
                  <h2 className="font-headline text-[18px] leading-[26px] font-bold text-on-surface">
                    {cat.title}
                  </h2>
                  <p className="font-body text-[13px] leading-[20px] text-on-surface/80 text-pretty">
                    {cat.desc}
                  </p>
                </div>
              </button>
            );
          })}
        </section>

        {/* Custom Question Drawer (only visible when Input Soal Sendiri is active) */}
        {category === 'custom_only' && (
          <section className="rounded-[20px] bg-surface border border-primary/25 p-4 flex flex-col gap-2">
            <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-3">
              <div className="flex-1 w-full">
                <label
                  htmlFor="custom-questions-textarea"
                  className="block font-label text-[12px] font-bold text-primary mb-1.5"
                >
                  Ketik pertanyaan (pisahkan per baris) atau unggah .txt / .json
                </label>
                <textarea
                  id="custom-questions-textarea"
                  rows={2}
                  value={customText}
                  onChange={(e) => setCustomText(e.target.value)}
                  className="w-full rounded-[14px] bg-background/20 border border-primary/25 text-primary placeholder:text-primary/60 font-body text-[13px] px-3.5 py-2 focus:border-primary focus:outline-none"
                  placeholder="Contoh: Ceritakan pencapaian terbesar Anda selama kuliah tingkat akhir."
                />
              </div>

              <div className="shrink-0 flex items-center gap-2">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".txt,.json"
                  onChange={handleFileUpload}
                  className="sr-only"
                />
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Paperclip className="w-4 h-4" aria-hidden="true" />
                  <span>Unggah .txt / .json</span>
                </Button>
              </div>
            </div>

            {uploadNotice && (
              <p
                className={cn(
                  'font-label text-[12px] font-bold',
                  uploadNotice.ok ? 'text-accent-emerald' : 'text-accent-crimson'
                )}
              >
                {uploadNotice.text}
              </p>
            )}
          </section>
        )}

        {/* 2 & 3. Jumlah Soal + Modal Lihat Soal & Uji Mikrofon Minimalis */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
          {/* Left 5 cols: Jumlah Pertanyaan & See Question */}
          <article className="lg:col-span-5 rounded-[20px] bg-surface border border-primary/25 p-5 flex flex-col justify-between gap-4">
            <div className="flex flex-col gap-1">
              <h2 className="font-headline text-[18px] leading-[26px] font-bold text-on-surface">
                Jumlah Pertanyaan
              </h2>
              <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                Pilih durasi latihan dan intip daftar soal sebelum mulai.
              </p>
            </div>

            <div className="flex items-center gap-2">
              {COUNT_OPTIONS.map((opt) => {
                const active = questionCount === opt.value && category !== 'custom_only';
                return (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={category === 'custom_only'}
                    aria-pressed={active}
                    onClick={() => setQuestionCount(opt.value)}
                    className={cn(
                      'flex-1 rounded-full py-2.5 font-mono text-[13px] font-bold tabular-nums transition-colors duration-150 cursor-pointer disabled:opacity-45',
                      active
                        ? 'bg-primary text-on-primary'
                        : 'bg-background/25 border border-primary/25 text-primary hover:bg-background/40'
                    )}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-primary/15">
              <span className="font-body text-[13px] text-on-surface/80 tabular-nums">
                {sessionQuestions.length > 0
                  ? `${sessionQuestions.length} soal • ~${estimatedMinutes} menit`
                  : 'Tambahkan minimal 1 soal'}
              </span>

              <div className="flex items-center gap-2">
                {category !== 'custom_only' && (
                  <button
                    type="button"
                    onClick={() => setShuffleSeed((s) => s + 1)}
                    title="Acak urutan pertanyaan"
                    aria-label="Acak urutan pertanyaan"
                    className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-background/25 border border-primary/30 text-primary hover:bg-background/40 transition-colors duration-150 cursor-pointer"
                  >
                    <Shuffle className="w-4 h-4" aria-hidden="true" />
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setPreviewOpen(true)}
                  disabled={sessionQuestions.length === 0}
                  className="inline-flex items-center gap-1.5 rounded-full bg-background/30 border border-primary/35 px-4 py-2 font-label text-[12px] font-bold text-primary hover:bg-background/45 transition-colors duration-150 cursor-pointer disabled:opacity-45"
                >
                  <Eye className="w-4 h-4" aria-hidden="true" />
                  <span>Lihat Soal</span>
                </button>
              </div>
            </div>
          </article>

          {/* Right 7 cols: Uji Mikrofon (Super Clean, No ASR Model Picker!) */}
          <article className="lg:col-span-7 rounded-[20px] bg-surface border border-primary/25 p-5 flex flex-col justify-between gap-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="font-headline text-[18px] leading-[26px] font-bold text-on-surface">
                  Uji Mikrofon
                </h2>
                <p className={cn('font-body text-[13px] leading-[20px] mt-0.5', micStatus.color)}>
                  {micStatus.text}
                </p>
              </div>

              <Button
                variant={micActive ? 'crimson' : 'primary'}
                size="sm"
                onClick={handleToggleMicCheck}
                className="shrink-0"
              >
                {micActive ? (
                  <>
                    <MicOff className="w-4 h-4" aria-hidden="true" />
                    <span>Hentikan Uji</span>
                  </>
                ) : (
                  <>
                    <Mic className="w-4 h-4" aria-hidden="true" />
                    <span>Uji Mikrofon</span>
                  </>
                )}
              </Button>
            </div>

            {/* Real 12-Bar Live Audio Level Meter */}
            <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex items-center gap-4">
              <AudioLines className="w-5 h-5 text-primary shrink-0" aria-hidden="true" />
              <div
                className="flex-1 grid grid-cols-12 gap-1.5 h-7 items-end"
                aria-label="Indikator level suara mikrofon"
              >
                {Array.from({ length: 12 }, (_, idx) => {
                  const isLit = micActive && idx < activeBars;
                  const heights = [
                    'h-2',
                    'h-2.5',
                    'h-3.5',
                    'h-4',
                    'h-5',
                    'h-6',
                    'h-7',
                    'h-6',
                    'h-5',
                    'h-4',
                    'h-3.5',
                    'h-3',
                  ];
                  const barTone = !isLit
                    ? 'bg-primary/20'
                    : idx >= 10
                      ? 'bg-accent-crimson'
                      : idx >= 8
                        ? 'bg-accent-amber'
                        : 'bg-accent-emerald';
                  return (
                    <span
                      key={idx}
                      className={cn(
                        'rounded-full transition-colors duration-75',
                        heights[idx],
                        barTone
                      )}
                    />
                  );
                })}
              </div>
              <span className="font-mono text-[12px] font-bold text-primary tabular-nums min-w-[54px] text-right">
                {micActive ? `${Math.round(micDb)} dB` : '-- dB'}
              </span>
            </div>

            <div className="flex items-center justify-between gap-2 pt-2 border-t border-primary/15 text-[12px] text-on-surface/80">
              <span>Format stream: 16 kHz Mono PCM (250 ms)</span>
              <span className="font-bold text-primary">Engine ASR: Otomatis</span>
            </div>
          </article>
        </section>
      </main>

      {/* Primary Action Footer */}
      <footer className="flex flex-col items-center gap-2 pt-1">
        {category === 'custom_only' && sessionQuestions.length === 0 && (
          <p className="inline-flex items-center gap-1.5 font-label text-[12px] font-bold text-primary">
            <AlertCircle className="w-4 h-4 text-accent-crimson" aria-hidden="true" />
            <span>Isi minimal 1 pertanyaan kustom terlebih dahulu.</span>
          </p>
        )}
        <Button
          variant="primary"
          size="lg"
          onClick={handleLaunch}
          disabled={sessionQuestions.length === 0}
          className="px-8 py-3.5"
        >
          <Play className="w-4 h-4 fill-current" aria-hidden="true" />
          <span>Mulai Wawancara</span>
        </Button>
      </footer>

      {/* Pop-up Modal: Daftar Pertanyaan Terpilih (max-h-[85dvh]) */}
      {previewOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="modal-title"
          onClick={(e) => {
            if (e.target === e.currentTarget) setPreviewOpen(false);
          }}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-primary/50 backdrop-blur-md"
        >
          <div className="w-full max-w-2xl rounded-[28px] bg-surface border-2 border-primary p-6 md:p-8 flex flex-col gap-5 max-h-[85dvh] overflow-hidden">
            <header className="flex items-start justify-between gap-4 border-b border-primary/20 pb-4 shrink-0">
              <div>
                <h2
                  id="modal-title"
                  className="font-headline text-[22px] md:text-[26px] leading-[32px] font-bold text-primary"
                >
                  Daftar Pertanyaan Terpilih
                </h2>
                <p className="font-body text-[13px] text-on-surface/80 mt-0.5">
                  Kategori {activeCategoryLabel} • {sessionQuestions.length} Pertanyaan
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewOpen(false)}
                aria-label="Tutup pratinjau soal"
                className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-background/25 border border-primary/25 text-primary hover:bg-background/40 transition-colors cursor-pointer shrink-0"
              >
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </header>

            <ol className="flex-1 overflow-y-auto flex flex-col gap-2.5 pr-1">
              {sessionQuestions.map((q, idx) => (
                <li
                  key={q.id || idx}
                  className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex items-start gap-3.5"
                >
                  <span className="font-mono text-[14px] font-bold text-primary tabular-nums shrink-0 mt-0.5">
                    {String(idx + 1).padStart(2, '0')}
                  </span>
                  <div className="space-y-1">
                    <p className="font-body text-[14px] leading-[22px] text-primary">
                      {q.question_text}
                    </p>
                    {q.tips && (
                      <p className="font-body text-[12px] leading-[18px] text-on-surface/75">
                        Tips: {q.tips}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ol>

            <footer className="flex items-center justify-between gap-3 pt-3 border-t border-primary/20 shrink-0">
              {category !== 'custom_only' ? (
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={() => setShuffleSeed((s) => s + 1)}
                >
                  <Shuffle className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Acak Urutan</span>
                </Button>
              ) : (
                <span />
              )}
              <Button variant="primary" size="md" onClick={() => setPreviewOpen(false)}>
                Tutup Pratinjau
              </Button>
            </footer>
          </div>
        </div>
      )}
    </div>
  );
}
