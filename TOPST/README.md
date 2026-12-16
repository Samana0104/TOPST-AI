# TOPST 추론 (AI-G / D3-G)

| 보드 | 백엔드 | 설정 |
|---|---|---|
| AI-G | NPU (작업자) | `ai-g.json` |
| AI-G | NPU (화재) | `ai-g-fire.json` |
| AI-G | CPU (onnxruntime, 점검용) | `ai-g-cpu.json` |

```
*.json     보드별 설정 (파일 이름 = --board 이름)
server.json  MQTT 브로커·토픽 (mqtt 상주 모드)
models/    Window에서 scp로 받은 모델 (git 제외)
samples/   테스트 입력 이미지
main.cpp, CMakeLists.txt, backend/ common/ config/ mqtt/ process/   추론 프로그램 (C++)
run.sh     AI-G 실행 (./run.sh 만 치면 사용법)
outputs/   --dump 결과 (git 제외)
```

모든 명령은 이 `TOPST/` 폴더에서 실행.

## D3-G 에서 C++ 빌드·실행
```bash
make deps      # 처음 한 번
make run-cpp BOARD=d3-g IMAGE=samples/test.jpg
```

## 보드별 설정을 바꿀 때
전처리 값(`color`, `letterbox`, `scale`, `mean`, `std`, `layout`)은 **학습할 때 쓴 값과 같아야** 한다.

## 작업자·화재 모델 동시 실행
AI-G에서 각 모델을 별도 터미널로 실행한다. 두 프로세스가 모델을 계속 로드한 채 기본 토픽 `topst/+/frame`의 모든 JPEG 프레임을 구독한다.

```sh
./run.sh mqtt ai-g
./run.sh mqtt ai-g-fire
```

D3-G 웹에서 카메라별로 작업자와 화재 추론을 각각 켜거나 끈다. AI-G는 `topst/inference/mode`의 retained 메시지에서 기본 모드와 영상 토픽별 모드를 읽는다. 예를 들어 `{"default":"both","cameras":{"topst/camera/frame":"fire"}}`이면 해당 토픽만 화재 추론을 하고 나머지는 두 모델을 사용한다. 끈 모델은 메모리에 유지하며 해당 영상의 추론만 건너뛴다.
