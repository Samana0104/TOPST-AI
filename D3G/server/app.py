"""D3-G 서버: Raspberry Pi 카메라 영상(MQTT) 수신 → (AI-G 추론 요청) → 웹으로 제공.
    http://<D3-G IP>:8000/         영상 보기
    http://<D3-G IP>:8000/docs     API 문서
"""
import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import db
from .camera import FrameReceiver

MQTT_HOST = os.environ.get("MQTT_HOST", "127.0.0.1")   # 브로커(mosquitto)는 D3-G 에서 돈다
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
FRAME_TOPIC = os.environ.get("FRAME_TOPIC", "topst/camera/frame")
STREAM_POLL_S = 0.02

receiver = FrameReceiver(MQTT_HOST, MQTT_PORT, FRAME_TOPIC)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    receiver.start()
    yield
    receiver.stop()


app = FastAPI(title="TOPST D3-G Server", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return "<h3>TOPST camera</h3><img src='/stream' style='max-width:100%'>"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "camera": receiver.status()}


@app.get("/frame.jpg")
def frame() -> Response:
    _, jpg = receiver.latest()
    if jpg is None:
        raise HTTPException(404, "아직 받은 프레임이 없음 (카메라/MQTT 확인)")
    return Response(jpg, media_type="image/jpeg")


async def mjpeg() -> AsyncIterator[bytes]:
    last = -1
    while True:
        seq, jpg = receiver.latest()
        if jpg is not None and seq != last:
            last = seq
            yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n"
        await asyncio.sleep(STREAM_POLL_S)


@app.get("/stream")
def stream() -> StreamingResponse:
    return StreamingResponse(mjpeg(), media_type="multipart/x-mixed-replace; boundary=frame")


# TODO: 프레임을 AI-G 로 보내 추론 결과를 받아 /results 에 저장 (AI-G NPU 서버 구현 후)


class ResultIn(BaseModel):
    board: str          # "ai-g"
    data: dict          # 추론 결과 (형식은 후처리 정해지면 구체화)


@app.post("/results")
def post_result(result: ResultIn) -> dict:
    return {"id": db.add_result(result.board, result.data)}


@app.get("/results")
def get_results(board: Optional[str] = None, limit: int = db.DEFAULT_LIMIT) -> list[dict]:
    return db.list_results(board, limit)
