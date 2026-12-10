"""학습 결과(.pt) -> export/model.onnx (run.bat deploy 가 이 파일을 보드로 보냄)
    run.bat export                                     # runs/ 에서 가장 최근 best.pt
    run.bat export --weights runs/exp/weights/best.pt
"""
import argparse
import shutil
import sys
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent
EXPORT_DIR = ROOT / "export"


def latest_best() -> Path:
    cands = sorted((ROOT / "runs").glob("*/weights/best.pt"), key=lambda p: p.stat().st_mtime)
    if not cands:
        sys.exit("[FAIL] runs/*/weights/best.pt 없음: 먼저 run.bat train")
    return cands[-1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default=None, help="생략하면 runs/ 에서 가장 최근 best.pt")
    ap.add_argument("--imgsz", type=int, default=640, help="학습 때와 같은 값")
    # AI-G NPU 툴킷이 지원하는 opset 을 SDK 문서에서 확인해서 맞출 것
    ap.add_argument("--opset", type=int, default=13)
    args = ap.parse_args()

    weights = Path(args.weights) if args.weights else latest_best()
    print(f"weights: {weights}")

    model = YOLO(str(weights))
    out = model.export(format="onnx", imgsz=args.imgsz, opset=args.opset, simplify=True, dynamic=False)

    EXPORT_DIR.mkdir(exist_ok=True)
    dst = EXPORT_DIR / "model.onnx"
    shutil.copy(out, dst)
    print(f"\n[OK] {dst}")
    # TODO: AI-G 용 NPU 변환 (TOPST AI-G NPU Toolkit) -> net.so, npu_cmd.bin, quantized_network.bin 폴더
    print("다음: NPU 변환 후 run.bat deploy   (AI-G 로 전송)")


if __name__ == "__main__":
    main()
