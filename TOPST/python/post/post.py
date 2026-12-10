"""후처리 + 결과 덤프."""
from pathlib import Path

import numpy as np

from config import Config


def postprocess(outputs: list[np.ndarray], cfg: Config) -> list[np.ndarray]:
    # TODO: 모델에 맞는 후처리 (예: YOLO 박스 디코딩 + NMS)
    #       cpp/post/src/TPost.cpp 에도 같은 로직을 옮길 것
    return outputs


def dump(tensors: dict[str, np.ndarray], out_dir: Path, stem: str, tag: str) -> None:
    """C++ 결과와 비교할 수 있게 float32 raw 로 저장. 파일명: <stem>.<tag>.<name>.bin"""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, t in tensors.items():
        p = out_dir / f"{stem}.{tag}.{name}.bin"
        np.asarray(t, dtype=np.float32).tofile(p)
        print(f"  {name}: shape={list(np.shape(t))} -> {p}")
