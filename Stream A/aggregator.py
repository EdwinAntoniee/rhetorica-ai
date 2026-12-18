from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

from acoustic_analyzer import AcousticFrameResult, PauseSegment


@dataclass
class WordToken:
    word: str
    start_sec: float
    end_sec: float
    confidence: Optional[float] = None


@dataclass
class DetectedFiller:
    raw_word: str
    normalized_word: str
    canonical: str
    category: str  # "non_lexical" | "lexical"
    start_sec: float
    end_sec: float
    is_filler: bool
    reason: str
    severity: str = "medium"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "raw_word": self.raw_word,
            "normalized_word": self.normalized_word,
            "canonical": self.canonical,
            "category": self.category,
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "is_filler": self.is_filler,
            "reason": self.reason,
            "severity": self.severity,
        }


@dataclass
class ClassifiedPause:
    start_sec: float
    end_sec: float
    duration_sec: float
    pause_type: str  # "stumble_pause" | "rhetorical_pause" | "short_pause"
    committed_by_vad: bool
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "pause_type": self.pause_type,
            "committed_by_vad": self.committed_by_vad,
            "reason": self.reason,
        }


@dataclass
class AggregatorConfig:
    fillers_path: str = "fillers_id.json"
    wpm_window_sec: float = 10.0
    fast_wpm_threshold: float = 165.0
    fast_wpm_min_duration_sec: float = 3.0
    stumble_pause_threshold_sec: float = 0.6
    rhetorical_pause_min_sec: float = 0.3
    default_pause_before_sec: float = 0.25
    default_pause_after_sec: float = 0.25
    adjacent_filler_window_sec: float = 1.2


@dataclass
class AggregatorUpdate:
    timestamp_sec: float
    rolling_wpm: float
    is_fast_wpm: bool
    is_monotone: bool
    f0_std_5s_hz: Optional[float]
    silence_duration_sec: float
    vad_triggered_commit: bool
    active_warnings: List[str] = field(default_factory=list)
    confirmed_fillers: List[DetectedFiller] = field(default_factory=list)
    recent_pauses: List[ClassifiedPause] = field(default_factory=list)
    transcript_words: List[Dict[str, Any]] = field(default_factory=list)
    processing_time_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "rhetoric_update",
            "timestamp_sec": round(self.timestamp_sec, 3),
            "metrics": {
                "rolling_wpm": round(self.rolling_wpm, 1),
                "is_fast_wpm": self.is_fast_wpm,
                "is_monotone": self.is_monotone,
                "f0_std_5s_hz": (
                    round(self.f0_std_5s_hz, 2) if self.f0_std_5s_hz is not None else None
                ),
                "silence_duration_sec": round(self.silence_duration_sec, 3),
                "vad_triggered_commit": self.vad_triggered_commit,
            },
            "active_warnings": self.active_warnings,
            "fillers": [f.to_dict() for f in self.confirmed_fillers],
            "pauses": [p.to_dict() for p in self.recent_pauses],
            "words": self.transcript_words,
            "processing_time_ms": round(self.processing_time_ms, 2),
        }


class RhetoricAggregator:
    """
    Menggabungkan output akustik/jeda dari Stream A (AcousticAnalyzer)
    dengan word timestamps dari Stream B (ASR) menggunakan aturan fillers_id.json.
    """

    def __init__(self, config: Optional[AggregatorConfig] = None) -> None:
        self.config = config or AggregatorConfig()
        self._lexicon = self._load_fillers_config(Path(self.config.fillers_path))
        self._compile_normalization_and_patterns()
        self.reset()

    def reset(self) -> None:
        self._words: List[WordToken] = []
        self._raw_pauses: List[PauseSegment] = []
        self._classified_pauses: List[ClassifiedPause] = []
        self._filler_evaluations: List[DetectedFiller] = []

        self._latest_timestamp_sec: float = 0.0
        self._silence_duration_sec: float = 0.0
        self._vad_triggered_commit: bool = False
        self._is_monotone: bool = False
        self._f0_std_5s_hz: Optional[float] = None

        self._fast_wpm_start_sec: Optional[float] = None
        self._wpm_history: Deque[Tuple[float, float]] = deque()
        self._monotone_frames_count: int = 0
        self._total_frames_count: int = 0

    def _load_fillers_config(self, path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {
                "normalization": {},
                "context_rules_defaults": {},
                "non_lexical_fillers": [],
                "lexical_fillers": [],
            }
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _compile_normalization_and_patterns(self) -> None:
        norm_cfg = self._lexicon.get("normalization", {})
        self._lowercase = bool(norm_cfg.get("lowercase", True))
        self._strip_punct = bool(norm_cfg.get("strip_punctuation_for_matching", True))

        vocal_cfg = norm_cfg.get("elongated_vocal_collapse", {})
        self._vocal_enabled = bool(vocal_cfg.get("enabled", True))
        self._vocal_pattern = re.compile(vocal_cfg.get("pattern", r"([aeiouhm])\1{2,}"))
        self._vocal_replacement = vocal_cfg.get("replacement", r"\1\1")

        rep_cfg = norm_cfg.get("general_repeated_chars", {})
        self._rep_enabled = bool(rep_cfg.get("enabled", True))
        self._rep_pattern = re.compile(rep_cfg.get("pattern", r"([b-df-gj-ln-tv-z])\1{2,}"))
        self._rep_replacement = rep_cfg.get("replacement", r"\1")

        self._canonical_variants: Dict[str, str] = {
            str(k).lower(): str(v).lower()
            for k, v in norm_cfg.get("canonical_variants", {}).items()
        }

        defaults = self._lexicon.get("context_rules_defaults", {})
        self._pause_before_default = float(
            defaults.get("pause_before_threshold_sec", self.config.default_pause_before_sec)
        )
        self._pause_after_default = float(
            defaults.get("pause_after_threshold_sec", self.config.default_pause_after_sec)
        )
        self.config.stumble_pause_threshold_sec = float(
            defaults.get("stumble_pause_threshold_sec", self.config.stumble_pause_threshold_sec)
        )
        self.config.adjacent_filler_window_sec = float(
            defaults.get("adjacent_filler_window_sec", self.config.adjacent_filler_window_sec)
        )

        self._non_lexical_entries = list(self._lexicon.get("non_lexical_fillers", []))
        self._lexical_entries = list(self._lexicon.get("lexical_fillers", []))

        self._compiled_safe_patterns: Dict[str, List[re.Pattern[str]]] = {}
        for entry in self._lexical_entries:
            eid = entry.get("id", entry.get("canonical", ""))
            patterns = [
                re.compile(pat, flags=re.IGNORECASE)
                for pat in entry.get("safe_patterns", [])
            ]
            self._compiled_safe_patterns[eid] = patterns

    def normalize_token(self, token: str) -> str:
        text = token.strip()
        if self._lowercase:
            text = text.lower()
        if self._strip_punct:
            text = re.sub(r"^[^\w]+|[^\w]+$", "", text)
        if self._vocal_enabled:
            text = self._vocal_pattern.sub(self._vocal_replacement, text)
        if self._rep_enabled:
            text = self._rep_pattern.sub(self._rep_replacement, text)
        return text

    def _to_canonical(self, normalized_text: str, fallback_canonical: str) -> str:
        if normalized_text in self._canonical_variants:
            return self._canonical_variants[normalized_text]
        return fallback_canonical

    def ingest_acoustic(self, frame: AcousticFrameResult) -> None:
        self._latest_timestamp_sec = max(self._latest_timestamp_sec, frame.timestamp_sec)
        self._silence_duration_sec = frame.silence_duration_sec
        self._vad_triggered_commit = frame.vad_triggered_commit
        self._is_monotone = frame.is_monotone
        self._f0_std_5s_hz = frame.f0_std_5s_hz

        self._total_frames_count += 1
        if frame.is_monotone:
            self._monotone_frames_count += 1

        for pause in frame.completed_pauses:
            self._raw_pauses.append(pause)

    def ingest_words(self, words: List[Dict[str, Any]]) -> None:
        """
        Menerima daftar kata dari Stream B (ASR), misalnya:
        [{"word": "jadi", "start": 1.20, "end": 1.45, "confidence": 0.92}, ...]
        """
        for item in words:
            w_text = str(item.get("word", "")).strip()
            if not w_text:
                continue
            start_s = float(item.get("start", item.get("start_sec", self._latest_timestamp_sec)))
            end_s = float(item.get("end", item.get("end_sec", max(start_s + 0.1, start_s))))
            conf = item.get("confidence")
            self._latest_timestamp_sec = max(self._latest_timestamp_sec, end_s)
            self._words.append(
                WordToken(
                    word=w_text,
                    start_sec=start_s,
                    end_sec=end_s,
                    confidence=float(conf) if conf is not None else None,
                )
            )

        # Jaga urutan kronologis jika ada update parsial
        self._words.sort(key=lambda w: (w.start_sec, w.end_sec))

    def _compute_rolling_wpm(self, now_sec: float) -> float:
        window_start = now_sec - self.config.wpm_window_sec
        recent_words = [
            w for w in self._words if w.end_sec >= window_start and w.start_sec <= now_sec
        ]
        if len(recent_words) < 2:
            return 0.0

        span_sec = recent_words[-1].end_sec - recent_words[0].start_sec
        # Cegah lonjakan ekstrem pada rentang sangat pendek, namun tetap responsif saat bicara cepat
        effective_span = max(3.0, min(self.config.wpm_window_sec, span_sec))
        return (float(len(recent_words)) / effective_span) * 60.0

    def _pause_gap_around_word(self, idx: int) -> Tuple[float, float]:
        """Menghitung jeda sebelum dan sesudah kata ke-idx berdasarkan jarak antar kata & VAD pause."""
        cur = self._words[idx]
        gap_before = 0.0
        gap_after = 0.0

        if idx > 0:
            prev = self._words[idx - 1]
            gap_before = max(0.0, cur.start_sec - prev.end_sec)
        if idx + 1 < len(self._words):
            nxt = self._words[idx + 1]
            gap_after = max(0.0, nxt.start_sec - cur.end_sec)

        # Jika ada segmen hening VAD yang bersinggungan/berada di dekat kata, pakai nilai terbesar
        for p in self._raw_pauses:
            if p.end_sec <= cur.start_sec + 0.05 and (cur.start_sec - p.end_sec) <= 0.35:
                gap_before = max(gap_before, p.duration_sec)
            if p.start_sec >= cur.end_sec - 0.05 and (p.start_sec - cur.end_sec) <= 0.35:
                gap_after = max(gap_after, p.duration_sec)

        return gap_before, gap_after

    def _matches_any_regex(self, text: str, patterns: List[str]) -> bool:
        for pat in patterns:
            if re.search(pat, text, flags=re.IGNORECASE):
                return True
        return False

    def _evaluate_fillers(self) -> List[DetectedFiller]:
        """Mengevaluasi kata & frasa filler dengan aturan normalisasi dan konteks jeda."""
        results: List[DetectedFiller] = []
        norm_tokens = [self.normalize_token(w.word) for w in self._words]
        full_norm_text = " ".join(norm_tokens)

        # Kumpulkan frasa multi-word dari lexical_fillers terlebih dahulu (mis. "apa namanya")
        multi_word_entries = [
            e for e in self._lexical_entries if e.get("multi_word") or " " in e.get("canonical", "")
        ]
        consumed_indices: set[int] = set()

        for entry in multi_word_entries:
            eid = entry.get("id", entry.get("canonical", ""))
            canonical = str(entry.get("canonical", ""))
            variants = [str(v).lower() for v in entry.get("variants", [canonical])]
            regex_pats = entry.get("regex_patterns", [])
            signals = entry.get("filler_signals", {})
            safe_res = self._compiled_safe_patterns.get(eid, [])

            for i in range(len(self._words)):
                if i in consumed_indices:
                    continue
                for span_len in (2, 3):
                    if i + span_len > len(self._words):
                        continue
                    phrase_norm = " ".join(norm_tokens[i : i + span_len])
                    if not phrase_norm:
                        continue
                    matched = (phrase_norm in variants) or any(
                        re.fullmatch(pat, phrase_norm, flags=re.IGNORECASE)
                        for pat in regex_pats
                    )
                    if not matched:
                        continue

                    phrase_raw = " ".join(w.word for w in self._words[i : i + span_len])
                    start_s = self._words[i].start_sec
                    end_s = self._words[i + span_len - 1].end_sec

                    local_context = " ".join(
                        norm_tokens[max(0, i - 2) : min(len(norm_tokens), i + span_len + 3)]
                    )
                    is_safe = any(pat.search(local_context) for pat in safe_res)

                    gap_before = (
                        max(0.0, start_s - self._words[i - 1].end_sec) if i > 0 else 0.0
                    )
                    gap_after = (
                        max(0.0, self._words[i + span_len].start_sec - end_s)
                        if i + span_len < len(self._words)
                        else 0.0
                    )
                    p_before_req = float(signals.get("pause_before_sec", self._pause_before_default))
                    p_after_req = float(signals.get("pause_after_sec", self._pause_after_default))

                    has_pause = (gap_before >= p_before_req) or (gap_after >= p_after_req)
                    is_filler = (not is_safe) or has_pause
                    reason = (
                        "safe_pattern_without_hesitation"
                        if is_safe and not has_pause
                        else (
                            f"multi_word_filler_pause(before={gap_before:.2f}s,after={gap_after:.2f}s)"
                            if has_pause
                            else "multi_word_lexical_filler"
                        )
                    )

                    results.append(
                        DetectedFiller(
                            raw_word=phrase_raw,
                            normalized_word=phrase_norm,
                            canonical=self._to_canonical(phrase_norm, canonical),
                            category="lexical",
                            start_sec=start_s,
                            end_sec=end_s,
                            is_filler=is_filler,
                            reason=reason,
                            severity=str(entry.get("severity", "high")),
                        )
                    )
                    for k in range(i, i + span_len):
                        consumed_indices.add(k)
                    break

        # Evaluasi kata tunggal untuk non-lexical dan lexical fillers
        for idx, word_obj in enumerate(self._words):
            if idx in consumed_indices:
                continue
            norm_w = norm_tokens[idx]
            if not norm_w:
                continue

            gap_before, gap_after = self._pause_gap_around_word(idx)

            # 1. Cek non-lexical fillers
            matched_nl = None
            for entry in self._non_lexical_entries:
                canonical = str(entry.get("canonical", norm_w))
                variants = [str(v).lower() for v in entry.get("variants", [canonical])]
                regex_pats = entry.get("regex_patterns", [])
                if norm_w in variants or self._matches_any_regex(norm_w, regex_pats):
                    matched_nl = entry
                    break

            if matched_nl is not None:
                canonical = str(matched_nl.get("canonical", norm_w))
                ctx_mode = str(matched_nl.get("context_mode", "always_unless_in_word"))
                has_pause = (gap_before >= self._pause_before_default) or (
                    gap_after >= self._pause_after_default
                )

                if ctx_mode == "always_unless_in_word":
                    is_filler = True
                    reason = "non_lexical_filler"
                elif ctx_mode == "pause_or_mid_clause":
                    is_filler = has_pause or (0 < idx < len(self._words) - 1)
                    reason = "non_lexical_mid_clause_or_pause" if is_filler else "low_confidence_short_vocal"
                else:
                    # pause_or_adjacent_filler
                    near_other = any(
                        abs(prev_f.end_sec - word_obj.start_sec)
                        <= self.config.adjacent_filler_window_sec
                        or abs(word_obj.end_sec - prev_f.start_sec)
                        <= self.config.adjacent_filler_window_sec
                        for prev_f in results
                        if prev_f.is_filler
                    )
                    is_filler = has_pause or near_other
                    reason = (
                        "non_lexical_pause_or_adjacent_filler"
                        if is_filler
                        else "isolated_short_vocal_ignored"
                    )

                results.append(
                    DetectedFiller(
                        raw_word=word_obj.word,
                        normalized_word=norm_w,
                        canonical=self._to_canonical(norm_w, canonical),
                        category="non_lexical",
                        start_sec=word_obj.start_sec,
                        end_sec=word_obj.end_sec,
                        is_filler=is_filler,
                        reason=reason,
                        severity=str(matched_nl.get("severity", "medium")),
                    )
                )
                continue

            # 2. Cek lexical fillers
            matched_lex = None
            for entry in self._lexical_entries:
                if entry.get("multi_word") or " " in entry.get("canonical", ""):
                    continue
                entry_canonical = str(entry.get("canonical", norm_w))
                variants = [str(v).lower() for v in entry.get("variants", [entry_canonical])]
                regex_pats = entry.get("regex_patterns", [])
                mapped_variant = self._to_canonical(norm_w, norm_w)

                if (
                    norm_w in variants
                    or mapped_variant in variants
                    or self._matches_any_regex(norm_w, regex_pats)
                ):
                    matched_lex = entry
                    break

            if matched_lex is not None:
                eid = matched_lex.get("id", matched_lex.get("canonical", ""))
                canonical = str(matched_lex.get("canonical", norm_w))
                signals = matched_lex.get("filler_signals", {})
                safe_res = self._compiled_safe_patterns.get(eid, [])

                local_window_text = " ".join(
                    norm_tokens[max(0, idx - 1) : min(len(norm_tokens), idx + 3)]
                )
                is_safe = any(pat.search(local_window_text) for pat in safe_res)

                p_before_req = float(signals.get("pause_before_sec", self._pause_before_default))
                p_after_req = float(signals.get("pause_after_sec", self._pause_after_default))
                has_pause = (gap_before >= p_before_req) or (gap_after >= p_after_req)

                adjacent_required = bool(signals.get("adjacent_to_other_filler", True))
                near_other_filler = adjacent_required and any(
                    f.is_filler
                    and (
                        abs(f.end_sec - word_obj.start_sec)
                        <= self.config.adjacent_filler_window_sec
                        or abs(word_obj.end_sec - f.start_sec)
                        <= self.config.adjacent_filler_window_sec
                    )
                    for f in results
                )

                rep_window = float(signals.get("repeated_in_window_sec", 0.0))
                repeated_recently = False
                if rep_window > 0.0:
                    for prev_idx in range(max(0, idx - 6), idx):
                        if norm_tokens[prev_idx] == norm_w and (
                            word_obj.start_sec - self._words[prev_idx].end_sec
                        ) <= rep_window:
                            repeated_recently = True
                            break

                ctx_mode = str(matched_lex.get("context_mode", "context_aware"))
                if ctx_mode == "high_likelihood_filler" and not is_safe:
                    is_filler = True
                    reason = "high_likelihood_lexical_filler"
                elif is_safe and not has_pause and not near_other_filler and not repeated_recently:
                    is_filler = False
                    reason = "safe_context_without_hesitation"
                else:
                    signals_hit = []
                    if has_pause:
                        signals_hit.append(f"pause({gap_before:.2f}s/{gap_after:.2f}s)")
                    if near_other_filler:
                        signals_hit.append("adjacent_filler")
                    if repeated_recently:
                        signals_hit.append("repeated_lexical")
                    is_filler = len(signals_hit) > 0
                    reason = (
                        "lexical_filler:" + ",".join(signals_hit)
                        if is_filler
                        else "normal_lexical_usage"
                    )

                results.append(
                    DetectedFiller(
                        raw_word=word_obj.word,
                        normalized_word=norm_w,
                        canonical=self._to_canonical(norm_w, canonical),
                        category="lexical",
                        start_sec=word_obj.start_sec,
                        end_sec=word_obj.end_sec,
                        is_filler=is_filler,
                        reason=reason,
                        severity=str(matched_lex.get("severity", "medium")),
                    )
                )

        results.sort(key=lambda item: (item.start_sec, item.end_sec))
        return results

    def _classify_pauses(self, confirmed_fillers: List[DetectedFiller]) -> List[ClassifiedPause]:
        """Membedakan stumble pause (> 0.6s) vs rhetorical pause berdasarkan konteks."""
        classified: List[ClassifiedPause] = []
        stumble_thresh = self.config.stumble_pause_threshold_sec
        first_speech_sec = self._words[0].start_sec if self._words else None

        for p in self._raw_pauses:
            # Belum ada kata sama sekali, atau jeda berakhir sebelum ucapan pertama
            if first_speech_sec is None or p.end_sec <= first_speech_sec:
                continue

            # Jika jeda dimulai sebelum kata pertama muncul, pangkas awalnya ke first_speech_sec
            eff_start = max(p.start_sec, first_speech_sec)
            eff_end = p.end_sec
            eff_duration = max(0.0, eff_end - eff_start)

            if eff_duration < self.config.rhetorical_pause_min_sec:
                classified.append(
                    ClassifiedPause(
                        start_sec=eff_start,
                        end_sec=eff_end,
                        duration_sec=eff_duration,
                        pause_type="short_pause",
                        committed_by_vad=p.committed_by_vad,
                        reason="duration_below_rhetorical_threshold",
                    )
                )
                continue

            near_filler = any(
                f.is_filler
                and abs(f.start_sec - eff_end) <= self.config.adjacent_filler_window_sec
                for f in confirmed_fillers
            )

            # Cek apakah jeda berada di tengah rangkaian kata (bukan setelah tanda baca akhir klausa)
            words_before = [w for w in self._words if w.end_sec <= eff_end + 0.05]
            ends_with_terminal_punct = bool(
                words_before and re.search(r"[.!?]$", words_before[-1].word.strip())
            )
            has_words_after = any(w.start_sec >= eff_end - 0.05 for w in self._words)

            if eff_duration > stumble_thresh and (
                near_filler or (has_words_after and not ends_with_terminal_punct)
            ):
                p_type = "stumble_pause"
                reason = (
                    "long_pause_with_filler_or_mid_phrase"
                    if (near_filler or has_words_after)
                    else "long_pause_exceeding_0.6s"
                )
            else:
                p_type = "rhetorical_pause"
                reason = (
                    "clause_boundary_or_deliberate_pause"
                    if ends_with_terminal_punct
                    else "measured_pause_within_bounds"
                )

            classified.append(
                ClassifiedPause(
                    start_sec=eff_start,
                    end_sec=eff_end,
                    duration_sec=eff_duration,
                    pause_type=p_type,
                    committed_by_vad=p.committed_by_vad,
                    reason=reason,
                )
            )

        return classified

    def step(
        self,
        acoustic_frame: Optional[AcousticFrameResult] = None,
        new_words: Optional[List[Dict[str, Any]]] = None,
    ) -> AggregatorUpdate:
        """Memproses pembaruan akustik dan/atau kata ASR, lalu menghasilkan payload UI."""
        t0 = time.perf_counter()

        if acoustic_frame is not None:
            self.ingest_acoustic(acoustic_frame)
        if new_words:
            self.ingest_words(new_words)

        now_sec = self._latest_timestamp_sec
        rolling_wpm = self._compute_rolling_wpm(now_sec)
        self._wpm_history.append((now_sec, rolling_wpm))

        # Pantau durasi Rolling WPM > 165 secara berkelanjutan (>= 3.0 detik)
        if rolling_wpm > self.config.fast_wpm_threshold:
            if self._fast_wpm_start_sec is None:
                self._fast_wpm_start_sec = now_sec
        else:
            self._fast_wpm_start_sec = None

        fast_duration = (
            (now_sec - self._fast_wpm_start_sec)
            if self._fast_wpm_start_sec is not None
            else 0.0
        )
        is_fast_wpm = fast_duration >= self.config.fast_wpm_min_duration_sec

        all_evaluated = self._evaluate_fillers()
        self._filler_evaluations = all_evaluated
        confirmed_fillers = [f for f in all_evaluated if f.is_filler]

        self._classified_pauses = self._classify_pauses(confirmed_fillers)
        stumble_count = sum(1 for p in self._classified_pauses if p.pause_type == "stumble_pause")

        warnings: List[str] = []
        if is_fast_wpm:
            warnings.append("Tempo Bicara Terlalu Cepat (>165 WPM selama >=3s)")
        if self._is_monotone:
            warnings.append("Intonasi Cenderung Monoton (std F0 < 15 Hz)")
        if stumble_count > 0:
            warnings.append(f"Terdeteksi {stumble_count} Stumble Pause (>0.6s)")
        if len(confirmed_fillers) > 0:
            warnings.append(f"Terdeteksi {len(confirmed_fillers)} Filler Word")

        # Tandai kata pada transkrip jika masuk dalam rentang waktu filler terkonfirmasi
        word_payload: List[Dict[str, Any]] = []
        for w in self._words:
            matched_f = next(
                (
                    f
                    for f in confirmed_fillers
                    if not (w.end_sec <= f.start_sec + 1e-6 or w.start_sec >= f.end_sec - 1e-6)
                ),
                None,
            )
            word_payload.append(
                {
                    "word": w.word,
                    "start_sec": round(w.start_sec, 3),
                    "end_sec": round(w.end_sec, 3),
                    "is_filler": matched_f is not None,
                    "filler_canonical": matched_f.canonical if matched_f else None,
                    "filler_category": matched_f.category if matched_f else None,
                }
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return AggregatorUpdate(
            timestamp_sec=now_sec,
            rolling_wpm=rolling_wpm,
            is_fast_wpm=is_fast_wpm,
            is_monotone=self._is_monotone,
            f0_std_5s_hz=self._f0_std_5s_hz,
            silence_duration_sec=self._silence_duration_sec,
            vad_triggered_commit=self._vad_triggered_commit,
            active_warnings=warnings,
            confirmed_fillers=confirmed_fillers,
            recent_pauses=self._classified_pauses,
            transcript_words=word_payload,
            processing_time_ms=elapsed_ms,
        )

    @staticmethod
    def _interpret_rhetoric_score(score: int) -> str:
        if score >= 85:
            return "Sangat mantap: tempo, jeda, intonasi, dan penggunaan filler sudah sangat terkendali."
        if score >= 70:
            return "Cukup baik: penyampaian sudah jelas, masih ada sedikit filler atau jeda ragu yang bisa dirapikan."
        if score >= 55:
            return "Perlu latihan: masih terasa hambatan pada tempo, jeda ragu, filler, atau variasi intonasi."
        return "Perlu banyak latihan: penyampaian sering tersendat atau kurang variatif; fokuskan latihan bertahap."

    @staticmethod
    def _interpret_wpm(wpm: float) -> str:
        if wpm < 110.0:
            return "Cenderung lambat (< 110 WPM): penyampaian cukup hati-hati, bisa terasa kurang mengalir bila terlalu pelan."
        if wpm <= 165.0:
            return "Idealnya terkendali (110-165 WPM): tempo bicara berada di rentang wajar untuk wawancara/presentasi."
        return "Terlalu cepat (> 165 WPM): berisiko terdengar terburu-buru dan menurunkan kejelasan artikulasi."

    @staticmethod
    def _interpret_fillers(total_confirmed: int) -> str:
        if total_confirmed == 0:
            return "Sangat bersih (0 filler): tidak ada kata atau gumaman pengisi terkonfirmasi."
        if total_confirmed <= 3:
            return "Sesekali muncul (1-3 filler): masih cukup wajar untuk bicara spontan, perhatikan momen kemunculannya."
        if total_confirmed <= 7:
            return "Cukup sering (4-7 filler): biasakan jeda diam sejenak daripada mengisi dengan gumaman/kata pengisi."
        return "Terlalu sering (>= 8 filler): cukup mengganggu ketegasan dan kelancaran penyampaian."

    @staticmethod
    def _interpret_pauses(stumble_count: int, ratio: float) -> str:
        if stumble_count == 0:
            return "Sangat baik (0 stumble pause): tidak terdeteksi jeda ragu > 0.6s di tengah frasa atau dekat filler."
        if ratio < 0.5:
            return "Dominan jeda retoris (rasio < 0.5): jeda terkontrol lebih banyak dibanding jeda ragu."
        if ratio <= 1.0:
            return "Seimbang / perlu waspada (rasio 0.5-1.0): mulai ada jeda ragu di tengah kalimat yang perlu diperhatikan."
        return "Jeda ragu dominan (rasio > 1.0): lebih banyak jeda ragu daripada jeda retoris; indikasi sering ragu menyusun kalimat."

    @staticmethod
    def _interpret_monotone(monotone_ratio: float) -> str:
        if monotone_ratio < 0.15:
            return "Intonasi bervariasi (< 0.15): variasi nada suara cukup hidup dan tidak datar."
        if monotone_ratio <= 0.40:
            return "Agak datar di beberapa bagian (0.15-0.40): beri penekanan suara pada kata-kata penting."
        return "Cenderung monoton (> 0.40): variasi nada rendah; latih naik-turun intonasi agar lebih menarik."

    def build_final_report(self) -> Dict[str, Any]:
        """Menyusun rekap metrik, rentang detik jeda, interpretasi, dan skor retorika (0-100)."""
        confirmed_fillers = [f for f in self._filler_evaluations if f.is_filler]
        filler_dist: Dict[str, int] = {}
        for f in confirmed_fillers:
            filler_dist[f.canonical] = filler_dist.get(f.canonical, 0) + 1

        stumble_pauses = [p for p in self._classified_pauses if p.pause_type == "stumble_pause"]
        rhetorical_pauses = [
            p for p in self._classified_pauses if p.pause_type == "rhetorical_pause"
        ]

        avg_wpm = (
            float(sum(wpm for _, wpm in self._wpm_history) / len(self._wpm_history))
            if self._wpm_history
            else 0.0
        )
        monotone_ratio = (
            float(self._monotone_frames_count / self._total_frames_count)
            if self._total_frames_count > 0
            else 0.0
        )

        score = 100.0
        score -= min(35.0, len(confirmed_fillers) * 3.5)
        score -= min(25.0, len(stumble_pauses) * 5.0)
        score -= min(20.0, monotone_ratio * 35.0)
        if avg_wpm > self.config.fast_wpm_threshold:
            score -= min(20.0, (avg_wpm - self.config.fast_wpm_threshold) * 0.5)
        rhetoric_score = max(0, min(100, int(round(score))))

        total_words = len(self._words)
        duration_sec = max(self._latest_timestamp_sec, 1e-6)
        overall_wpm = (total_words / duration_sec) * 60.0

        if len(self._words) >= 2:
            active_speech_sec = max(1e-6, self._words[-1].end_sec - self._words[0].start_sec)
            active_wpm = (total_words / active_speech_sec) * 60.0
        else:
            active_wpm = 0.0

        stumble_to_rhetorical_ratio = (
            round(len(stumble_pauses) / len(rhetorical_pauses), 2)
            if rhetorical_pauses
            else float(len(stumble_pauses))
        )

        pause_events = [
            {
                "pause_type": p.pause_type,
                "start_sec": round(p.start_sec, 2),
                "end_sec": round(p.end_sec, 2),
                "duration_sec": round(p.duration_sec, 2),
                "reason": p.reason,
            }
            for p in self._classified_pauses
            if p.pause_type in ("stumble_pause", "rhetorical_pause")
        ]

        return {
            "rhetoric_score": rhetoric_score,
            "rhetoric_score_interpretation": self._interpret_rhetoric_score(rhetoric_score),
            "duration_sec": round(self._latest_timestamp_sec, 2),
            "total_words": total_words,
            "overall_wpm": round(overall_wpm, 1),
            'active_wpm':round(active_wpm,1),
            "average_rolling_wpm": round(avg_wpm, 1),
            "wpm_interpretation": self._interpret_wpm(avg_wpm),
            "filler_summary": {
                "total_confirmed": len(confirmed_fillers),
                "distribution": filler_dist,
                "interpretation": self._interpret_fillers(len(confirmed_fillers)),
            },
            "pause_summary": {
                "stumble_pause_count": len(stumble_pauses),
                "rhetorical_pause_count": len(rhetorical_pauses),
                "stumble_to_rhetorical_ratio": stumble_to_rhetorical_ratio,
                "interpretation": self._interpret_pauses(
                    len(stumble_pauses), stumble_to_rhetorical_ratio
                ),
                "events": pause_events,
            },
            "prosody_summary": {
                "monotone_frame_ratio": round(monotone_ratio, 3),
                "interpretation": self._interpret_monotone(monotone_ratio),
            },
            "transcript": " ".join(w.word for w in self._words),
        }


if __name__ == "__main__":
    # Uji integrasi sederhana dengan mock AcousticFrameResult + mock word timestamps
    agg = RhetoricAggregator(AggregatorConfig(fillers_path="fillers_id.json"))

    # Simulasi kata dari Stream B (termasuk "jadi ketua" yang aman vs "ehm ... jadi" yang berjeda)
    mock_words = [
        {"word": "Saya", "start": 0.20, "end": 0.45},
        {"word": "pernah", "start": 0.48, "end": 0.75},
        {"word": "jadi", "start": 0.78, "end": 1.00},
        {"word": "ketua", "start": 1.02, "end": 1.35},
        {"word": "HIMTI.", "start": 1.38, "end": 1.80},
        {"word": "Ehm,", "start": 2.50, "end": 2.90},
        {"word": "jadi", "start": 2.95, "end": 3.20},
        {"word": "kayaaaaak", "start": 3.25, "end": 3.70},
        {"word": "anu", "start": 3.75, "end": 4.05},
        {"word": "gitu.", "start": 4.10, "end": 4.45},
    ]

    mock_frame = AcousticFrameResult(
        timestamp_sec=4.50,
        chunk_duration_sec=0.25,
        is_speech=False,
        speech_probability=0.02,
        silence_duration_sec=0.05,
        speech_duration_sec=0.0,
        vad_triggered_commit=False,
        pitch_f0_hz=155.0,
        f0_std_5s_hz=24.5,
        intensity_db=68.0,
        is_monotone=False,
        completed_pauses=[
            PauseSegment(start_sec=1.80, end_sec=2.50, duration_sec=0.70, committed_by_vad=True)
        ],
    )

    update = agg.step(acoustic_frame=mock_frame, new_words=mock_words)
    print("=== REALTIME UPDATE ===")
    print(json.dumps(update.to_dict(), indent=2, ensure_ascii=False))

    print("\n=== FINAL REPORT ===")
    print(json.dumps(agg.build_final_report(), indent=2, ensure_ascii=False))