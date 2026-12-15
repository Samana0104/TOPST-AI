"""D3-G 서버: 카메라 영상과 작업자·화재 AI-G 추론 결과를 MQTT 로 받아 웹으로 제공.
    카메라 프레임: topst/+/frame
    작업자·화재 결과: topst/ai-g/result, topst/ai-g-fire/result
    http://<D3-G IP>:8000/         영상 + 검출 박스
    http://<D3-G IP>:8000/docs     API 문서
"""
import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse

from .mqtt_receiver import INFERENCE_MODE_TOPIC, CameraConfig, MqttReceiver

MQTT_HOST = os.environ.get("MQTT_HOST", "127.0.0.1")   # 브로커(mosquitto)는 D3-G 에서 돈다
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
# Camera 1 기본 입력 토픽. AI-G 는 topst/+/frame 패턴으로 모든 카메라 토픽을 구독한다.
FRAME_TOPIC = os.environ.get("FRAME_TOPIC", "topst/camera/frame")
RESULT_TOPIC = os.environ.get("RESULT_TOPIC", "topst/+/result")   # + = 보드 설정 이름
AI_G_RESULT_TOPIC = "topst/ai-g/result"
DETECTION_LABELS = "helmet,vest,person,fire,smoke"
DEFAULT_CAMERA = "camera1"
DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")
CAMERAS = {
    DEFAULT_CAMERA: CameraConfig(
        FRAME_TOPIC,
        os.environ.get("CAMERA1_RESULT_TOPIC", AI_G_RESULT_TOPIC),
        tuple(os.environ.get("CAMERA1_LABELS", DETECTION_LABELS).split(",")),
        frozenset(),
    ),
    "camera2": CameraConfig(
        os.environ.get("CAMERA2_FRAME_TOPIC", "topst/camera2/frame"),
        os.environ.get("CAMERA2_RESULT_TOPIC", AI_G_RESULT_TOPIC),
        tuple(os.environ.get("CAMERA2_LABELS", DETECTION_LABELS).split(",")),
        frozenset(),
    ),
}
STREAM_POLL_S = 0.02

receiver = MqttReceiver(MQTT_HOST, MQTT_PORT, CAMERAS, RESULT_TOPIC, INFERENCE_MODE_TOPIC)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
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


@app.post("/inference-mode")
def set_inference_mode(worker_enabled: bool = Body(), fire_enabled: bool = Body()) -> dict:
    if not receiver.set_inference_mode(worker_enabled, fire_enabled):
        raise HTTPException(503, "MQTT 브로커에 연결되지 않아 추론 모드를 변경하지 못함")
    return {"worker_enabled": worker_enabled, "fire_enabled": fire_enabled}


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
    """MQTT 로 받은 가장 최근 추론 결과. age_s = 받은 지 몇 초."""
    result, age = receiver.latest_result()
    if result is None:
        raise HTTPException(404, "아직 받은 추론 결과가 없음 (AI-G: ./run.sh mqtt)")
    return {**result, "age_s": round(age, 2)}
