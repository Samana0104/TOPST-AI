"""D3-G: onnxruntime CPU 추론."""
import numpy as np
import onnxruntime as ort

from config import Config


class CpuBackend:
    def __init__(self, cfg: Config):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = cfg.num_threads
        self.sess = ort.InferenceSession(
            str(cfg.model), opts, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.sess.get_inputs()[0].name

    def run(self, x: np.ndarray) -> list:
        return self.sess.run(None, {self.input_name: x})
