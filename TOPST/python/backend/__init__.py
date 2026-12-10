from config import Config


def create_backend(cfg: Config):
    """backend: "cpu" -> onnxruntime (D3-G), "npu" -> NPU SDK (AI-G)"""
    if cfg.backend == "cpu":
        from .cpu import CpuBackend
        return CpuBackend(cfg)
    if cfg.backend == "npu":
        from .npu import NpuBackend
        return NpuBackend(cfg)
    raise ValueError(f"unknown backend: {cfg.backend}")
