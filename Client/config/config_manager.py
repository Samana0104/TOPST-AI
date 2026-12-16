"""config.json 을 읽어 항목별 설정(데이터 클래스)으로 주고, 실행 중 바뀐 값을 다시 저장한다."""
import json
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path

JSON_INDENT = 4
# 영상 토픽은 topst/<name>/frame. AI-G 와 D3-G 서버가 topst/+/frame 을 구독해 카메라를 자동으로 추가한다
FRAME_TOPIC_PREFIX = "topst"
FRAME_TOPIC_SUFFIX = "frame"
# MQTT 토픽 구분자·와일드카드라 이름에 들어가면 토픽이 깨진다
INVALID_NAME_CHARS = "/+#"


@dataclass
class MqttConfig:
    broker: str
    port: int
    name: str                        # 카메라 이름. 토픽 topst/<name>/frame 과 D3-G 웹의 카메라 칸이 된다
    reconnect_min_s: int
    reconnect_max_s: int

    def __post_init__(self) -> None:
        # replace() 로 실행 옵션을 넣을 때도 다시 검사된다
        if not self.name.strip() or any(c in self.name for c in INVALID_NAME_CHARS):
            raise ValueError(f"카메라 이름이 잘못됨: {self.name!r} (비어 있거나 / + # 포함)")

    @property
    def topic(self) -> str:
        return f"{FRAME_TOPIC_PREFIX}/{self.name}/{FRAME_TOPIC_SUFFIX}"


class CameraType(str, Enum):
    """str 을 같이 상속해서 json 에 "web" 처럼 그대로 저장된다."""
    WEB = "web"                      # 웹캠 (번호 또는 /dev/ 장치)
    VIRTUAL = "virtual"              # 막대가 흘러가는 테스트 화면 (시험·시연용)


@dataclass
class CameraConfig:
    type: CameraType
    source: str                      # web 의 카메라 번호·장치 경로(/dev/video0). virtual 은 쓰지 않는다
    width: int
    height: int
    max_read_fails: int              # 연속으로 이만큼 읽기 실패하면 다시 연다
    read_retry_s: float              # 읽기 실패 후 다시 읽기까지 대기
    reopen_s: float                  # 다시 열기 전 대기

    def __post_init__(self) -> None:
        self.type = CameraType(self.type)
        # json 에 0 처럼 숫자로 적어도 되게
        self.source = str(self.source)


@dataclass
class StreamConfig:
    fps: float
    quality: int                     # JPEG 품질 1~100
    report_interval_s: float


class ConfigManager:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise RuntimeError(f"{path} 를 읽을 수 없음: {err}") from err
        try:
            self.mqtt = MqttConfig(**values["mqtt"])
            self.camera = CameraConfig(**values["camera"])
            self.stream = StreamConfig(**values["stream"])
        except KeyError as err:
            raise RuntimeError(f"{path} 에 {err} 항목이 없음") from err
        except (TypeError, ValueError) as err:
            # 값이 빠졌거나 모르는 이름이 있을 때 (예: missing 1 required positional argument: 'port'),
            # camera.type 이 web / virtual 이 아닐 때
            raise RuntimeError(f"{path} 설정 오류: {err}") from err

    def save(self) -> None:
        """지금 값을 파일에 쓴다."""
        values = {"mqtt": asdict(self.mqtt), "camera": asdict(self.camera), "stream": asdict(self.stream)}
        tmp = self.path.with_name(f"{self.path.name}.tmp")
        tmp.write_text(json.dumps(values, indent=JSON_INDENT, ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
        tmp.replace(self.path)
