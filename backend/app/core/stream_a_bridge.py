"""
Owner Role: Role 1 (Backend Core)
Purpose: Memuat kode Role 3 dari folder "Stream A/" tanpa mengubah file mereka.
Kalau nanti dipindah ke app/services/, cukup ubah file ini.
"""
from __future__ import annotations

import sys

from app.config import settings

_dir = str(settings.stream_a_dir)
if _dir not in sys.path:
    sys.path.append(_dir)

from acoustic_analyzer import AcousticAnalyzer, AcousticConfig  # noqa: E402
from aggregator import AggregatorConfig, RhetoricAggregator  # noqa: E402


def new_analyzer() -> AcousticAnalyzer:
    return AcousticAnalyzer(
        AcousticConfig(
            sample_rate=settings.sample_rate,
            vad_commit_silence_sec=settings.vad_reset_sec,
        )
    )


def new_aggregator() -> RhetoricAggregator:
    return RhetoricAggregator(
        AggregatorConfig(fillers_path=str(settings.stream_a_dir / "fillers_id.json"))
    )
