"""D3-G 서버: 카메라 영상과 작업자·화재 AI-G 추론 결과를 MQTT 로 받아 웹으로 제공.
    카메라 프레임: topst/+/frame
    작업자·화재 결과: topst/ai-g/result, topst/ai-g-fire/result
    http://<D3-G IP>:8000/         영상 + 검출 박스
    http://<D3-G IP>:8000/docs     API 문서
"""
import asyncio
import json
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse

from .config import ConfigManager
from .event_store import EventStore
from .mqtt_receiver import INFERENCE_MODE_TOPIC, MAX_CAMERAS, MqttReceiver

# 카메라·라벨은 설정하지 않는다: 영상 토픽이 들어오면 카메라가 추가되고, 라벨은 AI-G 결과에 실려 온다
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"
DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")
STREAM_POLL_S = 0.02
STATUS_INTERVAL_S = 0.5
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
event_store = EventStore(DATA_DIR / "events.sqlite3", DATA_DIR / "event_images")
subscribers: set[asyncio.Event] = set()


try:
    config = ConfigManager(CONFIG_PATH)
except RuntimeError as err:
    raise SystemExit(str(err)) from err   # 설정 오류는 traceback 없이 이유만 보여 주고 종료
receiver = MqttReceiver(
    config.mqtt.broker, config.mqtt.port, config.mqtt.result_topic,
    INFERENCE_MODE_TOPIC, event_store,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    event_store.initialize()
    loop = asyncio.get_running_loop()
    receiver.start(lambda: loop.call_soon_threadsafe(notify_camera_subscribers))
    yield
    receiver.stop()


def notify_camera_subscribers() -> None:
    for subscriber in tuple(subscribers):
        subscriber.set()


app = FastAPI(title="TOPST D3-G Server", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return DASHBOARD_HTML.read_text(encoding="utf-8")


@app.get("/cameras")
def cameras() -> dict:
    return receiver.dashboard()


async def camera_events() -> AsyncIterator[str]:
    updated = asyncio.Event()
    subscribers.add(updated)
    try:
        while True:
            # 느린 연결에는 쌓인 알림을 합쳐 최신 상태만 보낸다.
            updated.clear()
            data = json.dumps(receiver.dashboard(), ensure_ascii=False, separators=(",", ":"))
            yield f"data: {data}\n\n"
            try:
                await asyncio.wait_for(updated.wait(), timeout=STATUS_INTERVAL_S)
            except asyncio.TimeoutError:
                # 추론이 멈춰도 수신률, 경과 시간, 연결 끊김을 갱신한다.
                pass
    finally:
        subscribers.discard(updated)


@app.get("/cameras/events")
async def stream_camera_events() -> StreamingResponse:
    return StreamingResponse(
        camera_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/inference-mode")
def set_inference_mode(
    worker_enabled: bool = Body(), fire_enabled: bool = Body(), camera: str | None = Body(default=None),
) -> dict:
    try:
        success = receiver.set_inference_mode(worker_enabled, fire_enabled, camera)
    except KeyError:
        raise HTTPException(404, "등록된 카메라가 아님") from None
    if not success:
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


@app.post("/frames")
def frames(sequences: list[tuple[str, int]]) -> Response:
    """요청한 순서의 인덱스를 필드명으로, 새 프레임 순번을 파일명으로 보낸다."""
    if len(sequences) > MAX_CAMERAS:
        raise HTTPException(400, "카메라 수 초과")
    boundary = secrets.token_hex(16)
    parts = []
    for index, (camera, last) in enumerate(sequences):
        seq, jpg = receiver.latest(camera)
        if jpg is None or seq == last:
            continue
        header = (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="{index}"; filename="{seq}"\r\n'
            'Content-Type: image/jpeg\r\n\r\n'
        )
        parts.extend((header.encode(), jpg, b"\r\n"))
    if not parts:
        return Response(status_code=204)
    parts.append(f"--{boundary}--\r\n".encode())
    return Response(b"".join(parts), media_type=f"multipart/form-data; boundary={boundary}")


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


@app.get("/events")
def events(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)) -> dict:
    return event_store.list_events(limit, offset)


@app.post("/events/image-saving")
def set_image_saving(enabled: bool = Body(embed=True)) -> dict:
    return {"image_saving": event_store.set_image_saving(enabled)}


@app.get("/events/{event_id}/image")
def event_image(event_id: int) -> FileResponse:
    image_path = event_store.image_path(event_id)
    if image_path is None:
        raise HTTPException(404, "저장된 감지 이미지가 없음")
    return FileResponse(image_path, media_type="image/jpeg")
