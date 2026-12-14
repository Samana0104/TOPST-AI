# TOPST 추론 (AI-G / D3-G)

| 보드 | 백엔드 | 설정 |
|---|---|---|
| AI-G | NPU | `boards/ai-g.json` |
| D3-G | CPU (onnxruntime) | `boards/d3-g.json` |

```
boards/    보드별 설정
models/    Window에서 scp로 받은 모델 (git 제외)
samples/   테스트 입력 이미지
cpp/       추론 프로그램 (C++)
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
