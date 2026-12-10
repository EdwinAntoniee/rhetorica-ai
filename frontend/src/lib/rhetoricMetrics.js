/**
 * Pure domain helpers for Rhetorica AI — aligned with Role 3 (Stream A/aggregator.py)
 * while maintaining full compatibility with Master Prompt payloads.
 *
 * - Context-aware transcript token rendering (`words[]` priority, regex fallback)
 * - Exact Role 3 deduction-based Rhetoric Score (0-100):
 *     100 - min(35, fillers * 3.5)
 *         - min(25, stumble_pauses * 5.0)
 *         - min(20, monotone_frame_ratio * 35.0)
 *         - min(20, max(0, avg_wpm - 165) * 0.5)
 * - 5 official Indonesian interpretation helpers mirroring aggregator.py
 * - Full consumption of backend `build_final_report()` + client-side aggregation
 */

export const STORAGE_KEYS = {
  CONFIG: 'rhetorica_ai_session_config_v1',
  REPORT: 'rhetorica_ai_last_report_v1',
};

export const SCORE_CAPS = {
  filler: 35,
  stumble: 25,
  monotone: 20,
  fastWpm: 20,
};

const FAST_WPM_THRESHOLD = 165.0;

function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/**
 * Fallback tokenizer when payload only provides a raw transcript string (Master Prompt format).
 */
export function buildHighlightedTokens(transcript, fillersDetected = []) {
  if (!transcript) return [];
  if (!fillersDetected || fillersDetected.length === 0) {
    return [{ type: 'text', text: transcript }];
  }

  const categoryByPhrase = new Map();
  for (const filler of fillersDetected) {
    const raw = filler?.word || filler?.raw_word || filler?.canonical;
    if (!raw) continue;
    const normalized = String(raw).trim().toLowerCase().replace(/^[^\w]+|[^\w]+$/g, '');
    if (!normalized) continue;
    if (!categoryByPhrase.has(normalized)) {
      categoryByPhrase.set(normalized, filler.category || 'non_lexical');
    }
  }

  const phrases = Array.from(categoryByPhrase.keys()).sort((a, b) => b.length - a.length);
  if (phrases.length === 0) {
    return [{ type: 'text', text: transcript }];
  }

  const pattern = new RegExp(`\\b(${phrases.map(escapeRegex).join('|')})\\b`, 'gi');
  const tokens = [];
  let lastIndex = 0;

  for (const match of transcript.matchAll(pattern)) {
    const matchIndex = match.index ?? 0;
    if (matchIndex > lastIndex) {
      tokens.push({ type: 'text', text: transcript.slice(lastIndex, matchIndex) });
    }
    const matchedText = match[0];
    tokens.push({
      type: 'filler',
      text: matchedText,
      category: categoryByPhrase.get(matchedText.toLowerCase()) || 'non_lexical',
    });
    lastIndex = matchIndex + matchedText.length;
  }

  if (lastIndex < transcript.length) {
    tokens.push({ type: 'text', text: transcript.slice(lastIndex) });
  }

  return tokens;
}

/**
 * Context-aware token builder:
 * - Primary: consumes Role 3 `words[]` directly (`is_filler`, `filler_category`, `filler_canonical`)
 *   so safe patterns like "Saya pernah jadi ketua HIMTI" NEVER get false-positive highlights.
 * - Fallback: regex highlighting over `transcript` string if `words[]` is absent.
 */
export function buildDisplayTokens({ words = [], transcript = '', fillersDetected = [] }) {
  if (Array.isArray(words) && words.length > 0) {
    const tokens = [];
    words.forEach((w, idx) => {
      if (idx > 0) {
        tokens.push({ type: 'text', text: ' ' });
      }
      if (w.is_filler) {
        tokens.push({
          type: 'filler',
          text: w.word,
          canonical: w.filler_canonical || w.word,
          category: w.filler_category === 'lexical' ? 'lexical' : 'non_lexical',
          startSec: w.start_sec,
          endSec: w.end_sec,
        });
      } else {
        tokens.push({
          type: 'text',
          text: w.word,
        });
      }
    });
    return tokens;
  }

  return buildHighlightedTokens(transcript, fillersDetected);
}

/**
 * Live WPM zone classification:
 * - Ideal green: 130–160 WPM
 * - Warning amber: 110–129 WPM (pelan), <110 WPM (lambat), 161–165 WPM (mendekati batas)
 * - Alert rose/terracotta: >165 WPM or backend `is_fast_wpm` flag
 */
export function classifyWpmStatus(wpm, isFastFlag = false) {
  if (!wpm || wpm <= 0) {
    return { status: 'idle', label: 'Menunggu Suara', tone: 'neutral' };
  }
  if (isFastFlag || wpm > 165) {
    return { status: 'too_fast', label: 'Terlalu Cepat', tone: 'rose' };
  }
  if (wpm > 160) {
    return { status: 'slightly_fast', label: 'Mendekati Batas', tone: 'amber' };
  }
  if (wpm >= 130) {
    return { status: 'optimal', label: 'Tempo Ideal', tone: 'emerald' };
  }
  if (wpm >= 110) {
    return { status: 'slightly_slow', label: 'Agak Pelan', tone: 'amber' };
  }
  return { status: 'slow', label: 'Cenderung Lambat', tone: 'amber' };
}

export function classifyPitchStatus(pitchStdHz, pitchStatusFromBackend, isMonotoneFlag = false) {
  if (
    isMonotoneFlag ||
    pitchStatusFromBackend === 'monotone' ||
    (typeof pitchStdHz === 'number' && pitchStdHz > 0 && pitchStdHz < 15)
  ) {
    return { isMonotone: true, label: 'Intonasi Monoton', tone: 'amber' };
  }
  if (
    pitchStatusFromBackend === 'unknown' ||
    ((pitchStdHz === null || pitchStdHz === undefined || pitchStdHz === 0) && !pitchStatusFromBackend)
  ) {
    return { isMonotone: false, label: 'Menunggu Sinyal', tone: 'neutral' };
  }
  return { isMonotone: false, label: 'Dinamis', tone: 'emerald' };
}

// =========================================================================
// Official Role 3 Indonesian Interpretation Helpers (mirroring aggregator.py)
// =========================================================================

export function interpretRhetoricScore(score) {
  if (score >= 85) {
    return 'Sangat mantap: tempo, jeda, intonasi, dan penggunaan filler sudah sangat terkendali.';
  }
  if (score >= 70) {
    return 'Cukup baik: penyampaian sudah jelas, masih ada sedikit filler atau jeda ragu yang bisa dirapikan.';
  }
  if (score >= 55) {
    return 'Perlu latihan: masih terasa hambatan pada tempo, jeda ragu, filler, atau variasi intonasi.';
  }
  return 'Perlu banyak latihan: penyampaian sering tersendat atau kurang variatif; fokuskan latihan bertahap.';
}

export function interpretWpm(wpm) {
  if (wpm < 110.0) {
    return 'Cenderung lambat (< 110 WPM): penyampaian cukup hati-hati, bisa terasa kurang mengalir bila terlalu pelan.';
  }
  if (wpm <= 165.0) {
    return 'Idealnya terkendali (110-165 WPM): tempo bicara berada di rentang wajar untuk wawancara/presentasi.';
  }
  return 'Terlalu cepat (> 165 WPM): berisiko terdengar terburu-buru dan menurunkan kejelasan artikulasi.';
}

export function interpretFillers(totalConfirmed) {
  if (totalConfirmed === 0) {
    return 'Sangat bersih (0 filler): tidak ada kata atau gumaman pengisi terkonfirmasi.';
  }
  if (totalConfirmed <= 3) {
    return 'Sesekali muncul (1-3 filler): masih cukup wajar untuk bicara spontan, perhatikan momen kemunculannya.';
  }
  if (totalConfirmed <= 7) {
    return 'Cukup sering (4-7 filler): biasakan jeda diam sejenak daripada mengisi dengan gumaman/kata pengisi.';
  }
  return 'Terlalu sering (>= 8 filler): cukup mengganggu ketegasan dan kelancaran penyampaian.';
}

export function interpretPauses(stumbleCount, ratio) {
  if (stumbleCount === 0) {
    return 'Sangat baik (0 stumble pause): tidak terdeteksi jeda ragu > 0.6s di tengah frasa atau dekat filler.';
  }
  if (ratio < 0.5) {
    return 'Dominan jeda retoris (rasio < 0.5): jeda terkontrol lebih banyak dibanding jeda ragu.';
  }
  if (ratio <= 1.0) {
    return 'Seimbang / perlu waspada (rasio 0.5-1.0): mulai ada jeda ragu di tengah kalimat yang perlu diperhatikan.';
  }
  return 'Jeda ragu dominan (rasio > 1.0): lebih banyak jeda ragu daripada jeda retoris; indikasi sering ragu menyusun kalimat.';
}

export function interpretMonotone(monotoneRatio) {
  if (monotoneRatio < 0.15) {
    return 'Intonasi bervariasi (< 0.15): variasi nada suara cukup hidup dan tidak datar.';
  }
  if (monotoneRatio <= 0.4) {
    return 'Agak datar di beberapa bagian (0.15-0.40): beri penekanan suara pada kata-kata penting.';
  }
  return 'Cenderung monoton (> 0.40): variasi nada rendah; latih naik-turun intonasi agar lebih menarik.';
}

export function getRhetoricGrade(score, customSummary = null, noSpeech = false) {
  if (noSpeech || score === null || score === undefined) {
    return {
      grade: 'Tidak Ada Ucapan',
      badgeVariant: 'amber',
      summary:
        customSummary ||
        'Tidak ada ucapan terdeteksi. Coba jawab lagi dengan suara yang lebih jelas dekat mikrofon.',
    };
  }
  const summary = customSummary || interpretRhetoricScore(score);
  if (score >= 85) {
    return { grade: 'Sangat Mantap', badgeVariant: 'emerald', summary };
  }
  if (score >= 70) {
    return { grade: 'Cukup Baik', badgeVariant: 'slate', summary };
  }
  if (score >= 55) {
    return { grade: 'Perlu Latihan', badgeVariant: 'amber', summary };
  }
  return { grade: 'Perlu Banyak Latihan', badgeVariant: 'rose', summary };
}

/**
 * Exact Role 3 Rhetoric Score Deduction Formula (Stream A/aggregator.py lines 770-776):
 *   score = 100.0
 *   score -= min(35.0, confirmed_fillers * 3.5)
 *   score -= min(25.0, stumble_pauses * 5.0)
 *   score -= min(20.0, monotone_frame_ratio * 35.0)
 *   if avg_wpm > 165.0: score -= min(20.0, (avg_wpm - 165.0) * 0.5)
 */
export function computeRhetoricScore({
  avgWpm = 0,
  totalFillers = 0,
  nonLexicalCount = 0,
  lexicalCount = 0,
  stumblePauseCount = 0,
  rhetoricalPauseCount = 0,
  monotoneFrameRatio = 0,
  avgPitchStdHz = 0,
}) {
  const confirmedFillers =
    totalFillers > 0 ? totalFillers : nonLexicalCount + lexicalCount;
  const clampedMonotone = Math.max(0, Math.min(1, Number(monotoneFrameRatio) || 0));

  const fillerDeduction = Math.min(SCORE_CAPS.filler, confirmedFillers * 3.5);
  const stumbleDeduction = Math.min(SCORE_CAPS.stumble, stumblePauseCount * 5.0);
  const monotoneDeduction = Math.min(SCORE_CAPS.monotone, clampedMonotone * 35.0);
  const fastWpmDeduction =
    avgWpm > FAST_WPM_THRESHOLD
      ? Math.min(SCORE_CAPS.fastWpm, (avgWpm - FAST_WPM_THRESHOLD) * 0.5)
      : 0.0;

  const rawScore =
    100.0 - fillerDeduction - stumbleDeduction - monotoneDeduction - fastWpmDeduction;
  const total = Math.max(0, Math.min(100, Math.round(rawScore)));

  const toPct = (deduction, cap) => Math.max(0, Math.min(100, Math.round(((cap - deduction) / cap) * 100)));

  return {
    total,
    deductions: {
      filler: Number(fillerDeduction.toFixed(1)),
      stumble: Number(stumbleDeduction.toFixed(1)),
      monotone: Number(monotoneDeduction.toFixed(1)),
      fastWpm: Number(fastWpmDeduction.toFixed(1)),
    },
    breakdown: [
      {
        key: 'filler',
        label: 'Kebersihan Filler Word',
        weightPct: SCORE_CAPS.filler,
        deduction: Number(fillerDeduction.toFixed(1)),
        score: toPct(fillerDeduction, SCORE_CAPS.filler),
        detail: `${confirmedFillers} filler terkonfirmasi (-${fillerDeduction.toFixed(1)} dari maks ${SCORE_CAPS.filler} poin)`,
      },
      {
        key: 'pause',
        label: 'Kelancaran Jeda (Stumble)',
        weightPct: SCORE_CAPS.stumble,
        deduction: Number(stumbleDeduction.toFixed(1)),
        score: toPct(stumbleDeduction, SCORE_CAPS.stumble),
        detail: `${stumblePauseCount} jeda gugup vs ${rhetoricalPauseCount} jeda retoris (-${stumbleDeduction.toFixed(1)} dari maks ${SCORE_CAPS.stumble} poin)`,
      },
      {
        key: 'pitch',
        label: 'Dinamika Intonasi (F0)',
        weightPct: SCORE_CAPS.monotone,
        deduction: Number(monotoneDeduction.toFixed(1)),
        score: toPct(monotoneDeduction, SCORE_CAPS.monotone),
        detail: `Rasio monoton ${(clampedMonotone * 100).toFixed(1)}%${avgPitchStdHz > 0 ? ` · σ F0 ${avgPitchStdHz.toFixed(1)} Hz` : ''} (-${monotoneDeduction.toFixed(1)} dari maks ${SCORE_CAPS.monotone} poin)`,
      },
      {
        key: 'wpm',
        label: 'Kontrol Tempo (WPM)',
        weightPct: SCORE_CAPS.fastWpm,
        deduction: Number(fastWpmDeduction.toFixed(1)),
        score: toPct(fastWpmDeduction, SCORE_CAPS.fastWpm),
        detail:
          avgWpm > 0
            ? `Rata-rata ${avgWpm.toFixed(1)} WPM (Ambang >165 WPM · -${fastWpmDeduction.toFixed(1)} poin)`
            : 'Belum ada data WPM',
      },
    ],
  };
}

/**
 * Aggregates per-question recordings + consumes full Role 3 `build_final_report()`
 * whenever provided by the backend (per-question or session-level).
 */
export function buildPostSessionReport({
  sessionId,
  modelType,
  mode,
  categoryLabel,
  startedAt,
  endedAt,
  questionRecords = [],
  backendSummary = null,
}) {
  const timeline = [];
  const fillerMap = new Map();
  const pauseEvents = [];

  let totalWords = 0;
  let totalNonLexical = 0;
  let totalLexical = 0;
  let totalStumble = 0;
  let totalRhetorical = 0;
  let totalDurationSec = 0;

  const wpmSamples = [];
  const pitchSamples = [];
  const latencySamples = [];
  let monotoneFrames = 0;
  let totalMetricFrames = 0;

  let elapsedCursor = 0;

  const normalizedQuestions = questionRecords.map((record, idx) => {
    const qBackend = record.backendReport || null;
    const wordsArr = Array.isArray(record.words) ? record.words : [];
    const transcript = (
      qBackend?.transcript ||
      record.fullTranscript ||
      wordsArr.map((w) => w.word).join(' ')
    ).trim();

    const wordCount =
      typeof qBackend?.total_words === 'number'
        ? qBackend.total_words
        : wordsArr.length > 0
          ? wordsArr.length
          : transcript
            ? transcript.split(/\s+/).filter(Boolean).length
            : 0;
    totalWords += wordCount;

    const durationSec = Math.max(
      Number(qBackend?.duration_sec) || Number(record.durationSec) || 0,
      1
    );
    totalDurationSec += durationSec;

    const fillers = record.fillers || [];
    const pauses = record.pauses || [];

    // Aggregate filler distribution (preferring canonical name matching Role 3 filler_summary.distribution)
    let qNonLexical = 0;
    let qLexical = 0;
    if (fillers.length > 0) {
      for (const f of fillers) {
        const key = String(f.canonical || f.word || f.raw_word || '').trim().toLowerCase();
        if (!key) continue;
        const cat = f.category === 'lexical' ? 'lexical' : 'non_lexical';
        if (cat === 'lexical') qLexical++;
        else qNonLexical++;

        const prev = fillerMap.get(key) || { word: key, category: cat, count: 0 };
        prev.count += 1;
        fillerMap.set(key, prev);
      }
    } else if (qBackend?.filler_summary?.distribution) {
      for (const [canonical, count] of Object.entries(qBackend.filler_summary.distribution)) {
        const n = Number(count) || 0;
        if (n <= 0) continue;
        const cat = ['um', 'umm', 'em', 'emm', 'ehm', 'eh', 'ah', 'hm', 'hmm', 'aa', 'ee', 'uu', 'mm'].includes(
          canonical.toLowerCase()
        )
          ? 'non_lexical'
          : 'lexical';
        if (cat === 'lexical') qLexical += n;
        else qNonLexical += n;

        const prev = fillerMap.get(canonical) || { word: canonical, category: cat, count: 0 };
        prev.count += n;
        fillerMap.set(canonical, prev);
      }
    }

    totalNonLexical += qNonLexical;
    totalLexical += qLexical;

    // Aggregate pauses & chronological pause_summary.events (ignoring short_pause < 0.3s)
    const rawPauseEvents =
      Array.isArray(qBackend?.pause_summary?.events) && qBackend.pause_summary.events.length > 0
        ? qBackend.pause_summary.events
        : pauses.filter((p) => {
            const pType = p.pause_type || p.type;
            return pType === 'stumble_pause' || pType === 'rhetorical_pause';
          });

    let qStumble = 0;
    let qRhetorical = 0;
    for (const p of rawPauseEvents) {
      const pType = p.pause_type || p.type || 'rhetorical_pause';
      if (pType === 'stumble_pause') qStumble += 1;
      else if (pType === 'rhetorical_pause') qRhetorical += 1;

      pauseEvents.push({
        questionIndex: idx + 1,
        pause_type: pType,
        start_sec: Number((p.start_sec ?? p.start ?? 0).toFixed(2)),
        end_sec: Number((p.end_sec ?? p.end ?? 0).toFixed(2)),
        duration_sec: Number((p.duration_sec ?? 0).toFixed(2)),
        reason: p.reason || (pType === 'stumble_pause' ? 'long_pause_exceeding_0.6s' : 'measured_pause_within_bounds'),
      });
    }

    if (typeof qBackend?.pause_summary?.stumble_pause_count === 'number') {
      qStumble = qBackend.pause_summary.stumble_pause_count;
    }
    if (typeof qBackend?.pause_summary?.rhetorical_pause_count === 'number') {
      qRhetorical = qBackend.pause_summary.rhetorical_pause_count;
    }

    totalStumble += qStumble;
    totalRhetorical += qRhetorical;

    const qTimeline = record.metricTimeline || [];
    let qWpmSum = 0;
    let qWpmCount = 0;
    let qPitchSum = 0;
    let qPitchCount = 0;

    for (const point of qTimeline) {
      const wpm = Number(point.rolling_wpm) || 0;
      const pitch = point.pitch_std_hz != null ? Number(point.pitch_std_hz) : 0;
      const latency = Number(point.latency_ms) || 0;

      totalMetricFrames += 1;
      if (point.is_monotone || point.pitch_status === 'monotone' || (pitch > 0 && pitch < 15)) {
        monotoneFrames += 1;
      }

      if (wpm > 0) {
        wpmSamples.push(wpm);
        qWpmSum += wpm;
        qWpmCount += 1;
      }
      if (pitch > 0) {
        pitchSamples.push(pitch);
        qPitchSum += pitch;
        qPitchCount += 1;
      }
      if (latency > 0) latencySamples.push(latency);

      timeline.push({
        label: `Q${idx + 1} · ${Math.round(point.timeSec || 0)}d`,
        sessionTimeSec: Math.round(elapsedCursor + (point.timeSec || 0)),
        questionIndex: idx + 1,
        rolling_wpm: Number(wpm.toFixed(1)),
        pitch_std_hz: Number(pitch.toFixed(1)),
        latency_ms: Math.round(latency),
      });
    }

    elapsedCursor += durationSec;

    return {
      questionIndex: idx + 1,
      questionId: record.question?.id || `q_${idx + 1}`,
      questionText: record.question?.question_text || '',
      category: record.question?.category || 'custom',
      durationSec: Number(durationSec.toFixed(2)),
      wordCount,
      transcript,
      words: wordsArr,
      segments: record.segments || [],
      fillers,
      pauses: rawPauseEvents,
      avgWpm:
        typeof qBackend?.average_rolling_wpm === 'number'
          ? Number(qBackend.average_rolling_wpm.toFixed(1))
          : qWpmCount > 0
            ? Number((qWpmSum / qWpmCount).toFixed(1))
            : 0,
      overallWpm:
        typeof qBackend?.overall_wpm === 'number'
          ? Number(qBackend.overall_wpm.toFixed(1))
          : Number(((wordCount / Math.max(durationSec, 1)) * 60).toFixed(1)),
      avgPitchStdHz: qPitchCount > 0 ? Number((qPitchSum / qPitchCount).toFixed(1)) : 0,
      nonLexicalCount: qNonLexical,
      lexicalCount: qLexical,
      stumblePauseCount: qStumble,
      rhetoricalPauseCount: qRhetorical,
      warningCount: (record.warningsHistory || []).length,
    };
  });

  // Prefer single-question backend report if session had 1 question and no separate session summary
  const effectiveBackend =
    backendSummary ||
    (questionRecords.length === 1 && questionRecords[0]?.backendReport
      ? questionRecords[0].backendReport
      : null);

  const avgRollingWpm =
    typeof effectiveBackend?.average_rolling_wpm === 'number'
      ? Number(effectiveBackend.average_rolling_wpm.toFixed(1))
      : wpmSamples.length > 0
        ? Number((wpmSamples.reduce((a, b) => a + b, 0) / wpmSamples.length).toFixed(1))
        : 0;

  const overallWpm =
    typeof effectiveBackend?.overall_wpm === 'number'
      ? Number(effectiveBackend.overall_wpm.toFixed(1))
      : totalDurationSec > 0
        ? Number(((totalWords / totalDurationSec) * 60).toFixed(1))
        : 0;

  const maxWpm = wpmSamples.length > 0 ? Math.round(Math.max(...wpmSamples)) : Math.round(avgRollingWpm);
  const avgPitchStdHz =
    pitchSamples.length > 0
      ? Number((pitchSamples.reduce((a, b) => a + b, 0) / pitchSamples.length).toFixed(1))
      : 0;
  const avgLatencyMs =
    latencySamples.length > 0
      ? Number((latencySamples.reduce((a, b) => a + b, 0) / latencySamples.length).toFixed(1))
      : 0;

  const monotoneFrameRatio =
    typeof effectiveBackend?.prosody_summary?.monotone_frame_ratio === 'number'
      ? Number(effectiveBackend.prosody_summary.monotone_frame_ratio)
      : totalMetricFrames > 0
        ? Number((monotoneFrames / totalMetricFrames).toFixed(3))
        : 0;

  const finalTotalFillers =
    typeof effectiveBackend?.filler_summary?.total_confirmed === 'number'
      ? effectiveBackend.filler_summary.total_confirmed
      : totalNonLexical + totalLexical;

  const finalStumbleCount =
    typeof effectiveBackend?.pause_summary?.stumble_pause_count === 'number'
      ? effectiveBackend.pause_summary.stumble_pause_count
      : totalStumble;

  const finalRhetoricalCount =
    typeof effectiveBackend?.pause_summary?.rhetorical_pause_count === 'number'
      ? effectiveBackend.pause_summary.rhetorical_pause_count
      : totalRhetorical;

  const stumbleToRhetoricalRatio =
    typeof effectiveBackend?.pause_summary?.stumble_to_rhetorical_ratio === 'number'
      ? effectiveBackend.pause_summary.stumble_to_rhetorical_ratio
      : finalRhetoricalCount > 0
        ? Number((finalStumbleCount / finalRhetoricalCount).toFixed(2))
        : Number(finalStumbleCount);

  // Merge backend distribution if client map was empty
  if (fillerMap.size === 0 && effectiveBackend?.filler_summary?.distribution) {
    for (const [canonical, count] of Object.entries(effectiveBackend.filler_summary.distribution)) {
      const cat = ['um', 'umm', 'em', 'emm', 'ehm', 'eh', 'ah', 'hm', 'hmm', 'aa', 'ee', 'uu', 'mm'].includes(
        canonical.toLowerCase()
      )
        ? 'non_lexical'
        : 'lexical';
      fillerMap.set(canonical, { word: canonical, category: cat, count: Number(count) || 0 });
    }
  }

  const finalPauseEvents =
    pauseEvents.length > 0
      ? pauseEvents
      : (effectiveBackend?.pause_summary?.events || []).map((e) => ({
          questionIndex: 1,
          pause_type: e.pause_type || 'rhetorical_pause',
          start_sec: Number(e.start_sec || 0),
          end_sec: Number(e.end_sec || 0),
          duration_sec: Number(e.duration_sec || 0),
          reason: e.reason || '',
        }));

  const isNoSpeech =
    effectiveBackend?.no_speech === true ||
    effectiveBackend?.rhetoric_score === null ||
    (totalWords === 0 &&
      normalizedQuestions.every((q) => !q.transcript && (!q.words || q.words.length === 0)));

  const calculated = computeRhetoricScore({
    avgWpm: avgRollingWpm,
    totalFillers: finalTotalFillers,
    nonLexicalCount: totalNonLexical,
    lexicalCount: totalLexical,
    stumblePauseCount: finalStumbleCount,
    rhetoricalPauseCount: finalRhetoricalCount,
    monotoneFrameRatio,
    avgPitchStdHz,
  });

  const finalScore = isNoSpeech
    ? null
    : typeof effectiveBackend?.rhetoric_score === 'number'
      ? Math.max(0, Math.min(100, Math.round(effectiveBackend.rhetoric_score)))
      : calculated.total;

  // Official 5 Role 3 interpretations (prefers exact strings from backend build_final_report())
  const interpretations = {
    score: isNoSpeech
      ? effectiveBackend?.rhetoric_score_interpretation ||
        'Tidak ada ucapan terdeteksi. Coba jawab lagi dengan suara lebih jelas.'
      : effectiveBackend?.rhetoric_score_interpretation || interpretRhetoricScore(finalScore),
    wpm: effectiveBackend?.wpm_interpretation || interpretWpm(avgRollingWpm),
    fillers:
      effectiveBackend?.filler_summary?.interpretation || interpretFillers(finalTotalFillers),
    pauses:
      effectiveBackend?.pause_summary?.interpretation ||
      interpretPauses(finalStumbleCount, stumbleToRhetoricalRatio),
    prosody:
      effectiveBackend?.prosody_summary?.interpretation || interpretMonotone(monotoneFrameRatio),
  };

  const fillerDistribution = Array.from(fillerMap.values()).sort((a, b) => b.count - a.count);

  return {
    sessionId: sessionId || `sess_${Date.now().toString(36)}`,
    modelType: modelType || 'auto',
    mode,
    categoryLabel,
    startedAt: startedAt || new Date().toISOString(),
    endedAt: endedAt || new Date().toISOString(),
    noSpeech: isNoSpeech,
    rhetoricScore: finalScore,
    scoreSource:
      typeof effectiveBackend?.rhetoric_score === 'number' || effectiveBackend?.no_speech === true
        ? 'backend_aggregator'
        : 'client_role3_formula',
    gradeInfo: getRhetoricGrade(finalScore, interpretations.score, isNoSpeech),
    scoreBreakdown: calculated.breakdown,
    interpretations,
    summary: {
      totalQuestions: normalizedQuestions.length,
      totalWords,
      totalDurationSec: Number(totalDurationSec.toFixed(2)),
      avgWpm: avgRollingWpm,
      averageRollingWpm: avgRollingWpm,
      overallWpm,
      maxWpm,
      totalFillers: finalTotalFillers,
      nonLexicalCount: totalNonLexical,
      lexicalCount: totalLexical,
      stumblePauseCount: finalStumbleCount,
      rhetoricalPauseCount: finalRhetoricalCount,
      stumbleToRhetoricalRatio,
      avgPitchStdHz,
      monotoneFrameRatio,
      pitchStatus: monotoneFrameRatio >= 0.4 || (avgPitchStdHz > 0 && avgPitchStdHz < 15) ? 'monotone' : 'dynamic',
      avgLatencyMs,
    },
    fillerDistribution,
    pauseEvents: finalPauseEvents,
    timeline,
    recommendations: [
      interpretations.wpm,
      interpretations.fillers,
      interpretations.pauses,
      interpretations.prosody,
    ],
    questions: normalizedQuestions,
  };
}

export function saveToSessionStorage(key, value) {
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors
  }
}

export function loadFromSessionStorage(key, fallback = null) {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}
