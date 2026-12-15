# TOPST-AI

## 카메라 관제 웹

D3-G에서 `make -C D3G run`을 실행하고 `http://10.10.16.136:8000/`을 연다.
카메라마다 영상·검출 박스, 영상 수신 FPS, 누적 프레임 수, 추론 결과 수신률, 최근 추론 시간과 마지막 수신 이후 경과 시간을 확인할 수 있다.
수신률은 D3-G가 최근 5초 동안 받은 메시지 기준이다. 2초 넘게 영상이나 추론 결과가 오지 않으면 해당 상태를 표시한다.

| 항목 | Camera 1 · 작업자 안전 | Camera 2 · 화재 감시 |
| --- | --- | --- |
| 영상 토픽 | `topst/camera/frame` | `topst/camera2/frame` |
| 추론 결과 토픽 | `topst/ai-g/result` | `topst/ai-g-fire/result` |
| AI-G 모델 폴더 | `models/npu/` | `models/npu-fire/` |

- Raspberry Pi에서 Camera 1은 `make -C Client run`으로 실행한다 (설정은 `Client/config.json`). Camera 2는 `Client/` 폴더에서 `.venv/bin/python main.py --camera /dev/video2 --topic topst/camera2/frame`처럼 실제 장치 경로를 지정해 실행한다. USB를 뺐다 꽂을 때 장치 번호가 바뀌는 환경에서는 `/dev/v4l/by-id/` 아래의 고정 경로를 사용한다.
- `Window/run.bat` 메뉴 5는 AI-G 대상 폴더명을 묻고, 최신 `export\npu_N`을 해당 경로로 보낸다. 예: 대상 `npu_construct` → `models/npu_construct/`. 해당 경로를 가리키는 보드 설정을 선택해 카메라마다 다른 모델을 사용할 수 있다.
- AI-G의 `TOPST/`에서 건설 모델과 화재 모델을 각각 별도 터미널에서 실행한다. 화재 모델은 `./run.sh mqtt ai-g-fire topst/camera2/frame`으로 실행한다. 두 프로세스가 각각의 모델을 메모리에 올리며, 대시보드 Camera 2의 화재 모드 버튼은 화재 모델 추론만 일시 중지/재개하고 건설 모델에는 영향을 주지 않는다. OFF 상태에서도 화재 모델은 메모리에 유지된다.
- 기본 클래스 순서는 작업자 안전 `helmet,no-helmet,no-vest,person,vest`, 화재 `Fire,Smoke`다. AI-G에 올린 모델의 `data.yaml` 순서가 다르면 D3-G 서버의 `CAMERA1_LABELS`, `CAMERA2_LABELS`를 해당 순서의 쉼표 구분 목록으로 지정한다.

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
