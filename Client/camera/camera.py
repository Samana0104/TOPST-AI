"""프레임을 주는 카메라의 공통 형태. 실제 구현은 WebCamera(웹캠) / VirtualCamera(테스트 화면)."""
from abc import ABC, abstractmethod

import cv2
import numpy as np

from config import CameraConfig


class Camera(ABC):
    def __init__(self, cfg: CameraConfig) -> None:
        self.cfg = cfg
        # 장치를 쓰지 않는 VirtualCamera 에는 아무것도 열지 않은 빈 캡처로 남는다 (release 를 한곳에 두려고)
        self.cap = cv2.VideoCapture()

    @abstractmethod
    def read(self) -> np.ndarray | None:
        """프레임 하나. 아직 못 읽었으면 None."""

    def set_size(self, width: int, height: int) -> None:
        """다음 프레임부터 이 크기로. 웹캠은 지원하는 해상도 중 가까운 것으로 바뀔 수 있다."""
        self.cfg.width = width
        self.cfg.height = height

    def release(self) -> None:
        self.cap.release()
