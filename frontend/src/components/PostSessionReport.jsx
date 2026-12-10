import React, { useMemo } from 'react';
import {
  Activity,
  ArrowDown,
  BarChart3,
  ChevronDown,
  Download,
  FileText,
  Gauge,
  RotateCcw,
  Timer,
} from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Badge, BrandMark, Button } from '@/components/ui/primitives';
import { buildDisplayTokens } from '@/lib/rhetoricMetrics';
import { cn } from '@/lib/utils';

function formatPauseReason(reason = '') {
  const map = {
    long_pause_with_filler_or_mid_phrase: 'Jeda >0,6d di tengah frasa / dekat filler',
    long_pause_exceeding_0_6s: 'Jeda melebihi ambang 0,6 detik',
    'long_pause_exceeding_0.6s': 'Jeda melebihi ambang 0,6 detik',
    clause_boundary_or_deliberate_pause: 'Jeda terukur pada batas klausa',
    measured_pause_within_bounds: 'Jeda retoris alami dalam rentang aman',
  };
  return map[reason] || reason || 'Tercatat oleh Stream A VAD';
}

function RhetoricRadialGauge({ score, noSpeech = false }) {
  const isUnavailable = noSpeech || score === null || score === undefined;
  const clamped = isUnavailable ? 0 : Math.max(0, Math.min(100, Number(score) || 0));
  const radius = 66;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (clamped / 100) * circumference;

  const ringClass = isUnavailable
    ? 'text-primary/25'
    : clamped >= 80
      ? 'text-accent-emerald'
      : clamped >= 60
        ? 'text-accent-amber'
        : 'text-accent-crimson';

  return (
    <div
      className="relative w-44 h-44 flex items-center justify-center"
      role="img"
      aria-label={
        isUnavailable
          ? 'Belum ada skor karena tidak ada ucapan terdeteksi'
          : `Skor retorika ${clamped} dari 100`
      }
    >
      <svg viewBox="0 0 160 160" className="w-full h-full -rotate-90" aria-hidden="true">
        <circle
          cx="80"
          cy="80"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="12"
          className="text-primary/15"
        />
        <circle
          cx="80"
          cy="80"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          className={cn('transition-all duration-700 ease-out', ringClass)}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono text-[38px] md:text-[46px] leading-none font-bold text-primary tabular-nums">
          {isUnavailable ? '--' : clamped}
        </span>
        <span className="font-label text-[12px] font-bold text-on-surface/75 mt-1">
          {isUnavailable ? 'Belum Ada Suara' : 'dari 100'}
        </span>
      </div>
    </div>
  );
}

function AnnotatedTranscript({ words = [], transcript = '', fillers = [], pauses = [] }) {
  const tokens = useMemo(
    () => buildDisplayTokens({ words, transcript, fillersDetected: fillers }),
    [words, transcript, fillers]
  );

  const visiblePauses = pauses.filter((p) => {
    const pType = p.pause_type || p.type;
    return pType === 'stumble_pause' || pType === 'rhetorical_pause';
  });

  if (tokens.length === 0) {
    return (
      <p className="font-body text-[14px] italic text-on-surface/70">
        Tidak ada transkrip yang terekam pada pertanyaan ini.
      </p>
    );
  }

  return (
    <p className="font-body text-[15px] leading-[26px] text-primary">
      “
      {tokens.map((tok, idx) => {
        if (tok.type === 'filler') {
          return (
            <mark
              key={idx}
              className="mx-0.5 inline-flex items-center rounded-[6px] bg-accent-crimson/20 text-primary border border-accent-crimson/45 px-2 py-0.5 font-label text-[12px] font-bold"
            >
              {tok.text}
            </mark>
          );
        }
        return <React.Fragment key={idx}>{tok.text}</React.Fragment>;
      })}
      {visiblePauses.map((p, idx) => {
        const isStumble = (p.pause_type || p.type) === 'stumble_pause';
        return (
          <span
            key={`p_${idx}`}
            className={cn(
              'mx-1 inline-flex items-center rounded-[6px] border px-2 py-0.5 font-mono text-[12px] font-bold tabular-nums',
              isStumble
                ? 'bg-accent-amber/20 text-primary border-accent-amber/45'
                : 'bg-background/25 text-primary border-primary/25'
            )}
          >
            [{isStumble ? 'Jeda' : 'Napas'} {Number(p.duration_sec || 0).toFixed(1)}d]
          </span>
        );
      })}
      ”
    </p>
  );
}

export default function PostSessionReport({ report, onStartNewPractice, onBackHome }) {
  if (!report) {
    return (
      <div className="relative z-10 min-h-[100dvh] flex items-center justify-center p-6">
        <div className="max-w-md w-full rounded-[28px] bg-surface border-2 border-primary/30 p-8 text-center flex flex-col items-center gap-4">
          <h1 className="font-headline text-[22px] font-bold text-primary">
            Belum Ada Rapor Sesi
          </h1>
          <p className="font-body text-[14px] text-on-surface/80">
            Selesaikan satu sesi wawancara untuk melihat evaluasi retorika Anda di sini.
          </p>
          <Button variant="primary" size="md" onClick={onStartNewPractice}>
            Mulai Latihan Baru
          </Button>
        </div>
      </div>
    );
  }

  const {
    sessionId,
    modelType,
    categoryLabel,
    noSpeech = false,
    rhetoricScore,
    gradeInfo,
    scoreBreakdown = [],
    interpretations = {},
    summary = {},
    fillerDistribution = [],
    pauseEvents = [],
    timeline = [],
    questions = [],
  } = report;

  const totalPauses = (summary.rhetoricalPauseCount || 0) + (summary.stumblePauseCount || 0);
  const rhetoricalPct =
    totalPauses > 0 ? Math.round(((summary.rhetoricalPauseCount || 0) / totalPauses) * 100) : 100;
  const stumblePct = totalPauses > 0 ? 100 - rhetoricalPct : 0;
  const monotonePct = ((Number(summary.monotoneFrameRatio) || 0) * 100).toFixed(1);

  const avgWpm = Number(summary.averageRollingWpm || summary.avgWpm || 0);
  const overallWpm = Number(summary.overallWpm || 0);
  const wpmMarkerPct = Math.max(4, Math.min(96, ((avgWpm - 80) / 130) * 100));
  const maxFillerCount = fillerDistribution[0]?.count || 1;
  const topFillerWord = fillerDistribution[0]?.word || null;

  const handlePrintPdf = () => window.print();

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(report, null, 2)], {
      type: 'application/json;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `rhetorica-rapor-${sessionId || 'sesi'}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <main className="relative z-10 text-on-background font-body">
      {/* 1. True 100dvh First Fold: Skor Retorika Keseluruhan */}
      <section className="min-h-[100dvh] w-full flex flex-col justify-between px-4 sm:px-6 py-5 max-w-6xl mx-auto gap-6">
        <header className="no-print flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={onBackHome}
            className="inline-flex items-center rounded-full bg-surface/95 border border-primary/25 px-4 py-1.5 hover:bg-surface transition-colors cursor-pointer"
          >
            <BrandMark compact />
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="neutral">
              {categoryLabel} • {summary.totalQuestions || questions.length} Soal
            </Badge>
            <Badge variant="navy">
              ASR: {!modelType || modelType === 'auto' ? 'Otomatis' : modelType}
            </Badge>
          </div>
        </header>

        {/* Centered Radial Gauge + 4-KPI Summary Card */}
        <div className="my-auto flex flex-col items-center gap-4">
          <article className="w-full max-w-4xl rounded-[28px] bg-surface border-2 border-primary/30 p-6 md:p-8 grid grid-cols-1 md:grid-cols-12 gap-6 md:gap-8 items-center print-surface print-break-avoid">
            {/* Left 5 cols: Radial Gauge */}
            <div className="md:col-span-5 flex flex-col items-center text-center gap-4 md:border-r md:border-primary/15 md:pr-6">
              <RhetoricRadialGauge score={rhetoricScore} noSpeech={noSpeech} />
              <div className="flex flex-col gap-1">
                <h1 className="font-display text-[22px] md:text-[26px] leading-[32px] font-bold text-primary text-balance">
                  Skor Retorika Keseluruhan
                </h1>
                <span
                  className={cn(
                    'font-label text-[12px] font-bold',
                    noSpeech
                      ? 'text-accent-amber'
                      : rhetoricScore >= 80
                        ? 'text-accent-emerald'
                        : rhetoricScore >= 60
                          ? 'text-accent-amber'
                          : 'text-accent-crimson'
                  )}
                >
                  Kategori: {gradeInfo?.grade || 'Cukup Baik'}
                </span>
              </div>
            </div>

            {/* Right 7 cols: Ringkasan Singkat + 4 KPI Mini-Cards */}
            <div className="md:col-span-7 flex flex-col gap-4 text-left">
              <div className="flex flex-col gap-1">
                <h2 className="font-headline text-[19px] leading-[28px] font-bold text-primary">
                  Ringkasan Singkat Sesi
                </h2>
                <p className="font-body text-[14px] md:text-[15px] leading-[24px] text-primary text-pretty">
                  {interpretations.score || gradeInfo?.summary}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3 flex flex-col gap-0.5">
                  <span className="font-label text-[12px] font-bold text-on-surface/75">
                    Tempo Bicara
                  </span>
                  <span className="font-mono text-[15px] font-bold text-primary tabular-nums">
                    {avgWpm > 0 ? `${Math.round(avgWpm)} WPM` : '-- WPM'}
                  </span>
                  <span className="font-body text-[12px] text-accent-emerald tabular-nums">
                    Overall {Math.round(overallWpm)} WPM
                  </span>
                </div>

                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3 flex flex-col gap-0.5">
                  <span className="font-label text-[12px] font-bold text-on-surface/75">
                    Filler Words
                  </span>
                  <span
                    className={cn(
                      'font-mono text-[15px] font-bold tabular-nums',
                      (summary.totalFillers || 0) > 0 ? 'text-accent-crimson' : 'text-accent-emerald'
                    )}
                  >
                    {summary.totalFillers || 0} kata
                  </span>
                  <span className="font-body text-[12px] text-on-surface/80 truncate">
                    {topFillerWord ? `Dominan “${topFillerWord}”` : 'Bersih dari filler'}
                  </span>
                </div>

                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3 flex flex-col gap-0.5">
                  <span className="font-label text-[12px] font-bold text-on-surface/75">
                    Jeda Ragu
                  </span>
                  <span className="font-mono text-[15px] font-bold text-accent-amber tabular-nums">
                    {summary.stumblePauseCount || 0} kejadian
                  </span>
                  <span className="font-body text-[12px] text-on-surface/80 tabular-nums">
                    Rasio {Number(summary.stumbleToRhetoricalRatio || 0).toFixed(2)}
                  </span>
                </div>

                <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3 flex flex-col gap-0.5">
                  <span className="font-label text-[12px] font-bold text-on-surface/75">
                    Intonasi
                  </span>
                  <span
                    className={cn(
                      'font-mono text-[15px] font-bold',
                      summary.pitchStatus === 'monotone'
                        ? 'text-accent-amber'
                        : 'text-accent-emerald'
                    )}
                  >
                    {summary.pitchStatus === 'monotone' ? 'Monoton' : 'Dinamis'}
                  </span>
                  <span className="font-body text-[12px] text-on-surface/80 tabular-nums">
                    Monoton {monotonePct}%
                  </span>
                </div>
              </div>
            </div>
          </article>

          {noSpeech && (
            <div className="no-print w-full max-w-4xl rounded-[20px] bg-surface border-2 border-accent-amber px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <p className="font-body text-[13px] text-primary">
                <strong>Tidak Ada Ucapan Terdeteksi:</strong> Skor ditampilkan sebagai{' '}
                <strong>--</strong> (bukan 100) karena belum ada kata yang berhasil ditranskripsi.
              </p>
              <Button variant="primary" size="sm" onClick={onStartNewPractice} className="shrink-0">
                <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Coba Jawab Lagi</span>
              </Button>
            </div>
          )}
        </div>

        {/* Bottom Scroll Indicator */}
        <div className="no-print flex justify-center">
          <a
            href="#rincian-evaluasi"
            className="inline-flex items-center gap-2 rounded-full bg-surface border border-primary/30 px-5 py-2.5 font-label text-[12px] md:text-[13px] font-bold text-primary hover:bg-surface/90 transition-colors"
          >
            <ArrowDown className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>Klik atau scroll ke bawah untuk melihat rincian aspek evaluasi</span>
          </a>
        </div>
      </section>

      <div className="no-print max-w-7xl mx-auto px-6">
        <hr className="border-t-2 border-warm-cream/70" />
      </div>

      {/* 2. Below-the-Fold Bento Grid Rincian Evaluasi */}
      <section
        id="rincian-evaluasi"
        className="py-16 px-4 sm:px-6 max-w-7xl mx-auto flex flex-col gap-8"
      >
        <div className="flex flex-col gap-1.5 max-w-2xl">
          <h2 className="font-display text-[26px] leading-[34px] md:text-[38px] md:leading-[48px] font-bold tracking-[-0.5px] text-primary text-balance">
            Rincian Aspek Evaluasi
          </h2>
          <p className="font-body text-[15px] leading-[25px] text-primary text-pretty">
            Analisis menyeluruh dari {summary.totalWords || 0} kata verbatim pada seluruh jawaban
            wawancara Anda.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
          {/* Bento 1: Distribusi Filler Words */}
          <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-5 print-surface print-break-avoid">
            <header className="flex items-start justify-between gap-4">
              <div>
                <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                  Distribusi Filler Words
                </h3>
                <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                  Total {summary.totalFillers || 0} kata pengisi terkonfirmasi sepanjang sesi
                </p>
              </div>
              <BarChart3 className="w-6 h-6 text-accent-crimson shrink-0" aria-hidden="true" />
            </header>

            {fillerDistribution.length > 0 ? (
              <div className="flex flex-col gap-3">
                {fillerDistribution.slice(0, 5).map((item, idx) => {
                  const widthPct = Math.max(12, Math.round((item.count / maxFillerCount) * 100));
                  const barTone =
                    idx === 0
                      ? 'bg-accent-crimson'
                      : idx === 1
                        ? 'bg-accent-amber'
                        : 'bg-primary';
                  return (
                    <div key={item.word} className="flex flex-col gap-1">
                      <div className="flex justify-between font-body text-[13px] text-primary">
                        <span>
                          “{item.word}”{' '}
                          <span className="text-[11px] opacity-70">({item.category})</span>
                        </span>
                        <span className="font-mono font-bold tabular-nums">{item.count} kali</span>
                      </div>
                      <div className="h-2.5 w-full rounded-full bg-background/25 overflow-hidden">
                        <div
                          className={cn('h-full rounded-full', barTone)}
                          style={{ width: `${widthPct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 text-[13px] text-accent-emerald font-bold">
                Sangat bersih — tidak ada filler word terkonfirmasi pada sesi ini.
              </div>
            )}

            <p className="font-body text-[12.5px] leading-[19px] text-on-surface/85 pt-3 border-t border-primary/15">
              {interpretations.fillers}
            </p>
          </article>

          {/* Bento 2: Analisis Tempo (WPM) */}
          <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-5 print-surface print-break-avoid">
            <header className="flex items-start justify-between gap-4">
              <div>
                <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                  Analisis Tempo (WPM)
                </h3>
                <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                  Perbandingan Rolling WPM vs Overall WPM terhadap zona ideal
                </p>
              </div>
              <Gauge className="w-6 h-6 text-primary shrink-0" aria-hidden="true" />
            </header>

            <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-3">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-mono text-[24px] leading-[32px] font-bold text-primary tabular-nums">
                  {avgWpm > 0 ? `${avgWpm.toFixed(1)} WPM` : '-- WPM'}
                </span>
                <span className="font-label text-[12px] font-bold text-accent-emerald tabular-nums">
                  Overall: {overallWpm.toFixed(1)} WPM
                </span>
              </div>

              <div className="relative h-3 rounded-full bg-surface border border-primary/20 overflow-hidden">
                <div
                  className="absolute inset-y-0 bg-accent-emerald/35"
                  style={{ left: '38%', width: '24%' }}
                />
                {avgWpm > 0 && (
                  <div
                    className="absolute top-0 bottom-0 w-2.5 -ml-1 rounded-full bg-primary"
                    style={{ left: `${wpmMarkerPct}%` }}
                  />
                )}
              </div>

              <div className="flex justify-between font-mono text-[11px] font-bold text-on-surface/75 tabular-nums">
                <span>110 Pelan</span>
                <span className="text-accent-emerald">130–160 Ideal</span>
                <span className="text-accent-crimson">&gt;165 Cepat</span>
              </div>
            </div>

            <p className="font-body text-[12.5px] leading-[19px] text-on-surface/85 pt-3 border-t border-primary/15">
              {interpretations.wpm}
            </p>
          </article>

          {/* Bento 3: Rasio Jeda (Pause Analysis + Chronological Events) */}
          <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-5 print-surface print-break-avoid">
            <header className="flex items-start justify-between gap-4">
              <div>
                <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                  Rasio Jeda (Pause Analysis)
                </h3>
                <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                  Jeda bernapas alami vs jeda ragu (&gt; 0,6 detik)
                </p>
              </div>
              <Timer className="w-6 h-6 text-accent-amber shrink-0" aria-hidden="true" />
            </header>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-1">
                <span className="font-label text-[12px] font-bold text-on-surface/80">
                  Jeda Alami
                </span>
                <span className="font-mono text-[24px] leading-[30px] font-bold text-accent-emerald tabular-nums">
                  {rhetoricalPct}%
                </span>
                <span className="font-body text-[12px] text-on-surface/75 tabular-nums">
                  {summary.rhetoricalPauseCount || 0} jeda retoris
                </span>
              </div>
              <div className="rounded-[14px] bg-background/25 border border-primary/20 p-4 flex flex-col gap-1">
                <span className="font-label text-[12px] font-bold text-on-surface/80">
                  Jeda Ragu
                </span>
                <span className="font-mono text-[24px] leading-[30px] font-bold text-accent-amber tabular-nums">
                  {stumblePct}%
                </span>
                <span className="font-body text-[12px] text-on-surface/75 tabular-nums">
                  {summary.stumblePauseCount || 0} kejadian (&gt;0,6d)
                </span>
              </div>
            </div>

            {pauseEvents.length > 0 && (
              <div className="max-h-32 overflow-y-auto rounded-[12px] bg-background/15 border border-primary/15 divide-y divide-primary/15 text-[12px]">
                {pauseEvents.slice(0, 8).map((ev, idx) => (
                  <div
                    key={`${ev.questionIndex}_${ev.start_sec}_${idx}`}
                    className="px-3 py-1.5 flex items-center justify-between gap-2"
                  >
                    <span className="truncate text-primary">
                      <strong>Q{ev.questionIndex || 1}</strong> · {formatPauseReason(ev.reason)}
                    </span>
                    <span
                      className={cn(
                        'font-mono font-bold tabular-nums shrink-0',
                        ev.pause_type === 'stumble_pause'
                          ? 'text-accent-amber'
                          : 'text-accent-emerald'
                      )}
                    >
                      {Number(ev.start_sec).toFixed(1)}–{Number(ev.end_sec).toFixed(1)}d (
                      {Number(ev.duration_sec).toFixed(1)}d)
                    </span>
                  </div>
                ))}
              </div>
            )}

            <p className="font-body text-[12.5px] leading-[19px] text-on-surface/85 pt-3 border-t border-primary/15">
              {interpretations.pauses}
            </p>
          </article>

          {/* Bento 4: Dinamika Intonasi (Real Recharts LineChart) */}
          <article className="h-full rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col justify-between gap-5 print-surface print-break-avoid">
            <header className="flex items-start justify-between gap-4">
              <div>
                <h3 className="font-headline text-[19px] leading-[28px] font-bold text-on-surface">
                  Dinamika Intonasi (Tone/Pitch)
                </h3>
                <p className="font-body text-[13px] leading-[20px] text-on-surface/80">
                  Tren variasi nada σ F0 (Hz) • ambang monoton &lt; 15 Hz
                </p>
              </div>
              <Activity className="w-6 h-6 text-accent-emerald shrink-0" aria-hidden="true" />
            </header>

            <div className="rounded-[14px] bg-background/25 border border-primary/20 p-3 flex flex-col gap-2">
              {timeline.length >= 2 ? (
                <div className="h-36 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={timeline} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(19,27,43,0.15)" />
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 10, fill: '#131B2B' }}
                        tickLine={false}
                        interval="preserveStartEnd"
                      />
                      <YAxis tick={{ fontSize: 10, fill: '#131B2B' }} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#CFEAE0',
                          borderColor: '#131B2B',
                          borderRadius: 12,
                          fontSize: 12,
                          color: '#131B2B',
                        }}
                      />
                      <ReferenceLine y={15} stroke="#7C3F00" strokeDasharray="4 4" />
                      <Line
                        type="monotone"
                        dataKey="pitch_std_hz"
                        name="σ F0 (Hz)"
                        stroke="#0E4D42"
                        strokeWidth={2.5}
                        dot={{ r: 3, fill: '#131B2B' }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="h-24 flex items-center justify-center text-[13px] text-on-surface/75">
                  Belum cukup titik data pitch untuk menampilkan grafik kontur.
                </div>
              )}

              <div className="flex items-center justify-between text-[12px] pt-1">
                <span className="text-on-surface/80 tabular-nums">
                  Rasio monoton: <strong>{monotonePct}%</strong>
                </span>
                <span
                  className={cn(
                    'font-label font-bold',
                    summary.pitchStatus === 'monotone'
                      ? 'text-accent-amber'
                      : 'text-accent-emerald'
                  )}
                >
                  Status: {summary.pitchStatus === 'monotone' ? 'Monoton' : 'Dinamis'}
                </span>
              </div>
            </div>

            <p className="font-body text-[12.5px] leading-[19px] text-on-surface/85 pt-3 border-t border-primary/15">
              {interpretations.prosody}
            </p>
          </article>

          {/* Bento 5: Rincian Penalti Skor Retorika Role 3 (35 / 25 / 20 / 20) */}
          {scoreBreakdown.length > 0 && (
            <article className="md:col-span-2 rounded-[20px] bg-surface border border-primary/25 p-6 flex flex-col gap-4 print-surface print-break-avoid">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-primary/15 pb-3">
                <div>
                  <h3 className="font-headline text-[19px] font-bold text-on-surface">
                    Rincian Penilaian Skor Retorika (Rubrik 35 / 25 / 20 / 20)
                  </h3>
                  <p className="font-body text-[13px] text-on-surface/80">
                    Skor dasar 100 dikurangi penalti maks: Filler 35 · Stumble 25 · Monoton 20 · WPM
                    Cepat 20
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {scoreBreakdown.map((item) => (
                  <div
                    key={item.key}
                    className="rounded-[14px] bg-background/25 border border-primary/20 p-3.5 flex flex-col justify-between gap-2"
                  >
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="font-label text-[12px] font-bold text-primary">
                        {item.label}
                      </span>
                      <span className="font-mono text-[12px] font-bold text-accent-crimson tabular-nums">
                        -{item.deduction}
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-surface border border-primary/15 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-primary"
                        style={{ width: `${item.score}%` }}
                      />
                    </div>
                    <p className="font-body text-[11.5px] leading-[17px] text-on-surface/80">
                      {item.detail}
                    </p>
                  </div>
                ))}
              </div>
            </article>
          )}

          {/* Bento 6: Transkrip Evaluasi Per Pertanyaan (Full Width) */}
          <article className="md:col-span-2 rounded-[20px] bg-surface border border-primary/25 p-6 md:p-8 flex flex-col gap-6 print-surface">
            <header className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-primary/15 pb-5">
              <div>
                <h3 className="font-headline text-[19px] md:text-[22px] font-bold text-on-surface">
                  Transkrip Evaluasi Per Pertanyaan
                </h3>
                <p className="font-body text-[13px] text-on-surface/80 mt-0.5">
                  Klik setiap pertanyaan untuk meninjau sorotan kata pengisi dan jeda ragu.
                </p>
              </div>

              <div className="no-print flex flex-wrap items-center gap-2">
                <Button variant="primary" size="sm" onClick={handlePrintPdf}>
                  <FileText className="w-4 h-4" aria-hidden="true" />
                  <span>Unduh Rapor PDF</span>
                </Button>
                <Button variant="subtle" size="sm" onClick={handleExportJson}>
                  <Download className="w-4 h-4" aria-hidden="true" />
                  <span>Export JSON</span>
                </Button>
                <Button variant="subtle" size="sm" onClick={onStartNewPractice}>
                  <RotateCcw className="w-4 h-4" aria-hidden="true" />
                  <span>Latihan Ulang</span>
                </Button>
              </div>
            </header>

            <div className="flex flex-col gap-3">
              {questions.map((q, idx) => (
                <details
                  key={q.questionId || idx}
                  open={idx === 0}
                  className="rounded-[14px] bg-background/20 border border-primary/20 overflow-hidden print-break-avoid"
                >
                  <summary className="flex items-center justify-between gap-4 p-4 cursor-pointer select-none hover:bg-background/30 transition-colors">
                    <div className="flex items-center gap-3.5">
                      <span className="font-mono text-[14px] font-bold text-primary tabular-nums shrink-0">
                        {String(q.questionIndex || idx + 1).padStart(2, '0')}
                      </span>
                      <span className="font-headline text-[15px] md:text-[17px] font-bold text-primary text-balance">
                        {q.questionText}
                      </span>
                    </div>
                    <ChevronDown
                      className="accordion-chevron w-5 h-5 text-primary transition-transform duration-150 shrink-0"
                      aria-hidden="true"
                    />
                  </summary>

                  <div className="print-expand px-4 pb-4 pt-3 border-t border-primary/15 flex flex-col gap-3">
                    <AnnotatedTranscript
                      words={q.words}
                      transcript={q.transcript}
                      fillers={q.fillers}
                      pauses={q.pauses}
                    />
                    <div className="flex flex-wrap items-center gap-4 font-label text-[12px] font-bold text-accent-emerald tabular-nums">
                      <span>{q.wordCount || 0} kata</span>
                      <span>Durasi {Math.round(q.durationSec || 0)}d</span>
                      <span>WPM {Math.round(q.avgWpm || q.overallWpm || 0)}</span>
                      <span className="text-accent-crimson">
                        Filler {(q.nonLexicalCount || 0) + (q.lexicalCount || 0)}
                      </span>
                      <span className="text-accent-amber">
                        Jeda ragu {q.stumblePauseCount || 0}
                      </span>
                    </div>
                  </div>
                </details>
              ))}
            </div>
          </article>
        </div>
      </section>
    </main>
  );
}
