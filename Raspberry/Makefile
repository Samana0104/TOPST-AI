# Raspberry 서버
#   make install   가상환경(.venv) 생성 + 라이브러리 설치
#   make run       서버 실행 (필요하면 install 먼저 자동 실행)
#   make dev       코드 수정 시 자동 재시작
#   make clean     가상환경/캐시 삭제
#
# 옵션: make run PORT=9000 HOST=127.0.0.1

PYTHON ?= python3
VENV   := .venv
HOST   ?= 0.0.0.0
PORT   ?= 8000

ifeq ($(OS),Windows_NT)
  BIN := $(VENV)/Scripts
else
  BIN := $(VENV)/bin
endif

STAMP := $(VENV)/.installed

.PHONY: help install run dev clean

help:
	@echo "make install | run | dev | clean   (PORT=$(PORT) HOST=$(HOST))"

$(BIN)/python:
	$(PYTHON) -m venv $(VENV) || { echo "venv 생성 실패: sudo apt install python3-venv"; exit 1; }

# requirements.txt 가 바뀌면 다시 설치
$(STAMP): requirements.txt | $(BIN)/python
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/python -m pip install -r requirements.txt
	@touch $@

install: $(STAMP)

run: $(STAMP)
	$(BIN)/python main.py --host $(HOST) --port $(PORT)

dev: $(STAMP)
	$(BIN)/python main.py --host $(HOST) --port $(PORT) --reload

clean:
	rm -rf $(VENV) data/*.db
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
