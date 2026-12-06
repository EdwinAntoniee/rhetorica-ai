"""
Owner Role: Role 1 (Backend Core)
Purpose: Konfigurasi global sistem Rhetorica AI.

Input: Environment variables (opsional dari file backend/.env).
Output: Objek `settings` yang dipakai buffer, pipeline, dan server.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass

REPO_ROOT = Path(__file__).resolve().parents[2]


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    # Audio
    sample_rate: int = 16000
    channels: int = 1
    chunk_ms: int = 250
    max_chunk_bytes: int = 64000  # 2 detik PCM16, di atas ini ditolak

    # Sliding window buffer
    window_sec: float = _float("WINDOW_SEC", 3.0)
    overlap_sec: float = _float("OVERLAP_SEC", 0.5)
    partial_step_sec: float = _float("PARTIAL_STEP_SEC", 0.5)
    vad_reset_sec: float = _float("VAD_RESET_SECONDS", 0.7)
    pre_roll_sec: float = _float("PRE_ROLL_SEC", 0.5)

    # ASR
    active_asr_model: str = os.getenv("ACTIVE_ASR_MODEL", "faster-whisper")
    allow_mock_asr: bool = _bool("ALLOW_MOCK_ASR", True)

    # Modul Role 3
    stream_a_dir: Path = Path(os.getenv("STREAM_A_DIR", str(REPO_ROOT / "Stream A")))

    # Server
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    cors_origins: tuple = tuple(
        os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    )


settings = Settings()
