# Raspberry Pi 카메라: USB 웹캠 → JPEG → MQTT → D3-G
#   make install   가상환경(.venv) 생성 + 라이브러리 설치
#   make run       카메라 전송 시작 (필요하면 install 먼저 자동 실행)
#   make run NAME=<이름>   그 카메라 이름으로 보내기 (topst/<이름>/frame), 예: camera2 (비우면 config.json 의 name)
#   make buzzer    부저 패키지 설치 후 화재·연기 경고 구독 (첫 빌드에 sudo apt install swig python3-dev build-essential 필요)
#   make clean     가상환경/캐시 삭제
# 브로커·카메라·fps 등 설정은 config.json

PYTHON ?= python3
VENV   := .venv
BIN    := $(VENV)/bin
STAMP  := $(VENV)/.installed

NAME ?=

.PHONY: help install run buzzer clean

help:
	@sed -n '1,7p' Makefile

$(BIN)/python:
	$(PYTHON) -m venv $(VENV) || { echo "venv 생성 실패: sudo apt install python3-venv"; exit 1; }

# requirements.txt 가 바뀌면 다시 설치
$(STAMP): requirements.txt | $(BIN)/python
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/python -m pip install -r requirements.txt
	@touch $@

install: $(STAMP)

run: $(STAMP)
	$(BIN)/python main.py $(if $(NAME),--name $(NAME))

$(VENV)/.buzzer-installed: buzzer/requirements.txt | $(BIN)/python
	$(BIN)/python -m pip install -r buzzer/requirements.txt
	@touch $@

buzzer: $(VENV)/.buzzer-installed
	$(BIN)/python buzzer/buzzer.py

clean:
	rm -rf $(VENV)
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
