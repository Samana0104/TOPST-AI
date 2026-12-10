"""Run the exported YOLO detection model on a D3-G camera feed."""

import argparse
import ast
import os
import sys
import time

import cv2
import numpy as np

from backend import create_backend
from config import load_config
from pre import preprocess


def decode(output, cfg, frame_shape, confidence, iou):
    # Window/export.py exports YOLO11 detections as [1, 4 + classes, anchors].
    if output.ndim != 3 or output.shape[0] != 1 or not 4 < output.shape[1] < output.shape[2]:
        raise ValueError(f"Expected raw YOLO detection output, got {output.shape}")

    predictions = output[0].T
    class_ids = predictions[:, 4:].argmax(axis=1)
    scores = predictions[np.arange(len(predictions)), class_ids + 4]
    keep = scores >= confidence
    boxes = predictions[keep, :4].copy()
    scores = scores[keep]
    class_ids = class_ids[keep]

    # Convert center-based xywh to top-left xywh for class-aware NMS.
    boxes[:, :2] -= boxes[:, 2:] / 2
    height, width = frame_shape[:2]
    model_w, model_h = cfg.input_width, cfg.input_height
    resized_w, resized_h = model_w, model_h
    if cfg.letterbox:
        scale = min(model_w / width, model_h / height)
        resized_w, resized_h = int(width * scale + 0.5), int(height * scale + 0.5)
    left, top = (model_w - resized_w) // 2, (model_h - resized_h) // 2

    detections = []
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
                detections.append((int(x1), int(y1), int(x2), int(y2), int(class_id), scores[index]))
    return detections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", default="0", help="camera index or device path, e.g. /dev/video0")
    parser.add_argument("--conf", type=float, default=0.25, help="minimum detection confidence")
    parser.add_argument("--iou", type=float, default=0.45, help="NMS overlap threshold")
    parser.add_argument("--headless", action="store_true", help="print detections without opening a window")
    args = parser.parse_args()
    if not 0 < args.conf < 1 or not 0 < args.iou < 1:
        parser.error("--conf and --iou must be between 0 and 1")
    if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        args.headless = True

    cfg = load_config("d3-g")
    if not cfg.model.is_file():
        sys.exit(f"Model missing: {cfg.model}. Export and deploy model.onnx first.")
    backend = create_backend(cfg)
    raw_names = backend.sess.get_modelmeta().custom_metadata_map.get("names", "{}")
    try:
        names = ast.literal_eval(raw_names)
    except (ValueError, SyntaxError):
        names = {}
    if isinstance(names, list):
        names = dict(enumerate(names))
    if not isinstance(names, dict):
        names = {}

    source = int(args.camera) if args.camera.isdecimal() else args.camera
    camera = cv2.VideoCapture(source)
    window = "TOPST D3-G camera test"
    window_open = False
    last_report = 0.0
    try:
        if not camera.isOpened():
            sys.exit(f"Cannot open camera: {args.camera}")
        print("Camera running. Press Ctrl+C to stop." if args.headless else "Camera running. Press Q to stop.")
        while True:
            started = time.perf_counter()
            ok, frame = camera.read()
            if not ok:
                sys.exit(f"Cannot read frame from camera: {args.camera}")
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
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, label, (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX,
                                0.5, (0, 255, 0), 1, cv2.LINE_AA)
            if args.headless:
                if now - last_report >= 1:
                    print(" | ".join([status, *labels]), flush=True)
                    last_report = now
                continue
            cv2.putText(frame, status, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 255, 0), 2, cv2.LINE_AA)
            cv2.imshow(window, frame)
            window_open = True
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        if window_open:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
