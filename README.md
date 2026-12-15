# TOPST-AI

## 카메라 관제 웹

D3-G에서 `make -C D3G run`을 실행하고 `http://10.10.16.136:8000/`을 연다.
카메라마다 영상·검출 박스, 영상 수신 FPS, 누적 프레임 수, 추론 결과 수신률, 최근 추론 시간과 마지막 수신 이후 경과 시간을 확인할 수 있다.
수신률은 D3-G가 최근 5초 동안 받은 메시지 기준이다. 2초 넘게 영상이나 추론 결과가 오지 않으면 해당 상태를 표시한다.

| 항목 | Camera 1 | Camera 2 |
| --- | --- | --- |
| 영상 토픽 | `topst/camera/frame` | `topst/camera2/frame` |
| 기본 감시 | 작업자 인식 | 작업자 인식 |
| 추론 결과 토픽 | `topst/ai-g/result` | `topst/ai-g/result` |
| 결과 JSON의 `camera` | `"camera1"` (생략 가능) | `"camera2"` |

- Raspberry Pi에서 Camera 1은 `make -C Client run`으로 실행한다 (설정은 `Client/config.json`). Camera 2는 `Client/` 폴더에서 `.venv/bin/python main.py --camera /dev/video2 --topic topst/camera2/frame`처럼 실제 장치 경로를 지정해 실행한다. USB를 뺐다 꽂을 때 장치 번호가 바뀌는 환경에서는 `/dev/v4l/by-id/` 아래의 고정 경로를 사용한다.
- `Window/run.bat` 메뉴 5는 AI-G 대상 폴더명을 묻고, 최신 `export\npu_N`을 해당 경로로 보낸다. `ai-g.json`은 `models/npu_construction/`을, `ai-g-fire.json`은 `models/npu_fire/`를 사용한다. 모델 폴더명과 MQTT 결과 토픽을 정하는 `board` 값은 별개다.
- 현재 AI-G 실행 파일은 프로세스당 카메라 한 대를 처리하며 결과에 `camera` 필드를 넣지 않는다. `./run.sh mqtt ai-g`의 기존 결과는 Camera 1에 표시된다. 공통 토픽에서 Camera 2의 추론 결과를 표시하려면 AI-G가 결과 JSON에 `"camera":"camera2"`를 넣어야 한다.
- 공통 결과의 클래스 번호는 `0=helmet`, `1=vest`, `2=person`, `3=fire`, `4=smoke`다. AI-G가 다른 순서로 발행하면 D3-G 서버의 `CAMERA1_LABELS`, `CAMERA2_LABELS`를 실제 순서에 맞춘다.
- 각 카메라의 `작업자` 버튼과 Camera 1의 `화재` 버튼은 해당 영상의 검출 표시를 전환한다. Camera 2의 `화재` 버튼은 서버가 알려주는 상태에 맞춰 별도 화재 모델을 일시 중지하거나 재개한다.
- 별도 화재 모델을 실행하려면 AI-G에서 `./run.sh mqtt ai-g-fire topst/camera2/frame`을 사용한다. `topst/ai-g-fire/result`에 발행되는 `0=fire`, `1=smoke` 결과는 Camera 2의 공통 결과와 별도로 표시된다.

## 가상 카메라 (테스트·시연용)

카메라 없이 막대가 옆으로 흘러가는 테스트 화면을 보낸다. 시간과 프레임 번호가 찍혀서 D3-G 웹에서 영상이 갱신되는지 바로 보인다.
카메라 종류는 `--camera-type`(또는 `config.json` 의 `camera.type`)으로 고른다: `web` 은 웹캠(번호·`/dev/` 장치), `virtual` 은 테스트 화면.

### 실행 (`Client/` 폴더 안에서 실행)
윈도우 PC 는 `run.bat` 을 쓴다. 처음 실행할 때 `.venv` 를 만들고 패키지를 설치하며, 미리보기 창이 함께 뜬다.
```bat
:: 메뉴: 1. web(웹캠) / 2. virtual(테스트 화면) 을 고르고 토픽 입력 (엔터면 config.json 값, Camera 2 는 topst/camera2/frame). 더블클릭도 같음
.\run.bat

:: Camera 1 자리에 테스트 화면
.\run.bat run --camera-type virtual

:: Camera 2 자리에 테스트 화면
.\run.bat run --camera-type virtual --topic topst/camera2/frame
```
Camera 1·2 를 동시에 보내려면 터미널 두 개에서 각각 실행한다.
