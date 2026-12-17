# TOPST 추론 (AI-G NPU, 빌드는 D3-G)

<<<<<<< Updated upstream
| 모델 | name (결과 토픽) | mode (토글) |
=======
[Python 학습 모델을 C++와 NPU로 배포하는 과정과 다음 프로젝트 검증표](PORTING.md)

| 보드 | 백엔드 | 설정 |
>>>>>>> Stashed changes
|---|---|---|
| 작업자 | `ai-g` | `construction` |
| 화재 | `ai-g-fire` | `fire` |

```
config.json  설정 하나: MQTT 브로커·구독·결과·모드 토픽 + models (모델마다 name·mode·모델 폴더·라벨)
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
`name` 은 결과 토픽(`topst/{name}/result`)에 들어가는 이름(D3-G 는 토픽으로 모델을 구분한다), `mode` 는 D3-G 토글에서 이 모델을 켜는 이름(`construction`, `fire`)이다.
모델을 더하려면 `config.json` 의 `models` 에 항목을 하나 더한다. 입력 크기는 NPU 모델에서 읽는다.
NPU 클러스터(`/dev/npu0`, `/dev/npu1`)마다 추론 스레드가 하나씩 있고, 각 클러스터에 모든 모델을 올린다. 비어 있는 클러스터가 대기 중인 (모델, 카메라) 작업을 가져가므로 한 모델만 켜져 있어도 두 NPU 가 모두 일한다.
전처리는 학습(ultralytics YOLO)과 같은 letterbox(여백 114) + RGB 로 고정이다.

## 작업자·화재 모델 동시 실행
AI-G에서 `./run.sh` 하나로 실행한다. 한 프로세스가 `models` 의 모델을 모두 NPU 에 올린 채 기본 토픽 `topst/+/frame`의 모든 JPEG 프레임을 구독한다. 프레임은 한 번 디코딩해 켜진 모델마다 작업 대기열에 넣는다. 대기열은 (모델, 카메라)마다 최신 프레임 하나만 두고, 비어 있는 NPU 클러스터가 순서대로 가져가 추론한다.

```sh
./run.sh
```

D3-G 웹에서 카메라별로 작업자와 화재 추론을 각각 켜거나 끈다. AI-G는 `topst/inference/mode`의 retained 메시지에서 기본 모드와 영상 토픽별 모드를 읽는다. 예를 들어 `{"default":"both","cameras":{"topst/camera/frame":"fire"}}`이면 해당 토픽만 화재 추론을 하고 나머지는 두 모델을 사용한다. 끈 모델은 메모리에 유지하며 해당 영상의 추론만 건너뛴다.
