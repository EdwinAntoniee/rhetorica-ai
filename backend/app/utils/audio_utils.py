"""
Owner Role: Role 1 (Backend Core)
Purpose: Konversi audio PCM 16-bit mono little-endian <-> NumPy float32 [-1, 1].
"""
from __future__ import annotations

import numpy as np


def pcm16_bytes_to_float32(raw: bytes) -> np.ndarray:
    if len(raw) % 2 != 0:
        raise ValueError("Panjang data PCM 16-bit harus genap")
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def float32_to_pcm16_bytes(samples: np.ndarray) -> bytes:
    """Dibutuhkan engine Vosk (Role 5)."""
    scaled = np.clip(np.asarray(samples, dtype=np.float32) * 32768.0, -32768, 32767)
    return scaled.astype("<i2").tobytes()
