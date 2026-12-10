"""
Owner Role: Role 1 (Backend Core)
Purpose: Orkestrasi Dual-Stream untuk SATU jawaban.

  audio -> Stream A (tiap chunk, cepat) -> SlidingWindowBuffer -> antrean
        -> worker Stream B (lambat, task terpisah) -> Aggregator -> client

Stream A tidak pernah menunggu ASR. Kalau ASR tertinggal, segmen PARSIAL lama
dibuang (sudah basi), segmen FINAL tidak pernah dibuang.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import Any, Awaitable, Callable, Deque, List, Optional, Tuple

from app.config import settings
from app.core.asr_adapter import normalize_words
from app.core.buffer_manager import AudioSegment, SlidingWindowBuffer
from app.core.tempo import LiveTempo
from app.core.transcript import TranscriptCommitter
from app.schemas.ws_payload import (
    ErrorMessage,
    FillerItem,
    FinalReport,
    LiveUpdate,
    Metrics,
    PauseItem,
    StartSession,
)
from app.utils.audio_utils import pcm16_bytes_to_float32

log = logging.getLogger("rhetorica.session")

Send = Callable[[dict], Awaitable[None]]


class InterviewSession:
    def __init__(self, config: StartSession, analyzer, aggregator, engine, engine_lock, send: Send):
        self.config = config
        self.analyzer = analyzer
        self.aggregator = aggregator
        self.engine = engine
        self.engine_lock = engine_lock
        self.send = send
        self.buffer = SlidingWindowBuffer(
            sample_rate=settings.sample_rate,
            window_sec=settings.window_sec,
            overlap_sec=settings.overlap_sec,
            partial_step_sec=settings.partial_step_sec,
            silence_reset_sec=settings.vad_reset_sec,
            pre_roll_sec=settings.pre_roll_sec,
        )
        self.transcript = TranscriptCommitter()
        self.tempo = LiveTempo()
        self._samples = 0
        self._now = 0.0
        self._latency_ms: Optional[float] = None
        self._stream_a_ms = 0.0
        self._queue: Deque[Optional[Tuple[AudioSegment, float]]] = deque()
        self._wakeup = asyncio.Event()
        self._agg_lock = asyncio.Lock()
        self._worker = asyncio.create_task(self._asr_worker())

    async def feed(self, raw: bytes) -> None:
        """Dipanggil untuk setiap chunk binary dari browser."""
        arrived = time.perf_counter()
        samples = pcm16_bytes_to_float32(raw)
        if samples.size == 0:
            return
        self._samples += samples.size
        now = self._samples / settings.sample_rate
        self._now = now

        # Stream A
        frame = await asyncio.to_thread(self.analyzer.process_chunk, samples, now)
        self._stream_a_ms = frame.processing_time_ms

        # Stream B (hanya antre, tidak ditunggu)
        for segment in self.buffer.push(samples, frame.is_speech):
            self._enqueue((segment, arrived))

        async with self._agg_lock:
            update = await asyncio.to_thread(self.aggregator.step, frame, None)
            payload = self._payload(update, [now - frame.chunk_duration_sec, now], False)
        await self.send(payload)

    async def finish(self) -> None:
        """Flush sisa audio, tunggu ASR selesai, kirim rapor akhir."""
        for segment in self.buffer.flush():
            self._enqueue((segment, time.perf_counter()))
        self._enqueue(None)
        await self._worker
        async with self._agg_lock:
            report = await asyncio.to_thread(self.aggregator.build_final_report)
        if report.get("total_words", 0) == 0:
            # Tanpa ucapan, skor 100 menyesatkan: tandai agar frontend tampilkan pesan khusus
            report["no_speech"] = True
            report["rhetoric_score"] = None
            report["rhetoric_score_interpretation"] = "Tidak ada ucapan terdeteksi. Coba jawab lagi dengan suara lebih jelas."
        await self.send(
            FinalReport(
                session_id=self.config.session_id,
                question_index=self.config.question_index,
                report=report,
            ).model_dump()
        )

    async def close(self) -> None:
        """Client putus / sesi diganti: hentikan worker."""
        if not self._worker.done():
            self._worker.cancel()
        await asyncio.gather(self._worker, return_exceptions=True)

    def _enqueue(self, item: Optional[Tuple[AudioSegment, float]]) -> None:
        # Buang parsial yang belum sempat diproses: sudah digantikan yang lebih baru
        if self._queue:
            self._queue = deque(q for q in self._queue if q is None or q[0].is_final)
        self._queue.append(item)
        self._wakeup.set()

    async def _asr_worker(self) -> None:
        while True:
            while not self._queue:
                self._wakeup.clear()
                await self._wakeup.wait()
            item = self._queue.popleft()
            if item is None:
                return
            segment, arrived = item
            try:
                words = await asyncio.to_thread(self._transcribe, segment)
                new_words = self.transcript.apply(segment, words)
                async with self._agg_lock:
                    update = await asyncio.to_thread(self.aggregator.step, None, new_words)
                    self._latency_ms = (time.perf_counter() - arrived) * 1000
                    payload = self._payload(
                        update, [segment.start_sec, segment.end_sec], segment.is_final
                    )
                await self.send(payload)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Satu segmen gagal tidak boleh mematikan sesi
                log.exception("ASR gagal pada segmen %.2f-%.2f", segment.start_sec, segment.end_sec)
                try:
                    await self.send(
                        ErrorMessage(code="asr_failed", message="Satu segmen gagal ditranskrip").model_dump()
                    )
                except Exception:
                    return

    def _transcribe(self, segment: AudioSegment) -> List[dict]:
        # Lock: model dipakai bersama antar sesi
        with self.engine_lock:
            if hasattr(self.engine, "set_context"):
                self.engine.set_context(self.config.question_text)
            return normalize_words(self.engine.transcribe(segment.audio))

    def _payload(self, update: Any, window: List[float], is_final: bool) -> dict:
        std = update.f0_std_5s_hz
        ends = [w["end"] for w in self.transcript.committed] + [w["end"] for w in self.transcript.partial]
        wpm, too_fast = self.tempo.update(self._now, ends)
        warnings = [w for w in update.active_warnings if not w.startswith("Tempo Bicara Terlalu Cepat")]
        if too_fast:
            warnings.insert(0, "Tempo Bicara Terlalu Cepat (>165 WPM selama >=3s)")
        pitch = "unknown" if std is None else ("monotone" if update.is_monotone else "dynamic")
        return LiveUpdate(
            session_id=self.config.session_id,
            question_index=self.config.question_index,
            timestamp_window=[round(max(0.0, t), 3) for t in window],
            is_final_segment=is_final,
            transcript=self.transcript.committed_text,
            partial_transcript=self.transcript.partial_text,
            words=update.transcript_words,
            metrics=Metrics(
                rolling_wpm=round(wpm, 1),
                cadence_status="too_fast" if too_fast else "normal",
                pitch_std_hz=None if std is None else round(std, 2),
                pitch_status=pitch,
                latency_ms=None if self._latency_ms is None else round(self._latency_ms, 1),
                stream_a_ms=round(self._stream_a_ms, 2),
                silence_duration_sec=round(update.silence_duration_sec, 3),
            ),
            fillers_detected=[
                FillerItem(word=f.raw_word, start=f.start_sec, end=f.end_sec, category=f.category)
                for f in update.confirmed_fillers
            ],
            pauses_detected=[
                PauseItem(
                    start=p.start_sec, end=p.end_sec,
                    duration_sec=round(p.duration_sec, 3), type=p.pause_type,
                )
                for p in update.recent_pauses
            ],
            active_warnings=warnings,
        ).model_dump()
