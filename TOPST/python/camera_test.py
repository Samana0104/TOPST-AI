"""D3-G 카메라 영상으로 export 한 YOLO 검출 모델을 돌린다."""

import argparse
import ast
import os
import sys
import time

import cv2
import numpy as np

from backend import create_backend
from config import Config, load_config
from pre import preprocess

DEFAULT_CONF = 0.25
DEFAULT_IOU = 0.45
BOX_FIELDS = 4                 # YOLO 출력 앞 4 칸: cx, cy, w, h
REPORT_INTERVAL_S = 1.0        # headless 모드 출력 주기
BOX_COLOR = (0, 255, 0)        # BGR 초록
LABEL_MIN_Y = 15               # 라벨이 화면 위로 잘리지 않게
KEY_ESC = 27
KEY_MASK = 0xFF                # waitKey 결과의 하위 8비트만 키 코드

Detection = tuple[int, int, int, int, int, float]   # x1, y1, x2, y2, class_id, score


def decode(output: np.ndarray, cfg: Config, frame_shape: tuple[int, ...],
           confidence: float, iou: float) -> list[Detection]:
    # Window/export.py 는 YOLO11 검출 결과를 [1, 4 + classes, anchors] 로 내보낸다
    if output.ndim != 3 or output.shape[0] != 1 or not BOX_FIELDS < output.shape[1] < output.shape[2]:
        raise ValueError(f"YOLO raw 검출 출력이 아님: {output.shape}")

    predictions = output[0].T
    class_ids = predictions[:, BOX_FIELDS:].argmax(axis=1)
    scores = predictions[np.arange(len(predictions)), class_ids + BOX_FIELDS]
    keep = scores >= confidence
    boxes = predictions[keep, :BOX_FIELDS].copy()
    scores = scores[keep]
    class_ids = class_ids[keep]

    # 클래스별 NMS 를 위해 중심 xywh -> 왼쪽 위 xywh
    boxes[:, :2] -= boxes[:, 2:] / 2
    height, width = frame_shape[:2]
    model_w, model_h = cfg.input_width, cfg.input_height
    resized_w, resized_h = model_w, model_h
    if cfg.letterbox:
        scale = min(model_w / width, model_h / height)
        resized_w, resized_h = int(width * scale + 0.5), int(height * scale + 0.5)
    left, top = (model_w - resized_w) // 2, (model_h - resized_h) // 2

    detections: list[Detection] = []
    for class_id in np.unique(class_ids):
        indices = np.flatnonzero(class_ids == class_id)
        selected = cv2.dnn.NMSBoxes(
            boxes[indices].tolist(), scores[indices].tolist(), confidence, iou
        )
        for index in indices[np.asarray(selected, dtype=int).reshape(-1)]:
            x, y, w, h = boxes[index]
            x1, x2 = np.clip((np.array([x, x + w]) - left) * width / resized_w, 0, width - 1)
            y1, y2 = np.clip((np.array([y, y + h]) - top) * height / resized_h, 0, height - 1)
            if x2 > x1 and y2 > y1:
                detections.append((int(x1), int(y1), int(x2), int(y2), int(class_id), float(scores[index])))
    return detections


def load_names(raw_names: str) -> dict:
    """onnx 메타데이터의 클래스 이름 ("{0: 'person', ...}" 또는 리스트) -> dict. 못 읽으면 빈 dict."""
    try:
        names = ast.literal_eval(raw_names)
    except (ValueError, SyntaxError):
        return {}
    if isinstance(names, list):
        return dict(enumerate(names))
    return names if isinstance(names, dict) else {}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", default="0", help="카메라 번호 또는 장치 경로 (예: /dev/video0)")
    parser.add_argument("--conf", type=float, default=DEFAULT_CONF, help="최소 검출 신뢰도")
    parser.add_argument("--iou", type=float, default=DEFAULT_IOU, help="NMS 겹침 기준")
    parser.add_argument("--headless", action="store_true", help="창 없이 검출 결과만 출력")
    args = parser.parse_args()
    if not 0 < args.conf < 1 or not 0 < args.iou < 1:
        parser.error("--conf 와 --iou 는 0 과 1 사이")
    if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        args.headless = True

    cfg = load_config("d3-g")
    if not cfg.model.is_file():
        sys.exit(f"모델 없음: {cfg.model}. model.onnx 를 먼저 export·전송할 것")
    backend = create_backend(cfg)
    names = load_names(backend.sess.get_modelmeta().custom_metadata_map.get("names", "{}"))

    source = int(args.camera) if args.camera.isdecimal() else args.camera
    camera = cv2.VideoCapture(source)
    window = "TOPST D3-G camera test"
    window_open = False
    last_report = 0.0
    try:
        if not camera.isOpened():
            sys.exit(f"카메라를 열 수 없음: {args.camera}")
        print("카메라 실행 중. Ctrl+C 로 종료." if args.headless else "카메라 실행 중. Q 로 종료.")
        while True:
            started = time.perf_counter()
            ok, frame = camera.read()
            if not ok:
                sys.exit(f"카메라에서 프레임을 읽을 수 없음: {args.camera}")
            outputs = backend.run(preprocess(frame, cfg))
            detections = decode(outputs[0], cfg, frame.shape, args.conf, args.iou)
            now = time.perf_counter()
            status = f"{1 / (now - started):.1f} FPS | {len(detections)} detections"
            labels = []
            for x1, y1, x2, y2, class_id, score in detections:
                name = names.get(class_id, names.get(str(class_id), f"class {class_id}"))
                label = f"{name} {score:.2f}"
                labels.append(label)
                if not args.headless:
                    cv2.rectangle(frame, (x1, y1), (x2, y2), BOX_COLOR, 2)
                    cv2.putText(frame, label, (x1, max(LABEL_MIN_Y, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX,
                                0.5, BOX_COLOR, 1, cv2.LINE_AA)
            if args.headless:
                if now - last_report >= REPORT_INTERVAL_S:
                    print(" | ".join([status, *labels]), flush=True)
                    last_report = now
                continue
            cv2.putText(frame, status, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, BOX_COLOR, 2, cv2.LINE_AA)
            cv2.imshow(window, frame)
            window_open = True
            if cv2.waitKey(1) & KEY_MASK in (ord("q"), KEY_ESC):
                break
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        if window_open:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
