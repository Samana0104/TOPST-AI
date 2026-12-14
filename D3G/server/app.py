"""D3-G 서버: Raspberry Pi 카메라 영상과 AI-G 추론 결과를 MQTT 로 받아 웹으로 제공.
    Pi ──topst/camera/frame──▶ 브로커(D3-G) ──▶ AI-G (NPU 추론) ──topst/ai-g/result──▶ 여기
    http://<D3-G IP>:8000/         영상 + 검출 박스
    http://<D3-G IP>:8000/docs     API 문서
"""
import asyncio
import os
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import db
from .mqtt_receiver import CameraConfig, MqttReceiver

MQTT_HOST = os.environ.get("MQTT_HOST", "127.0.0.1")   # 브로커(mosquitto)는 D3-G 에서 돈다
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
# Client/config.json, TOPST/cpp/main.cpp 와 같은 토픽
FRAME_TOPIC = os.environ.get("FRAME_TOPIC", "topst/camera/frame")
RESULT_TOPIC = os.environ.get("RESULT_TOPIC", "topst/+/result")   # + = 보드 설정 이름
DEFAULT_CAMERA = "camera1"
DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")
CAMERAS = {
    DEFAULT_CAMERA: CameraConfig(
        FRAME_TOPIC,
        os.environ.get("CAMERA1_RESULT_TOPIC", "topst/ai-g/result"),
        tuple(os.environ.get("CAMERA1_LABELS", "helmet,no-helmet,no-vest,person,vest").split(",")),
        frozenset({"no-helmet", "no-vest"}),
    ),
    "camera2": CameraConfig(
        os.environ.get("CAMERA2_FRAME_TOPIC", "topst/camera2/frame"),
        os.environ.get("CAMERA2_RESULT_TOPIC", "topst/ai-g-fire/result"),
        tuple(os.environ.get("CAMERA2_LABELS", "Fire,Smoke").split(",")),
        frozenset({"Fire", "Smoke"}),
    ),
}
STREAM_POLL_S = 0.02
# shortcut: 결과는 초당 수 회 오므로 DB 에는 검출이 있는 결과만 보드마다 이 간격으로 저장한다.
#           전부 남겨야 하거나 이벤트(새 물체 등장) 기준 저장이 필요하면 바꾼다
RESULT_SAVE_INTERVAL_S = 1.0

_save_lock = threading.Lock()
_last_saved: dict[str, float] = {}


def save_result(result: dict) -> None:
    """MQTT 스레드에서 불린다. 검출이 있는 결과만, 보드마다 RESULT_SAVE_INTERVAL_S 에 한 번 저장."""
    if not result.get("detections"):
        return
    board = str(result.get("board", "unknown"))
    now = time.monotonic()
    with _save_lock:
        if now - _last_saved.get(board, float("-inf")) < RESULT_SAVE_INTERVAL_S:
            return
        _last_saved[board] = now
    db.add_result(board, result)


receiver = MqttReceiver(MQTT_HOST, MQTT_PORT, CAMERAS, RESULT_TOPIC, on_result=save_result)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    receiver.start()
    yield
    receiver.stop()


app = FastAPI(title="TOPST D3-G Server", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return DASHBOARD_HTML.read_text(encoding="utf-8")


@app.get("/cameras")
def cameras() -> dict:
    return receiver.dashboard()


def check_camera(camera: str) -> None:
    # CAMERAS 외에 처음 보는 영상 토픽으로 자동 추가된 카메라도 있다
    if not receiver.has_camera(camera):
        raise HTTPException(404, "등록된 카메라가 아님")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "camera": receiver.status(DEFAULT_CAMERA)}


@app.get("/frame.jpg")
def frame(camera: str = DEFAULT_CAMERA) -> Response:
    check_camera(camera)
    _, jpg = receiver.latest(camera)
    if jpg is None:
        raise HTTPException(404, "아직 받은 프레임이 없음 (카메라/MQTT 확인)")
    return Response(jpg, media_type="image/jpeg")


async def mjpeg(camera: str) -> AsyncIterator[bytes]:
    last = -1
    while True:
        seq, jpg = receiver.latest(camera)
        if jpg is not None and seq != last:
            last = seq
            yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n"
        await asyncio.sleep(STREAM_POLL_S)


@app.get("/stream")
def stream(camera: str = DEFAULT_CAMERA) -> StreamingResponse:
    check_camera(camera)
    return StreamingResponse(
        mjpeg(camera),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/results/latest")
def latest_result() -> dict:
    """MQTT 로 받은 가장 최근 추론 결과 (DB 저장 여부와 무관). age_s = 받은 지 몇 초."""
    result, age = receiver.latest_result()
    if result is None:
        raise HTTPException(404, "아직 받은 추론 결과가 없음 (AI-G: ./run.sh mqtt)")
    return {**result, "age_s": round(age, 2)}


class ResultIn(BaseModel):
    board: str          # "ai-g"
    data: dict          # 추론 결과 (MQTT 결과와 같은 형식: width, height, infer_ms, detections)


@app.post("/results")
def post_result(result: ResultIn) -> dict:
    return {"id": db.add_result(result.board, result.data)}


@app.get("/results")
def get_results(board: Optional[str] = None, limit: int = db.DEFAULT_LIMIT) -> list[dict]:
    return db.list_results(board, limit)
