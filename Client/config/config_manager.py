"""config.json 을 읽어 항목별 설정(데이터 클래스)으로 주고, 실행 중 바뀐 값을 다시 저장한다."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

JSON_INDENT = 4


@dataclass
class MqttConfig:
    broker: str
    port: int
    topic: str
    reconnect_min_s: int
    reconnect_max_s: int


@dataclass
class CameraConfig:
    source: str                      # 카메라 번호, 장치 경로(/dev/video0) 또는 영상 파일
    width: int
    height: int
    max_read_fails: int              # 연속으로 이만큼 읽기 실패하면 다시 연다
    read_retry_s: float              # 읽기 실패 후 다시 읽기까지 대기
    reopen_s: float                  # 다시 열기 전 대기

    def __post_init__(self) -> None:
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
        except TypeError as err:
            # 값이 빠졌거나 모르는 이름이 있을 때 (예: missing 1 required positional argument: 'port')
            raise RuntimeError(f"{path} 설정 오류: {err}") from err

    def save(self) -> None:
        """지금 값을 파일에 쓴다."""
        values = {"mqtt": asdict(self.mqtt), "camera": asdict(self.camera), "stream": asdict(self.stream)}
        # 임시 파일에 다 쓴 뒤 바꿔치기: 쓰는 도중 꺼져도 config.json 이 깨지지 않는다
        # newline: 윈도우에서도 LF 로 써서 git diff 에 줄 전체가 바뀐 것처럼 보이지 않게
        tmp = self.path.with_name(f"{self.path.name}.tmp")
        tmp.write_text(json.dumps(values, indent=JSON_INDENT, ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
        tmp.replace(self.path)
