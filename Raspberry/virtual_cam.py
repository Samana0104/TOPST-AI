r"""TOPST-AI 가상 카메라 노드 (웹캠 / 영상 파일 / 이미지 / 이미지 폴더 / 테스트 패턴 -> MQTT JPEG).

사용 예시 (Raspberry/ 폴더 안에서 실행):
  1) 파일 없이 테스트 화면 송출:
     python virtual_cam.py --cam 1
     python virtual_cam.py --cam 2
     python virtual_cam.py --cam both
  2) 영상/이미지 파일로 단일 카메라 송출:
     python virtual_cam.py --cam 1 --source samples/construction.mp4
     python virtual_cam.py --cam 2 --source samples/fire.mp4
  3) Camera 1·2 각각 다른 영상으로 동시 송출:
     python virtual_cam.py --cam both --source1 samples/construction.mp4 --source2 samples/fire.mp4
  4) PC 웹캠(0번)으로 송출:
     python virtual_cam.py --cam 1 --source 0
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import threading
import time
from collections.abc import Iterator

import cv2
import numpy as np
import paho.mqtt.client as mqtt

DEFAULT_BROKER = "10.10.16.136"
DEFAULT_PORT = 1883
CAMERA1_TOPIC = "topst/camera/frame"
CAMERA2_TOPIC = "topst/camera2/frame"
IMAGE_EXTS = ("*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp")
IMAGE_EXT_SET = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp"})
REPORT_INTERVAL_S = 5.0
RECONNECT_MIN_S = 1
RECONNECT_MAX_S = 10
BYTES_PER_KB = 1024


def read_image_unicode(path: str) -> np.ndarray | None:
    """Windows 한글 경로에서도 안전하게 이미지를 읽는다."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except OSError:
        return None


def test_pattern_frames(width: int, height: int, label: str, topic: str) -> Iterator[np.ndarray]:
    """웹캠이나 파일이 없을 때 동작 확인용 움직이는 테스트 프레임을 생성한다."""
    idx = 0
    while True:
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:] = (30, 35, 45)

        bar_x = (idx * 12) % width
        bar_color = (0, 180, 255) if topic == CAMERA1_TOPIC else (60, 80, 255)
        cv2.rectangle(frame, (bar_x, 0), (min(bar_x + 40, width - 1), height - 1), bar_color, -1)

        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, f"TOPST VIRTUAL {label}", (24, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(frame, f"Topic: {topic}", (24, 110),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (180, 230, 255), 2, cv2.LINE_AA)
        cv2.putText(frame, f"Time:  {now_str}", (24, 155),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 255, 200), 2, cv2.LINE_AA)
        cv2.putText(frame, f"Frame: #{idx}", (24, 200),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 220, 150), 2, cv2.LINE_AA)

        idx += 1
        yield frame


def frame_source(source: str, width: int, height: int, label: str, topic: str) -> Iterator[np.ndarray]:
    if source.lower() == "test":
        yield from test_pattern_frames(width, height, label, topic)
        return

    if source.isdecimal():
        cam_idx = int(source)
        cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(cam_idx)
        if not cap.isOpened():
            cap = cv2.VideoCapture(cam_idx)
        if not cap.isOpened():
            raise RuntimeError(f"[{label}] 웹캠을 열 수 없습니다: {source}")
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        try:
            while True:
                ok, frame = cap.read()
                if ok and frame is not None:
                    yield frame
                else:
                    time.sleep(0.05)
        finally:
            cap.release()
        return

    if os.path.isdir(source):
        paths: list[str] = []
        for ext in IMAGE_EXTS:
            paths.extend(glob.glob(os.path.join(source, ext)))
        paths.sort()
        if not paths:
            raise RuntimeError(f"[{label}] 폴더에 이미지 파일이 없습니다: {source}")
        print(f"[{label}] 이미지 폴더 로드: {len(paths)}장 순환 송출")
        while True:
            for path in paths:
                img = read_image_unicode(path)
                if img is not None:
                    yield img
        return

    if os.path.isfile(source) and os.path.splitext(source)[1].lower() in IMAGE_EXT_SET:
        img = read_image_unicode(source)
        if img is None:
            raise RuntimeError(f"[{label}] 이미지를 읽을 수 없습니다: {source}")
        print(f"[{label}] 단일 이미지 로드: {source}")
        while True:
            yield img

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"[{label}] 영상을 열 수 없습니다: {source}")
    print(f"[{label}] 영상 파일 로드 (무한 반복): {source}")
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    raise RuntimeError(f"[{label}] 영상 프레임을 읽을 수 없습니다: {source}")
            yield frame
    finally:
        cap.release()


def stream_worker(
    client: mqtt.Client,
    label: str,
    topic: str,
    source: str,
    width: int,
    height: int,
    fps: float,
    quality: int,
    stop_event: threading.Event,
) -> None:
    interval = 1.0 / max(fps, 0.1)
    encode_opts = [cv2.IMWRITE_JPEG_QUALITY, quality]
    sent = 0
    last_report = time.monotonic()

    print(f"[{label}] 송출 시작: source={source} -> {topic} ({fps} fps)")
    try:
        for frame in frame_source(source, width, height, label, topic):
            if stop_event.is_set():
                break
            started = time.monotonic()
            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height))

            ok, jpg = cv2.imencode(".jpg", frame, encode_opts)
            if ok and client.is_connected():
                client.publish(topic, jpg.tobytes(), qos=0)
                sent += 1

            now = time.monotonic()
            if now - last_report >= REPORT_INTERVAL_S:
                fps_actual = sent / (now - last_report)
                kb = len(jpg) // BYTES_PER_KB if ok else 0
                print(f"[{label}] {fps_actual:.1f} fps 전송, {width}x{height}, {kb} KB/frame")
                sent = 0
                last_report = now

            remaining = interval - (time.monotonic() - started)
            if remaining > 0:
                stop_event.wait(remaining)
    except RuntimeError as err:
        print(f"[오류] {err}", file=sys.stderr)


def build_streams(args: argparse.Namespace) -> list[tuple[str, str, str]]:
    """(라벨, 토픽, 소스) 목록을 만든다."""
    if args.topic:
        return [("CAM", args.topic, args.source)]
    if args.cam == "1":
        return [("CAM1", CAMERA1_TOPIC, args.source1 or args.source)]
    if args.cam == "2":
        return [("CAM2", CAMERA2_TOPIC, args.source2 or args.source)]
    return [
        ("CAM1", CAMERA1_TOPIC, args.source1 or args.source),
        ("CAM2", CAMERA2_TOPIC, args.source2 or args.source),
    ]


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser(description="TOPST-AI 가상 카메라 MQTT 송출기")
    ap.add_argument("--broker", default=DEFAULT_BROKER, help=f"MQTT 브로커 주소 (기본: {DEFAULT_BROKER})")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"MQTT 포트 (기본: {DEFAULT_PORT})")
    ap.add_argument("--cam", choices=("1", "2", "both"), default="1",
                    help="카메라 선택: 1(작업자 안전) | 2(화재 감시) | both(동시 송출)")
    ap.add_argument("--topic", default=None, help="직접 토픽 지정 시 --cam 대신 사용")
    ap.add_argument("--source", default="test", help="공통 소스: test | 0(웹캠) | 영상·이미지·폴더 경로")
    ap.add_argument("--source1", default=None, help="Camera 1 전용 소스 (--cam 1 또는 both)")
    ap.add_argument("--source2", default=None, help="Camera 2 전용 소스 (--cam 2 또는 both)")
    ap.add_argument("--width", type=int, default=640, help="송출 너비 (기본: 640)")
    ap.add_argument("--height", type=int, default=480, help="송출 높이 (기본: 480)")
    ap.add_argument("--fps", type=float, default=10.0, help="초당 전송 프레임 수 (기본: 10)")
    ap.add_argument("--quality", type=int, default=80, help="JPEG 품질 1~100 (기본: 80)")
    args = ap.parse_args()

    streams = build_streams(args)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = lambda c, u, f, rc, p: print(f"[mqtt] 연결됨 {args.broker}:{args.port} ({rc})")
    client.on_disconnect = lambda c, u, f, rc, p: print(f"[mqtt] 연결 끊김 ({rc})")
    client.reconnect_delay_set(min_delay=RECONNECT_MIN_S, max_delay=RECONNECT_MAX_S)
    client.connect_async(args.broker, args.port)
    client.loop_start()

    stop_event = threading.Event()
    threads = [
        threading.Thread(
            target=stream_worker,
            args=(client, label, topic, src, args.width, args.height, args.fps, args.quality, stop_event),
            daemon=True,
        )
        for label, topic, src in streams
    ]

    print(f"브로커: mqtt://{args.broker}:{args.port}  (종료: Ctrl+C)")
    for thread in threads:
        thread.start()

    try:
        while any(thread.is_alive() for thread in threads):
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\n가상 카메라 노드를 종료합니다.")
        stop_event.set()
    finally:
        for thread in threads:
            thread.join(timeout=2.0)
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
