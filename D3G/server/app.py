"""D3-G 서버: 카메라 영상과 작업자·화재 AI-G 추론 결과를 MQTT 로 받아 웹으로 제공.
    카메라 프레임: topst/+/frame
    작업자·화재 결과: topst/ai-g/result, topst/ai-g-fire/result
    http://<D3-G IP>:8000/         영상 + 검출 박스
    http://<D3-G IP>:8000/docs     API 문서
"""
import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse

from .mqtt_receiver import INFERENCE_MODE_TOPIC, MqttReceiver

# 카메라·라벨은 설정하지 않는다: 영상 토픽이 들어오면 카메라가 추가되고, 라벨은 AI-G 결과에 실려 온다
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"
DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")
STREAM_POLL_S = 0.02


def load_config(path: Path) -> dict:
    """config.json 의 mqtt 설정 (broker, port, result_topic). 잘못되면 이유를 보여 주고 종료."""
    try:
        mqtt = json.loads(path.read_text(encoding="utf-8"))["mqtt"]
        return {"broker": str(mqtt["broker"]), "port": int(mqtt["port"]), "result_topic": str(mqtt["result_topic"])}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"설정 파일 오류 ({path}): {type(e).__name__}: {e}") from e


CONFIG = load_config(CONFIG_PATH)
receiver = MqttReceiver(CONFIG["broker"], CONFIG["port"], CONFIG["result_topic"], INFERENCE_MODE_TOPIC)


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
    # 카메라 이름은 영상 토픽이다 (/cameras 로 목록 확인)
    if not receiver.has_camera(camera):
        raise HTTPException(404, "등록된 카메라가 아님")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", **receiver.status()}


@app.get("/frame.jpg")
def frame(camera: str) -> Response:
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
def stream(camera: str) -> StreamingResponse:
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
