"""카메라별 최신 JPEG, 추론 결과 및 MQTT 수신 지표."""
import json
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import paho.mqtt.client as mqtt


RECONNECT_MIN_S = 1
RECONNECT_MAX_S = 10
RATE_WINDOW_S = 5.0
STALE_S = 2.0
INFERENCE_MODE_TOPIC = "topst/inference/mode"
FIRE_RESULT_TOPIC = "topst/ai-g-fire/result"
INFERENCE_MODE_QOS = 1
# 카메라는 아무 토픽으로나 보낼 수 있어서 전체를 구독하고, 결과 토픽이 아닌 JPEG 를 영상으로 받는다
FRAME_FILTER = "#"
JPEG_MAGIC = b"\xff\xd8"
# 처음 보는 토픽은 카메라로 자동 추가한다. 메모리가 끝없이 늘지 않게 개수를 막고, 끊긴 것은 지운다
MAX_CAMERAS = 16
DYNAMIC_CAMERA_TTL_S = 60.0


@dataclass(frozen=True)
class CameraConfig:
    frame_topic: str
    result_topic: str
    labels: tuple[str, ...]
    alert_labels: frozenset[str]


@dataclass
class CameraState:
    frame: bytes | None = None
    frames: int = 0
    frame_at: float = 0.0
    active_since: float = 0.0
    result: dict | None = None
    results: int = 0
    result_at: float = 0.0
    fire_result: dict | None = None
    fire_results: int = 0
    fire_result_at: float = 0.0
    last_alert_at: float | None = None
    fire_last_alert_at: float | None = None
    frame_times: deque[float] = field(default_factory=deque)
    result_times: deque[float] = field(default_factory=deque)
    fire_result_times: deque[float] = field(default_factory=deque)


def recent_rate(times: deque[float], now: float) -> float:
    while times and now - times[0] >= RATE_WINDOW_S:
        times.popleft()
    return round(len(times) / RATE_WINDOW_S, 1)


def valid_detection(detection: Any) -> bool:
    if not isinstance(detection, dict):
        return False
    cls = detection.get("cls")
    score = detection.get("score")
    box = detection.get("box")
    return (
        type(cls) is int and cls >= 0
        and type(score) in (int, float) and 0 <= score <= 1
        and isinstance(box, list) and len(box) == 4
        and all(type(value) in (int, float) and abs(value) <= 2**31 for value in box)
    )


def valid_result(result: dict) -> bool:
    width, height = result.get("width"), result.get("height")
    infer_ms, detections = result.get("infer_ms"), result.get("detections")
    return (
        type(width) is int and 0 < width <= 2**31
        and type(height) is int and 0 < height <= 2**31
        and type(infer_ms) in (int, float) and 0 <= infer_ms <= 2**31
        and isinstance(detections, list) and all(valid_detection(d) for d in detections)
    )


def record_result(state: CameraState, result: dict, now: float) -> None:
    # 화면은 추론 규격에 정의된 필드만 사용한다.
    state.result = {key: result[key] for key in ("width", "height", "infer_ms")}
    state.result["detections"] = [
        {key: d[key] for key in ("cls", "score", "box")} for d in result["detections"]
    ]
    state.results += 1
    state.result_at = now
    state.result_times.append(now)
    recent_rate(state.result_times, now)


class MqttReceiver:
    def __init__(self, host: str, port: int, cameras: dict[str, CameraConfig], result_topic: str,
                 inference_mode_topic: str = INFERENCE_MODE_TOPIC) -> None:
        self.host, self.port = host, port
        self._inference_mode_topic = inference_mode_topic
        self._worker_enabled = True
        self._fire_enabled = True
        self.cameras = dict(cameras)          # 자동 추가 카메라가 붙으므로 복사본
        self._dynamic: set[str] = set()
        self._rejected: set[str] = set()
        self._lock = threading.Lock()
        self._states = {name: CameraState() for name in cameras}
        self._frame_cameras = {cfg.frame_topic: name for name, cfg in cameras.items()}
        self._default_result_cameras: dict[str, str] = {}
        for name, cfg in cameras.items():
            # camera 필드가 없는 기존 결과는 같은 토픽을 쓰는 첫 카메라에 연결한다.
            self._default_result_cameras.setdefault(cfg.result_topic, name)
        if len(self._frame_cameras) != len(cameras):
            raise ValueError("카메라별 영상 토픽은 서로 달라야 함")
        self._result: dict | None = None
        self._result_at = 0.0
        self._results = 0

        # 결과 필터에 맞는 메시지는 결과로, 나머지는 on_message(영상)로 간다.
        result_filters = [result_topic]
        result_topics = self._default_result_cameras.keys() | {FIRE_RESULT_TOPIC}
        result_filters.extend(topic for topic in result_topics
                              if not mqtt.topic_matches_sub(result_topic, topic))
        self._subscriptions = [(FRAME_FILTER, 0)]
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="topst-d3g")
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_frame
        for topic in result_filters:
            self._client.message_callback_add(topic, self._on_result_message)
        self._client.reconnect_delay_set(min_delay=RECONNECT_MIN_S, max_delay=RECONNECT_MAX_S)

    def start(self) -> None:
        # 브로커가 늦게 떠도 서버는 뜨고, 백그라운드에서 재연결한다.
        self._client.connect_async(self.host, self.port)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any,
                    properties: Any) -> None:
        if not reason_code.is_failure:
            client.subscribe(self._subscriptions)
            with self._lock:
                payload = self._mode_payload(self._worker_enabled, self._fire_enabled)
                info = client.publish(
                    self._inference_mode_topic, payload, qos=INFERENCE_MODE_QOS, retain=True,
                )
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                print(f"[mqtt] 추론 모드 상태 전송 실패: {mqtt.error_string(info.rc)}")

    @staticmethod
    def _mode_payload(worker_enabled: bool, fire_enabled: bool) -> bytes:
        if worker_enabled and fire_enabled:
            return b"both"
        if worker_enabled:
            return b"construction"
        if fire_enabled:
            return b"fire"
        return b"off"

    def set_inference_mode(self, worker_enabled: bool, fire_enabled: bool) -> bool:
        payload = self._mode_payload(worker_enabled, fire_enabled)
        with self._lock:
            if not self._client.is_connected():
                return False
            info = self._client.publish(
                self._inference_mode_topic, payload, qos=INFERENCE_MODE_QOS, retain=True,
            )
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                print(f"[mqtt] 추론 모드 전송 실패: {mqtt.error_string(info.rc)}")
                return False
            self._worker_enabled = worker_enabled
            self._fire_enabled = fire_enabled
            for state in self._states.values():
                if not worker_enabled:
                    state.result = None
                if not fire_enabled:
                    state.fire_result = None
            return True

    def _on_frame(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        # 전체를 구독하므로 영상이 아닌 메시지도 온다
        if not msg.payload.startswith(JPEG_MAGIC):
            return
        with self._lock:
            name = self._frame_cameras.get(msg.topic)
            if name is None:
                name = self._add_camera(msg.topic)
                if name is None:
                    return
            state = self._states[name]
            now = time.monotonic()
            if state.frame is None or now - state.frame_at > STALE_S:
                state.active_since = now
            state.frame = msg.payload
            state.frames += 1
            state.frame_at = now
            state.frame_times.append(now)
            recent_rate(state.frame_times, now)

    def _add_camera(self, topic: str) -> str | None:
        """처음 보는 영상 토픽을 카메라로 추가한다 (추론 결과 연결 없이 영상만). _lock 안에서 부른다."""
        if len(self._states) >= MAX_CAMERAS or topic in self._states:
            if topic not in self._rejected:
                self._rejected.add(topic)
                print(f"[mqtt] 카메라를 더 추가할 수 없어 무시: {topic} (최대 {MAX_CAMERAS})")
            return None
        labels = next(iter(self.cameras.values())).labels
        self.cameras[topic] = CameraConfig(topic, "", labels, frozenset())
        self._states[topic] = CameraState()
        self._frame_cameras[topic] = topic
        self._dynamic.add(topic)
        print(f"[mqtt] 새 카메라: {topic}")
        return topic

    def _drop_stale_cameras(self, now: float) -> None:
        """영상이 오래 끊긴 자동 추가 카메라를 지운다. _lock 안에서 부른다."""
        for name in [n for n in self._dynamic if now - self._states[n].frame_at > DYNAMIC_CAMERA_TTL_S]:
            del self.cameras[name], self._states[name], self._frame_cameras[name]
            self._dynamic.discard(name)
            self._rejected.clear()           # 자리가 났으니 막혔던 토픽도 다시 받는다
            print(f"[mqtt] 끊긴 카메라 제거: {name}")

    def has_camera(self, camera: str) -> bool:
        with self._lock:
            return camera in self._states

    def _on_result_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        try:
            result = json.loads(msg.payload)
        except ValueError:
            print(f"[mqtt] 결과 JSON 아님: {msg.topic}")
            return
        if not isinstance(result, dict):
            print(f"[mqtt] 결과 형식 아님: {msg.topic}")
            return

        frame_topic = result.get("frame_topic")
        if frame_topic is not None and not isinstance(frame_topic, str):
            print(f"[mqtt] 결과 frame_topic 형식 오류: {msg.topic}")
            return
        with self._lock:
            now = time.monotonic()
            self._result = result
            self._result_at = now
            self._results += 1
            if isinstance(frame_topic, str):
                camera = self._frame_cameras.get(frame_topic)
            else:
                camera = result.get("camera", self._default_result_cameras.get(msg.topic))
                if msg.topic == FIRE_RESULT_TOPIC and camera is None:
                    camera = "camera2"
            state = self._states.get(camera) if isinstance(camera, str) else None
            if state is None or not valid_result(result):
                return
            if msg.topic == FIRE_RESULT_TOPIC:
                if self._fire_enabled:
                    state.fire_result = {
                        key: result[key] for key in ("width", "height", "infer_ms")
                    }
                    state.fire_result["detections"] = [
                        {key: d[key] for key in ("cls", "score", "box")}
                        for d in result["detections"]
                    ]
                    state.fire_results += 1
                    state.fire_result_at = now
                    state.fire_result_times.append(now)
                    recent_rate(state.fire_result_times, now)
                    if any(d["cls"] in (0, 1) for d in result["detections"]):
                        state.fire_last_alert_at = time.time()
                return
            cfg = self.cameras.get(camera)
            if self._worker_enabled and cfg is not None:
                if frame_topic is None and cfg.result_topic != msg.topic:
                    return
                record_result(state, result, now)
                if any(d["cls"] < len(cfg.labels) and cfg.labels[d["cls"]] in cfg.alert_labels
                       for d in result["detections"]):
                    state.last_alert_at = time.time()

    def latest(self, camera: str) -> tuple[int, bytes | None]:
        """(순번, JPEG). 순번이 같으면 새 프레임이 아니다. 지워진 카메라면 (0, None)."""
        with self._lock:
            state = self._states.get(camera)
            if state is None:
                return 0, None
            return state.frames, state.frame

    def latest_result(self) -> tuple[dict | None, float | None]:
        with self._lock:
            if self._result is None:
                return None, None
            return self._result, time.monotonic() - self._result_at

    def status(self, camera: str) -> dict:
        """기존 /health 응답에 쓰는 전체 결과 수와 기본 카메라 상태."""
        with self._lock:
            state = self._states[camera]
            now = time.monotonic()
            return {
                "mqtt_connected": self._client.is_connected(),
                "frames": state.frames,
                "last_frame_age_s": round(now - state.frame_at, 2) if state.frames else None,
                "results": self._results,
                "last_result_age_s": round(now - self._result_at, 2) if self._results else None,
            }

    def dashboard(self) -> dict:
        with self._lock:
            now = time.monotonic()
            self._drop_stale_cameras(now)
            cameras = {}
            for name, state in self._states.items():
                frame_age = now - state.frame_at if state.frames else None
                result_age = now - state.result_at if state.results else None
                fire_result_age = now - state.fire_result_at if state.fire_results else None
                frame_live = frame_age is not None and frame_age <= STALE_S
                result_live = (frame_live and result_age is not None and result_age <= STALE_S
                               and state.result_at >= state.active_since)
                fire_result_live = (
                    frame_live and fire_result_age is not None and fire_result_age <= STALE_S
                    and state.fire_result_at >= state.active_since
                )
                cameras[name] = {
                    "frames": state.frames,
                    "frame_fps": recent_rate(state.frame_times, now),
                    "frame_age_s": round(frame_age, 2) if frame_age is not None else None,
                    "frame_live": frame_live,
                    "results": state.results,
                    "result_fps": recent_rate(state.result_times, now),
                    "result_age_s": round(result_age, 2) if result_age is not None else None,
                    "result_live": result_live,
                    "result": state.result,
                    "last_alert_at": state.last_alert_at,
                    "fire_results": state.fire_results,
                    "fire_result_fps": recent_rate(state.fire_result_times, now),
                    "fire_result_age_s": round(fire_result_age, 2) if fire_result_age is not None else None,
                    "fire_result_live": fire_result_live,
                    "fire_result": state.fire_result,
                    "fire_last_alert_at": state.fire_last_alert_at,
                    "labels": self.cameras[name].labels,
                    "alert_labels": sorted(self.cameras[name].alert_labels),
                }
            return {
                "mqtt_connected": self._client.is_connected(),
                "worker_enabled": self._worker_enabled,
                "fire_enabled": self._fire_enabled,
                "cameras": cameras,
            }
