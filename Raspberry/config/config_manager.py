"""config.json 을 읽고, 실행 중 바뀐 값을 다시 저장한다."""
import json
from pathlib import Path

REQUIRED_KEYS = {
    "mqtt": ("broker", "port", "topic", "reconnect_min_s", "reconnect_max_s"),
    "camera": ("source", "width", "height", "max_read_fails", "read_retry_s", "reopen_s"),
    "stream": ("fps", "quality", "report_interval_s"),
}
JSON_INDENT = 4


class ConfigManager:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            self.values: dict = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise RuntimeError(f"{path} 를 읽을 수 없음: {err}") from err
        missing = [f"{section}.{key}" for section, keys in REQUIRED_KEYS.items()
                   for key in keys if key not in self.values.get(section, {})]
        if missing:
            raise RuntimeError(f"{path} 에 없는 값: {', '.join(missing)}")

    def get(self, section: str, key: str) -> str | int | float:
        return self.values[section][key]

    def set(self, section: str, key: str, value: str | int | float) -> None:
        """값을 바꾸고 바로 파일에 저장한다."""
        self.values[section][key] = value
        # 임시 파일에 다 쓴 뒤 바꿔치기: 쓰는 도중 꺼져도 config.json 이 깨지지 않는다
        tmp = self.path.with_name(f"{self.path.name}.tmp")
        # newline: 윈도우에서도 LF 로 써서 git diff 에 줄 전체가 바뀐 것처럼 보이지 않게
        tmp.write_text(json.dumps(self.values, indent=JSON_INDENT, ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
        tmp.replace(self.path)
