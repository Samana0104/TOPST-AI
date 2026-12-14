"""카메라 없이 막대가 옆으로 흘러가는 테스트 화면을 만든다 (시험·시연용).
화면이 계속 움직이고 시간·프레임 번호가 찍혀서, D3-G 웹에서 영상이 실제로 갱신되는지 바로 보인다."""
import time

import cv2
import numpy as np

from camera.camera import Camera
from config import CameraConfig

BACKGROUND_BGR = (45, 35, 30)
BAR_BGR = (255, 180, 0)
TEXT_BGR = (255, 255, 255)
BAR_WIDTH = 40
BAR_STEP = 12                        # 프레임마다 막대가 움직이는 픽셀
TEXT_X = 24
TEXT_Y = 60
LINE_GAP = 45
FONT_SCALE = 0.8
FONT_THICKNESS = 2


class VirtualCamera(Camera):
    def __init__(self, cfg: CameraConfig) -> None:
        super().__init__(cfg)
        self.index = 0

    def read(self) -> np.ndarray | None:
        width, height = self.cfg.width, self.cfg.height
        frame = np.full((height, width, 3), BACKGROUND_BGR, np.uint8)
        bar_x = (self.index * BAR_STEP) % width
        cv2.rectangle(frame, (bar_x, 0), (min(bar_x + BAR_WIDTH, width - 1), height - 1), BAR_BGR, -1)
        lines = ["TOPST VIRTUAL CAMERA", f"Time:  {time.strftime('%Y-%m-%d %H:%M:%S')}", f"Frame: #{self.index}"]
        for i, text in enumerate(lines):
            cv2.putText(frame, text, (TEXT_X, TEXT_Y + i * LINE_GAP), cv2.FONT_HERSHEY_SIMPLEX,
                        FONT_SCALE, TEXT_BGR, FONT_THICKNESS, cv2.LINE_AA)
        self.index += 1
        return frame
