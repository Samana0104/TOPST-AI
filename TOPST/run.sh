#!/bin/sh
# AI-G 실행 (make·python·gcc 가 없어서 Makefile 대신 이걸 쓴다)
# bin/ 의 실행 파일은 PC 의 run.bat deploy 가 D3-G 에서 빌드해 넣는다.
# 같은 board 로 두 개 띄우면 MQTT client id 가 겹쳐 서로 끊는다.
ROOT=$(dirname "$0")
if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ] || [ $# -gt 1 ]; then
    cat <<'HELP'
사용법:
  ./run.sh              모델 설정을 골라 상주 실행
  ./run.sh ai-g         작업자 모델
  ./run.sh ai-g-fire    화재 모델
브로커·구독·결과·모드 토픽은 config.json (기본 topst/+/frame = 모든 카메라)
모드 제어: D3-G 웹의 작업자/화재 토글 (두 모델 프로세스 모두 실행 필요)
board: TOPST/*.json 의 이름. config.json 은 MQTT 설정이라 제외
HELP
    [ $# -gt 1 ] && exit 2
    exit 0
fi
BOARD=${1:-}
if [ -z "$BOARD" ] && [ -t 0 ]; then
    echo "실행할 모델 설정을 선택하세요:"
    INDEX=0
    for CONFIG in "$ROOT"/*.json; do
        [ -f "$CONFIG" ] || continue
        [ "${CONFIG##*/}" = config.json ] && continue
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
        [ "${CONFIG##*/}" = config.json ] && continue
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
exec "$ROOT/bin/topst" --root "$ROOT" --board "$BOARD"
