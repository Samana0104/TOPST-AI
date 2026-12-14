# TOPST-AI 작업 규칙

## 프로젝트
- 학습 PC(Windows)에서 YOLO 모델을 학습해 onnx 로 변환하고, AI-G 의 NPU 로 추론하는 프로젝트다.
- 실행 구성:
  ```
  Raspberry Pi (USB 웹캠) ──topst/camera/frame──▶ D3-G 브로커(mosquitto) ──▶ AI-G (NPU 추론, ./run.sh mqtt)
                                                     │  ◀──topst/ai-g/result──┘
                                                     └──▶ D3-G 서버: 웹으로 영상·검출 박스 제공, 결과 DB 저장
  ```
- 모든 연결은 D3-G 의 mosquitto 브로커(1883)를 거친다. Pi 는 JPEG 프레임을 publish, AI-G 와 D3-G 서버가 각각 subscribe.
  AI-G 는 결과를 JSON 으로 `topst/<board>/result` 에 publish (`width`, `height`, `infer_ms`, `detections[{cls, score, box}]`,
  박스는 원본 프레임 픽셀 기준, cls 는 0 부터). D3-G 서버는 `topst/+/result` 를 구독한다.
  토픽 이름은 `Raspberry/main.py`, `D3G/server/app.py`, `TOPST/cpp/main.cpp` 가 같아야 한다.
- AI-G 의 MQTT 는 libmosquitto 를 `make build-aig` 가 정적 라이브러리로 빌드해 실행 파일에 넣는다 (AI-G 에 설치 없음).
- 코드 배포: D3-G 는 `git pull`. AI-G 는 git 이 없어서 `Window/run.bat deploy` 로 실행에 필요한 것만 tar/scp 전송한다.
  (`run.sh`, `boards/`, `samples/`, `models/`, `bin/`. 소스·Makefile·python 은 AI-G 에서 못 쓰므로 보내지 않는다)
  AI-G 실행 파일은 deploy 가 D3-G 에서 `make build-aig` 로 빌드해(**push 된 코드 기준**) 같이 보낸다. AI-G 에서는 `TOPST/run.sh` 로 실행.
  deploy 는 AI-G 의 기존 `models/` 를 `models.prev/<날짜-시간>/` 로 복사해 두고 덮어쓴다. 자동으로 지우지 않으니 디스크(여유 3.3 GB)는 직접 정리한다.
- 모델 흐름: `run.bat train` → `export`(`export/model.onnx`) → `convert`(`export/npu/`) → `deploy`(AI-G `models/npu/`).
- 사용자와의 설명 및 주석은 한국어를 기본으로 하고, 코드 식별자는 영어로 작성한다.

## 실행 환경
PC 에서 잘 돌아도 보드에서 깨지는 경우가 많다. 아래 표가 기준이다.

| 위치 | OS | Python | C++ 컴파일러 | 비고 |
| --- | --- | --- | --- | --- |
| 학습 PC | Windows 11 | 3.14 | 없음 (OpenCV/onnxruntime C++ 없음) | `Window/` 실행 |
| D3-G `10.10.16.136` | Ubuntu 22.04 aarch64 | **3.10** | g++ 11.4, cmake 3.22, make | `D3G/` 서버 + MQTT 브로커, git pull, OpenCV 4.5.4 |
| AI-G `10.10.16.106` | Telechips Yocto 4.0 aarch64 | **없음** | **없음** | `TOPST/` NPU 추론, git·인터넷 없음 → scp 전송 |
| Raspberry Pi | Pi OS | 3.11 | - | `Raspberry/` 카메라 (USB 웹캠) |

- 보드 접속은 `topst@<IP>`, PC 의 SSH 키로 비밀번호 없이 된다. **비밀번호를 파일·커밋·로그에 넣지 않는다.**
- 보드에 apt 설치 등 시스템 변경은 사용자에게 먼저 묻는다.
- AI-G 에서 돌릴 코드는 C++ 뿐이다. AI-G 에서 Python 확인은 할 수 없다.
  D3-G 와 aarch64·glibc 2.35·gcc 11 이 같아서 D3-G 에서 빌드해 보낸다. 단 OpenCV 는 AI-G 가 4.5.5(D3-G 4.5.4)이고
  `cv::Size` 등을 넘기는 ABI 가 달라서, AI-G 의 `.so` 와 4.5.5 헤더로 링크한다 (`make build-aig` 가 처리).
- AI-G 에서 onnxruntime 을 4 스레드로 돌리면 segfault, 3 스레드 반복 실행 중 보드가 재부팅됐다. CPU 확인은 `boards/ai-g-cpu.json`(1 스레드).
- AI-G 의 NPU 는 `libtcndnpu.so`, `/dev/npu0`, 모델은 폴더(`net.so`, `npu_cmd.bin`, `quantized_network.bin`).
  헤더는 공식 `topst-development/libtc-ndnpu` 를 `make build-aig` 가 받는다. 입력은 RGB HWC uint8 (`boards/ai-g.json` 은 NHWC, scale 1).
  `/dev/npu*` 는 AI-G 의 udev 규칙(`/etc/udev/rules.d/60-npu.rules`)으로 video 그룹이 쓴다.
- onnx → NPU 변환은 TOPST AI-G NPU Toolkit(ENLIGHT SDK 0.9.9, Python 3.8). 재배포 금지라 커밋하지 않고
  `run.bat convert` 가 처음 실행 때 `Window/toolkit/` 에 툴킷과 Python 3.8(embeddable, torch 1.12)을 받는다.
  `Window/convert.py` 는 이 3.8 로 돌므로 3.8 문법만 쓴다. net.so(aarch64)는 D3-G 에서 gcc 로 빌드한다.
  **YOLO11 은 변환 불가**(C2PSA 의 MatMul 미지원). YOLOv8 Detect 헤드만 확인했다. 클래스 번호는 1 부터.

## 폴더 구조
| 경로 | 내용 | 수정 |
| --- | --- | --- |
| `Window/run.bat` | 학습 PC 진입점: `setup` / `train` / `export` / `convert`(NPU 변환) / `deploy`(AI-G 로 전송) (더블클릭 시 메뉴). 보드 IP·계정 설정 포함 | 자유 |
| `Window/train.py`, `Window/export.py`, `Window/convert.py` | YOLO 학습, `best.pt` → `export/model.onnx` → `export/npu/` | 자유 |
| `Window/datasets/`, `runs/`, `export/`, `.venv/`, `toolkit/` | 데이터셋, 학습 결과, 보드로 보낼 모델, 가상환경, NPU 툴킷 | 커밋하지 않는다 |
| `TOPST/boards/*.json` | 보드별 설정 (전처리 값, 모델 경로, 백엔드). Python·C++ 공용 | 자유 |
| `TOPST/python/` | 보드 추론 — 빠른 확인용 (`main.py`, `compare.py`, `config/`, `pre/`, `post/`, `backend/`) | 자유 |
| `TOPST/cpp/` | 보드 추론 — 배포용 (`main.cpp`, 모듈마다 `inc/` + `src/`) | 자유 |
| `TOPST/Makefile` | D3-G 용: `install` / `run` / `build` / `run-cpp` / `compare` / `build-aig`(AI-G 용 빌드) | 자유 |
| `TOPST/run.sh` | AI-G 용 실행 (`./run.sh` 만 치면 사용법, `./run.sh <board> [image]`, 상주는 `./run.sh mqtt`). make 가 없어서 대신 쓴다 | 자유 |
| `TOPST/bin/`, `dist-aig/`, `cpp/build-aig/` | AI-G 실행 파일, D3-G 의 AI-G 빌드 산출물 | 커밋하지 않는다 |
| `TOPST/models/`, `outputs/`, `cpp/build/`, `.venv/`, `third_party/` | 받은 모델, 비교 덤프, 빌드 산출물, 가상환경, onnxruntime | 커밋하지 않는다 |
| `Raspberry/` | 카메라: USB 웹캠 → JPEG → MQTT publish (`main.py`, `make run`) | 자유 |
| `D3G/` | 서버: MQTT 로 프레임·추론 결과 수신, 웹 제공(`/` 영상+박스, `/stream`, `/frame.jpg`), 결과 저장·조회(`/results`, `/results/latest`). FastAPI + SQLite, `make deps` / `make run` | 자유 |
| `D3G/data/` | SQLite DB | 커밋하지 않는다 |

- C++ 모듈은 폴더 안에 `inc/`(헤더)와 `src/`(구현)를 둔다. (`cpp/pre/inc/TPre.h`, `cpp/pre/src/TPre.cpp`) `main.cpp` 는 `cpp/` 최상위.
  새 모듈은 폴더를 만들고 `cpp/CMakeLists.txt` 의 `TOPST_MODULES` 에 추가한다. 등록된 모듈의 `src/*.cpp` 는 자동 포함된다.
- 모든 모듈의 `inc/` 가 한 include 경로를 공유하므로 헤더 파일 이름은 모듈끼리 겹치지 않게 짓는다.

## 코딩 컨벤션 — Python
`Window/`, `TOPST/python/`, `D3G/`, `Raspberry/` 의 Python 코드에 적용한다.

### 이름 규칙 (PEP 8, 현재 코드 방식)
| 대상 | 규칙 | 예시 |
| --- | --- | --- |
| 클래스 | PascalCase | `CpuBackend`, `Config`, `ResultIn` |
| 함수·메서드 | snake_case | `load_config()`, `preprocess()` |
| 변수·매개변수 | snake_case | `input_width`, `pad_value` |
| 상수 | 대문자 + SNAKE_CASE | `ROOT`, `EXPORT_DIR`, `DB_PATH` |
| 패키지 디렉터리·모듈 파일 | 소문자 (snake_case) | `pre/pre.py`, `backend/cpu.py` |

- 리눅스는 대소문자를 구분하므로 import 경로도 폴더·파일 이름과 정확히 맞춘다.

### 하면 좋은 것
- 매개변수와 반환값에 타입을 지정한다.
- 모듈화할 때는 디렉터리를 만들고 `__init__.py` 를 둔다.
- 문자열 조립은 f-string 을 쓴다.
- 의미가 드러나지 않는 숫자는 이름 있는 상수로 만든다. 인덱스처럼 바로 보이는 숫자는 그대로 둔다.

### Python 버전 — 가장 낮은 실행 위치에 맞춘다
- `TOPST/python/`, `D3G/` 는 **3.10**(D3-G), `Raspberry/` 는 **3.11** 에서 돌아가야 한다. `Window/` 는 PC 전용이라 제한 없다.
- PC(3.14)에서 통과해도 보드에서 깨진다. 쓰지 말 것: `tomllib`, `ExceptionGroup` / `except*`, `typing.Self`,
  `asyncio.TaskGroup`, `datetime.UTC`, 3.12+ 의 `type X = ...` 와 새 제네릭 문법, f-string 안의 같은 따옴표 중첩.
  (`match` 문, `X | None` 표기는 3.10 에서 된다)

## 코딩 컨벤션 — C++
`TOPST/cpp/` 에 적용한다. **C++17 을 유지한다.** (`CMakeLists.txt` 의 `CMAKE_CXX_STANDARD 17`)
C++20 기능(`concept` / `requires`, `std::jthread`, `std::span`, `<ranges>`, `[[likely]]`, 지정 초기화 등)은 쓰지 않는다.

### 이름 규칙
| 대상 | 규칙 | 예시 |
| --- | --- | --- |
| 네임스페이스 | `KTopst` 하나로 통합 (`main()` 만 밖) | `namespace KTopst { ... }` |
| 클래스·구조체 | `T` + PascalCase | `TConfig`, `TTensor`, `TCpuBackend` |
| 함수·멤버 함수 | PascalCase | `LoadConfig()`, `Preprocess()`, `Run()` |
| 변수·매개변수·멤버 변수 | camelCase (접미사 없음) | `inputWidth`, `padValue`, `session` |
| 상수 | 대문자 + SNAKE_CASE | `DEFAULT_THREADS` |
| 파일 | `T` + PascalCase, 클래스명과 맞춤 (클래스가 없으면 모듈 이름) | `TCpuBackend.cpp`, `TPre.h` / `TPre.cpp` |

- 구현 전용 클래스·함수는 `.cpp` 안의 `KTopst` 속 익명 네임스페이스에 둔다. (`TCpuBackend.cpp` 의 `TCpuBackend`)
- 외부 C 헤더(`npu_api.h`)는 `extern "C"` 로 감싸 네임스페이스 밖에서 include 한다.
- json 키와 Python 쪽 이름은 snake_case 그대로다. (`input_width` ↔ C++ `inputWidth`)

### 하지 말아야 할 것
- `new` / `delete` 로 직접 할당하지 않는다. `std::make_unique` / `std::make_shared` 를 쓴다.
- `mutex` 를 `lock()` / `unlock()` 으로 직접 다루지 않는다. 블록 안에 `std::scoped_lock` 을 선언한다.
- `NULL`, `0` 을 널 포인터로 쓰지 않는다. `nullptr` 을 쓴다.
- 매크로 함수를 만들지 않는다. `inline` / `constexpr` 함수와 `const` / `constexpr` 상수를 쓴다.
- `typedef struct` 를 쓰지 않는다.
- `auto` 를 남발하지 않는다. 타입이 바로 보일 때(범위 기반 for, `make_unique` 결과, 반복자)만 쓴다.
- **`std::format` 을 쓰지 않는다.** C++20 기능이고 보드(g++ 11.4)에도 없다. 문자열은 `std::string` + `std::to_string` 이나 `std::ostringstream` 으로 만든다.

### 하면 좋은 것
- 바뀌지 않는 변수·매개변수와, 멤버를 바꾸지 않는 멤버 함수에 `const` 를 붙인다. 컴파일 타임 값은 `constexpr`.
- 헤더에는 그 헤더가 직접 쓰는 헤더만 include 한다. 포인터·참조만 쓰면 전방 선언을 쓴다.
- 부모 클래스는 `virtual` 소멸자, 상속하지 않을 클래스는 `final`, 재정의 함수는 `override`.
- 복사가 필요 없으면 복사 생성자·대입을 `= delete`.
- 애트리뷰트를 상황에 맞게 쓴다. (`[[nodiscard]]`, `[[maybe_unused]]` 등)
- 고정 크기 배열은 `std::array`, 가변 배열은 `std::vector`.
- 우리 헤더는 `.h`. **외부 라이브러리 헤더는 원래 이름 그대로** (`<opencv2/core.hpp>`). 확장자 일괄 치환 시 외부 헤더까지 바꾸지 않게 주의한다.

### 형식
- 헤더는 `#pragma once`. 들여쓰기 공백 4칸, 여는·닫는 중괄호는 각각 독립된 줄.
- 새로 작성하거나 수정하는 코드에만 적용하고, 관련 없는 기존 코드를 재포맷하지 않는다.

## Python / C++ 결과 일치
`TOPST/python` 과 `TOPST/cpp` 는 같은 입력에 같은 결과를 내야 한다. (`make compare`, 현재 비트 단위 일치)

- 전처리를 바꾸면 `python/pre/pre.py` 와 `cpp/pre/src/TPre.cpp` 를 **같이** 바꾼다. 반올림 방식까지 맞춘다.
- 보드 Python 은 pip OpenCV 를 쓰지 않는다. C++ 와 같은 시스템 OpenCV(apt `python3-opencv`)를 써야 리사이즈 결과가 같다.
  그래서 venv 는 `--system-site-packages`, numpy 는 `<2` (시스템 cv2 가 numpy 1.x 빌드).
- onnxruntime 버전은 `TOPST/Makefile` 의 `ORT_VERSION` 한 곳에서 Python·C++ 를 같이 정한다.
- 보드 패키지는 `python/requirements-board.txt`, PC 확인용은 `python/requirements.txt`.

## 최소 구현 원칙 — Ponytail 기반
공식 원칙: https://github.com/DietrichGebert/ponytail/blob/main/AGENTS.md
이 문서는 프로젝트용 요약 규칙이며 플러그인 설치나 훅·명령어 활성화를 의미하지 않는다.

- 요구사항을 완전히 만족하는 가장 작은 변경을 선택한다. 요청하지 않은 기능, 미래용 옵션, 래퍼, 추상화 계층은 추가하지 않는다.
- 기존 프로젝트 구현 → 표준 라이브러리 → 이미 쓰는 의존성(OpenCV, onnxruntime, ultralytics, FastAPI) → 필요한 최소 직접 구현 순서로 검토한다.
  몇 줄을 줄이려고 의존성을 추가하지 않는다. 특히 보드(AI-G)는 의존성을 늘리기 어렵다.
- 줄 수보다 가독성과 정확성을 우선한다. 난해한 한 줄 표현, 템플릿·매크로·메타프로그래밍 남용, 의미 없는 축약을 피한다.
- 변경 전에 호출부와 영향을 받는 코드를 검색한다. Python·C++ 짝이 있는 코드는 양쪽을 같이 고친다.
- 입력 검증, 오류 처리, 타임아웃, 스레드 안전성은 간결화를 이유로 제거하지 않는다.
- 주석은 코드로 드러나지 않는 이유를 짧게 설명한다. 알려진 임시 제약은 `shortcut: <제약>, <개선이 필요한 조건>` 으로 기록한다.
- 검색은 `rg`(없으면 `grep -rn`)로 범위를 좁히고, 이미 확인한 내용을 불필요하게 다시 읽지 않는다.

## 줄바꿈
- `*.bat` 은 CRLF, `Makefile` / `*.sh` 는 LF. (`.gitattributes`) 셸이나 sed 로 고친 뒤 줄바꿈이 바뀌지 않았는지 `file` 로 확인한다.

## 검증 및 보고
- `TOPST/python`: PC 에서 `python/main.py` 로 확인하고, 보드 동작은 D3-G 에서 `make run` 으로 확인한다.
- `TOPST/cpp`: PC 에서는 빌드할 수 없다. push 후 D3-G 에서 `git pull` → `make build` 로 확인한다. 새 경고를 남기지 않는다.
- 전처리·백엔드를 바꾸면 D3-G 에서 `make compare` 가 통과하는지 확인한다.
- `Window/run.bat`: 보드 전송은 `set DRYRUN=1` 로 먼저 명령만 확인한다. 이 PC 는 현재 폴더 실행이 막혀 있어 `.\run.bat` 이나 전체 경로로 실행한다.
- `D3G/`: 서버 API 는 `TestClient` 나 `curl` 로 `/health`, `/frame.jpg`, `/results`(정상·잘못된 본문), `/results/latest` 를 확인한다.
  브로커 없이도 서버는 떠야 한다 (`/health` 의 `mqtt_connected` 로 연결 상태 확인).
- `Raspberry/`: 웹캠이 없으면 `--camera <영상 파일>` 로 흐름을 확인한다. MQTT 전체 경로는 D3-G 브로커로 확인한다.
- AI-G NPU, 실제 학습(GPU), 하드웨어 연동처럼 직접 확인할 수 없는 동작은 보고에 명시한다.
- 사용자 변경을 보존하고, 완료 전에 diff 를 확인해 작업 범위 밖 변경이 없는지 살핀다.
- 결과는 변경 내용과 검증 결과를 간결하게 보고한다. 확인하지 못한 동작과 남은 제약이 있으면 명시한다.

## 커밋
- 메시지는 한국어 Conventional Commits: `feat(topst): ...`, `fix(window): ...`, `refactor: ...`
- 사용자가 IDE 에서 직접 commit / push / pull 하기도 한다. 커밋·amend·push 전에 `git fetch` 로 원격 상태를 확인하고,
  이미 push 된 커밋은 amend 하지 않는다. force push 하지 않는다.
