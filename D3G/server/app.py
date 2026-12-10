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
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import db
from .mqtt_receiver import MqttReceiver

MQTT_HOST = os.environ.get("MQTT_HOST", "127.0.0.1")   # 브로커(mosquitto)는 D3-G 에서 돈다
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
# Raspberry/main.py, TOPST/cpp/main.cpp 와 같은 토픽
FRAME_TOPIC = os.environ.get("FRAME_TOPIC", "topst/camera/frame")
RESULT_TOPIC = os.environ.get("RESULT_TOPIC", "topst/+/result")   # + = 보드 이름 (ai-g)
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


receiver = MqttReceiver(MQTT_HOST, MQTT_PORT, FRAME_TOPIC, RESULT_TOPIC, on_result=save_result)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    receiver.start()
    yield
    receiver.stop()


app = FastAPI(title="TOPST D3-G Server", lifespan=lifespan)

# 영상 위 canvas 에 /results/latest 의 박스를 그린다. 박스는 원본 프레임 픽셀 기준이라 화면 크기에 맞춰 늘린다
INDEX_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>TOPST</title></head>
<body>
<h3>TOPST camera</h3>
<div style="position:relative;display:inline-block">
  <img id="video" src="/stream" style="max-width:100%;display:block">
  <canvas id="boxes" style="position:absolute;left:0;top:0;width:100%;height:100%"></canvas>
</div>
<pre id="status">결과 대기 중</pre>
<script>
const STALE_S = 2;      // 이보다 오래된 결과는 지운다 (AI-G 가 멈춘 경우)
const POLL_MS = 200;
const video = document.getElementById("video");
const canvas = document.getElementById("boxes");
const statusText = document.getElementById("status");

function draw(result) {
  canvas.width = video.clientWidth;
  canvas.height = video.clientHeight;
  const g = canvas.getContext("2d");
  g.clearRect(0, 0, canvas.width, canvas.height);
  if (!result || result.age_s > STALE_S) {
    statusText.textContent = "결과 없음 (AI-G 확인: ./run.sh mqtt)";
    return;
  }
  const sx = canvas.width / result.width, sy = canvas.height / result.height;
  g.lineWidth = 2;
  g.strokeStyle = g.fillStyle = "lime";
  g.font = "14px sans-serif";
  for (const d of result.detections) {
    const [x1, y1, x2, y2] = d.box;
    g.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
    g.fillText(`${d.cls} ${d.score.toFixed(2)}`, x1 * sx + 2, Math.max(14, y1 * sy - 4));
  }
  statusText.textContent = `${result.board}: ${result.detections.length} 개, 추론 ${result.infer_ms.toFixed(1)} ms`;
}

async function poll() {
  try {
    const r = await fetch("/results/latest");
    draw(r.ok ? await r.json() : null);
  } catch (e) {
    draw(null);
  }
  setTimeout(poll, POLL_MS);
}
poll();
</script>
</body></html>"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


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
