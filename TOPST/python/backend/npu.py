"""AI-G: NPU 추론은 C++(cpp/backend/src/TNpuBackend.cpp) 로만 한다.

AI-G 에는 Python 이 없고 NPU 라이브러리(libtcndnpu)에 Python 바인딩도 없다.
Python 확인은 같은 onnx 모델로 backend=cpu 로 한다.
"""
import numpy as np

from config import Config


class NpuBackend:
    def __init__(self, cfg: Config) -> None:
        raise NotImplementedError("NPU 는 AI-G 의 C++ 실행 파일로만 돈다 (run.sh)")

    def run(self, x: np.ndarray) -> list[np.ndarray]:
        raise NotImplementedError
