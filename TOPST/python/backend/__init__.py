from __future__ import annotations

from typing import TYPE_CHECKING

from config import Config

if TYPE_CHECKING:
    from .cpu import CpuBackend
    from .npu import NpuBackend


def create_backend(cfg: Config) -> CpuBackend | NpuBackend:
    """backend: "cpu" -> onnxruntime (D3-G), "npu" -> NPU (AI-G, C++ 전용)"""
    # 쓰는 백엔드만 import: onnxruntime 이 없는 환경에서도 npu 쪽은 불러올 수 있게
    if cfg.backend == "cpu":
        from .cpu import CpuBackend
        return CpuBackend(cfg)
    if cfg.backend == "npu":
        from .npu import NpuBackend
        return NpuBackend(cfg)
    raise ValueError(f"unknown backend: {cfg.backend}")
