"""카메라별 최신 JPEG, 추론 결과 및 MQTT 수신 지표."""
import json
import sqlite3
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import paho.mqtt.client as mqtt

from .event_store import ALERT_LABELS, EventStore

ALERT_REFRESH_S = 0.5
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
MAX_CAMERAS = 16
CAMERA_TTL_S = 60.0
# 라벨은 AI-G 결과에 실려 온다 (TOPST/*.json). 이상한 값이 와도 메모리가 크게 늘지 않게 막는다
MAX_LABELS = 1000
MAX_LABEL_LEN = 100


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
    alert_sent_at: float | None = None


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


def valid_labels(labels: Any) -> bool:
    return (
        isinstance(labels, list) and len(labels) <= MAX_LABELS
        and all(isinstance(label, str) and len(label) <= MAX_LABEL_LEN for label in labels)
    )


def valid_result(result: dict) -> bool:
    width, height = result.get("width"), result.get("height")
    infer_ms, detections = result.get("infer_ms"), result.get("detections")
    return (
        valid_labels(result.get("labels", [])) and valid_labels(result.get("alert_labels", []))
        and type(width) is int and 0 < width <= 2**31
        and type(height) is int and 0 < height <= 2**31
        and type(infer_ms) in (int, float) and 0 <= infer_ms <= 2**31
        and isinstance(detections, list) and all(valid_detection(d) for d in detections)
    )


def screen_result(result: dict) -> dict:
    """화면은 추론 규격에 정의된 필드만 사용한다. 라벨이 없는 옛 AI-G 결과는 빈 목록."""
    screen = {key: result[key] for key in ("width", "height", "infer_ms")}
    screen["detections"] = [{key: d[key] for key in ("cls", "score", "box")} for d in result["detections"]]
    screen["labels"] = list(result.get("labels", []))
    screen["alert_labels"] = list(result.get("alert_labels", []))
    return screen


def has_alert(result: dict) -> bool:
    labels, alert_labels = result["labels"], result["alert_labels"]
    return any(d["cls"] < len(labels) and labels[d["cls"]] in alert_labels for d in result["detections"])


def record_result(state: CameraState, result: dict, now: float) -> None:
    state.result = screen_result(result)
    if has_alert(state.result):
        state.last_alert_at = time.time()
    state.results += 1
    state.result_at = now
    state.result_times.append(now)
    recent_rate(state.result_times, now)


class MqttReceiver:
    def __init__(self, host: str, port: int, result_topic: str,
                 inference_mode_topic: str = INFERENCE_MODE_TOPIC,
                 event_store: EventStore | None = None) -> None:
        self.host, self.port = host, port
        self._inference_mode_topic = inference_mode_topic
        self._event_store = event_store
        self._default_mode = (True, True)
        self._camera_modes: dict[str, tuple[bool, bool]] = {}
        self._rejected: set[str] = set()
        self._lock = threading.Lock()
        self._states: dict[str, CameraState] = {}   # 영상 토픽 -> 상태
        self._result: dict | None = None
        self._result_at = 0.0
        self._results = 0
        self._notify: Callable[[], None] = lambda: None

        # 결과 필터에 맞는 메시지는 결과로, 나머지는 on_message(영상)로 간다.
        result_filters = [result_topic]
        if not mqtt.topic_matches_sub(result_topic, FIRE_RESULT_TOPIC):
            result_filters.append(FIRE_RESULT_TOPIC)
        self._subscriptions = [(FRAME_FILTER, 0)]
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="topst-d3g")
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = lambda *_: self._notify()
        self._client.on_message = self._on_frame
        for topic in result_filters:
            self._client.message_callback_add(topic, self._on_result_message)
        self._client.reconnect_delay_set(min_delay=RECONNECT_MIN_S, max_delay=RECONNECT_MAX_S)

    def start(self, notify: Callable[[], None] | None = None) -> None:
        if notify is not None:
            self._notify = notify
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
                self._publish_modes(self._default_mode, self._camera_modes)
            self._notify()

    @staticmethod
    def _mode_name(worker_enabled: bool, fire_enabled: bool) -> str:
        if worker_enabled and fire_enabled:
            return "both"
        if worker_enabled:
            return "construction"
        if fire_enabled:
            return "fire"
        return "off"

    def _publish_modes(self, default: tuple[bool, bool], modes: dict[str, tuple[bool, bool]]) -> bool:
        # retained 메시지 하나로 AI-G 재연결 시 모든 카메라 설정을 복원한다.
        name = self._mode_name(*default)
        payload = name.encode()
        if modes:
            cameras = {topic: self._mode_name(*mode) for topic, mode in modes.items()}
            payload = json.dumps({"default": name, "cameras": cameras}).encode()
        info = self._client.publish(self._inference_mode_topic, payload, qos=INFERENCE_MODE_QOS, retain=True)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            print(f"[mqtt] 추론 모드 전송 실패: {mqtt.error_string(info.rc)}")
            return False
        return True

    def set_inference_mode(self, worker_enabled: bool, fire_enabled: bool, camera: str | None = None) -> bool:
        mode = (worker_enabled, fire_enabled)
        with self._lock:
            if camera is not None and camera not in self._states:
                raise KeyError(camera)
            if not self._client.is_connected():
                return False

            # camera 생략 시 전체 설정과 새 카메라의 기본값을 바꾼다.
            default = mode if camera is None else self._default_mode
            modes = {} if camera is None else self._camera_modes.copy()
            if camera is not None:
                if mode == default:
                    modes.pop(camera, None)
                else:
                    modes[camera] = mode
            if not self._publish_modes(default, modes):
                return False
            self._default_mode = default
            self._camera_modes = modes
            for frame_topic, state in self._states.items():
                if camera is not None and camera != frame_topic:
                    continue
                if not worker_enabled:
                    state.result = None
                    state.result_times.clear()
                if not fire_enabled:
                    state.fire_result = None
                    state.fire_result_times.clear()
                    self._update_alert(frame_topic, state, False, time.monotonic())
        self._notify()
        return True

    def _update_alert(self, frame_topic: str, state: CameraState, active: bool, now: float) -> None:
        """상태 변화는 즉시 발행하고, 감지가 이어지면 부저의 만료 시간을 갱신한다."""
        if state.alert_sent_at is None:
            if not active:
                return
        elif active and now - state.alert_sent_at < ALERT_REFRESH_S:
            return

        event = {"type": "fire" if active else "clear", "detected_at": time.time()}
        info = self._client.publish(f"{frame_topic}/alert", json.dumps(event), qos=1, retain=False)
        if info.rc == mqtt.MQTT_ERR_SUCCESS:
            state.alert_sent_at = now if active else None
        else:
            print(f"[mqtt] 화재 경고 발행 실패: {frame_topic}, rc={info.rc}")

    def _on_frame(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        # 전체를 구독하므로 영상이 아닌 메시지도 온다
        if not msg.payload.startswith(JPEG_MAGIC):
            return
        with self._lock:
            now = time.monotonic()
            state = self._states.get(msg.topic)
            if state is None:
                state = self._add_camera(msg.topic, now)
                if state is None:
                    return
            resumed = state.frame is None or now - state.frame_at > STALE_S
            if resumed:
                state.active_since = now
            state.frame = msg.payload
            state.frames += 1
            state.frame_at = now
            state.frame_times.append(now)
            recent_rate(state.frame_times, now)
        if resumed:
            self._notify()

    def _add_camera(self, topic: str, now: float) -> CameraState | None:
        """처음 보는 영상 토픽을 카메라로 추가한다. _lock 안에서 부른다."""
        self._drop_stale_cameras(now)        # 대시보드를 아무도 안 열어도 자리가 나게
        if len(self._states) >= MAX_CAMERAS:
            if topic not in self._rejected:
                self._rejected.add(topic)
                print(f"[mqtt] 카메라를 더 추가할 수 없어 무시: {topic} (최대 {MAX_CAMERAS})")
            return None
        state = CameraState()
        self._states[topic] = state
        print(f"[mqtt] 새 카메라: {topic}")
        return state

    def _drop_stale_cameras(self, now: float) -> None:
        """영상이 CAMERA_TTL_S 넘게 끊긴 카메라를 지운다. _lock 안에서 부른다."""
        previous_count = len(self._camera_modes)
        for name in [n for n, state in self._states.items() if now - state.frame_at > CAMERA_TTL_S]:
            del self._states[name]
            self._camera_modes.pop(name, None)
            self._rejected.clear()           # 자리가 났으니 막혔던 토픽도 다시 받는다
            print(f"[mqtt] 끊긴 카메라 제거: {name}")

        if len(self._camera_modes) != previous_count:
            self._publish_modes(self._default_mode, self._camera_modes)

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
        if not isinstance(frame_topic, str):
            print(f"[mqtt] 결과에 frame_topic 이 없어 카메라를 알 수 없음: {msg.topic}")
            return
        with self._lock:
            now = time.monotonic()
            self._result = result
            self._result_at = now
            self._results += 1
            # AI-G 가 추론한 영상 토픽으로 카메라를 찾는다. 영상이 아직 안 왔거나 지워졌으면 버린다
            state = self._states.get(frame_topic)
            if state is None or not valid_result(result):
                return
            worker_enabled, fire_enabled = self._camera_modes.get(frame_topic, self._default_mode)
            if msg.topic == FIRE_RESULT_TOPIC:
                if fire_enabled and not getattr(msg, "retain", False):
                    state.fire_result = screen_result(result)
                    state.fire_results += 1
                    state.fire_result_at = now
                    state.fire_result_times.append(now)
                    recent_rate(state.fire_result_times, now)
                    active = has_alert(state.fire_result)
                    if active:
                        state.fire_last_alert_at = time.time()
                    self._update_alert(frame_topic, state, active, now)
                    frame = state.frame
                    source = "fire"
                else:
                    return
            elif worker_enabled:
                record_result(state, result, now)
                frame = state.frame
                source = "worker"
            else:
                return
        self._record_alert_events(frame_topic, source, result, frame)

    def _record_alert_events(
        self, frame_topic: str, source: str, result: dict, frame: bytes | None,
    ) -> None:
        if self._event_store is None:
            return
        labels = result.get("labels", [])
        detections = []
        for detection in result["detections"]:
            class_id = detection["cls"]
            if class_id < len(labels) and labels[class_id] in ALERT_LABELS:
                detections.append((labels[class_id], detection["box"]))
        try:
            self._event_store.record_detections(frame_topic, source, detections, frame)
        except sqlite3.Error as err:
            print(f"[events] 감지 기록 저장 실패: {frame_topic}: {err}")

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

    def status(self) -> dict:
        """/health 응답: 브로커 연결, 카메라 수, 전체 결과 수."""
        with self._lock:
            now = time.monotonic()
            return {
                "mqtt_connected": self._client.is_connected(),
                "cameras": len(self._states),
                "results": self._results,
                "last_result_age_s": round(now - self._result_at, 2) if self._results else None,
            }

    def dashboard(self) -> dict:
        with self._lock:
            now = time.monotonic()
            self._drop_stale_cameras(now)
            cameras = {}
            for name, state in self._states.items():
                worker_enabled, fire_enabled = self._camera_modes.get(name, self._default_mode)
                frame_age = now - state.frame_at if state.frames else None
                result_age = now - state.result_at if state.results else None
                fire_result_age = now - state.fire_result_at if state.fire_results else None
                frame_live = frame_age is not None and frame_age <= STALE_S
                result_live = (frame_live and state.result is not None and result_age is not None and result_age <= STALE_S
                               and state.result_at >= state.active_since)
                fire_result_live = (
                    frame_live and state.fire_result is not None and fire_result_age is not None and fire_result_age <= STALE_S
                    and state.fire_result_at >= state.active_since
                )
                cameras[name] = {
                    "worker_enabled": worker_enabled,
                    "fire_enabled": fire_enabled,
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
                }
            return {
                "mqtt_connected": self._client.is_connected(),
                "worker_enabled": self._default_mode[0],
                "fire_enabled": self._default_mode[1],
                "cameras": cameras,
            }
