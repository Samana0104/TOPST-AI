"""사용법 (TOPST 폴더에서):
    python python/main.py --board d3-g --image samples/test.jpg [--dump]
"""
import argparse
import sys
import time
from pathlib import Path

import cv2

from backend import create_backend
from config import ROOT, load_config
from post import dump, postprocess
from pre import preprocess


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, help="boards/<board>.json")
    ap.add_argument("--image", required=True)
    ap.add_argument("--dump", action="store_true", help="입력/출력을 outputs/ 에 저장 (C++ 비교용)")
    args = ap.parse_args()

    cfg = load_config(args.board)
    img = cv2.imread(args.image)
    if img is None:
        sys.exit(f"이미지를 열 수 없음: {args.image}")

    backend = create_backend(cfg)
    x = preprocess(img, cfg)

    t0 = time.perf_counter()
    outputs = backend.run(x)
    ms = (time.perf_counter() - t0) * 1000

    print(f"[{cfg.board}/{cfg.backend}] input={list(x.shape)} infer={ms:.1f} ms")
    for i, o in enumerate(outputs):
        print(f"  out{i}: shape={list(o.shape)}")

    if args.dump:
        tensors = {"input": x, **{f"out{i}": o for i, o in enumerate(outputs)}}
        dump(tensors, ROOT / "outputs", Path(args.image).stem, "py")

    postprocess(outputs, cfg)


if __name__ == "__main__":
    main()
