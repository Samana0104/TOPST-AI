"""AI-G: NPU 추론. SDK 확인 후 채울 것.

SDK에 Python 바인딩이 없으면 AI-G는 C++(cpp/src/backend/npu_backend.cpp)로만 돌리고,
Python 확인은 같은 onnx 모델로 backend=cpu 로 한다.
"""
import numpy as np

from config import Config


class NpuBackend:
    def __init__(self, cfg: Config):
        # TODO: NPU SDK 초기화 + cfg.model 로드
        raise NotImplementedError("NPU backend 미구현: AI-G NPU SDK 연동 필요")

    def run(self, x: np.ndarray) -> list:
        # TODO: 입력 x(float32, cfg.layout) 를 NPU 입력 형식(양자화 등)에 맞게 넣고 출력 받기
        raise NotImplementedError
