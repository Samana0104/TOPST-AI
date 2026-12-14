"""웹캠·영상 파일에서 프레임을 읽는다. 라이브 카메라는 끊기면 다시 연다."""
import os
import time

import cv2
import numpy as np


class Camera:
    def __init__(self, source: str, width: int, height: int,
                 max_read_fails: int, read_retry_s: float, reopen_s: float) -> None:
        """max_read_fails 번 연속 읽기 실패하면 다시 연다. 실패 후 read_retry_s, 다시 열기 전 reopen_s 만큼 쉰다."""
        self.name = source
        self.source: int | str = int(source) if source.isdecimal() else source
        # 번호나 /dev/ 장치면 라이브 카메라: 끊겨도 다시 연다. 영상 파일은 끝나면 멈춘다
        self.live = isinstance(self.source, int) or self.source.startswith("/dev/")
        self.width = width
        self.height = height
        self.max_read_fails = max_read_fails
        self.read_retry_s = read_retry_s
        self.reopen_s = reopen_s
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
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        return cap

    def read(self) -> np.ndarray | None:
        """프레임 하나. 아직 못 읽었으면 None. 영상 파일을 열 수 없거나 끝나면 RuntimeError."""
        if not self.cap.isOpened():
            if not self.live:
                raise RuntimeError(f"카메라를 열 수 없음: {self.name}")
            self.cap.release()
            time.sleep(self.reopen_s)
            self.cap = self._open()
            return None
        ok, frame = self.cap.read()
        if ok:
            self.fails = 0
            return frame
        self.fails += 1
        if self.fails >= self.max_read_fails:
            if not self.live:
                raise RuntimeError(f"카메라에서 프레임을 읽을 수 없음: {self.name}")
            print(f"카메라 연결 끊김, 다시 여는 중: {self.name}")
            self.cap.release()
            self.fails = 0
        time.sleep(self.read_retry_s)
        return None

    def release(self) -> None:
        self.cap.release()
