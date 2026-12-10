#!/bin/sh
# AI-G 실행 (make·python·gcc 가 없어서 Makefile 대신 이걸 쓴다)
# bin/ 의 실행 파일은 PC 의 run.bat deploy 가 D3-G 에서 빌드해 넣는다.
#   ./run.sh                                    ai-g (NPU), samples/test.jpg
#   ./run.sh ai-g-cpu ~/lab/inputs/dog.png      CPU(onnxruntime) 로 확인
#   ./run.sh <board> <image> --dump             outputs/ 에 텐서 덤프
#   ./run.sh mqtt [board]                       상주: D3-G 브로커의 카메라 프레임 추론 -> topst/<board>/result
#                                               브로커 바꾸기: BROKER=10.10.16.136 ./run.sh mqtt
#                                               같은 board 로 두 개를 띄우면 MQTT client id 가 겹쳐 서로 끊는다
ROOT=$(dirname "$0")
if [ "$1" = "mqtt" ]; then
    exec "$ROOT/bin/topst" --root "$ROOT" --board "${2:-ai-g}" --mqtt "${BROKER:-10.10.16.136}"
fi
BOARD=${1:-ai-g}
IMAGE=${2:-$ROOT/samples/test.jpg}
[ $# -gt 0 ] && shift
[ $# -gt 0 ] && shift
exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD" --image "$IMAGE" "$@"
