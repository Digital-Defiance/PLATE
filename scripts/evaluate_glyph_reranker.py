"""Compare the pilot and existing FontID on identical held-out glyph queries."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from PIL import Image

from train_glyph_reranker import Encoder, degrade, font_files, glyph, tensor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--fontid-root", type=Path, required=True)
    parser.add_argument("--fontid-model", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fontid_root))
    from fontid.synth import query_windows, to_tensor_array

    torch.set_num_threads(4)
    report = json.loads((args.pilot / "results.json").read_text())
    paths = dict(font_files(args.fonts, 100000, report["seed"]))
    # Use the recorded family names, even if some unusable fonts were skipped.
    names = report["test_families"]
    model = Encoder()
    model.load_state_dict(torch.load(args.pilot / "encoder.pt", map_location="cpu", weights_only=True))
    model.eval()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.fontid_model), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    _, _, input_h, input_w = session.get_inputs()[0].shape
    rng = np.random.default_rng(123)
    counts = {f"{model}_{k}": 0 for model in ("fontid", "pilot", "pixels") for k in ("top1", "top5")}
    total = 0

    def fontid(images):
        vectors = []
        for ink in images:
            # FontID expects dark ink on a light background.
            gray = 255 - ink
            windows = query_windows(gray, input_h, input_w)
            v = session.run(["embedding"], {"image": to_tensor_array(windows)})[0].mean(0)
            vectors.append(v / max(float(np.linalg.norm(v)), 1e-12))
        return np.stack(vectors)

    with torch.no_grad():
        for char in "ABERGast":
            refs = [glyph(paths[n], char) for n in names]
            queries = [degrade(a, rng) for a in refs]
            a, b = tensor(refs, "cpu"), tensor(queries, "cpu")
            matrices = {
                "pilot": (model(b) @ model(a).T).numpy(),
                "pixels": (torch.nn.functional.normalize(b.flatten(1), dim=1) @
                           torch.nn.functional.normalize(a.flatten(1), dim=1).T).numpy(),
                "fontid": np.einsum("ik,jk->ij", fontid(queries), fontid(refs)),
            }
            for label, scores in matrices.items():
                if not np.isfinite(scores).all():
                    raise ValueError(f"Non-finite {label} scores")
                ranks = np.argsort(-scores, axis=1)
                for k in (1, 5):
                    counts[f"{label}_top{k}"] += int((ranks[:, :k] == np.arange(len(names))[:, None]).any(1).sum())
            total += len(names)
    result = {"queries": total, "characters": "ABERGast", "families": len(names),
              "accuracy": {k: v / total for k, v in counts.items()},
              "scope": "Held-out Google OFL families, synthetic single glyphs, same-character candidate references. FontID is designed for word images."}
    (args.pilot / "fontid-comparison.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
