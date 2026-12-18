import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2


def parse_device(value: str) -> int | str:
    return int(value) if value.isdecimal() else value


def main() -> None:
    parser = argparse.ArgumentParser(description="USB 웹캠 영상을 MJPEG AVI 파일로 저장")
    parser.add_argument("--camera", default="0", help="카메라 번호 또는 장치 경로 (기본: 0)")
    parser.add_argument("--output", help="저장할 AVI 파일 (기본: recording_날짜_시간.avi)")
    parser.add_argument("--width", type=int, default=640, help="요청 해상도 너비 (기본: 640)")
    parser.add_argument("--height", type=int, default=640, help="요청 해상도 높이 (기본: 640)")
    parser.add_argument("--fps", type=float, default=30.0, help="저장 영상 FPS (기본: 30)")
    parser.add_argument("--seconds", type=float, help="지정한 초만큼 저장 (생략하면 Ctrl+C까지 저장)")
    args = parser.parse_args()

    if args.width <= 0 or args.height <= 0 or args.fps <= 0:
        parser.error("width, height, fps는 0보다 커야 합니다")
    if args.seconds is not None and args.seconds <= 0:
        parser.error("seconds는 0보다 커야 합니다")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = Path(args.output or f"recording_{timestamp}.avi").expanduser()
    if output_path.exists():
        sys.exit(f"이미 파일이 있습니다: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    device = parse_device(args.camera)
    capture = cv2.VideoCapture(device)
    if not capture.isOpened():
        sys.exit(f"카메라를 열 수 없습니다: {args.camera}")

    writer = None
    frame_count = 0
    started = 0.0
    try:
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
        ok, frame = capture.read()
        if not ok or frame is None:
            sys.exit("카메라에서 프레임을 읽을 수 없습니다")

        height, width = frame.shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        writer = cv2.VideoWriter(str(output_path), fourcc, args.fps, (width, height))
        if not writer.isOpened():
            sys.exit(f"영상 파일을 만들 수 없습니다: {output_path}")

        started = time.monotonic()
        print(f"저장 중: {output_path} ({width}x{height}, {args.fps:g} FPS, MJPEG/AVI)")
        print("종료: Ctrl+C")
        while True:
            if args.seconds is not None and time.monotonic() - started >= args.seconds:
                break
            writer.write(frame)
            frame_count += 1
            ok, frame = capture.read()
            if not ok or frame is None:
                raise RuntimeError("카메라 프레임 읽기에 실패했습니다")
    except KeyboardInterrupt:
        pass
    finally:
        capture.release()
        if writer is not None:
            writer.release()

    elapsed = time.monotonic() - started
    print(f"저장 완료: {output_path}")
    print(f"프레임: {frame_count}, 경과: {elapsed:.1f}초, 평균: {frame_count / elapsed:.1f} FPS")


if __name__ == "__main__":
    main()
