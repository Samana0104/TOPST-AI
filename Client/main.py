import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

import cv2

from camera import create_camera
from config import CameraType, ConfigManager
from mqtt import MqttClient

CONFIG_PATH = Path(__file__).with_name("config.json")
BYTES_PER_KB = 1024
ESC_KEY = 27
KEY_MASK = 0xFF
FPS_SLIDER = "fps"
QUALITY_SLIDER = "quality"
SLIDER_MIN = 1
MAX_FPS = 30
MAX_QUALITY = 100
WIDTH_SLIDER = "width"
HEIGHT_SLIDER = "height"
MIN_WIDTH = 160
MIN_HEIGHT = 120
MAX_WIDTH = 1920
MAX_HEIGHT = 1080
# 웹캠은 해상도를 바꿀 때마다 잠깐 멈추므로, 슬라이더가 이만큼 멈춰 있을 때 한 번만 적용한다
SIZE_APPLY_DELAY_S = 0.5


def main() -> None:
    # 파일/서비스로 출력을 돌려도 상태 로그가 바로 보이게 (기본은 모아서 늦게 씀)
    sys.stdout.reconfigure(line_buffering=True)
    try:
        cfg = ConfigManager(CONFIG_PATH)
    except RuntimeError as err:
        sys.exit(str(err))

    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default=cfg.mqtt.broker, help="MQTT 브로커 (D3-G)")
    ap.add_argument("--port", type=int, default=cfg.mqtt.port)
    ap.add_argument("--name", default=cfg.mqtt.name, help="카메라 이름. topst/<name>/frame 으로 보낸다")
    # 문자열로 받고, replace() 가 CameraConfig 를 다시 만들 때 CameraType 으로 바뀐다
    ap.add_argument("--camera-type", choices=[t.value for t in CameraType], default=cfg.camera.type.value,
                    help="web: 웹캠, virtual: 막대가 흘러가는 테스트 화면")
    ap.add_argument("--camera", default=cfg.camera.source, help="웹캠 번호 또는 장치 경로(/dev/video0). virtual 은 무시")
    ap.add_argument("--width", type=int, default=cfg.camera.width)
    ap.add_argument("--height", type=int, default=cfg.camera.height)
    ap.add_argument("--fps", type=float, default=cfg.stream.fps, help="보내는 초당 프레임 수")
    ap.add_argument("--quality", type=int, default=cfg.stream.quality, help="JPEG 품질 1~100")
    ap.add_argument("--show", action="store_true", help="보내는 영상을 화면 창으로 미리 본다 (PC 용)")
    args = ap.parse_args()

    # 실행 옵션은 이번 실행에만 쓰는 복사본에 반영한다 (슬라이더 저장 때 config.json 에 섞이지 않게)
    try:
        mqtt_cfg = replace(cfg.mqtt, broker=args.broker, port=args.port, name=args.name)
    except ValueError as err:
        sys.exit(str(err))
    camera_cfg = replace(cfg.camera, type=args.camera_type, source=args.camera, width=args.width, height=args.height)
    fps = args.fps
    quality = args.quality
    # virtual 은 source 를 쓰지 않으니 로그·창 제목에 종류를 보여 준다
    camera_label = camera_cfg.source if camera_cfg.type == CameraType.WEB else camera_cfg.type.value
    title = f"camera {camera_label} -> {mqtt_cfg.topic}"
    if args.show:
        try:
            cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        except cv2.error:
            # opencv-python-headless(라즈베리 기본)는 창 기능이 빠져 있다
            sys.exit("화면 창을 열 수 없음: opencv-python-headless 대신 opencv-python 을 설치")
        # 값은 루프에서 읽으므로 콜백은 비워 둔다
        cv2.createTrackbar(FPS_SLIDER, title, round(fps), max(MAX_FPS, round(fps)), lambda _: None)
        cv2.setTrackbarMin(FPS_SLIDER, title, SLIDER_MIN)
        cv2.createTrackbar(QUALITY_SLIDER, title, quality, MAX_QUALITY, lambda _: None)
        cv2.setTrackbarMin(QUALITY_SLIDER, title, SLIDER_MIN)
        cv2.createTrackbar(WIDTH_SLIDER, title, camera_cfg.width, max(MAX_WIDTH, camera_cfg.width), lambda _: None)
        cv2.setTrackbarMin(WIDTH_SLIDER, title, MIN_WIDTH)
        cv2.createTrackbar(HEIGHT_SLIDER, title, camera_cfg.height, max(MAX_HEIGHT, camera_cfg.height), lambda _: None)
        cv2.setTrackbarMin(HEIGHT_SLIDER, title, MIN_HEIGHT)
    # 슬라이더로 고르는 중인 크기와, 그 값이 된 시각
    pending_size = (camera_cfg.width, camera_cfg.height)
    pending_since = time.monotonic()
    try:
        camera = create_camera(camera_cfg)
    except RuntimeError as err:
        sys.exit(str(err))
    client = MqttClient(mqtt_cfg)

    sent, last_report = 0, time.monotonic()
    print(f"카메라 {camera_label} -> mqtt://{mqtt_cfg.broker}:{mqtt_cfg.port}/{mqtt_cfg.topic}  (Ctrl+C 로 종료)")
    try:
        while True:
            started = time.monotonic()
            frame = camera.read()
            if frame is None:
                continue

            ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if ok and client.publish(mqtt_cfg.topic, jpg.tobytes()):
                sent += 1
            if args.show:
                cv2.imshow(title, frame)
                key = cv2.waitKey(1) & KEY_MASK
                # q / ESC 를 누르거나 창의 X 로 닫으면 종료
                if key in (ord("q"), ESC_KEY) or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                    break
                # 슬라이더가 바뀌면 바로 적용하고 config.json 에 저장
                slider_fps = cv2.getTrackbarPos(FPS_SLIDER, title)
                if slider_fps != round(fps):
                    fps = float(slider_fps)
                    cfg.stream.fps = fps
                    cfg.save()
                slider_quality = cv2.getTrackbarPos(QUALITY_SLIDER, title)
                if slider_quality != quality:
                    quality = slider_quality
                    cfg.stream.quality = quality
                    cfg.save()
                slider_size = (cv2.getTrackbarPos(WIDTH_SLIDER, title), cv2.getTrackbarPos(HEIGHT_SLIDER, title))
                if slider_size != pending_size:
                    pending_size, pending_since = slider_size, time.monotonic()
                elif (slider_size != (camera_cfg.width, camera_cfg.height)
                      and time.monotonic() - pending_since >= SIZE_APPLY_DELAY_S):
                    camera.set_size(*slider_size)
                    cfg.camera.width, cfg.camera.height = slider_size
                    cfg.save()
                    print(f"해상도 변경: {slider_size[0]}x{slider_size[1]}")

            now = time.monotonic()
            if now - last_report >= cfg.stream.report_interval_s:
                print(f"{sent / (now - last_report):.1f} fps 전송, {frame.shape[1]}x{frame.shape[0]}, {len(jpg) // BYTES_PER_KB} KB/frame")
                sent, last_report = 0, now
            time.sleep(max(0.0, 1.0 / fps - (time.monotonic() - started)))
    except RuntimeError as err:
        sys.exit(str(err))
    except OSError as err:
        sys.exit(f"{CONFIG_PATH} 저장 실패: {err}")
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        client.close()
        if args.show:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
