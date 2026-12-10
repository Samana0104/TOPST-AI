"""boards/<board>.json 을 읽는다. C++ 쪽(cpp/config/src/TConfig.cpp)과 같은 키를 쓴다."""
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # TOPST/


@dataclass
class Config:
    board: str
    backend: str          # "cpu" | "npu"
    model: Path
    num_threads: int
    input_width: int
    input_height: int
    layout: str           # "NCHW" | "NHWC"
    color: str            # "RGB" | "BGR"
    letterbox: bool
    pad_value: int
    scale: float
    mean: list[float]
    std: list[float]


def load_config(board: str) -> Config:
    path = ROOT / "boards" / f"{board}.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    return Config(
        board=d["board"],
        backend=d["backend"],
        model=ROOT / d["model"],
        num_threads=int(d.get("num_threads", 1)),
        input_width=int(d["input_width"]),
        input_height=int(d["input_height"]),
        layout=d.get("layout", "NCHW"),
        color=d.get("color", "RGB"),
        letterbox=bool(d.get("letterbox", 1)),
        pad_value=int(d.get("pad_value", 114)),
        scale=float(d.get("scale", 1.0)),
        mean=list(d.get("mean", [0.0, 0.0, 0.0])),
        std=list(d.get("std", [1.0, 1.0, 1.0])),
    )
