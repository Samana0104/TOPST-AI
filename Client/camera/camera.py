"""프레임을 주는 카메라의 공통 형태. 실제 구현은 WebCamera(웹캠) / VirtualCamera(영상 파일)."""
from abc import ABC, abstractmethod

import cv2
import numpy as np

from config import CameraConfig


class Camera(ABC):
    def __init__(self, cfg: CameraConfig) -> None:
        self.cfg = cfg
        self.cap = cv2.VideoCapture()

    @abstractmethod
    def read(self) -> np.ndarray | None:
        """프레임 하나. 아직 못 읽었으면 None, 더 읽을 수 없으면 RuntimeError."""

    def release(self) -> None:
        self.cap.release()
