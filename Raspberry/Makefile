# Raspberry Pi 카메라: USB 웹캠 → JPEG → MQTT → D3-G
#   make install   가상환경(.venv) 생성 + 라이브러리 설치
#   make run       카메라 전송 시작 (필요하면 install 먼저 자동 실행)
#   make clean     가상환경/캐시 삭제
#
# 옵션: make run BROKER=10.10.16.136 CAMERA=0 FPS=10 TOPIC=topst/camera/frame

PYTHON ?= python3
VENV   := .venv
BIN    := $(VENV)/bin
STAMP  := $(VENV)/.installed

BROKER ?= 10.10.16.136
CAMERA ?= 0
FPS    ?= 10
TOPIC  ?= topst/camera/frame

.PHONY: help install run clean

help:
	@sed -n '1,6p' Makefile

$(BIN)/python:
	$(PYTHON) -m venv $(VENV) || { echo "venv 생성 실패: sudo apt install python3-venv"; exit 1; }

# requirements.txt 가 바뀌면 다시 설치
$(STAMP): requirements.txt | $(BIN)/python
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/python -m pip install -r requirements.txt
	@touch $@

install: $(STAMP)

run: $(STAMP)
	$(BIN)/python main.py --broker $(BROKER) --camera $(CAMERA) --fps $(FPS) --topic $(TOPIC)

clean:
	rm -rf $(VENV)
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
