"""Python 과 C++ 결과 비교.
    python python/compare.py test          # outputs/test.py.*.bin vs outputs/test.cpp.*.bin
    python python/compare.py test --atol 1e-3
"""
import argparse
import sys

import numpy as np

from config import ROOT

DEFAULT_ATOL = 1e-3   # 허용 오차. 같은 OpenCV·onnxruntime 이면 0 이 나온다


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stem", help="이미지 파일명 (확장자 제외)")
    ap.add_argument("--atol", type=float, default=DEFAULT_ATOL)
    args = ap.parse_args()

    out_dir = ROOT / "outputs"
    py_files = sorted(out_dir.glob(f"{args.stem}.py.*.bin"))
    if not py_files:
        sys.exit(f"{out_dir} 에 {args.stem}.py.*.bin 없음 (main.py --dump 로 먼저 생성)")

    ok = True
    for pf in py_files:
        name = pf.name.split(".")[-2]
        cf = out_dir / f"{args.stem}.cpp.{name}.bin"
        if not cf.exists():
            print(f"{name:8s} C++ 결과 없음")
            ok = False
            continue
        a = np.fromfile(pf, np.float32)
        b = np.fromfile(cf, np.float32)
        if a.size != b.size:
            print(f"{name:8s} 크기 다름: py={a.size} cpp={b.size}")
            ok = False
            continue
        d = np.abs(a - b)
        good = d.max() <= args.atol
        ok &= good
        print(f"{name:8s} max={d.max():.3e} mean={d.mean():.3e} {'OK' if good else 'FAIL'}")

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
