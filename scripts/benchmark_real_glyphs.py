"""Diagnostic glyph retrieval on annotated logo lines. No model training."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

from train_glyph_reranker import Encoder, font_files, glyph, normalize_glyph, tensor

ROOT = Path(__file__).resolve().parents[1]


def extract(path, box, words):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        white = Image.new("RGBA", rgba.size, "white")
        gray = np.asarray(Image.alpha_composite(white, rgba).convert("L").crop(box))
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.median(border) > 127:
        mask = 255 - mask
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    pieces = sorted((int(x), int(y), int(w), int(h), i)
                    for i, (x, y, w, h, area) in enumerate(stats[1:], 1)
                    if h >= 8 and area >= 12)
    letters = [c for c in words if c.isalnum()]
    if len(pieces) != len(letters):
        return None, f"{len(pieces)} components for {len(letters)} letters"
    return [(c, normalize_glyph(((labels[y:y+h, x:x+w] == i) * 255).astype(np.uint8)))
            for c, (x, y, w, h, i) in zip(letters, pieces)], None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--wavestead", type=Path)
    parser.add_argument("--local-font", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(4)
    report = json.loads((args.pilot / "results.json").read_text())
    families = font_files(args.fonts, len(report["train_families"]) + len(report["test_families"]), report["seed"])
    if args.local_font:
        families.append(("supplied local font", args.local_font))
    model = Encoder()
    model.load_state_dict(torch.load(args.pilot / "encoder.pt", map_location="cpu", weights_only=True))
    model.eval()
    cases = [
        ("research-force-tagline", ROOT / "samples/fixtures/research_force_logo.jpeg",
         (165, 1060, 980, 1105), "INDEPENDENT RESEARCH. ON THE RECORD."),
        ("lantern", ROOT / "samples/fixtures/lantern_voting/source.jpeg",
         (220, 825, 805, 900), "VOTING LIBRARY"),
    ]
    if args.wavestead:
        cases.append(("wavestead", args.wavestead, (710, 245, 2110, 490), "Wavestead"))
    results = []
    with torch.no_grad():
        for name, path, box, words in cases:
            parts, error = extract(path, box, words)
            if error:
                results.append({"case": name, "skipped": error})
                continue
            chars = sorted(set(c for c, _ in parts))
            scores = []
            for family, font in families:
                try:
                    refs = {c: glyph(font, c) for c in chars}
                    if any(v is None for v in refs.values()):
                        continue
                    a = tensor([refs[c] for c, _ in parts], "cpu")
                    b = tensor([ink for _, ink in parts], "cpu")
                    score = float((model(a) * model(b)).sum(1).mean())
                    scores.append((score, family))
                except (ValueError, OSError):
                    continue
            results.append({"case": name, "top5": sorted(scores, reverse=True)[:5],
                            "scope": "Unverified visual suggestions from pilot font pool"})
    (args.pilot / "real-glyphs.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
