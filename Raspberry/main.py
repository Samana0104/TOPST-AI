"""Raspberry Pi 카메라: USB 웹캠 프레임을 JPEG 로 압축해 MQTT 로 D3-G 에 보낸다. 보통은 `make run`.
    python main.py --broker 10.10.16.136 [--camera 0] [--fps 10] [--width 640 --height 480]
"""
import argparse
import sys
import time

import cv2
import paho.mqtt.client as mqtt

D3G_BROKER = "10.10.16.136"
FRAME_TOPIC = "topst/camera/frame"   # D3G/server/app.py, TOPST/cpp/main.cpp 의 FRAME_TOPIC 과 같아야 한다
REPORT_INTERVAL_S = 5.0
MAX_READ_FAILS = 30                  # 연속 실패 시 카메라를 다시 연다
READ_RETRY_S = 0.1                   # 읽기 실패 후 다시 읽기까지 대기
CAMERA_REOPEN_S = 1.0
RECONNECT_MIN_S = 1
RECONNECT_MAX_S = 10
BYTES_PER_KB = 1024


def open_camera(source: int | str, width: int, height: int) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(source)
    if cap.isOpened():
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    return cap


def main() -> None:
    # 파일/서비스로 출력을 돌려도 상태 로그가 바로 보이게 (기본은 모아서 늦게 씀)
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default=D3G_BROKER, help="MQTT 브로커 (D3-G)")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topic", default=FRAME_TOPIC)
    ap.add_argument("--camera", default="0", help="카메라 번호 또는 장치 경로 (예: /dev/video0)")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=float, default=10.0, help="보내는 초당 프레임 수")
    ap.add_argument("--quality", type=int, default=80, help="JPEG 품질 1~100")
    args = ap.parse_args()

    source = int(args.camera) if args.camera.isdecimal() else args.camera
    live_camera = isinstance(source, int) or source.startswith("/dev/")
    cap = open_camera(source, args.width, args.height)

    # 브로커가 서로 다른 ID를 부여해야 카메라 두 대가 동시에 접속할 수 있다.
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = lambda c, u, f, rc, p: print(f"[mqtt] 연결됨 {args.broker}:{args.port} ({rc})")
    client.on_disconnect = lambda c, u, f, rc, p: print(f"[mqtt] 연결 끊김 ({rc})")
    client.reconnect_delay_set(min_delay=RECONNECT_MIN_S, max_delay=RECONNECT_MAX_S)
    # connect_async: 브로커(D3-G)가 아직 안 떠 있어도 카메라는 돌고, 백그라운드에서 재연결한다
    client.connect_async(args.broker, args.port)
    client.loop_start()

    interval = 1.0 / args.fps
    encode_opts = [cv2.IMWRITE_JPEG_QUALITY, args.quality]
    sent, fails, last_report = 0, 0, time.monotonic()
    print(f"카메라 {args.camera} -> mqtt://{args.broker}:{args.port}/{args.topic}  (Ctrl+C 로 종료)")
    try:
        while True:
            if not cap.isOpened():
                if not live_camera:
                    sys.exit(f"카메라를 열 수 없음: {args.camera}")
                cap.release()
                time.sleep(CAMERA_REOPEN_S)
                cap = open_camera(source, args.width, args.height)
                continue
            started = time.monotonic()
            ok, frame = cap.read()
            if not ok:
                fails += 1
                if fails >= MAX_READ_FAILS:
                    if not live_camera:
                        sys.exit(f"카메라에서 프레임을 읽을 수 없음: {args.camera}")
                    print(f"카메라 연결 끊김, 다시 여는 중: {args.camera}")
                    cap.release()
                    fails = 0
                time.sleep(READ_RETRY_S)
                continue
            fails = 0

            ok, jpg = cv2.imencode(".jpg", frame, encode_opts)
            # 연결이 끊겨 있으면 쌓아두지 않고 버린다 (실시간 영상이라 지난 프레임은 의미 없음)
            if ok and client.is_connected():
                client.publish(args.topic, jpg.tobytes(), qos=0)
                sent += 1

            now = time.monotonic()
            if now - last_report >= REPORT_INTERVAL_S:
                print(f"{sent / (now - last_report):.1f} fps 전송, {frame.shape[1]}x{frame.shape[0]}, {len(jpg) // BYTES_PER_KB} KB/frame")
                sent, last_report = 0, now
            time.sleep(max(0.0, interval - (time.monotonic() - started)))
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
