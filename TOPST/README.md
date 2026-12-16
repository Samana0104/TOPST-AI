# TOPST 추론 (AI-G NPU, 빌드는 D3-G)

| 보드 | 백엔드 | 설정 |
|---|---|---|
| AI-G | NPU (작업자) | `ai-g.json` |
| AI-G | NPU (화재) | `ai-g-fire.json` |

```
*.json     모델별 설정 (board·mode, 전처리, 모델 폴더, 라벨)
config.json  MQTT 브로커·구독·결과·모드 토픽 + 실행할 모델 목록(models)
models/    Window에서 scp로 받은 모델 (git 제외)
main.cpp, CMakeLists.txt, config/ model/ mqtt/ npu/ process/   추론 프로그램 (C++)
run.sh     AI-G 실행 (./run.sh, -h 는 사용법)
```

모든 명령은 이 `TOPST/` 폴더에서 실행.

## D3-G 에서 C++ 빌드
```bash
make deps       # 처음 한 번
make build      # 컴파일 확인용 (MQTT·NPU 없음)
make build-aig  # AI-G 용 (보통 PC 의 run.bat deploy 가 부른다)
```

## 모델 설정을 바꿀 때
`board` 는 결과 토픽(`topst/{board}/result`)과 결과 JSON 의 이름, `mode` 는 D3-G 토글에서 이 모델을 켜는 이름(`construction`, `fire`)이다.
모델을 더하려면 `<name>.json` 을 만들고 `config.json` 의 `models` 에 이름을 넣는다.
`npu_cluster`(0, 1)는 모델이 쓸 NPU(`/dev/npu0`, `/dev/npu1`)다. 모델마다 다르게 두면 각자 작업 스레드에서 동시에 추론한다 (같으면 번갈아 쓴다).
전처리 값(`color`, `letterbox`, `scale`, `mean`, `std`, `layout`)은 **학습할 때 쓴 값과 같아야** 한다.

## 작업자·화재 모델 동시 실행
AI-G에서 `./run.sh` 하나로 실행한다. 한 프로세스가 `models` 의 모델을 모두 NPU 에 올린 채 기본 토픽 `topst/+/frame`의 모든 JPEG 프레임을 구독한다. 프레임은 한 번 디코딩해 켜진 모델의 작업 스레드에 나눠 주고, 각 모델은 카메라마다 최신 프레임만 돌아가며 추론한다.

```sh
./run.sh
```

D3-G 웹에서 카메라별로 작업자와 화재 추론을 각각 켜거나 끈다. AI-G는 `topst/inference/mode`의 retained 메시지에서 기본 모드와 영상 토픽별 모드를 읽는다. 예를 들어 `{"default":"both","cameras":{"topst/camera/frame":"fire"}}`이면 해당 토픽만 화재 추론을 하고 나머지는 두 모델을 사용한다. 끈 모델은 메모리에 유지하며 해당 영상의 추론만 건너뛴다.
