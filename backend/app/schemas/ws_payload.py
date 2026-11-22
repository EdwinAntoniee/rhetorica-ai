"""
Owner Role: Role 1, Role 2, Role 3
Purpose: Kontrak skema Pydantic JSON untuk komunikasi dua arah Client <-> Server melalui WebSocket (/ws/interview).

Input / Output Contract:
Input: JSON setup sesi dari Client (model ASR pilihan, paket soal) dan hasil agregasi Stream A + Stream B dari Server.
Output: Skema tervalidasi (SessionConfig, LiveMetricsPayload, TranscriptSegment, WarningBadge, PostSessionSummary).

TODO Checklist:
- [ ] Definisikan skema pesan masuk Client -> Server (start_session, asr_model, question_id, end_session).
- [ ] Definisikan skema pesan keluar Server -> Client untuk Stream A (is_speech, pitch_hz, pause_type).
- [ ] Definisikan skema pesan keluar Server -> Client untuk Stream B & Aggregator (verbatim_text, highlighted_fillers, rolling_wpm, warning_badges).
- [ ] Definisikan skema rangkuman akhir sesi (rhetoric_score 0-100, filler_stats, wpm_timeline, pitch_stats).
"""
