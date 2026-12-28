"""Evaluate text conditioned retrieval on the available annotated wordmarks."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.adaptive_retrieval import select
from scripts.bench_typographic_space import compose
from scripts.compact_glyph_space import decode
from scripts.font_shape_finder import CHARS, read_atlas


def tight(ink):
    y, x = np.where(ink >= 128)
    return ink[y.min():y.max()+1, x.min():x.max()+1] if len(x) else None


def read_crop(path):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        gray = np.asarray(Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("L"))
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    if np.median(border) < 128:
        gray = 255-gray
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    crop = tight(ink)
    if crop is None:
        raise ValueError("Empty crop")
    return crop


def normalize_height(ink, height=64):
    ink = tight(ink)
    if ink is None:
        return None
    return cv2.resize(ink, (max(1, round(ink.shape[1]*height/ink.shape[0])), height),
                      interpolation=cv2.INTER_AREA)


def fit_score(query, candidate):
    """Fit height and bounded width, then compare ink at a common origin."""
    candidate = normalize_height(candidate)
    if candidate is None:
        return 0., 1.
    scale = float(np.clip(query.shape[1] / candidate.shape[1], .8, 1.25))
    candidate = stretch_height(candidate, max(1, round(candidate.shape[1]*scale)))
    width = max(query.shape[1], candidate.shape[1])
    a = np.zeros((query.shape[0], width), bool)
    b = np.zeros_like(a)
    a[:, :query.shape[1]] = query >= 128
    b[:, :candidate.shape[1]] = candidate >= 128
    return float((a & b).sum() / max(1, (a | b).sum())), scale


def stretch_height(image, width):
    return cv2.resize(image, (width, image.shape[0]), interpolation=cv2.INTER_LINEAR)


def coarse_word(masks, widths, text, height, width):
    """Compose a word from the quantized glyph index for retrieval."""
    cursor, pieces = 0., []
    for pos, ch in enumerate(text):
        if ch.isspace():
            cursor += 20
            continue
        if ch not in CHARS or widths[CHARS.index(ch)] <= 0:
            return None
        i = CHARS.index(ch)
        w = max(1, round(float(widths[i])*50))
        glyph = (masks[i].reshape(height, width)*17).astype(np.uint8)
        glyph = cv2.resize(glyph, (w, 120), interpolation=cv2.INTER_LINEAR)
        pieces.append((round(cursor), glyph))
        cursor += w + (4 if pos+1 < len(text) and not text[pos+1].isspace() else 0)
    if not pieces:
        return None
    image = np.zeros((128, max(x+g.shape[1] for x, g in pieces)), np.uint8)
    for x, glyph in pieces:
        image[9:128, x:x+glyph.shape[1]] = np.maximum(image[9:128, x:x+glyph.shape[1]], glyph[:119])
    return image


def evaluate(manifest, atlas, index, policy):
    entries = json.loads(manifest.read_text())["cases"]
    meta = json.loads((index / "styles.json").read_text())
    schema = json.loads((index / "schema.json").read_text())
    with np.load(index / "glyphs.npz") as data:
        masks, widths = decode(data["packed"]), data["widths"]
    families = [r["family_name"].casefold() for r in meta]
    policy = json.loads(policy.read_text())
    cases, omitted = [], []
    for entry in entries:
        text = entry["text"]
        if any(c not in CHARS and not c.isspace() for c in text):
            omitted.append({"text": text, "reason": "Punctuation absent from the Latin glyph index"})
            continue
        image = read_crop(Path(entry["image"]))
        query = normalize_height(image)
        retrieval = np.full(len(meta), -np.inf)
        for j in range(len(meta)):
            word = coarse_word(masks[j], widths[j], text, schema["height"], schema["width"])
            if word is not None:
                retrieval[j] = fit_score(query, word)[0]
        ranking = np.argsort(-retrieval, kind="stable")
        ranking = ranking[np.isfinite(retrieval[ranking])]
        scores = np.full(len(meta), -np.inf)
        tracking = np.zeros(len(meta))
        for j in ranking:
            doc, glyphs = read_atlas(atlas, meta[j]["key"])
            for delta in (-.04, 0., .04):
                adjusted = {**doc, "track": float(doc.get("track") or 4) + delta*float(doc["band"]["cap"])}
                word = compose(adjusted, glyphs, text)
                if word is None:
                    continue
                score, _ = fit_score(query, word)
                if score > scores[j]:
                    scores[j], tracking[j] = score, delta
        valid = ranking[np.isfinite(scores[ranking])]
        if not len(valid):
            omitted.append({"text": text, "reason": "No candidate supports the text"})
            continue
        def summarize(ids, scores=scores, tracking=tracking):
            order = sorted((int(j) for j in ids if np.isfinite(scores[j])), key=lambda j: (-scores[j], j))
            seen, result = set(), []
            for j in order:
                if families[j] in seen:
                    continue
                seen.add(families[j])
                result.append({"key": meta[j]["key"], "family": meta[j]["family_name"],
                               "style": meta[j]["style_name"], "fit": float(scores[j]),
                               "tracking_delta": float(tracking[j])})
                if len(result) == 3:
                    break
            return result
        full = summarize(valid)
        methods = {str(k): {"scored": min(k, len(valid)), "alternatives": summarize(valid[:k])}
                   for k in (50, 200, 500)}
        adaptive, info = select(valid, families, lambda ids, scores=scores: scores[ids], policy)
        methods["adaptive"] = {"scored": info["scored"], "alternatives": summarize([i for i, _ in adaptive])}
        for method in methods.values():
            method["top1_agreement"] = method["alternatives"][0]["key"] == full[0]["key"]
        cases.append({"text": text, "image": entry["image"], "exhaustive": full, "methods": methods})
    return {"cases": cases, "omitted": omitted,
            "notes": "Known transcriptions and prepared crops. Full catalog atlas fitting uses a tracking grid. "
                     "The synthetic policy is applied without real crop calibration. No original font identities "
                     "or rewrite ground truth are available. Agreement measures search retention only."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "atlas", "index", "policy", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    report = evaluate(args.manifest, args.atlas, args.index, args.policy)
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps({"cases": len(report["cases"]), "omitted": report["omitted"],
                      "agreement": {m: float(np.mean([c["methods"][m]["top1_agreement"] for c in report["cases"]]))
                                    for m in ("50", "200", "500", "adaptive")}}, indent=2))


if __name__ == "__main__":
    main()
