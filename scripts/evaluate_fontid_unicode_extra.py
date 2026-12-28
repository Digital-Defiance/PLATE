"""Compare FontID candidates on supplemental families excluded from pilot training."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bench_fontid_robustness import normalize
from scripts.train_fontid_lowres_pilot import embed_batches, make_model, verify_index_encoder, windows
from scripts.train_fontid_unicode_pilot import rank_family, summarize


def read_manifest(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def check_extra(rows, training_rows, indexed, held):
    excluded = {normalize(r["family"]) for r in training_rows}
    for row in rows:
        family = normalize(row["family"])
        if family in excluded or family in held:
            raise ValueError(f"Supplemental family overlaps original corpus: {family}")
        if family not in indexed or row["split"] != "test" or row["original_holdout"]:
            raise ValueError(f"Invalid supplemental record: {family}")


def run(args):
    import torch

    torch.set_num_threads(4)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    held = {normalize(n) for n in checkpoint["holdout_families"]}
    config = checkpoint["config"]
    baseline = make_model(config)
    baseline.load_state_dict(checkpoint["embedder"])
    error = verify_index_encoder(baseline, args.index)
    del checkpoint
    pilot = make_model(config)
    candidate = torch.load(args.pilot, map_location="cpu", weights_only=True)
    if candidate["config"] != config:
        raise ValueError("Candidate and baseline configurations differ")
    reserved = set(candidate.get("reserved_families", []))
    pilot.load_state_dict(candidate["embedder"])
    del candidate
    baseline.to(args.device).eval()
    pilot.to(args.device).eval()
    info = json.loads((args.index / "index.json").read_text())
    names = [normalize(s["family_name"]) for s in info["styles"]]
    families, ids = np.unique(names, return_inverse=True)
    family_ids = {name: i for i, name in enumerate(families)}
    index = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    index /= np.maximum(np.linalg.norm(index, axis=1, keepdims=True), 1e-12)
    rows = read_manifest(args.manifest)
    original = read_manifest(args.exclude_manifest)
    if args.reserved_families:
        requested = {normalize(n) for n in json.loads(args.reserved_families.read_text())}
        if not requested or requested != reserved:
            raise ValueError("Reserved families do not match the candidate checkpoint")
        if any(normalize(r["family"]) not in reserved for r in rows):
            raise ValueError("Evaluation includes a family not reserved for this candidate")
        original = [r for r in original if normalize(r["family"]) not in reserved]
    check_extra(rows, original, set(families), held)
    if not rows:
        raise ValueError("Empty supplemental evaluation")
    results = []
    for offset in range(0, len(rows), args.batch):
        batch = rows[offset:offset + args.batch]
        inputs = []
        for row in batch:
            with Image.open(args.manifest.parent / row["image"]) as image:
                inputs.append(windows(np.array(image.convert("L"))))
        old = embed_batches(baseline, inputs, args.device, args.batch).numpy()
        new = embed_batches(pilot, inputs, args.device, args.batch).numpy()
        for row, a, b in zip(batch, old, new):
            target = family_ids[normalize(row["family"])]
            results.append({**row, "baseline_rank": rank_family(a, index, ids, len(families), target),
                            "pilot_rank": rank_family(b, index, ids, len(families), target)})
    report = {"checkpoint_onnx_max_error": error, "summary": summarize(results),
              "scope": "Synthetic supplemental families excluded from pilot training and original corpus. "
                       "The baseline may have trained on these families. Sizes and words are correlated."}
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    (args.out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("checkpoint", "pilot", "index", "manifest", "exclude-manifest", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    parser.add_argument("--reserved-families", type=Path)
    parser.add_argument("--batch", type=int, default=16)
    args = parser.parse_args()
    if args.batch < 1 or args.out.exists():
        parser.error("Batch must be positive and output must be new")
    run(args)


if __name__ == "__main__":
    main()
