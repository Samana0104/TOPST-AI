# TOPST 보드 실행 (D3-G: Ubuntu. AI-G 는 make 가 없어서 대상 아님)
#   make deps       처음 한 번: apt 패키지 (sudo)
#   make install    .venv + Python 라이브러리
#   make run        Python 추론
#   make build      C++ 빌드 (onnxruntime aarch64 자동 다운로드)
#   make run-cpp    C++ 추론
#   make compare    Python / C++ 결과 비교
#   make clean      빌드/출력 삭제   (distclean: .venv, onnxruntime 까지)
#
# 옵션: make run BOARD=d3-g IMAGE=samples/test.jpg

BOARD ?= d3-g
IMAGE ?= samples/test.jpg

PYTHON ?= python3
VENV   := .venv
BIN    := $(VENV)/bin
STAMP  := $(VENV)/.installed

# Python(pip) 과 C++ 가 같은 onnxruntime 버전을 쓰게 여기 한 곳에서 지정
ORT_VERSION ?= 1.20.1
ORT_NAME    := onnxruntime-linux-aarch64-$(ORT_VERSION)
ORT_DIR     := third_party/$(ORT_NAME)
ORT_URL     := https://github.com/microsoft/onnxruntime/releases/download/v$(ORT_VERSION)/$(ORT_NAME).tgz

BUILD := cpp/build
EXE   := $(BUILD)/topst
STEM   = $(basename $(notdir $(IMAGE)))

.PHONY: help deps install run build run-cpp compare clean distclean

help:
	@sed -n '2,9p' Makefile

deps:
	sudo apt-get update
	sudo apt-get install -y make build-essential cmake pkg-config libopencv-dev python3-opencv python3-venv python3-pip curl

# ---- Python ----
# --system-site-packages: C++ 와 같은 시스템 OpenCV(python3-opencv)를 쓰기 위해
$(BIN)/python:
	$(PYTHON) -m venv --system-site-packages $(VENV) || { echo "venv 생성 실패: make deps 먼저"; exit 1; }

$(STAMP): python/requirements-board.txt Makefile | $(BIN)/python
	$(BIN)/python -m pip install --upgrade pip
	# 한 번에 설치해야 numpy<2 조건이 onnxruntime 의존성에도 적용된다
	$(BIN)/python -m pip install -r python/requirements-board.txt onnxruntime==$(ORT_VERSION)
	@touch $@

install: $(STAMP)

run: $(STAMP)
	$(BIN)/python python/main.py --board $(BOARD) --image $(IMAGE)

# ---- C++ ----
$(ORT_DIR):
	mkdir -p third_party
	curl -fL $(ORT_URL) | tar -xz -C third_party

build: $(ORT_DIR)
	cmake -S cpp -B $(BUILD) -DCMAKE_BUILD_TYPE=Release -DONNXRUNTIME_ROOT=$(abspath $(ORT_DIR))
	cmake --build $(BUILD) -j$$(nproc)

run-cpp: build
	./$(EXE) --board $(BOARD) --image $(IMAGE)

# ---- 비교 ----
compare: $(STAMP) build
	$(BIN)/python python/main.py --board $(BOARD) --image $(IMAGE) --dump
	./$(EXE) --board $(BOARD) --image $(IMAGE) --dump
	$(BIN)/python python/compare.py $(STEM)

clean:
	rm -rf $(BUILD) outputs
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

distclean: clean
	rm -rf $(VENV) third_party
