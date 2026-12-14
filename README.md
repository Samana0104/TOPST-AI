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

- Raspberry Pi에서 기존 Camera 1 실행은 `make -C Raspberry run`을 사용한다. Camera 2는 `make -C Raspberry run CAMERA=/dev/video2 TOPIC=topst/camera2/frame`처럼 실제 장치 경로를 지정해 실행한다. USB를 뺐다 꽂을 때 장치 번호가 바뀌는 환경에서는 `/dev/v4l/by-id/` 아래의 고정 경로를 사용한다.
- AI-G의 `TOPST/`에서 Camera 1은 `./run.sh mqtt`로 실행한다. Camera 2는 변환한 화재 모델 파일을 `models/npu-fire/`에 둔 뒤 `FRAME_TOPIC=topst/camera2/frame ./run.sh mqtt ai-g-fire`로 실행한다. `run.bat deploy`의 기본 모델 배포 경로는 `models/npu/`이다.
- 기본 클래스 순서는 작업자 안전 `helmet,no-helmet,no-vest,person,vest`, 화재 `Fire,Smoke`다. AI-G에 올린 모델의 `data.yaml` 순서가 다르면 D3-G 서버의 `CAMERA1_LABELS`, `CAMERA2_LABELS`를 해당 순서의 쉼표 구분 목록으로 지정한다.
