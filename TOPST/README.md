# TOPST 추론 (AI-G / D3-G)

| 보드 | 백엔드 | 설정 |
|---|---|---|
| AI-G | NPU (SDK 연동 예정) | `boards/ai-g.json` |
| D3-G | CPU (onnxruntime) | `boards/d3-g.json` |

```
boards/    보드별 설정 (Python, C++ 공용)
models/    Window에서 scp로 받은 모델 (git 제외)
samples/   테스트 입력 이미지
python/    빠른 확인용
cpp/       배포용
outputs/   --dump 결과 (git 제외)
```

모든 명령은 이 `TOPST/` 폴더에서 실행.

## Python
```bash
pip install -r python/requirements.txt
python python/main.py --board d3-g --image samples/test.jpg
```

## C++
```bash
# onnxruntime: https://github.com/microsoft/onnxruntime/releases 의 linux-aarch64 tgz 를 풀어서 경로 지정
cmake -S cpp -B cpp/build -DONNXRUNTIME_ROOT=/opt/onnxruntime
cmake --build cpp/build -j
./cpp/build/topst --board d3-g --image samples/test.jpg
```

## Python ↔ C++ 결과 비교
```bash
python python/main.py   --board d3-g --image samples/test.jpg --dump
./cpp/build/topst       --board d3-g --image samples/test.jpg --dump
python python/compare.py test
```
`input`(전처리 결과)부터 다르면 전처리 문제, `input`은 같은데 `out*`이 다르면 추론/모델 문제.

## 보드별 설정을 바꿀 때
전처리 값(`color`, `letterbox`, `scale`, `mean`, `std`, `layout`)은 **학습할 때 쓴 값과 같아야** 한다.
