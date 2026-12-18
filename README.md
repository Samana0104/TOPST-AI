# TOPST-AI

[엣지 NPU 기반 실시간 안전·화재 관제 시스템 시연 영상 (YouTube)](https://www.youtube.com/watch?v=5sJB27_Z7Wk)

## 카메라 관제 웹

D3-G에서 `make -C D3G run`을 실행하고 `http://10.10.16.136:8000/`을 연다.
카메라마다 영상·검출 박스, 영상 수신 FPS, 누적 프레임 수, 추론 결과 수신률, 최근 추론 시간과 마지막 수신 이후 경과 시간을 확인할 수 있다.
수신률은 D3-G가 최근 5초 동안 받은 메시지 기준이다. 2초 넘게 영상이나 추론 결과가 오지 않으면 해당 상태를 표시한다.

카메라는 서버에 미리 등록하지 않는다. 카메라(`Client/`)에서는 이름만 정하고, 영상(JPEG)은 `topst/<이름>/frame` 으로 보내진다. 서버는 새 카메라가 들어오면 칸을 만들고, 60초 넘게 끊기면 지운다 (최대 16개).
AI-G 결과는 결과 JSON 의 `frame_topic` 으로 해당 카메라 칸에 붙는다. 서버 설정(브로커, 결과 토픽)은 `D3G/config.json` 이다. 아래는 현재 쓰는 구성 예시다.

| 항목 | Camera 1 | Camera 2 |
| --- | --- | --- |
| 카메라 이름 (`name`) | `camera` | `camera2` |
| 영상 토픽 (자동) | `topst/camera/frame` | `topst/camera2/frame` |
| 기본 감시 | 작업자 인식 | 작업자 인식 |
| 작업자 결과 토픽 | `topst/ai-g/result` | `topst/ai-g/result` |
| 화재 결과 토픽 | `topst/ai-g-fire/result` | `topst/ai-g-fire/result` |

- Raspberry Pi에서는 `make -C Client run`으로 실행한다 (카메라 이름·장치는 `Client/config.json`). 카메라 이름만 정하면 영상 토픽은 `topst/<이름>/frame` 으로 정해지고, D3-G 웹에 그 이름으로 칸이 생긴다. 카메라를 더 붙이려면 `Client/` 폴더에서 `make run NAME=camera2` 나 `.venv/bin/python main.py --camera /dev/video2 --name camera2`처럼 장치와 다른 이름을 지정해 하나 더 실행한다. USB를 뺐다 꽂을 때 장치 번호가 바뀌는 환경에서는 `/dev/v4l/by-id/` 아래의 고정 경로를 사용한다.
- `Window/run.bat` 메뉴 3(`release`)은 AI-G 대상 폴더명을 묻고 export → convert → deploy 를 이어서 실행해, 새 `export\npu_N`을 해당 경로로 보낸다. `TOPST/config.json` 의 `models` 에서 작업자 모델은 `models/npu_construction/`을, 화재 모델은 `models/npu_fire/`를 사용한다. 모델 폴더명과 MQTT 결과 토픽을 정하는 `name` 값은 별개다.
- 두 모델을 배포할 때는 각 모델을 학습한 직후 각각 `run.bat release npu_construction`, `run.bat release npu_fire`를 실행한다. 중간 단계가 실패하면 `export` / `convert` / `deploy <폴더명>` 으로 그 단계만 다시 실행한다.
- AI-G에서는 `./run.sh` 하나만 실행한다. 한 프로세스가 `TOPST/config.json` 의 `models`(작업자 `ai-g`, 화재 `ai-g-fire`)를 모두 메모리에 올리고 기본 구독 `topst/+/frame`으로 모든 카메라 프레임을 받는다. 결과는 모델별 토픽(`topst/ai-g/result`, `topst/ai-g-fire/result`)으로 보낸다. 브로커·구독·결과 토픽도 `TOPST/config.json` 에서 바꾼다.
- 웹의 `작업자`와 `화재` 토글은 해당 카메라에만 적용된다. 새 카메라는 기본적으로 두 모델을 모두 사용한다. 영상이 60초 넘게 끊겨 패널이 제거되면 개별 설정도 초기화된다. `POST /inference-mode`에서 `camera`에 영상 토픽을 지정하며, 생략하면 전체 카메라와 기본값을 함께 변경한다.
- 두 결과 토픽의 JSON에는 입력 `frame_topic`이 포함되며, D3-G는 그 토픽에 해당하는 카메라 영상에 작업자·화재 결과를 함께 표시한다.
- 감지 기록은 `fire`, `smoke`, `no-helmet`, `no-vest` 클래스에 대해 D3-G의 `D3G/data/events.sqlite3`와 `D3G/data/event_images/`에 저장된다. 대시보드에서 기록과 이미지를 확인하고 이미지 파일 저장을 켜거나 끌 수 있다. 이미지 저장을 꺼도 클래스·카메라·시간 기록은 유지된다.
- 같은 카메라·모델·클래스에서 직전 추론 박스의 네 좌표가 각각 10픽셀 이내로 달라지면 같은 위치로 보고 10초에 한 번, 아니면 최소 1초에 한 번 기록한다. 기록/이미지는 자동 만료하지 않으므로 D3-G 저장 공간을 관리한다.
- AI-G 결과에 원본 프레임 식별자가 없으므로 감지 이미지는 결과 수신 시점에 D3-G가 보유한 최신 JPEG다.
- 클래스 번호 순서는 `TOPST/config.json` 의 모델 항목마다 있는 `labels` 배열과 같다. 경고로 강조할 라벨은 `alert_labels`에 설정하고 AI-G 결과에 실어 보낸다.
- 작업자 모델은 사람 박스 상단 35%에 helmet 중심이 없고 no-helmet도 검출되지 않으면 안전모 미착용을 보완 생성한다. 사람 박스 높이 25~85% 영역에 vest 중심이 없고 no-vest도 검출되지 않으면 안전조끼 미착용을 보완 생성한다. 보완 박스 점수는 사람 검출 점수를 사용한다.
- 화재 모델의 클래스 번호는 `0=Fire`, `1=Smoke`다. 화재 모델 결과도 해당 프레임 토픽의 카메라에 표시된다.

## 가상 카메라 (테스트·시연용)

카메라 없이 막대가 옆으로 흘러가는 테스트 화면을 보낸다. 시간과 프레임 번호가 찍혀서 D3-G 웹에서 영상이 갱신되는지 바로 보인다.
카메라 종류는 `--camera-type`(또는 `config.json` 의 `camera.type`)으로 고른다: `web` 은 웹캠(번호·`/dev/` 장치), `virtual` 은 테스트 화면.

### 실행 (`Client/` 폴더 안에서 실행)
윈도우 PC 는 `run.bat` 을 쓴다. 처음 실행할 때 `.venv` 를 만들고 패키지를 설치하며, 미리보기 창이 함께 뜬다.
```bat
:: 메뉴: 1. web(웹캠) / 2. virtual(테스트 화면) 을 고르고 카메라 이름 입력 (엔터면 config.json 값). 더블클릭도 같음
.\run.bat

:: config.json 의 카메라 이름으로 테스트 화면
.\run.bat --camera-type virtual

:: 다른 이름으로 테스트 화면 (topst/camera2/frame 으로 보내고, 웹에 칸이 하나 더 생긴다)
.\run.bat --camera-type virtual --name camera2
```
카메라 여러 대를 동시에 보내려면 터미널마다 이름을 다르게 해서 각각 실행한다.
