import os
import sys

_BACKEND = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
if not os.path.isdir(_BACKEND):
    raise ImportError(f"Folder backend tidak ditemukan di {_BACKEND}. Jalankan dari dalam repo Rhetorica AI.")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from app.services.stream_b.whisper_engine import FasterWhisperEngine, WhisperEngine
from app.services.stream_b.base import TARGET_SR
