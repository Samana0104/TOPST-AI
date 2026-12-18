#!/bin/sh
# AI-G 실행 (make·python·gcc 가 없어서 Makefile 대신 이걸 쓴다)
# bin/ 의 실행 파일은 PC 의 run.bat deploy 가 D3-G 에서 빌드해 넣는다.
# 두 개 띄우면 MQTT client id 가 겹쳐 서로 끊는다.
ROOT=$(dirname "$0")
usage() {
    cat <<'HELP'
사용법:
  ./run.sh
  config.json 의 models (기본: ai-g 작업자 + ai-g-fire 화재) 를 한 프로세스로 실행한다
  브로커·구독·결과·모드 토픽도 config.json (기본 구독 topst/+/frame = 모든 카메라)
  모드 제어: D3-G 웹의 작업자/화재 토글
  ./run.sh benchmark --video <파일> [--model <모델명> | --model-dir <폴더>] [--csv <시간.csv>] [--predictions-csv <검출.csv>]
  NPU 입력·추론 경로를 영상 전체에 실행한다. 기본 모델은 config.json 의 첫 번째 모델.
HELP
}
if [ $# -gt 0 ]; then
    case "$1" in
        -h|--help) usage; exit 0 ;;
        benchmark)
            shift
            exec "$ROOT/bin/topst" --root "$ROOT" --benchmark "$@"
            ;;
        *) usage >&2; exit 2 ;;
    esac
fi
exec "$ROOT/bin/topst" --root "$ROOT"
