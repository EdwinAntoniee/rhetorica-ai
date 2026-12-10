"""
Owner Role: Role 1 (Backend Core)
Purpose: Menggabungkan hasil ASR dari jendela yang saling overlap tanpa kata dobel.

Aggregator (Role 3) hanya menambah kata (append), jadi setiap kata hanya boleh
dikirim SEKALI, yaitu setelah final. Kata dari segmen parsial hanya untuk preview.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

from app.core.buffer_manager import AudioSegment

Word = Dict[str, Any]


def _norm(word: str) -> str:
    return re.sub(r"\W+", "", word.lower())


class TranscriptCommitter:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.committed: List[Word] = []
        self.partial: List[Word] = []
        self._committed_until = 0.0

    @property
    def committed_text(self) -> str:
        return " ".join(w["word"] for w in self.committed)

    @property
    def partial_text(self) -> str:
        return " ".join(w["word"] for w in self.partial)

    def apply(self, segment: AudioSegment, words: List[Word]) -> List[Word]:
        """`words` bertimestamp relatif segmen. Return: kata yang baru dikunci."""
        new: List[Word] = []
        tail: List[Word] = []
        for w in words:
            text = str(w.get("word", "")).strip()
            if not text:
                continue
            item = {
                **w,
                "word": text,
                "start": segment.start_sec + float(w["start"]),
                "end": segment.start_sec + float(w["end"]),
            }
            mid = (item["start"] + item["end"]) / 2
            if mid < self._committed_until or self._is_duplicate(item):
                continue
            if segment.is_final and mid < segment.commit_until_sec:
                new.append(item)
                self.committed.append(item)
            else:
                tail.append(item)
        if segment.is_final:
            self._committed_until = max(self._committed_until, segment.commit_until_sec)
        self.partial = tail
        return new

    def _is_duplicate(self, item: Word) -> bool:
        """Jaga-jaga kalau timestamp ASR bergeser antar jendela."""
        if not self.committed:
            return False
        last = self.committed[-1]
        return _norm(last["word"]) == _norm(item["word"]) and item["start"] < last["end"] - 0.05
