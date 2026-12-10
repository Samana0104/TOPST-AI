"""Raspberry Pi 카메라가 MQTT 로 보내는 JPEG 프레임을 받아 최신 1장만 들고 있는다."""
import threading
import time
from typing import Any, Optional, Tuple

import paho.mqtt.client as mqtt

RECONNECT_MIN_S = 1
RECONNECT_MAX_S = 10


class FrameReceiver:
    def __init__(self, host: str, port: int, topic: str) -> None:
        self.host, self.port, self.topic = host, port, topic
        self._lock = threading.Lock()
        self._frame: Optional[bytes] = None
        self._seq = 0
        self._received_at = 0.0

        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="topst-d3g")
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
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
        client.subscribe(self.topic, qos=0)

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        with self._lock:
            self._frame = msg.payload
            self._seq += 1
            self._received_at = time.monotonic()

    def latest(self) -> Tuple[int, Optional[bytes]]:
        """(순번, JPEG). 순번이 같으면 새 프레임이 아니다."""
        with self._lock:
            return self._seq, self._frame

    def status(self) -> dict:
        with self._lock:
            age = time.monotonic() - self._received_at if self._frame is not None else None
            return {
                "mqtt_connected": self._client.is_connected(),
                "frames": self._seq,
                "last_frame_age_s": round(age, 2) if age is not None else None,
            }
