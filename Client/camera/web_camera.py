"""웹캠 (번호 또는 /dev/ 장치). 끊기면 다시 연다."""
import os
import time

import cv2
import numpy as np

from camera.camera import Camera
from config import CameraConfig


class WebCamera(Camera):
    def __init__(self, cfg: CameraConfig) -> None:
        super().__init__(cfg)
        self.device: int | str = int(cfg.source) if cfg.source.isdecimal() else cfg.source
        self.fails = 0
        self._open()

    def _open(self) -> None:
        # 윈도우 웹캠은 기본 방식(MSMF)이 여는 데 오래 걸리거나 실패해서 DirectShow 를 먼저 쓴다
        if isinstance(self.device, int) and os.name == "nt":
            self.cap.open(self.device, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap.open(self.device)
        if self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.height)

    def set_size(self, width: int, height: int) -> None:
        super().set_size(width, height)
        if self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read(self) -> np.ndarray | None:
        if not self.cap.isOpened():
            self.cap.release()
            time.sleep(self.cfg.reopen_s)
            self._open()
            return None
        ok, frame = self.cap.read()
        if ok:
            self.fails = 0
            return frame
        self.fails += 1
        if self.fails >= self.cfg.max_read_fails:
            print(f"카메라 연결 끊김, 다시 여는 중: {self.cfg.source}")
            self.cap.release()
            self.fails = 0
        time.sleep(self.cfg.read_retry_s)
        return None
