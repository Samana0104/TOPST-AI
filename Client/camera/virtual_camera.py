"""영상 파일을 카메라처럼 보낸다 (시험·시연용). 끝나면 처음부터 반복한다."""
import cv2
import numpy as np

from camera.camera import Camera
from config import CameraConfig


class VirtualCamera(Camera):
    def __init__(self, cfg: CameraConfig) -> None:
        super().__init__(cfg)
        if not self.cap.open(cfg.source):
            raise RuntimeError(f"영상을 열 수 없음: {cfg.source}")

    def read(self) -> np.ndarray | None:
        ok, frame = self.cap.read()
        if not ok:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()
            if not ok:
                raise RuntimeError(f"영상에서 프레임을 읽을 수 없음: {self.cfg.source}")
        # 웹캠과 달리 파일은 해상도를 고를 수 없어서 설정 크기로 줄인다 (큰 영상을 그대로 보내지 않게)
        if frame.shape[1] != self.cfg.width or frame.shape[0] != self.cfg.height:
            frame = cv2.resize(frame, (self.cfg.width, self.cfg.height))
        return frame
