"""전처리. cpp/pre/src/pre.cpp 와 계산 순서/반올림이 똑같아야 결과가 일치한다."""
import cv2
import numpy as np

from config import Config


def preprocess(bgr: np.ndarray, cfg: Config) -> np.ndarray:
    W, H = cfg.input_width, cfg.input_height
    h, w = bgr.shape[:2]

    if cfg.letterbox:
        r = min(W / w, H / h)
        nw, nh = int(w * r + 0.5), int(h * r + 0.5)
        resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        left, top = (W - nw) // 2, (H - nh) // 2
        img = cv2.copyMakeBorder(
            resized, top, H - nh - top, left, W - nw - left,
            cv2.BORDER_CONSTANT, value=(cfg.pad_value,) * 3,
        )
    else:
        img = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_LINEAR)

    if cfg.color == "RGB":
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    x = img.astype(np.float32) * np.float32(cfg.scale)
    x = (x - np.array(cfg.mean, np.float32)) / np.array(cfg.std, np.float32)

    if cfg.layout == "NCHW":
        x = x.transpose(2, 0, 1)
    return np.ascontiguousarray(x[None])  # 배치 차원 추가
