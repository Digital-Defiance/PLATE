"""Export the pilot glyph encoder to ONNX and verify numerical agreement."""
import argparse
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch

from train_glyph_reranker import Encoder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    args = parser.parse_args()
    model = Encoder()
    model.load_state_dict(torch.load(args.pilot / "encoder.pt", map_location="cpu", weights_only=True))
    model.eval()
    path = args.pilot / "encoder.onnx"
    sample = torch.rand(2, 1, 48, 48)
    torch.onnx.export(model, sample, str(path), input_names=["image"], output_names=["embedding"],
                      dynamic_axes={"image": {0: "batch"}, "embedding": {0: "batch"}},
                      opset_version=17, dynamo=False)
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    with torch.no_grad():
        expected = model(sample).numpy()
    actual = session.run(["embedding"], {"image": sample.numpy()})[0]
    np.testing.assert_allclose(actual, expected, atol=1e-5, rtol=1e-4)
    print(f"Export verified: {path}")


if __name__ == "__main__":
    main()
