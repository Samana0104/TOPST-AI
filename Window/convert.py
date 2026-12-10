"""export/model.onnx -> export/npu/ (AI-G NPU 모델 폴더: net.so, npu_cmd.bin, quantized_network.bin)
    run.bat convert                              # export/model.onnx, 보정 이미지는 툴킷 샘플
    run.bat convert --calib datasets/mydata/images/train

TOPST AI-G NPU Toolkit(Python 3.8) 으로 돌린다. run.bat convert 가 toolkit/python38 로 실행한다.
그래서 이 파일은 3.8 문법만 쓴다 (list[str] 같은 표기는 __future__ annotations 로만).
net.so 는 aarch64 라 PC 에서 못 만든다: D3-G(AI-G 와 같은 aarch64 / glibc)에서 gcc 로 빌드해 받아 온다.
"""
from __future__ import annotations

import argparse
import ast
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import onnx
import onnx.utils

ROOT = Path(__file__).resolve().parent
TOOLKIT = ROOT / "toolkit" / "tc-nn-toolkit"
WORK = ROOT / "toolkit" / "work"
NPU_DIR = ROOT / "export" / "npu"
NAME = "model"
# 컴파일러는 툴킷 폴더 기준 ./output_code/<enlight 파일 이름>/ 에 결과를 쓴다
COMPILED = TOOLKIT / "output_code" / f"{NAME}_quantized"
# net.so 빌드에 필요한 툴킷 소스 (network.h, post_process.c 는 컴파일러가 만든 것으로 바꾼다)
NETBUILD_SRCS = ["Makefile", "network.c", "classifier", "custom_postproc", "detector", "enlight"]
REMOTE_BUILD = "/tmp/topst-netbuild"
# YOLOv8 Detect 헤드의 마지막 Conv: cv2 = 박스(DFL), cv3 = 클래스. 스케일마다 하나씩 3 개
HEAD_RE = re.compile(r"^/model\.\d+/cv([23])\.(\d+)/cv[23]\.\d+\.2/Conv_output_0$")
NUM_SCALES = 3
LOG_TAIL_LINES = 15
SSH_OPTS = ["-o", "ConnectTimeout=5", "-o", "BatchMode=yes"]


def head_outputs(model: onnx.ModelProto) -> list[str]:
    """툴킷 순서(스케일마다 cv3, cv2)로 정렬한 헤드 Conv 출력 이름."""
    found = {}
    for node in model.graph.node:
        for out in node.output:
            m = HEAD_RE.match(out)
            if m:
                found[(int(m.group(2)), 0 if m.group(1) == "3" else 1)] = out
    if len(found) != NUM_SCALES * 2:
        sys.exit(f"[FAIL] YOLOv8 Detect 헤드 Conv 를 찾지 못함 ({len(found)}/{NUM_SCALES * 2}). ultralytics YOLOv8 onnx 인지 확인")
    return [found[k] for k in sorted(found)]


def class_count(model: onnx.ModelProto) -> int:
    """ultralytics 가 onnx 메타데이터에 넣는 names 로 클래스 수를 얻는다."""
    for prop in model.metadata_props:
        if prop.key == "names":
            return len(ast.literal_eval(prop.value))
    sys.exit("[FAIL] onnx 메타데이터에 names 없음: --num-class 로 지정")


def run_tool(log_name: str, args: list[str]) -> None:
    """툴킷 스크립트를 툴킷 폴더에서 실행하고 출력은 work/<log_name>.log 에 남긴다."""
    log = WORK / f"{log_name}.log"
    print(f"=== {log_name}  (log: {log})")
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        code = subprocess.call([sys.executable] + args, cwd=TOOLKIT, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if code != 0:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        print("\n".join(lines[-LOG_TAIL_LINES:]))
        sys.exit(f"[FAIL] {log_name} 실패 (exit {code})")


def build_net_so(d3g: str) -> None:
    """컴파일러 결과 + 툴킷 build_network 소스를 D3-G 로 보내 net.so 를 빌드해 받아 온다."""
    print(f"=== net.so 빌드 (d3-g {d3g})")
    pkg = WORK / "netbuild.tar"
    with tarfile.open(pkg, "w") as tar:
        for src in NETBUILD_SRCS:
            tar.add(str(TOOLKIT / "build_network" / src), arcname=src)
        for gen in ["network.h", "post_process.c"]:
            tar.add(str(COMPILED / gen), arcname=gen)
    remote_tar = f"{REMOTE_BUILD}.tar"
    subprocess.check_call(["scp", "-q"] + SSH_OPTS + [str(pkg), f"{d3g}:{remote_tar}"])
    # CROSS_COMPILE 비움: D3-G 는 aarch64 라 기본 gcc 가 곧 AI-G 용 컴파일러
    # 툴킷 소스의 경고는 우리가 고칠 수 없어서 로그에만 두고, 실패할 때만 보여 준다
    cmd = (f"rm -rf {REMOTE_BUILD} && mkdir -p {REMOTE_BUILD} && tar -xf {remote_tar} -C {REMOTE_BUILD} && "
           f"rm -f {remote_tar} && cd {REMOTE_BUILD} && "
           f"{{ make -s CROSS_COMPILE= >build.log 2>&1 || {{ tail -n {LOG_TAIL_LINES} build.log; exit 1; }}; }}")
    subprocess.check_call(["ssh"] + SSH_OPTS + [d3g, cmd])
    subprocess.check_call(["scp", "-q"] + SSH_OPTS + [f"{d3g}:{REMOTE_BUILD}/net.so", str(NPU_DIR / "net.so")])
    pkg.unlink()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default=str(ROOT / "export" / "model.onnx"))
    ap.add_argument("--num-class", type=int, default=None, help="생략하면 onnx 메타데이터의 names 개수")
    ap.add_argument("--calib", default="my_dataset_path",
                    help="양자화 보정 이미지 폴더 (최대 100 장 사용). 학습 이미지 폴더를 주는 것이 좋다")
    ap.add_argument("--d3g", required=True, help="net.so 를 빌드할 D3-G, 예: topst@10.10.16.136")
    args = ap.parse_args()

    if not (TOOLKIT / "EnlightSDK").is_dir():
        sys.exit(f"[FAIL] 툴킷 없음: {TOOLKIT}")
    src = Path(args.onnx).resolve()
    calib = args.calib if args.calib == "my_dataset_path" else str(Path(args.calib).resolve())
    WORK.mkdir(parents=True, exist_ok=True)

    model = onnx.load(str(src))
    num_class = args.num_class or class_count(model)
    outputs = head_outputs(model)
    print(f"onnx: {src}\nclasses: {num_class}")

    # 1. 헤드 Conv 까지만 잘라낸다 (뒤의 DFL·NMS 는 툴킷 후처리가 net.so 안에서 한다)
    extracted = WORK / f"{NAME}_extracted.onnx"
    onnx.utils.extract_model(str(src), str(extracted), [model.graph.input[0].name], outputs)
    ops = {node.op_type for node in onnx.load(str(extracted)).graph.node}
    if "MatMul" in ops:
        # shortcut: 툴킷(ENLIGHT SDK 0.9.9)이 MatMul 미지원, 새 SDK 가 지원하면 YOLO11 도 가능
        sys.exit("[FAIL] MatMul(attention) 포함: YOLO11 등은 NPU 변환 불가. YOLOv8 로 학습 (--model yolov8n.pt)")

    # 2. 그리드 정보: value_info 가 이미 있으면 생성기가 레이어를 두 번 세서 지운 사본을 쓴다
    novi = WORK / f"{NAME}_novi.onnx"
    del model.graph.value_info[:]
    onnx.save(model, str(novi))
    grid_bin = WORK / f"{NAME}.bin"
    cv2_outputs = [name for name in outputs if "/cv2." in name]
    run_tool("gridbox", ["tools/gen_default_box_tools/default_box_generator.py", str(novi), "--version", "v8",
                         "--grid-layer-name"] + cv2_outputs + ["--output", str(grid_bin)])

    # 3. 변환 → 양자화 → 컴파일
    enlight = WORK / f"{NAME}.enlight"
    quantized = WORK / f"{NAME}_quantized.enlight"
    run_tool("convert", ["EnlightSDK/converter.py", str(extracted), "--type", "obj",
                         "--add-detection-post-process", str(grid_bin), "--dataset", "Custom", "--dataset-root", calib,
                         "--output", str(enlight), "--enable-track", "--mean", "0", "0", "0", "--std", "1", "1", "1",
                         "--num-class", str(num_class), "--yolo-version", "v8", "--enable-letterbox",
                         "--dfl-reg-max", "16", "--output-order", "cl"])
    run_tool("quantize", ["EnlightSDK/quantizer.py", str(enlight), "--output", str(quantized)])
    shutil.rmtree(COMPILED, ignore_errors=True)
    run_tool("compile", ["EnlightSDK/compiler.py", str(quantized), "--th-iou", "0.5", "--th-conf", "0.5"])

    # 4. 모델 폴더: 컴파일 결과 두 파일 + D3-G 에서 빌드한 net.so
    shutil.rmtree(NPU_DIR, ignore_errors=True)
    NPU_DIR.mkdir(parents=True)
    for name in ["npu_cmd.bin", "quantized_network.bin"]:
        shutil.copy(str(COMPILED / name), str(NPU_DIR / name))
    build_net_so(args.d3g)
    print(f"\n[OK] {NPU_DIR}")
    print("다음: run.bat deploy   (AI-G models/npu 로 전송)")


if __name__ == "__main__":
    main()
