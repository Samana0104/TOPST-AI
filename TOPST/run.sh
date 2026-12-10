#!/bin/sh
# AI-G 실행 (make·python·gcc 가 없어서 Makefile 대신 이걸 쓴다)
# bin/ 의 실행 파일은 PC 의 run.bat deploy 가 D3-G 에서 빌드해 넣는다.
#   ./run.sh                                    ai-g (NPU), samples/test.jpg
#   ./run.sh ai-g-cpu ~/lab/inputs/dog.png      CPU(onnxruntime) 로 확인
#   ./run.sh <board> <image> --dump             outputs/ 에 텐서 덤프
ROOT=$(dirname "$0")
BOARD=${1:-ai-g}
IMAGE=${2:-$ROOT/samples/test.jpg}
[ $# -gt 0 ] && shift
[ $# -gt 0 ] && shift
exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD" --image "$IMAGE" "$@"
