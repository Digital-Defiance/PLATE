"""Compare two FontID indexes on typeset fonts and a source-specimen sanity sample."""
import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFont


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def runs(values):
    edges = np.diff(np.r_[0, values.astype(np.int8), 0])
    return list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0]))


def specimen_crop(image):
    """Take a short single-line crop from a dark-on-light Adobe specimen."""
    mask = (image < 180).astype(np.uint8)
    bands = [(a, b) for a, b in runs(mask.sum(1) > max(3, image.shape[1] * .003))
             if b - a >= 8 and b - a < image.shape[0] * .8]
    if not bands:
        return None
    top, bottom = max(bands, key=lambda pair: mask[pair[0]:pair[1]].sum())
    cols = [(a, b) for a, b in runs(mask[top:bottom].sum(0) > 0) if b - a >= 2]
    if len(cols) < 5:
        return None
    left, right = cols[0][0], cols[min(7, len(cols) - 1)][1]
    pad = max(3, (bottom - top) // 8)
    return image[max(0, top - pad):min(image.shape[0], bottom + pad),
                 max(0, left - pad):min(image.shape[1], right + pad)]


def summarize(rows):
    return {"queries": len(rows),
            "before_top1": sum(r["before"] == 1 for r in rows),
            "before_top5": sum(r["before"] is not None for r in rows),
            "after_top1": sum(r["after"] == 1 for r in rows),
            "after_top5": sum(r["after"] is not None for r in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "candidate", "fontid-root", "google-fonts", "staging", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fontid_root.resolve()))
    from fontid.render import font_labels
    from fontid.synth import query_windows, to_tensor_array

    old_info = json.loads((args.previous / "index.json").read_text())
    new_info = json.loads((args.candidate / "index.json").read_text())
    assert old_info["dim"] == new_info["dim"]
    old = np.fromfile(args.previous / "index.f16.bin", np.float16).reshape(-1, old_info["dim"])
    new = np.fromfile(args.candidate / "index.f16.bin", np.float16).reshape(-1, new_info["dim"])
    assert np.array_equal(old, new[:len(old)])
    assert old_info["styles"] == new_info["styles"][:len(old)]
    assert len(new) == len(new_info["styles"]) == new_info["num_styles"]
    assert np.isfinite(new).all()
    assert (args.previous / "embedder.onnx").read_bytes() == (args.candidate / "embedder.onnx").read_bytes()
    vectors = new.astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.candidate / "embedder.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    names = [norm(s["family_name"]) for s in new_info["styles"]]

    def query(gray, expected):
        border = np.concatenate([gray[0], gray[-1], gray[:, 0], gray[:, -1]])
        if np.median(border) < 128:
            gray = 255 - gray
        windows = to_tensor_array(query_windows(gray, new_info["input_h"], new_info["input_w"]))
        embedding = session.run(["embedding"], {"image": windows})[0].mean(0)
        embedding /= max(float(np.linalg.norm(embedding)), 1e-12)
        scores = np.einsum("nd,d->n", vectors, embedding)
        assert np.isfinite(scores).all()

        def rank(count):
            hits = []
            for i in np.argsort(-scores[:count]):
                if names[i] not in hits:
                    hits.append(names[i])
                if len(hits) == 5:
                    break
            return hits.index(expected) + 1 if expected in hits else None

        return rank(len(old)), rank(len(new))

    known = set(names[:len(old)])
    files = list(args.google_fonts.rglob("*.ttf")) + list(args.google_fonts.rglob("*.otf"))
    random.Random(42).shuffle(files)
    google, seen = [], set()
    for path in files:
        try:
            meta, cmap = font_labels(path)
            family = norm(meta["family_name"])
            text = "Voting Library" if len(google) % 2 else "Independent Research"
            if family not in known or family in seen or not all(ord(c) in cmap for c in text):
                continue
            font = ImageFont.truetype(str(path), 64)
            box = font.getbbox(text)
            image = Image.new("L", (box[2] - box[0] + 30, box[3] - box[1] + 30), 255)
            ImageDraw.Draw(image).text((15 - box[0], 15 - box[1]), text, font=font, fill=0)
            before, after = query(np.asarray(image), family)
            google.append({"family": meta["family_name"], "before": before, "after": after})
            seen.add(family)
            if len(google) == 60:
                break
        except (ValueError, OSError, KeyError):
            continue

    with (args.staging / "labels.csv").open() as handle:
        specimens = list(csv.DictReader(handle))
    random.Random(42).shuffle(specimens)
    new_names, seen, adobe = set(names[len(old):]), set(), []
    for row in specimens:
        family = norm(row["family_name"])
        if family not in new_names or family in seen:
            continue
        image = cv2.imread(str(args.staging / row["image_path"]), cv2.IMREAD_GRAYSCALE)
        crop = specimen_crop(image) if image is not None else None
        if crop is None:
            continue
        before, after = query(crop, family)
        adobe.append({"family": row["family_name"], "before": before, "after": after})
        seen.add(family)
        if len(adobe) == 30:
            break

    result = {"prefix_unchanged": True, "old_styles": len(old), "new_styles": len(new),
              "independent_google_typeset": summarize(google),
              "same_specimen_adobe_sanity": summarize(adobe),
              "notes": "Adobe queries reuse source specimens and are not held-out accuracy.",
              "google_details": google, "adobe_details": adobe}
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if not k.endswith("_details")}, indent=2))


if __name__ == "__main__":
    main()
