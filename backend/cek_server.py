"""Cek backend: kirim file .wav ke server per 250 ms, seperti mikrofon asli.
Pakai (dari folder backend/, server sudah jalan):  python cek_server.py
"""
import asyncio
import json
import sys

import numpy as np
import soundfile as sf
import websockets
from scipy.signal import resample

URL = "ws://127.0.0.1:8000/ws/interview"


async def main(path: str) -> None:
    data, sr = sf.read(path, dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != 16000:
        data = resample(data, int(len(data) * 16000 / sr))
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")

    async with websockets.connect(URL) as ws:
        await ws.send(json.dumps({"type": "start_session", "session_id": "cek"}))
        print(await ws.recv())

        async def receive() -> None:
            async for raw in ws:
                msg = json.loads(raw)
                if msg["type"] == "rhetoric_update":
                    m = msg["metrics"]
                    tag = "FINAL " if msg["is_final_segment"] else "      "
                    print(f"{tag}t={msg['timestamp_window'][1]:5.2f}s wpm={m['rolling_wpm']:5.1f} "
                          f"pitch={m['pitch_status']:8} diam={m['silence_duration_sec']:.2f}s "
                          f"| {msg['partial_transcript'][:40]}")
                else:
                    print(json.dumps(msg, indent=2, ensure_ascii=False))
                    if msg["type"] == "final_report":
                        return

        receiver = asyncio.create_task(receive())
        for i in range(0, len(pcm), 4000):
            await ws.send(pcm[i : i + 4000].tobytes())
            await asyncio.sleep(0.25)
        await ws.send(json.dumps({"type": "end_answer"}))
        await receiver


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "../Stream A/tes_suara.wav"))
