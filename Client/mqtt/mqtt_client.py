"""MQTT 브로커(D3-G)에 연결해 메시지를 보낸다."""
import paho.mqtt.client as mqtt

from config import MqttConfig


class MqttClient:
    def __init__(self, cfg: MqttConfig) -> None:
        # 브로커가 서로 다른 ID를 부여해야 카메라 두 대가 동시에 접속할 수 있다.
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = lambda c, u, f, rc, p: print(f"[mqtt] 연결됨 {cfg.broker}:{cfg.port} ({rc})")
        self.client.on_disconnect = lambda c, u, f, rc, p: print(f"[mqtt] 연결 끊김 ({rc})")
        self.client.reconnect_delay_set(min_delay=cfg.reconnect_min_s, max_delay=cfg.reconnect_max_s)
        # connect_async: 브로커(D3-G)가 아직 안 떠 있어도 카메라는 돌고, 백그라운드에서 재연결한다
        self.client.connect_async(cfg.broker, cfg.port)
        self.client.loop_start()

    def publish(self, topic: str, payload: bytes) -> bool:
        """보냈으면 True. 연결이 끊겨 있으면 쌓아두지 않고 버린다 (실시간 영상이라 지난 프레임은 의미 없음)."""
        if not self.client.is_connected():
            return False
        self.client.publish(topic, payload, qos=0)
        return True

    def close(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()
