"""
Owner Role: Role 1 (Backend Core)
Purpose: Uji alur WebSocket lengkap dengan mock ASR.
"""
import numpy as np
from fastapi.testclient import TestClient

from app.main import app


def tone():
    t = np.arange(4000) / 16000
    return (0.25 * np.sin(2 * np.pi * 150 * t) * 32767).astype("<i2").tobytes()


def until(ws, kind):
    seen = []
    while True:
        seen.append(ws.receive_json())
        if seen[-1]["type"] == kind:
            return seen


def test_full_flow_and_errors():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/interview") as ws:
            ws.send_bytes(tone())
            assert ws.receive_json()["code"] == "no_session"
            ws.send_text("bukan json")
            assert ws.receive_json()["code"] == "bad_message"
            for question in (1, 2):  # dua pertanyaan di satu koneksi
                ws.send_json({"type": "start_session", "session_id": "s", "question_index": question})
                assert ws.receive_json()["type"] == "session_ready"
                ws.send_bytes(b"\x00")
                assert ws.receive_json()["code"] == "bad_chunk"
                for _ in range(16):
                    ws.send_bytes(tone())
                ws.send_json({"type": "end_answer"})
                msgs = until(ws, "final_report")
                assert msgs[-1]["question_index"] == question
                assert "rhetoric_score" in msgs[-1]["report"]
                assert any(m["type"] == "rhetoric_update" for m in msgs)


def test_empty_answer_has_no_score():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/interview") as ws:
            ws.send_json({"type": "start_session", "session_id": "kosong"})
            assert ws.receive_json()["type"] == "session_ready"
            ws.send_json({"type": "end_answer"})
            report = until(ws, "final_report")[-1]["report"]
            assert report["no_speech"] is True
            assert report["rhetoric_score"] is None
