"""Compress FP32 ONNX initializers to FP16 with FP32 Cast nodes (weight-only FP16).

Keeps model input/output and all compute kernels in float32 for universal
`onnxruntime-web` WASM compatibility while cutting model download size in half
(`86.2 MB -> 43.1 MB` on `web/fonts/fontid/embedder.onnx`).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper


def convert_weights_to_fp16(src: Path, dst: Path, min_elements: int = 64) -> dict[str, int]:
    model = onnx.load(str(src))
    graph = model.graph

    new_inits = []
    cast_nodes = []
    converted = 0
    bytes_before = 0
    bytes_after = 0

    for init in graph.initializer:
        arr = numpy_helper.to_array(init)
        bytes_before += arr.nbytes
        if arr.dtype == np.float32 and arr.size >= min_elements:
            f16 = arr.astype(np.float16)
            if np.all(np.isfinite(f16)):
                f16_name = f"{init.name}__f16"
                new_inits.append(numpy_helper.from_array(f16, name=f16_name))
                cast_nodes.append(
                    helper.make_node("Cast", inputs=[f16_name], outputs=[init.name], to=TensorProto.FLOAT)
                )
                bytes_after += f16.nbytes
                converted += 1
                continue
        new_inits.append(init)
        bytes_after += arr.nbytes

    del graph.initializer[:]
    graph.initializer.extend(new_inits)
    existing_nodes = list(graph.node)
    del graph.node[:]
    graph.node.extend(cast_nodes)
    graph.node.extend(existing_nodes)

    onnx.checker.check_model(model)
    dst.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(dst))
    return {
        "converted_tensors": converted,
        "bytes_before": bytes_before,
        "bytes_after": bytes_after,
        "file_bytes": dst.stat().st_size,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--min-elements", type=int, default=64)
    args = ap.parse_args()
    stats = convert_weights_to_fp16(args.src, args.dst, min_elements=args.min_elements)
    print(stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
