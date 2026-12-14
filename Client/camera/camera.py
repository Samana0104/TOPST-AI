"""웹캠·영상 파일에서 프레임을 읽는다. 라이브 카메라는 끊기면 다시 연다."""
import os
import time

import cv2
import numpy as np

from config import CameraConfig


class Camera:
    def __init__(self, cfg: CameraConfig) -> None:
        self.cfg = cfg
        self.source: int | str = int(cfg.source) if cfg.source.isdecimal() else cfg.source
        # 번호나 /dev/ 장치면 라이브 카메라: 끊겨도 다시 연다. 영상 파일은 끝나면 멈춘다
        self.live = isinstance(self.source, int) or self.source.startswith("/dev/")
        self.fails = 0
        self.cap = self._open()

    def _open(self) -> cv2.VideoCapture:
        cap = cv2.VideoCapture()
        # 윈도우 웹캠은 기본 방식(MSMF)이 여는 데 오래 걸리거나 실패해서 DirectShow 를 먼저 쓴다
        if isinstance(self.source, int) and os.name == "nt":
            cap.open(self.source, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.open(self.source)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.height)
        return cap

    def read(self) -> np.ndarray | None:
        """프레임 하나. 아직 못 읽었으면 None. 영상 파일을 열 수 없거나 끝나면 RuntimeError."""
        if not self.cap.isOpened():
            if not self.live:
                raise RuntimeError(f"카메라를 열 수 없음: {self.cfg.source}")
            self.cap.release()
            time.sleep(self.cfg.reopen_s)
            self.cap = self._open()
            return None
        ok, frame = self.cap.read()
        if ok:
            self.fails = 0
            return frame
        self.fails += 1
        if self.fails >= self.cfg.max_read_fails:
            if not self.live:
                raise RuntimeError(f"카메라에서 프레임을 읽을 수 없음: {self.cfg.source}")
            print(f"카메라 연결 끊김, 다시 여는 중: {self.cfg.source}")
            self.cap.release()
            self.fails = 0
        time.sleep(self.cfg.read_retry_s)
        return None

    def release(self) -> None:
        self.cap.release()
