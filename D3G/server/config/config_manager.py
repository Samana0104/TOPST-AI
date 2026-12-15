"""config.json 을 읽어 항목별 설정(데이터 클래스)으로 준다. 형식은 Client/config/config_manager.py 와 같다."""
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class MqttConfig:
    broker: str
    port: int
    result_topic: str                # AI-G 결과 구독 필터 (+ = 보드 이름)

    def __post_init__(self) -> None:
        # dataclass 는 타입을 검사하지 않아서 "1883" 같은 값이 그대로 들어온다
        if not isinstance(self.broker, str) or not isinstance(self.result_topic, str):
            raise ValueError("mqtt.broker, mqtt.result_topic 은 문자열이어야 함")
        if type(self.port) is not int:
            raise ValueError("mqtt.port 는 정수여야 함")


class ConfigManager:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise RuntimeError(f"{path} 를 읽을 수 없음: {err}") from err
        try:
            self.mqtt = MqttConfig(**values["mqtt"])
        except KeyError as err:
            raise RuntimeError(f"{path} 에 {err} 항목이 없음") from err
        except (TypeError, ValueError) as err:
            # 값이 빠졌거나 모르는 이름이 있을 때 (예: missing 1 required positional argument: 'port')
            raise RuntimeError(f"{path} 설정 오류: {err}") from err
