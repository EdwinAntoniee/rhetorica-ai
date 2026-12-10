"""
Owner Role: Role 1 (Backend Core & WebSocket)
Purpose: Entrypoint FastAPI + endpoint WebSocket /ws/interview.

Protokol:
  Client: {"type":"start_session", ...}  -> Server: session_ready
  Client: binary PCM16 mono 16 kHz (250 ms) -> Server: rhetoric_update
  Client: {"type":"end_answer"}          -> Server: final_report
  Satu koneksi bisa dipakai untuk beberapa pertanyaan berurutan.

Jalankan dari folder backend/:  uvicorn app.main:app --reload
"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from app.config import settings
from app.core import stream_a_bridge
from app.core.asr_adapter import ASRRegistry
from app.core.session import InterviewSession
from app.schemas.ws_payload import EndAnswer, ErrorMessage, SessionReady, StartSession

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("rhetorica")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.asr = ASRRegistry(allow_mock=settings.allow_mock_asr)
    # Load model default saat startup supaya sesi pertama tidak lambat
    await asyncio.to_thread(app.state.asr.get, settings.active_asr_model)
    yield


app = FastAPI(title="Rhetorica AI Backend", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "default_asr": settings.active_asr_model}


@app.websocket("/ws/interview")
async def interview(ws: WebSocket) -> None:
    # CORS middleware tidak berlaku untuk WebSocket, jadi Origin dicek manual
    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        await ws.close(code=1008)
        return
    await ws.accept()

    send_lock = asyncio.Lock()  # dua task mengirim ke socket yang sama
    session: Optional[InterviewSession] = None

    async def send(payload: dict) -> None:
        async with send_lock:
            await ws.send_json(payload)

    async def error(code: str, message: str) -> None:
        await send(ErrorMessage(code=code, message=message).model_dump())

    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break

            raw = message.get("bytes")
            if raw is not None:
                if session is None:
                    await error("no_session", "Kirim start_session dulu")
                elif len(raw) % 2 or len(raw) > settings.max_chunk_bytes:
                    await error("bad_chunk", "Chunk harus PCM16 dan maksimal 2 detik")
                else:
                    await session.feed(raw)
                continue

            try:
                data = json.loads(message.get("text") or "")
                kind = data.get("type") if isinstance(data, dict) else None
                if kind == "start_session":
                    config = StartSession.model_validate(data)
                    if session:
                        await session.close()
                        session = None
                    name = config.asr_model or settings.active_asr_model
                    try:
                        engine, lock = await asyncio.to_thread(ws.app.state.asr.get, name)
                        analyzer = await asyncio.to_thread(stream_a_bridge.new_analyzer)
                        aggregator = stream_a_bridge.new_aggregator()
                    except Exception:
                        log.exception("Gagal memulai sesi")
                        await error("start_failed", f"Gagal memuat model untuk '{name}'")
                        continue
                    session = InterviewSession(config, analyzer, aggregator, engine, lock, send)
                    await send(
                        SessionReady(
                            session_id=config.session_id,
                            asr_model=name,
                            asr_is_mock=getattr(engine, "is_mock", False),
                        ).model_dump()
                    )
                elif kind == "end_answer":
                    EndAnswer.model_validate(data)
                    if session is None:
                        await error("no_session", "Tidak ada sesi aktif")
                    else:
                        await session.finish()
                        session = None
                else:
                    await error("unknown_type", "type harus start_session atau end_answer")
            except (json.JSONDecodeError, ValidationError):
                await error("bad_message", "Pesan JSON tidak valid")
    except WebSocketDisconnect:
        pass
    finally:
        if session:
            await session.close()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port)
