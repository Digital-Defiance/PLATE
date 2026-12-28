"""Evaluate a source-glyph count warning for omitted OCR letters.

The estimate uses only the image, while the warning compares it with the
transcription. It is a heuristic and cannot identify which letter is missing.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from scripts.bench_fontid_real_wordmarks import read_crop, source_cases
from scripts.bench_fontid_text_rerank import ENCODINGS, HEIGHTS, WORDS, native_word
from scripts.bench_fontid_robustness import family_split
from scripts.bench_fontid_ocr_errors import transcriptions
from scripts.evaluate_fontid_independent import git_blob_sha


def character_count(text):
    return sum(c.isalnum() for c in text)


def estimate_glyphs(gray):
    """Count horizontal ink runs after discarding short, isolated marks."""
    if gray.ndim != 2 or min(gray.shape) < 3:
        return None
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.median(border) > 127:
        mask = 255 - mask
    if not np.any(mask):
        return None
    ys = np.flatnonzero(mask.any(axis=1))
    height = int(ys[-1] - ys[0] + 1)
    if height < 3:
        return None
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(n, dtype=bool)
    for i in range(1, n):
        _, _, _, h, area = stats[i]
        keep[i] = h >= max(2, round(height * .35)) and area >= max(2, round(height * height * .005))
    columns = keep[labels].any(axis=0)
    edges = np.diff(np.r_[False, columns, False].astype(np.int8))
    count = int(np.count_nonzero(edges == 1))
    return count or None


def warns(estimate, text, excess):
    return estimate is not None and estimate - character_count(text) >= excess


def rates(rows, excess):
    result = {}
    for mode in ("correct", "substitution", "deletion"):
        part = [r for r in rows if r["mode"] == mode]
        result[mode] = {"queries": len(part), "warning_rate":
                        sum(warns(r["estimate"], r["text"], excess) for r in part) / max(1, len(part))}
    return result


def run(args):
    manifest = json.loads(args.manifest.read_text())["families"]
    rows = []
    for item in manifest:
        path = args.font_root / item["upstream_path"]
        if git_blob_sha(path) != item["font_blob_sha"]:
            raise ValueError("Font hash mismatch")
        for word in WORDS:
            for height in HEIGHTS:
                for encoding in ENCODINGS:
                    gray = native_word(path, word, height, encoding)
                    estimate = estimate_glyphs(gray)
                    for mode, text in transcriptions(word).items():
                        rows.append({"family": item["family"], "split": family_split(item["family"], args.seed),
                                     "height": height, "encoding": encoding, "word": word,
                                     "mode": mode, "text": text, "estimate": estimate})
    calibration = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    if not calibration or not test:
        raise ValueError("Need separate calibration and test families")
    candidates = {n: rates(calibration, n) for n in (1, 2, 3)}
    viable = [n for n in candidates if candidates[n]["correct"]["warning_rate"] <= .05]
    chosen = max(viable, key=lambda n: (candidates[n]["deletion"]["warning_rate"], -n)) if viable else None
    real = []
    for label, path, box, text, curved in source_cases(args.wavestead):
        estimate = estimate_glyphs(read_crop(path, box, curved, label == "wavestead"))
        real.append({"case": label, "estimate": estimate, "annotated_characters": character_count(text),
                     "warning": warns(estimate, text, chosen) if chosen else None})
    return {"scope": "Exploratory synthetic projection-count heuristic. Real crops are qualitative checks "
                     "with annotated text. It can fail on touching letters, punctuation, ligatures and artwork.",
            "seed": args.seed, "families": len(manifest), "calibration": candidates,
            "chosen_excess": chosen, "test_by_excess": {n: rates(test, n) for n in (1, 2, 3)},
            "test": rates(test, chosen) if chosen else None,
            "test_by_height": {str(h): rates([r for r in test if r["height"] == h], chosen)
                               for h in HEIGHTS} if chosen else {}, "real": real, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("font-root", "manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--wavestead", type=Path)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    result = run(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))
