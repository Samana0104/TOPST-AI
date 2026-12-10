# D3-G 서버: Raspberry Pi 카메라 영상(MQTT) 수신 → AI-G 추론 요청 → 웹 제공
#   make deps      처음 한 번: mosquitto(MQTT 브로커) 설치 + 같은 망에서 접속 허용 (sudo)
#   make install   가상환경(.venv) 생성 + 라이브러리 설치
#   make run       서버 실행 (필요하면 install 먼저 자동 실행)
#   make dev       코드 수정 시 자동 재시작
#   make clean     가상환경/캐시 삭제
#
# 옵션: make run PORT=9000 HOST=127.0.0.1

PYTHON ?= python3
VENV   := .venv
BIN    := $(VENV)/bin
HOST   ?= 0.0.0.0
PORT   ?= 8000
STAMP  := $(VENV)/.installed

# D3-G 에 이미 있는 설정 파일과 같은 이름·내용이라 다시 실행해도 결과가 같다.
# (다른 이름으로 listener 1883 을 또 쓰면 리스너가 중복돼 mosquitto 가 시작에 실패한다)
MOSQUITTO_CONF := /etc/mosquitto/conf.d/listener.conf

.PHONY: help deps install run dev clean

help:
	@sed -n '1,8p' Makefile

# mosquitto 2.x 는 기본이 localhost 만 허용이라 Pi 가 접속하려면 리스너를 열어야 한다.
# shortcut: 인증 없이(allow_anonymous) 연다. 실험실 내부망 전제, 외부에 노출되면 계정/비밀번호 설정 필요
deps:
	sudo apt-get update
	sudo apt-get install -y mosquitto mosquitto-clients python3-venv python3-pip
	printf 'listener 1883 0.0.0.0\nallow_anonymous true\n' | sudo tee $(MOSQUITTO_CONF) >/dev/null
	sudo systemctl enable --now mosquitto
	sudo systemctl restart mosquitto

$(BIN)/python:
	$(PYTHON) -m venv $(VENV) || { echo "venv 생성 실패: make deps 먼저"; exit 1; }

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
	rm -rf $(VENV)
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
