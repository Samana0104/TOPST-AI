"""D3-G 서버 실행. 보통은 `make run` 으로 실행.
    python main.py --host 0.0.0.0 --port 8000 [--reload]
MQTT 설정은 환경변수: MQTT_HOST (기본 127.0.0.1), MQTT_PORT (1883), FRAME_TOPIC (topst/camera/frame),
RESULT_TOPIC (topst/+/result)
"""
import argparse

import uvicorn


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 이어야 보드에서 접속 가능")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--reload", action="store_true", help="코드 수정 시 자동 재시작 (개발용)")
    args = ap.parse_args()

    uvicorn.run("server.app:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
