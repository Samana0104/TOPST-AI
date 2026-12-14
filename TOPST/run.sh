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
  ./run.sh mqtt [board]                       상주: D3-G 카메라 프레임 추론 -> topst/<board>/result
  BROKER=10.10.16.136 ./run.sh mqtt           브로커 주소 바꾸기
  FRAME_TOPIC=topst/camera2/frame ./run.sh mqtt ai-g-fire
                                              Camera 2 영상으로 화재 추론
board: boards/*.json 의 이름 (ai-g, ai-g-cpu, ai-g-fire)
EOF
    exit 0
fi
if [ "$1" = "mqtt" ]; then
    exec "$ROOT/bin/topst" --root "$ROOT" --board "${2:-ai-g}" --mqtt "${BROKER:-10.10.16.136}"
fi
BOARD=${1:-ai-g}
IMAGE=${2:-$ROOT/samples/test.jpg}
[ $# -gt 0 ] && shift
[ $# -gt 0 ] && shift
exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD" --image "$IMAGE" "$@"
