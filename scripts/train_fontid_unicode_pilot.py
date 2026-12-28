"""Fine-tune FontID on shaped Unicode words and evaluate original-model holdouts.

Run in the separate FontID training environment. The shipped index stays fixed.
"""
import argparse
import copy
from collections import defaultdict
from functools import lru_cache
import json
import math
from pathlib import Path
import random
import time

import numpy as np
from PIL import Image

from scripts.bench_fontid_robustness import normalize
from scripts.train_fontid_lowres_pilot import (
    augment, embed_batches, embed_groups, make_model, verify_index_encoder, windows,
)


def load_records(manifest, indexed, held):
    records = [json.loads(line) for line in manifest.read_text().splitlines() if line]
    splits = defaultdict(set)
    for row in records:
        family = normalize(row["family"])
        if family not in indexed:
            raise ValueError(f"Family missing from fixed index: {row['family']}")
        if row["split"] not in {"train", "validation", "test"}:
            raise ValueError("Invalid split")
        if (family in held) != row["original_holdout"]:
            raise ValueError("Incorrect original holdout flag")
        if (row["split"] != "train") != (family in held):
            raise ValueError("Original model holdout leakage")
        if not (manifest.parent / row["image"]).is_file():
            raise ValueError(f"Missing image: {row['image']}")
        splits[family].add(row["split"])
    if any(len(value) != 1 for value in splits.values()):
        raise ValueError("Family appears in multiple splits")
    return records


def rank_family(vector, index, ids, count, target):
    scores = np.full(count, -np.inf, dtype=np.float32)
    np.maximum.at(scores, ids, index @ vector)
    order = np.argsort(-scores, kind="stable")
    return int(np.flatnonzero(order == target)[0]) + 1


def summarize(rows):
    def metrics(items):
        n = len(items)
        return {"queries": n, "families": len({r["family"] for r in items}),
                **{f"{model}_top{k}": sum(r[model + "_rank"] <= k for r in items) / n
                   for model in ("baseline", "pilot") for k in (1, 5)}}
    result = {}
    for split in ("validation", "test"):
        subset = [r for r in rows if r["split"] == split]
        if not subset:
            continue
        result[split] = {"overall": metrics(subset),
                         "groups": {g: metrics([r for r in subset if r["group"] == g])
                                    for g in sorted({r["group"] for r in subset})}}
    return result


def run(args):
    import torch
    import torch.nn.functional as F

    torch.manual_seed(args.seed)
    torch.set_num_threads(4)
    rng = np.random.default_rng(args.seed)
    chooser = random.Random(args.seed)
    device = torch.device(args.device)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    config = checkpoint["config"]
    if (config["input_h"], config["input_w"]) != (96, 384):
        raise ValueError("Expected 96x384 input")
    held = {normalize(n) for n in checkpoint["holdout_families"]}
    model = make_model(config)
    model.load_state_dict(checkpoint["embedder"])
    del checkpoint
    encoder_error = verify_index_encoder(model, args.index)
    teacher = copy.deepcopy(model).to(device).eval()
    model.to(device).eval()
    for name, param in model.named_parameters():
        param.requires_grad_(name.startswith(("body.layer4.", "neck.")))

    info = json.loads((args.index / "index.json").read_text())
    names = [normalize(s["family_name"]) for s in info["styles"]]
    families, ids = np.unique(names, return_inverse=True)
    family_ids = {n: i for i, n in enumerate(families)}
    index = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    index /= np.maximum(np.linalg.norm(index, axis=1, keepdims=True), 1e-12)
    records = load_records(args.manifest, set(families), held)
    train = [r for r in records if r["split"] == "train" and r["size_px"] == 72]
    reserved = ({normalize(n) for n in json.loads(args.reserved_families.read_text())}
                if args.reserved_families else set())
    if reserved & held:
        raise ValueError("Reserved families must be separate from original holdouts")
    if not reserved <= {normalize(r["family"]) for r in train}:
        raise ValueError("Reserved families must occur in the training corpus")
    train = [r for r in train if normalize(r["family"]) not in reserved]
    test = [r for r in records if r["split"] != "train"]
    if not train or not all(any(r["split"] == s for r in test) for s in ("validation", "test")):
        raise ValueError("Missing training or held-out data")
    by_group = defaultdict(list)
    for row in train:
        by_group[row["group"]].append(row)
    replay = by_group.get("ascii_words", [])
    if not replay:
        raise ValueError("ASCII replay examples required")

    @lru_cache(maxsize=2048)
    def image(name):
        with Image.open(args.manifest.parent / name) as im:
            return np.array(im.convert("L"))

    # Family centroids provide a stable target in the shipped index space.
    centroids = np.zeros((len(families), index.shape[1]), dtype=np.float32)
    np.add.at(centroids, ids, index)
    centroids /= np.maximum(np.linalg.norm(centroids, axis=1, keepdims=True), 1e-12)
    targets = torch.from_numpy(centroids).to(device)
    replay = chooser.sample(replay, min(args.replay_size, len(replay)))
    teacher_replay = embed_batches(teacher, [windows(image(r["image"])) for r in replay], device)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=.01)
    groups = sorted(by_group)
    print(f"Training on {device}: {len(train)} clean examples, {len(groups)} groups, "
          f"{len({normalize(r['family']) for r in train})} families; "
          f"{len(test)} held-out queries", flush=True)
    args.out.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    for step in range(args.steps):
        # Sample groups uniformly so common Latin faces do not swamp other scripts.
        chosen = [chooser.choice(by_group[chooser.choice(groups)]) for _ in range(args.batch)]
        labels = torch.tensor([family_ids[normalize(r["family"])] for r in chosen], device=device)
        queries = [windows(augment(image(r["image"]), "mixed", rng)) for r in chosen]
        pred = embed_groups(model, queries, device)
        classification = F.cross_entropy(pred @ targets.T / .07, labels)
        classification = classification + .5 * (1 - (pred * targets[labels]).sum(1)).mean()
        loss = args.classification_weight * classification
        if args.distill_weight:
            with torch.no_grad():
                reference = embed_groups(teacher, queries, device)
            loss = loss + args.distill_weight * (1 - (pred * reference).sum(1)).mean()
        if args.replay_weight:
            selected = chooser.sample(range(len(replay)), min(args.batch, len(replay)))
            clean = embed_groups(model, [windows(image(replay[i]["image"])) for i in selected], device)
            reference = teacher_replay[selected].to(device)
            loss = loss + args.replay_weight * (1 - (clean * reference).sum(1)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
        for group in opt.param_groups:
            group["lr"] = args.lr * (.1 + .9 * (1 + math.cos(math.pi * step / args.steps)) / 2)
        opt.step()
        if step == 0 or (step + 1) % 25 == 0:
            print(f"step {step+1}/{args.steps} loss {loss.item():.4f} "
                  f"elapsed {time.perf_counter()-start:.1f}s", flush=True)

    torch.save({"embedder": model.cpu().state_dict(), "config": config,
                "reserved_families": sorted(reserved)}, args.out / "pilot.pt")
    model.to(device).eval()
    results = []
    for offset in range(0, len(test), args.batch):
        batch = test[offset:offset + args.batch]
        inputs = [windows(image(r["image"])) for r in batch]
        baseline = embed_batches(teacher, inputs, device, args.batch).numpy()
        pilot = embed_batches(model, inputs, device, args.batch).numpy()
        for row, old, new in zip(batch, baseline, pilot):
            target = family_ids[normalize(row["family"])]
            results.append({**row, "baseline_rank": rank_family(old, index, ids, len(families), target),
                           "pilot_rank": rank_family(new, index, ids, len(families), target)})
    report = {"seed": args.seed, "steps": args.steps, "batch": args.batch, "lr": args.lr,
              "replay_weight": args.replay_weight, "distill_weight": args.distill_weight,
              "classification_weight": args.classification_weight, "checkpoint_onnx_max_error": encoder_error,
              "reserved_families": sorted(reserved),
              "training_families": len({normalize(r["family"]) for r in train}),
              "scope": "Synthetic clean shaped words, original checkpoint held-out families, fixed shipped index. "
                       "No real-logo or OCR evaluation. Both sizes of each word are correlated.",
              "summary": summarize(results)}
    (args.out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    (args.out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--index", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", choices=("mps", "cpu"), default="mps")
    p.add_argument("--steps", type=int, default=250)
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--lr", type=float, default=2e-5)
    p.add_argument("--seed", type=int, default=714)
    p.add_argument("--replay-size", type=int, default=64)
    p.add_argument("--replay-weight", type=float, default=4.)
    p.add_argument("--distill-weight", type=float, default=0.)
    p.add_argument("--classification-weight", type=float, default=1.)
    p.add_argument("--reserved-families", type=Path, help="Additional families excluded from training")
    args = p.parse_args()
    if (min(args.steps, args.batch, args.replay_size) < 1 or args.lr <= 0
            or min(args.replay_weight, args.distill_weight, args.classification_weight) < 0):
        p.error("Invalid training parameters")
    if args.out.exists():
        p.error("Output directory must be new")
    run(args)


if __name__ == "__main__":
    main()
