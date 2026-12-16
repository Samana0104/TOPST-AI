# TOPST 보드 실행 (D3-G: Ubuntu. AI-G 는 make 가 없어서 대상 아님)
#   make deps       처음 한 번: apt 패키지 (sudo)
#   make build      C++ 빌드 (onnxruntime aarch64 자동 다운로드)
#   make run-cpp    C++ 추론
#   make build-aig  AI-G 용 C++ 빌드 -> dist-aig/ (PC 의 run.bat deploy 가 부르고 AI-G 로 보낸다)
#   make clean      빌드/출력 삭제   (distclean: onnxruntime 등 third_party 까지)
#
# 옵션: make run-cpp BOARD=ai-g IMAGE=samples/test.jpg   (BOARD = TOPST/<board>.json)

BOARD ?= ai-g
IMAGE ?= samples/test.jpg

ORT_VERSION ?= 1.20.1
ORT_NAME    := onnxruntime-linux-aarch64-$(ORT_VERSION)
ORT_DIR     := third_party/$(ORT_NAME)
ORT_URL     := https://github.com/microsoft/onnxruntime/releases/download/v$(ORT_VERSION)/$(ORT_NAME).tgz

BUILD := build
EXE   := $(BUILD)/topst

.PHONY: help deps build run-cpp build-aig clean distclean

help:
	@sed -n '2,8p' Makefile

deps:
	sudo apt-get update
	sudo apt-get install -y make build-essential cmake pkg-config libopencv-dev curl

# ---- C++ ----
$(ORT_DIR):
	mkdir -p third_party
	curl -fL $(ORT_URL) | tar -xz -C third_party

# 결과 JSON 작성 (헤더 하나). 컴파일 때 실행 파일에 들어가서 AI-G 에는 따로 보낼 것이 없다
JSON_VERSION := 3.11.3
JSON_DIR     := third_party/nlohmann-json-$(JSON_VERSION)
JSON_HDR     := $(JSON_DIR)/nlohmann/json.hpp
JSON_URL     := https://github.com/nlohmann/json/releases/download/v$(JSON_VERSION)/json.hpp

# 받다가 끊기면 반쪽 파일이 남지 않게 .tmp 로 받은 뒤 옮긴다
$(JSON_HDR):
	mkdir -p $(JSON_DIR)/nlohmann
	curl -fL -o $@.tmp $(JSON_URL)
	mv $@.tmp $@

build: $(ORT_DIR) $(JSON_HDR)
	cmake -S . -B $(BUILD) -DCMAKE_BUILD_TYPE=Release -DONNXRUNTIME_ROOT=$(abspath $(ORT_DIR)) -DNLOHMANN_JSON_INCLUDE_DIR=$(abspath $(JSON_DIR))
	cmake --build $(BUILD) -j$$(nproc)

run-cpp: build
	./$(EXE) --board $(BOARD) --image $(IMAGE)

# ---- AI-G 용 빌드 ----
# AI-G 는 make·gcc 가 없어서 같은 aarch64·glibc 인 D3-G 에서 빌드한다.
# aig-libs/ 는 AI-G 의 OpenCV .so 와 그 의존성 (run.bat deploy 가 AI-G 에서 복사해 둔다)
AIG_LIBS  := third_party/aig-libs
AIG_BUILD := build-aig
AIG_DIST  := dist-aig
# AI-G OpenCV 와 같은 버전의 헤더 (4.5.4 와 4.5.5 는 cv::Size 등을 넘기는 방식이 달라 D3-G 헤더를 못 쓴다)
AIG_CV_VERSION := 4.5.5
AIG_CV_SRC     := third_party/opencv-$(AIG_CV_VERSION)
AIG_CV_URL     := https://github.com/opencv/opencv/archive/refs/tags/$(AIG_CV_VERSION).tar.gz

$(AIG_CV_SRC):
	mkdir -p third_party
	curl -fL $(AIG_CV_URL) | tar -xz -C third_party $(foreach m,core imgproc imgcodecs,opencv-$(AIG_CV_VERSION)/modules/$(m)/include)

# NPU 헤더 (Telechips 공식 libtc-ndnpu). 커밋을 고정해 AI-G 의 libtcndnpu.so.1 과 맞춘다
NPU_REV := 7440fceca893fe2a75c4c6e2e4718f524a117706
NPU_SRC := third_party/libtc-ndnpu-$(NPU_REV)
NPU_URL := https://github.com/topst-development/libtc-ndnpu/archive/$(NPU_REV).tar.gz

$(NPU_SRC):
	mkdir -p third_party
	curl -fL $(NPU_URL) | tar -xz -C third_party libtc-ndnpu-$(NPU_REV)/lib/include

# MQTT 클라이언트 (AI-G 에 없어서 정적 라이브러리로 넣는다). TLS·브로커·도구는 빼고 클라이언트 라이브러리만
MOSQ_VERSION := 2.0.18
MOSQ_SRC     := third_party/mosquitto-$(MOSQ_VERSION)
MOSQ_URL     := https://mosquitto.org/files/source/mosquitto-$(MOSQ_VERSION).tar.gz
MOSQ_LIB     := $(MOSQ_SRC)/build/lib/libmosquitto_static.a

$(MOSQ_LIB):
	mkdir -p third_party
	test -d $(MOSQ_SRC) || curl -fL $(MOSQ_URL) | tar -xz -C third_party
	cmake -S $(MOSQ_SRC) -B $(MOSQ_SRC)/build -DCMAKE_BUILD_TYPE=Release -DWITH_STATIC_LIBRARIES=ON -DWITH_PIC=ON \
		-DWITH_TLS=OFF -DWITH_CJSON=OFF -DWITH_SOCKS=OFF -DWITH_CLIENTS=OFF -DWITH_BROKER=OFF -DWITH_APPS=OFF \
		-DWITH_PLUGINS=OFF -DDOCUMENTATION=OFF
	cmake --build $(MOSQ_SRC)/build --target libmosquitto_static -j$$(nproc)

build-aig: $(ORT_DIR) $(JSON_HDR) $(AIG_CV_SRC) $(NPU_SRC) $(MOSQ_LIB)
	@test -f $(AIG_LIBS)/libtcndnpu.so.1 || { echo "$(AIG_LIBS) 없음: PC 에서 run.bat deploy 로 실행"; exit 1; }
	cmake -S . -B $(AIG_BUILD) -DCMAKE_BUILD_TYPE=Release -DONNXRUNTIME_ROOT=$(abspath $(ORT_DIR)) -DAIG_LIB_DIR=$(abspath $(AIG_LIBS)) -DAIG_OPENCV_SRC=$(abspath $(AIG_CV_SRC)) \
		-DTOPST_WITH_NPU=ON -DNPU_INCLUDE_DIR=$(abspath $(NPU_SRC))/lib/include \
		-DTOPST_WITH_MQTT=ON -DMOSQUITTO_ROOT=$(abspath $(MOSQ_SRC)) -DNLOHMANN_JSON_INCLUDE_DIR=$(abspath $(JSON_DIR))
	cmake --build $(AIG_BUILD) -j$$(nproc)
	rm -rf $(AIG_DIST)
	mkdir -p $(AIG_DIST)
	cp $(AIG_BUILD)/topst $(AIG_DIST)/
	cp -L $(ORT_DIR)/lib/libonnxruntime.so.1 $(AIG_DIST)/

clean:
	rm -rf $(BUILD) $(AIG_BUILD) $(AIG_DIST) outputs

distclean: clean
	rm -rf third_party
