"""Train a small character-conditioned font embedding on local Google OFL fonts."""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from torch import nn
from torch.nn import functional as F

CHARS = "ABCDEFGHIKLMNOPRSTUVWYadeghimnorst"


def font_files(root, limit, seed):
    """One font per OFL family. Keep families disjoint across splits."""
    if root.name != "ofl":
        raise ValueError("Use the Google Fonts ofl directory")
    families = []
    for folder in sorted(root.iterdir()):
        files = sorted(p for p in folder.glob("*") if p.suffix.lower() in {".ttf", ".otf"}
                       and "italic" not in p.name.lower())
        if files:
            regular = [p for p in files if "regular" in p.name.lower()]
            families.append((folder.name, (regular or files)[0]))
    random.Random(seed).shuffle(families)
    return families[:limit]


def glyph(path, char):
    font = ImageFont.truetype(str(path), 72)
    box = font.getbbox(char)
    if not box or box[2] <= box[0] or box[3] <= box[1]:
        return None
    im = Image.new("L", (box[2] - box[0] + 8, box[3] - box[1] + 8))
    ImageDraw.Draw(im).text((4 - box[0], 4 - box[1]), char, font=font, fill=255)
    arr = np.asarray(im)
    ys, xs = np.where(arr > 32)
    if not len(xs):
        return None
    arr = arr[ys.min():ys.max()+1, xs.min():xs.max()+1]
    return normalize_glyph(arr)


def normalize_glyph(arr):
    h, w = arr.shape
    scale = min(38 / h, 40 / w)
    arr = cv2.resize(arr, (max(1, round(w*scale)), max(1, round(h*scale))), interpolation=cv2.INTER_AREA)
    out = np.zeros((48, 48), np.uint8)
    h, w = arr.shape
    out[(48-h)//2:(48-h)//2+h, (48-w)//2:(48-w)//2+w] = arr
    return out


def degrade(a, rng):
    h, w = a.shape
    scale = rng.uniform(.45, 1)
    small = cv2.resize(a, (max(2, round(w*scale)), max(2, round(h*scale))), interpolation=cv2.INTER_AREA)
    a = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    if rng.random() < .8:
        a = cv2.GaussianBlur(a, (3, 3), rng.uniform(.3, 1.1))
    mat = cv2.getRotationMatrix2D((24, 24), rng.uniform(-5, 5), rng.uniform(.96, 1.04))
    mat[:, 2] += rng.uniform(-2, 2, 2)
    a = cv2.warpAffine(a, mat, (48, 48))
    return np.clip(a.astype(np.float32) + rng.normal(0, 3, a.shape), 0, 255).astype(np.uint8)


class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(1, 24, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(24, 48, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(48, 64, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d((4, 4)),
            nn.Flatten(), nn.Linear(64*4*4, 96))

    def forward(self, x):
        return F.normalize(self.net(x), dim=1)


def tensor(images, device):
    return torch.from_numpy(np.stack(images)[:, None].astype(np.float32) / 255).to(device)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--families", type=int, default=160)
    parser.add_argument("--steps", type=int, default=400)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(4)
    rng = np.random.default_rng(args.seed)
    families = font_files(args.fonts, args.families, args.seed)
    if len(families) < 20:
        raise ValueError("At least 20 font families are required")
    data = {}
    for name, path in families:
        try:
            chars = {c: glyph(path, c) for c in sorted(set(CHARS))}
            if all(v is not None for v in chars.values()):
                data[name] = chars
        except (OSError, ValueError, cv2.error):
            continue
    names = list(data)
    if len(names) < 20:
        raise ValueError("Too few usable families")
    split = int(len(names) * .75)
    train, test = names[:split], names[split:]
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model = Encoder().to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=.001)
    chars = sorted(set(CHARS))
    batch = min(32, len(train))
    model.train()
    for step in range(args.steps):
        char = random.choice(chars)
        chosen = random.sample(train, batch)
        clean = tensor([data[n][char] for n in chosen], device)
        query = tensor([degrade(data[n][char], rng) for n in chosen], device)
        a, b = model(clean), model(query)
        logits = b @ a.T / .07
        loss = F.cross_entropy(logits, torch.arange(batch, device=device))
        opt.zero_grad()
        loss.backward()
        opt.step()
        if (step + 1) % 100 == 0:
            print(f"step {step+1} loss {loss.item():.3f}", flush=True)
    model.eval()
    counts = {"pixel_top1": 0, "pixel_top5": 0, "model_top1": 0, "model_top5": 0}
    total = 0
    with torch.no_grad():
        for char in chars:
            refs = [data[n][char] for n in test]
            queries = [degrade(a, rng) for a in refs]
            a, b = tensor(refs, device), tensor(queries, device)
            learned = (model(b) @ model(a).T).cpu().numpy()
            # Same centred, normalized raw-pixel cosine baseline.
            x = F.normalize(a.flatten(1), dim=1)
            y = F.normalize(b.flatten(1), dim=1)
            pixels = (y @ x.T).cpu().numpy()
            for label, scores in [("pixel", pixels), ("model", learned)]:
                ranks = np.argsort(-scores, axis=1)
                truth = np.arange(len(test))[:, None]
                counts[label + "_top1"] += int((ranks[:, :1] == truth).any(1).sum())
                counts[label + "_top5"] += int((ranks[:, :5] == truth).any(1).sum())
            total += len(test)
    args.out.mkdir(parents=True, exist_ok=True)
    torch.save(model.cpu().state_dict(), args.out / "encoder.pt")
    report = {"device": device, "seed": args.seed, "steps": args.steps, "train_families": train,
              "test_families": test, "queries": total,
              "accuracy": {k: v / total for k, v in counts.items()},
              "scope": "Synthetic single-glyph retrieval, held-out families, same-character candidates"}
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["accuracy"], indent=2))


if __name__ == "__main__":
    main()
