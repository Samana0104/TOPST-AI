#!/bin/sh
# AI-G 실행 (make·python·gcc 가 없어서 Makefile 대신 이걸 쓴다)
# bin/ 의 실행 파일은 PC 의 run.bat deploy 가 D3-G 에서 빌드해 넣는다.
# 같은 board 로 mqtt 를 두 개 띄우면 MQTT client id 가 겹쳐 서로 끊는다.
ROOT=$(dirname "$0")
if [ $# -eq 0 ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
    cat <<'EOF'
사용법:
  ./run.sh ai-g                               NPU 로 samples/test.jpg 추론
  ./run.sh ai-g <image>                       NPU 로 이미지 추론
  ./run.sh ai-g-cpu <image>                   CPU(onnxruntime) 로 확인
  ./run.sh <board> <image> --dump             outputs/ 에 텐서 덤프
  ./run.sh mqtt [board] [frame-topic]          상주: 선택한 모델로 카메라 프레임 추론
                                                브로커·토픽은 server.json (기본 topst/+/frame = 모든 카메라)
  ./run.sh mqtt ai-g                           작업자 모델
  ./run.sh mqtt ai-g-fire                      화재 모델
  ./run.sh mqtt ai-g-fire topst/camera2/frame  특정 카메라 토픽만 구독
모드 제어: D3-G 웹의 작업자/화재 토글 (두 모델 프로세스 모두 실행 필요)
board: TOPST/*.json 의 이름 (ai-g, ai-g-cpu, ai-g-fire). server.json 은 MQTT 설정이라 제외
EOF
    exit 0
fi
if [ "$1" = "mqtt" ]; then
    BOARD=${2:-}
    if [ -z "$BOARD" ] && [ -t 0 ]; then
        echo "실행할 모델 설정을 선택하세요:"
        INDEX=0
        for CONFIG in "$ROOT"/*.json; do
            [ -f "$CONFIG" ] || continue
            [ "${CONFIG##*/}" = server.json ] && continue
            INDEX=$((INDEX + 1))
            NAME=${CONFIG##*/}
            NAME=${NAME%.json}
            printf "  %s. %s\n" "$INDEX" "$NAME"
        done
        printf "선택: "
        read -r CHOICE
        case "$CHOICE" in
            ''|*[!0-9]*)
                echo "잘못된 선택입니다." >&2
                exit 2
                ;;
        esac
        INDEX=0
        for CONFIG in "$ROOT"/*.json; do
            [ -f "$CONFIG" ] || continue
            [ "${CONFIG##*/}" = server.json ] && continue
            INDEX=$((INDEX + 1))
            if [ "$INDEX" -eq "$CHOICE" ]; then
                BOARD=${CONFIG##*/}
                BOARD=${BOARD%.json}
                break
            fi
        done
        if [ -z "$BOARD" ]; then
            echo "잘못된 선택입니다." >&2
            exit 2
        fi
    fi
    BOARD=${BOARD:-ai-g}
    if [ -n "${3:-}" ]; then
        exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD" --mqtt --frame-topic "$3"
    fi
    exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD" --mqtt
fi
BOARD=${1:-ai-g}
IMAGE=${2:-$ROOT/samples/test.jpg}
[ $# -gt 0 ] && shift
[ $# -gt 0 ] && shift
exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD" --image "$IMAGE" "$@"
