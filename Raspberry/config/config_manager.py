"""config.json 을 읽어 실행 기본값을 준다."""
import json
from pathlib import Path

REQUIRED_KEYS = ("broker", "port", "topic", "camera", "width", "height", "fps", "quality")


class ConfigManager:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            self.values: dict = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise RuntimeError(f"{path} 를 읽을 수 없음: {err}") from err
        missing = [key for key in REQUIRED_KEYS if key not in self.values]
        if missing:
            raise RuntimeError(f"{path} 에 없는 값: {', '.join(missing)}")

    def get(self, key: str) -> str | int | float:
        return self.values[key]
