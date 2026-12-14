"""카메라: 웹캠 프레임을 JPEG 로 압축해 MQTT 로 D3-G 에 보낸다. 라즈베리에서는 보통 `make run`.
    python main.py --broker 10.10.16.136 [--camera 0] [--fps 10] [--width 640 --height 480]
    python main.py --camera 0 --show        PC 웹캠 + 미리보기 창 (opencv-python 필요, q / ESC 로 종료)
"""
import argparse
import sys
import time

import cv2
import numpy as np

from camera import Camera
from mqtt_client import MqttClient

D3G_BROKER = "10.10.16.136"
FRAME_TOPIC = "topst/camera/frame"   # D3G/server/app.py, TOPST/cpp/main.cpp 의 FRAME_TOPIC 과 같아야 한다
REPORT_INTERVAL_S = 5.0
BYTES_PER_KB = 1024
ESC_KEY = 27
KEY_MASK = 0xFF


def show_frame(title: str, frame: np.ndarray) -> bool:
    """미리보기 창에 표시. q / ESC 를 누르거나 창을 닫으면 False."""
    cv2.imshow(title, frame)
    key = cv2.waitKey(1) & KEY_MASK
    if key in (ord("q"), ESC_KEY):
        return False
    return cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) >= 1


def main() -> None:
    # 파일/서비스로 출력을 돌려도 상태 로그가 바로 보이게 (기본은 모아서 늦게 씀)
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default=D3G_BROKER, help="MQTT 브로커 (D3-G)")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topic", default=FRAME_TOPIC)
    ap.add_argument("--camera", default="0", help="카메라 번호, 장치 경로(/dev/video0) 또는 영상 파일")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=float, default=10.0, help="보내는 초당 프레임 수")
    ap.add_argument("--quality", type=int, default=80, help="JPEG 품질 1~100")
    ap.add_argument("--show", action="store_true", help="보내는 영상을 화면 창으로 미리 본다 (PC 용)")
    args = ap.parse_args()

    title = f"camera {args.camera} -> {args.topic}"
    if args.show:
        try:
            cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        except cv2.error:
            # opencv-python-headless(라즈베리 기본)는 창 기능이 빠져 있다
            sys.exit("화면 창을 열 수 없음: opencv-python-headless 대신 opencv-python 을 설치")
    camera = Camera(args.camera, args.width, args.height)
    client = MqttClient(args.broker, args.port)

    interval = 1.0 / args.fps
    encode_opts = [cv2.IMWRITE_JPEG_QUALITY, args.quality]
    sent, last_report = 0, time.monotonic()
    print(f"카메라 {args.camera} -> mqtt://{args.broker}:{args.port}/{args.topic}  (Ctrl+C 로 종료)")
    try:
        while True:
            started = time.monotonic()
            frame = camera.read()
            if frame is None:
                continue

            ok, jpg = cv2.imencode(".jpg", frame, encode_opts)
            if ok and client.publish(args.topic, jpg.tobytes()):
                sent += 1
            if args.show and not show_frame(title, frame):
                break

            now = time.monotonic()
            if now - last_report >= REPORT_INTERVAL_S:
                print(f"{sent / (now - last_report):.1f} fps 전송, {frame.shape[1]}x{frame.shape[0]}, {len(jpg) // BYTES_PER_KB} KB/frame")
                sent, last_report = 0, now
            time.sleep(max(0.0, interval - (time.monotonic() - started)))
    except RuntimeError as err:
        sys.exit(str(err))
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        client.close()
        if args.show:
            # destroyWindow 는 X 로 이미 닫힌 창에서 예외가 나서 전체 닫기를 쓴다 (창은 하나뿐)
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
