"""An example of a neural decoder that runs with onnxruntime. It is not an entry, and it is not a good decoder.

It shows how to keep to the rules (RULES.md, "What a submission is" and "Valid entries"):

- The weights come from an `.npz` file, `weights.npz`, which `train.py` writes. The network is built here, in Python:
  a serialized model such as an `.onnx` file is not allowed.
- onnxruntime gets one thread, because the container has one CPU.
- A prediction depends on the model and on its own shot only. Sums of ordinary floats can round differently when the
  batch size changes, so the weights are integers: below 2^24 every float32 sum of integers is exact, in any order.
  Ordinary float weights are allowed too. Then run every sum in onnxruntime: in our tests its results did not depend
  on the batch, but nothing promises that on every CPU. NumPy's `@` does depend on it, even in batches of a fixed size.
  Decoding one shot per call is always safe, and slower.

The network is trained for two models, one per memory basis, so a decoder like this one is `instance_specific`.
"""

import hashlib
import pathlib

import numpy as np
import onnxruntime
import sinter

from onnx_graph import model

WEIGHTS = pathlib.Path(__file__).resolve().parent / "weights.npz"
LAYERS = ("w0", "b0", "w1", "b1")


def model_key(dem):
    """Names a detector error model in weights.npz: the decoder is not told which basis it decodes."""
    return hashlib.sha256(str(dem).encode()).hexdigest()[:16]


def session(w):
    """logits = relu(dets @ w0 + b0) @ w1 + b1, as an onnxruntime session."""
    # The largest value any sum can reach, whatever the syndrome.
    hidden = np.abs(w["w0"]).sum(axis=0) + np.abs(w["b0"])
    if any((a != np.round(a)).any() for a in w.values()) or (hidden @ np.abs(w["w1"]) + np.abs(w["b1"])).max() >= 2**24:
        raise ValueError("the weights must be integers small enough for exact float32 sums")
    network = model(
        nodes=[("MatMul", ["dets", "w0"], "m0"), ("Add", ["m0", "b0"], "a0"), ("Relu", ["a0"], "h"),
               ("MatMul", ["h", "w1"], "m1"), ("Add", ["m1", "b1"], "logits")],
        weights=w,
        inputs={"dets": ["shots", w["w0"].shape[0]]},
        outputs={"logits": ["shots", w["w1"].shape[1]]},
    )
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    return onnxruntime.InferenceSession(network, options, providers=["CPUExecutionProvider"])


class Compiled(sinter.CompiledDecoder):
    def __init__(self, dem):
        self.num_dets = dem.num_detectors
        key = model_key(dem)
        with np.load(WEIGHTS, allow_pickle=False) as f:
            if f"{key}.w0" not in f:
                raise ValueError("weights.npz has no network for this detector error model")
            self.session = session({n: f[f"{key}.{n}"].astype(np.float64) for n in LAYERS})

    def decode_shots_bit_packed(self, *, bit_packed_detection_event_data):
        dets = np.unpackbits(bit_packed_detection_event_data, axis=1, count=self.num_dets, bitorder="little")
        logits, = self.session.run(["logits"], {"dets": dets.astype(np.float32)})
        return np.packbits(logits > 0, axis=1, bitorder="little")


class ExampleDecoder(sinter.Decoder):
    def compile_decoder_for_dem(self, *, dem):
        return Compiled(dem)


decoder = ExampleDecoder()
