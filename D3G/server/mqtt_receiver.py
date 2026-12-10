"""MQTT 수신: Raspberry Pi 카메라의 JPEG 프레임과 AI-G 의 추론 결과. 둘 다 최신 1개만 들고 있는다."""
import json
import threading
import time
from collections.abc import Callable
from typing import Any, Optional, Tuple

import paho.mqtt.client as mqtt

RECONNECT_MIN_S = 1
RECONNECT_MAX_S = 10


class MqttReceiver:
    def __init__(self, host: str, port: int, frame_topic: str, result_topic: str,
                 on_result: Optional[Callable[[dict], None]] = None) -> None:
        self.host, self.port = host, port
        self.frame_topic, self.result_topic = frame_topic, result_topic
        self._on_result = on_result
        self._lock = threading.Lock()
        self._frame: Optional[bytes] = None
        self._seq = 0
        self._received_at = 0.0
        self._result: Optional[dict] = None
        self._result_at = 0.0
        self._results = 0

        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="topst-d3g")
        self._client.on_connect = self._on_connect
        self._client.message_callback_add(frame_topic, self._on_frame)
        self._client.message_callback_add(result_topic, self._on_result_message)
        self._client.reconnect_delay_set(min_delay=RECONNECT_MIN_S, max_delay=RECONNECT_MAX_S)

    def start(self) -> None:
        # connect_async + loop_start: 브로커가 늦게 떠도 서버는 뜨고, 백그라운드에서 재연결한다
        self._client.connect_async(self.host, self.port)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any,
                    properties: Any) -> None:
        # 재연결 때도 다시 구독해야 한다
        client.subscribe([(self.frame_topic, 0), (self.result_topic, 0)])

    def _on_frame(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        with self._lock:
            self._frame = msg.payload
            self._seq += 1
            self._received_at = time.monotonic()

    def _on_result_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        try:
            result = json.loads(msg.payload)
        except ValueError:
            print(f"[mqtt] 결과 JSON 아님: {msg.topic}")
            return
        if not isinstance(result, dict):
            print(f"[mqtt] 결과 형식 아님: {msg.topic}")
            return
        with self._lock:
            self._result = result
            self._result_at = time.monotonic()
            self._results += 1
        if self._on_result is not None:
            self._on_result(result)

    def latest(self) -> Tuple[int, Optional[bytes]]:
        """(순번, JPEG). 순번이 같으면 새 프레임이 아니다."""
        with self._lock:
            return self._seq, self._frame

    def latest_result(self) -> Tuple[Optional[dict], Optional[float]]:
        """(최근 추론 결과, 받은 지 몇 초)."""
        with self._lock:
            if self._result is None:
                return None, None
            return self._result, time.monotonic() - self._result_at

    def status(self) -> dict:
        with self._lock:
            now = time.monotonic()
            frame_age = now - self._received_at if self._frame is not None else None
            result_age = now - self._result_at if self._result is not None else None
            return {
                "mqtt_connected": self._client.is_connected(),
                "frames": self._seq,
                "last_frame_age_s": round(frame_age, 2) if frame_age is not None else None,
                "results": self._results,
                "last_result_age_s": round(result_age, 2) if result_age is not None else None,
            }
