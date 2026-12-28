"""Fine-tune the shipped FontID embedding on low-resolution Google font words.

Requires torch, timm, numpy, Pillow, OpenCV, fontTools and onnxruntime in a separate training
environment. Writes a local pilot only. The existing index is never modified.
Run as a module from the repository root.
"""
import argparse
import copy
import hashlib
import json
import math
import random
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFont, ImageDraw

from scripts.bench_fontid_robustness import (
    fingerprints, font_info, normalize, query_windows,
)

TRAIN_WORDS = ("Design", "Vector", "Studio", "Record", "Signal", "Beacon", "Library", "Research")
EVAL_WORDS = ("Archive", "Harbor", "Letter", "Public")
EVAL_WORDS_V2 = ("Ledger", "Parcel", "Serial", "Banner")
CONDITIONS = ("clean", "small", "tiny", "jpeg", "blur", "rotate")


def render(path, word, size=72):
    font = ImageFont.truetype(str(path), size)
    l, t, r, b = font.getbbox(word)
    im = Image.new("L", (r-l+24, b-t+24), 255)
    ImageDraw.Draw(im).text((12-l, 12-t), word, font=font, fill=0)
    return np.asarray(im).copy()


def augment(gray, condition, rng):
    if condition == "clean":
        return gray.copy()
    if condition == "mixed":
        condition = rng.choice(("clean", "small", "tiny", "jpeg", "blur", "rotate"),
                               p=(.2, .25, .15, .2, .1, .1))
    if condition == "clean":
        return gray.copy()
    h, w = gray.shape
    if condition in ("small", "tiny", "jpeg"):
        scale = {"small": .35, "tiny": .16, "jpeg": .4}[condition]
        if condition == "small":
            scale = rng.uniform(.25, .55)
        gray = cv2.resize(gray, (max(4, round(w*scale)), max(4, round(h*scale))),
                          interpolation=cv2.INTER_AREA)
        if condition == "jpeg":
            ok, data = cv2.imencode(".jpg", gray, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(35, 81))])
            if not ok:
                raise ValueError("JPEG encode failed")
            gray = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
    elif condition == "blur":
        gray = cv2.GaussianBlur(gray, (0, 0), float(rng.uniform(1.1, 2.5)))
    elif condition == "rotate":
        matrix = cv2.getRotationMatrix2D((w/2, h/2), float(rng.uniform(-9, 9)), 1)
        gray = cv2.warpAffine(gray, matrix, (w, h), borderValue=255)
    else:
        raise ValueError("Unknown condition")
    return gray


def windows(gray, height=96, width=384):
    return np.stack(query_windows(gray, height, width))[:, None]


def collect_fonts(root, indexed, held, count, seed):
    """Choose one regular face per indexed family, preserving original holdouts."""
    folders = sorted(p for p in root.glob("*/*") if p.is_dir())
    random.Random(seed).shuffle(folders)
    selected, seen = [], set()
    needed = set(map(ord, "".join(TRAIN_WORDS + EVAL_WORDS)))
    for folder in folders:
        if normalize(folder.name) not in indexed:
            continue
        files = sorted((p for p in folder.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                        and "italic" not in p.name.lower()),
                       key=lambda p: ("regular" not in p.name.lower(), p.name))
        for path in files:
            try:
                name, cmap = font_info(path)
            except (OSError, ValueError, KeyError):
                continue
            if name in indexed and name not in seen and needed <= cmap:
                selected.append((name, path))
                seen.add(name)
                break
    train = [(n, p) for n, p in selected if n not in held][:count]
    unseen = [(n, p) for n, p in selected if n in held]
    return train, unseen


def split_unseen(families, seed):
    ordered = sorted(families, key=lambda item: hashlib.sha256(f"{seed}:{item[0]}".encode()).digest())
    cut = max(1, len(ordered)//2)
    return ordered[:cut], ordered[cut:]


def make_model(config):
    import timm
    import torch
    from torch import nn
    import torch.nn.functional as F

    class Embedder(nn.Module):
        def __init__(self):
            super().__init__()
            self.body = timm.create_model(config["backbone"], pretrained=False, num_classes=0, in_chans=1)
            self.neck = nn.Sequential(nn.Linear(self.body.num_features, config["dim"], bias=False),
                                      nn.BatchNorm1d(config["dim"]))

        def forward(self, x):
            return F.normalize(self.neck(self.body(x)), dim=-1)

    return Embedder()



def verify_index_encoder(model, index):
    """Reject a checkpoint whose embedding space differs from the shipped ONNX."""
    import onnxruntime as ort
    import torch

    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(index / "embedder.onnx"), options, providers=["CPUExecutionProvider"])
    x = np.random.default_rng(42).normal(size=(1, 1, 96, 384)).astype(np.float32)
    model.eval()
    with torch.no_grad():
        actual = model(torch.from_numpy(x)).numpy()
    expected = session.run(["embedding"], {"image": x})[0]
    error = float(np.max(np.abs(actual - expected)))
    if not np.isfinite(error) or error > 1e-4:
        raise ValueError(f"Checkpoint and index encoder differ (max absolute error {error})")
    return error


def embed_groups(model, groups, device):
    """Average all windows for each word, retaining gradients."""
    import torch
    import torch.nn.functional as F

    sizes = [len(g) for g in groups]
    x = torch.from_numpy(np.concatenate(groups)).to(device=device, dtype=torch.float32) / 127.5 - 1
    embedded = model(x)
    return F.normalize(torch.stack([part.mean(0) for part in embedded.split(sizes)]), dim=-1)



def embed_batches(model, groups, device, batch_size=16):
    """Embed evaluation/teacher groups in batches without retaining gradients."""
    import torch
    with torch.no_grad():
        return torch.cat([embed_groups(model, groups[i:i+batch_size], device).cpu()
                          for i in range(0, len(groups), batch_size)])


def evaluate(model, families, index, names, device, seed, words=EVAL_WORDS):
    import torch
    rng = np.random.default_rng(seed)
    unique, ids = np.unique(names, return_inverse=True)
    records, groups = [], []
    model.eval()
    for family, path in families:
        for word in words:
            image = render(path, word)
            for condition in CONDITIONS:
                groups.append(windows(augment(image, condition, rng)))
                records.append({"family": family, "word": word, "condition": condition})
    vectors = embed_batches(model, groups, device).numpy()
    for row, vector in zip(records, vectors):
        scores = np.einsum("nd,d->n", index, vector)
        best = np.full(len(unique), -np.inf, dtype=np.float32)
        np.maximum.at(best, ids, scores)
        order = np.argsort(-best, kind="stable")
        rank = int(np.flatnonzero(unique[order] == row["family"])[0]) + 1
        others = best[order][unique[order] != row["family"]]
        row.update(rank=rank, margin=float(best[order[0]] - best[order[1]]),
                   unknown_margin=float(others[0] - others[1]))
    return records


def run(args):
    import torch
    import torch.nn.functional as F

    torch.manual_seed(args.seed)
    torch.set_num_threads(4)
    rng = np.random.default_rng(args.seed)
    rand = random.Random(args.seed)
    device = torch.device(args.device if args.device != "auto" else
                          "mps" if torch.backends.mps.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    config = checkpoint["config"]
    if (config["input_h"], config["input_w"]) != (96, 384):
        raise ValueError("Pilot expects the shipped 96x384 input")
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
    names = np.array([normalize(s["family_name"]) for s in info["styles"]])
    index = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    index /= np.maximum(np.linalg.norm(index, axis=1, keepdims=True), 1e-12)
    train, unseen = collect_fonts(args.fonts, set(names), held, args.families, args.seed)
    val, test = split_unseen(unseen, args.seed)
    if len(train) < args.batch or len(val) < 2 or len(test) < 2:
        raise ValueError("Insufficient training or original-checkpoint held-out families")
    print(f"device {device}; train {len(train)}, original-model unseen validation {len(val)}, test {len(test)}", flush=True)
    args.out.mkdir(parents=True, exist_ok=False)
    # Cache clean teacher targets for training words in batches.
    images = {(family, word): render(path, word) for family, path in train for word in TRAIN_WORDS}
    keys = list(images)
    targets = embed_batches(teacher, [windows(images[k]) for k in keys], device)
    cache = {k: (images[k], target) for k, target in zip(keys, targets)}
    del images, targets
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=.01)
    start = time.perf_counter()
    for step in range(args.steps):
        chosen = rand.sample(train, args.batch)
        words = [rand.choice(TRAIN_WORDS) for _ in chosen]
        items = [cache[(family, word)] for (family, _), word in zip(chosen, words)]
        queries = [windows(augment(image, "mixed", rng)) for image, _ in items]
        targets = torch.stack([target for _, target in items]).to(device)
        pred = embed_groups(model, queries, device)
        logits = pred @ targets.T / .07
        loss = (1 - (pred * targets).sum(1)).mean() + .25 * F.cross_entropy(
            logits, torch.arange(len(chosen), device=device))
        if args.clean_weight:
            clean = embed_groups(model, [windows(image) for image, _ in items], device)
            clean_loss = (1 - (clean * targets).sum(1)).mean()
            loss = loss + args.clean_weight * clean_loss
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
        for group in opt.param_groups:
            group["lr"] = args.lr * (.1 + .9 * (1 + math.cos(math.pi * step / args.steps)) / 2)
        opt.step()
        if step == 0 or (step+1) % 25 == 0:
            print(f"step {step+1}/{args.steps} loss {loss.item():.4f} elapsed {time.perf_counter()-start:.1f}s", flush=True)
    torch.save({"embedder": model.cpu().state_dict(), "config": config}, args.out / "pilot.pt")
    model.to(device)
    previous = None
    if args.compare_pilot:
        previous = make_model(config)
        checkpoint = torch.load(args.compare_pilot, map_location="cpu", weights_only=True)
        previous.load_state_dict(checkpoint["embedder"])
        previous.to(device).eval()
    words = EVAL_WORDS_V2 if args.eval_words == "v2" else EVAL_WORDS
    required = set(map(ord, "".join(words)))
    for family, path in val + test:
        if not required <= font_info(path)[1]:
            raise ValueError(f"Evaluation font lacks required glyphs: {family}")
    models = [("baseline", teacher), ("pilot", model)]
    if previous is not None:
        models.append(("previous", previous))
    results = {}
    for split, families in (("validation", val), ("test", test)):
        results[split] = {}
        for label, current in models:
            results[split][label] = evaluate(current, families, index, names, device, args.seed, words)
    report = {"seed": args.seed, "steps": args.steps, "clean_weight": args.clean_weight,
              "eval_words": list(words), "checkpoint_onnx_max_error": encoder_error, "train_families": [n for n, _ in train],
              "validation_families": [n for n, _ in val], "test_families": [n for n, _ in test],
              "index_sha256": fingerprints(args.index), "results": results,
              "scope": "Original-checkpoint held-out families; synthetic words and degradations. "
                       "The fixed shipped index is used for both models. No OCR or real logos."}
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Saved local pilot:", args.out, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--index", type=Path, required=True)
    p.add_argument("--fonts", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--families", type=int, default=320)
    p.add_argument("--steps", type=int, default=200)
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--lr", type=float, default=2e-5)
    p.add_argument("--seed", type=int, default=213)
    p.add_argument("--clean-weight", type=float, default=0,
                   help="Weight of an additional clean-embedding preservation loss")
    p.add_argument("--compare-pilot", type=Path, help="Evaluate an earlier pilot on the same queries")
    p.add_argument("--eval-words", choices=("v1", "v2"), default="v1")
    p.add_argument("--device", choices=("auto", "mps", "cpu"), default="auto")
    args = p.parse_args()
    if args.steps < 1 or args.batch < 2 or args.families < args.batch or args.lr <= 0 or args.clean_weight < 0:
        p.error("Invalid training parameters")
    if args.out.exists():
        p.error("Output directory must be new")
    run(args)


if __name__ == "__main__":
    main()
