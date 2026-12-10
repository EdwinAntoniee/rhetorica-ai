"""
Owner Role: Role 1, Role 2, Role 3
Purpose: Skema Pydantic untuk pesan WebSocket /ws/interview (mengikuti PRD 6.4).
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ---------- Client -> Server ----------
class StartSession(BaseModel):
    type: Literal["start_session"]
    session_id: str = Field(min_length=1, max_length=100)
    question_index: int = Field(default=1, ge=0)
    question_text: str = Field(default="", max_length=2000)
    asr_model: Optional[Literal["faster-whisper", "wav2vec2", "sherpa", "sherpa-onnx", "vosk"]] = None


class EndAnswer(BaseModel):
    type: Literal["end_answer"]


# ---------- Server -> Client ----------
class SessionReady(BaseModel):
    type: Literal["session_ready"] = "session_ready"
    session_id: str
    asr_model: str
    asr_is_mock: bool


class Metrics(BaseModel):
    rolling_wpm: float
    cadence_status: Literal["normal", "too_fast"]
    pitch_std_hz: Optional[float]
    pitch_status: Literal["dynamic", "monotone", "unknown"]
    latency_ms: Optional[float]  # null sampai ASR pertama selesai
    stream_a_ms: float
    silence_duration_sec: float


class FillerItem(BaseModel):
    word: str
    start: float
    end: float
    category: str


class PauseItem(BaseModel):
    start: float
    end: float
    duration_sec: float
    type: str


class LiveUpdate(BaseModel):
    type: Literal["rhetoric_update"] = "rhetoric_update"
    session_id: str
    question_index: int
    timestamp_window: List[float]
    is_final_segment: bool
    transcript: str  # kata yang sudah final (kumulatif)
    partial_transcript: str  # preview, masih bisa berubah
    words: List[Dict[str, Any]]  # kata final + flag is_filler untuk highlight
    metrics: Metrics
    fillers_detected: List[FillerItem]  # kumulatif: client cukup replace
    pauses_detected: List[PauseItem]  # kumulatif: client cukup replace
    active_warnings: List[str]


class FinalReport(BaseModel):
    type: Literal["final_report"] = "final_report"
    session_id: str
    question_index: int
    report: Dict[str, Any]


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str
