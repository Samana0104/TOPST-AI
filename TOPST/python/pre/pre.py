"""전처리. cpp/pre/src/TPre.cpp 와 계산 순서/반올림이 똑같아야 결과가 일치한다."""
import cv2
import numpy as np

from config import Config

CHANNELS = 3


def preprocess(bgr: np.ndarray, cfg: Config) -> np.ndarray:
    width, height = cfg.input_width, cfg.input_height
    h, w = bgr.shape[:2]

    if cfg.letterbox:
        r = min(width / w, height / h)
        # +0.5 후 버림: cpp 의 static_cast<int>(x + 0.5) 와 같은 반올림
        new_w, new_h = int(w * r + 0.5), int(h * r + 0.5)
        resized = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        left, top = (width - new_w) // 2, (height - new_h) // 2
        img = cv2.copyMakeBorder(
            resized, top, height - new_h - top, left, width - new_w - left,
            cv2.BORDER_CONSTANT, value=(cfg.pad_value,) * CHANNELS,
        )
    else:
        img = cv2.resize(bgr, (width, height), interpolation=cv2.INTER_LINEAR)

    if cfg.color == "RGB":
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    x = img.astype(np.float32) * np.float32(cfg.scale)
    x = (x - np.array(cfg.mean, np.float32)) / np.array(cfg.std, np.float32)

    if cfg.layout == "NCHW":
        x = x.transpose(2, 0, 1)
    return np.ascontiguousarray(x[None])  # 배치 차원 추가
