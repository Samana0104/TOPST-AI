"""YOLO 학습. 결과: runs/<name>/weights/best.pt
    run.bat train --data datasets/mydata/data.yaml
    run.bat train --data datasets/mydata/data.yaml --model yolov8s.pt --epochs 200
"""
import argparse
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="데이터셋 yaml (datasets/ 아래, git 제외)")
    ap.add_argument("--model", default="yolov8n.pt", help="시작 가중치. AI-G NPU 변환은 YOLOv8 만 된다 (YOLO11 불가)")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=640, help="TOPST/boards/*.json 의 input_width 와 맞출 것")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default=None, help="0 = 첫 번째 GPU, cpu = CPU")
    ap.add_argument("--name", default="exp")
    args = ap.parse_args()

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=str(ROOT / "runs"),
        name=args.name,
    )
    print(f"\n[OK] best: {model.trainer.best}")
    print(f"다음: run.bat export --weights {model.trainer.best}")


if __name__ == "__main__":
    main()
