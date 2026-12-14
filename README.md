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
- AI-G의 `TOPST/`에서 Camera 1은 `./run.sh mqtt`로 실행한다. Camera 2는 변환한 화재 모델 파일을 `models/npu-fire/`에 둔 뒤 `FRAME_TOPIC=topst/camera2/frame ./run.sh mqtt ai-g-fire`로 실행한다. `run.bat deploy`의 기본 모델 배포 경로는 `models/npu/`이다.
- 기본 클래스 순서는 작업자 안전 `helmet,no-helmet,no-vest,person,vest`, 화재 `Fire,Smoke`다. AI-G에 올린 모델의 `data.yaml` 순서가 다르면 D3-G 서버의 `CAMERA1_LABELS`, `CAMERA2_LABELS`를 해당 순서의 쉼표 구분 목록으로 지정한다.

## 가상 카메라 노드 (테스트·시연용)

### 준비
`TOPST-AI` 저장소 안의 `Client` 폴더로 이동한 뒤 필요한 패키지를 설치한다.
```bash
cd <TOPST-AI 폴더 경로>/Client
python -m pip install opencv-python paho-mqtt
```

영상·이미지로 실행할 때는 `Client/samples/` 폴더에 파일을 넣고 아래 이름으로 맞춘다. *(미디어 파일은 Git에 포함하지 않는다.)*
- Camera 1 (작업자 안전): `samples/construction.mp4` (또는 `samples/construction.jpg`)
- Camera 2 (화재 감시): `samples/fire.mp4` (또는 `samples/fire.jpg`)

### 실행 (`Client/` 폴더 안에서 실행)

#### 1. 캠이 있을 때 (PC 웹캠)
```bash
python virtual_cam.py --cam 1 --source 0
```

#### 2. 캠·파일이 없을 때 (내장 테스트 화면)
```bash
python virtual_cam.py --cam 1
python virtual_cam.py --cam 2
python virtual_cam.py --cam both
```

#### 3. 영상으로 실행할 때 (무한 반복)
```bash
# Camera 1 (작업자 안전)
python virtual_cam.py --cam 1 --source samples/construction.mp4

# Camera 2 (화재 감시)
python virtual_cam.py --cam 2 --source samples/fire.mp4

# Camera 1·2 동시 송출
python virtual_cam.py --cam both --source1 samples/construction.mp4 --source2 samples/fire.mp4
```

#### 4. 이미지로 실행할 때
```bash
# 단일 이미지
python virtual_cam.py --cam 1 --source samples/construction.jpg
python virtual_cam.py --cam 2 --source samples/fire.jpg

# 이미지 폴더 순환 송출
python virtual_cam.py --cam 2 --source samples/fire_images --fps 1
```
