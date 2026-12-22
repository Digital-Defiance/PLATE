"""Compare FontID and glyph reranking on local words against the full index.

Run in the separate FontID training environment (torch and onnxruntime).
No fonts, atlases, or model weights are copied to the report.
"""
import argparse
import collections
import csv
import functools
import io
import json
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .train_glyph_reranker import Encoder, normalize_glyph, tensor
else:
    from train_glyph_reranker import Encoder, normalize_glyph, tensor

ROOT = Path(__file__).resolve().parents[1]


def norm(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def columns(mask):
    edges = np.diff(np.r_[False, mask.any(axis=0), False].astype(np.int8))
    return list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0]))


def split_line(gray, text):
    """Return aligned glyphs only when projection agrees with the transcription."""
    if gray.ndim != 2 or min(gray.shape) < 3:
        return None
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.median(border) > 127:
        mask = 255 - mask
    spans = columns(mask > 0)
    chars = [c for c in text if c.isalnum()]
    if len(spans) != len(chars):
        return None
    parts = []
    for c, (left, right) in zip(chars, spans):
        crop = mask[:, left:right]
        ys = np.flatnonzero(crop.any(axis=1))
        if not len(ys):
            return None
        parts.append((c, normalize_glyph(crop[ys[0]:ys[-1]+1])))
    return parts


def render_word(path, text, size=64):
    font = ImageFont.truetype(str(path), size)
    box = font.getbbox(text)
    if not box or box[2] <= box[0] or box[3] <= box[1]:
        return None
    image = Image.new("L", (box[2]-box[0]+20, box[3]-box[1]+20), 255)
    ImageDraw.Draw(image).text((10-box[0], 10-box[1]), text, font=font, fill=0)
    return image


def degrade_word(image, rng):
    image = image.resize((max(8, round(image.width*.75)), max(8, round(image.height*.75))),
                         Image.Resampling.LANCZOS).resize(image.size, Image.Resampling.BICUBIC)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=int(rng.integers(55, 91)))
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return np.asarray(decoded.convert("L")).copy()


def reorder(scores, glyph_scores):
    """Reorder only atlas-covered slots in a fixed FontID shortlist."""
    eligible = [i for i, value in enumerate(glyph_scores) if value is not None]
    glyph_order = sorted(eligible, key=lambda i: (-glyph_scores[i], i))
    rank = {i: r for r, i in enumerate(glyph_order)}
    position = {i: r for r, i in enumerate(eligible)}
    combined_order = sorted(eligible, key=lambda i: (position[i] + rank[i], position[i]))

    def replace(order):
        result = list(range(len(scores)))
        for slot, item in zip(eligible, order):
            result[slot] = item
        return result

    return replace(glyph_order), replace(combined_order)


def atlas_map(index, directories):
    lookup = {}
    for directory in directories:
        with (directory / "index.csv").open(newline="") as f:
            for row in csv.DictReader(f):
                if row.get("glyph_ok") == "1":
                    lookup.setdefault((norm(row["family_name"]), norm(row["style_name"])),
                                      (directory / "atlas", row["key"]))
    return [lookup.get((norm(s["family_name"]), norm(s["style_name"]))) for s in index]


@functools.lru_cache(maxsize=256)
def raw_atlas(directory, key):
    meta = json.loads((directory / (key + ".json")).read_text())
    image = cv2.imread(str(directory / (key + ".g.png")), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return {}, None
    return meta, 255 - image


@functools.lru_cache(maxsize=256)
def load_atlas(directory, key):
    meta, ink = raw_atlas(directory, key)
    if ink is None:
        return {}
    result = {}
    for item in meta["glyphs"]:
        crop = ink[:, item["x0"]:item["x1"]]
        ys, xs = np.where(crop > 32)
        if len(xs):
            result[item["c"]] = normalize_glyph(crop[ys.min():ys.max()+1, xs.min():xs.max()+1])
    return result


def atlas_word(meta, ink, text):
    """Approximate typesetting from stored glyphs and median gaps."""
    if ink is None:
        return None
    glyphs = {g["c"]: g for g in meta["glyphs"]}
    if any(c not in glyphs and c != " " for c in text):
        return None
    x, placements = 0.0, []
    for c in text:
        if c == " ":
            x += max(1, meta["space"])
            continue
        g = glyphs[c]
        piece = ink[:, g["x0"]:g["x1"]]
        placements.append((round(x), piece))
        x += piece.shape[1] + (g["gap"] if g["gap"] is not None else meta["track"])
    if not placements:
        return None
    width = max(left + piece.shape[1] for left, piece in placements)
    result = np.zeros((ink.shape[0], width), np.uint8)
    for left, piece in placements:
        if left < 0:
            return None
        view = result[:, left:left + piece.shape[1]]
        np.maximum(view, piece, out=view)
    return result


def word_fidelity(gray, rendered):
    """Measure fitted ink overlap and aspect error for an atlas typesetting."""
    if rendered is None:
        return None
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    _, source = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.median(border) > 127:
        source = 255 - source

    def bounds(mask):
        ys, xs = np.where(mask > 127)
        return mask[ys.min():ys.max()+1, xs.min():xs.max()+1] if len(xs) else None

    source, rendered = bounds(source), bounds(rendered)
    if source is None or rendered is None:
        return None
    sh, sw = source.shape
    rh, rw = rendered.shape
    fitted = cv2.resize(rendered, (sw, sh), interpolation=cv2.INTER_LINEAR) > 127
    target = source > 127
    union = np.count_nonzero(fitted | target)
    return {"ink_iou": float(np.count_nonzero(fitted & target) / max(1, union)),
            "aspect_error": float(abs(np.log((rw / rh) / (sw / sh))))}


def unique_families(order, styles):
    seen, result = set(), []
    for i in order:
        name = norm(styles[i]["family_name"])
        if name not in seen:
            seen.add(name)
            result.append(i)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--atlas-dir", type=Path, action="append", required=True,
                        help="Directory containing index.csv and atlas/")
    parser.add_argument("--fontid-root", type=Path, required=True)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--wavestead", type=Path)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--shortlist", type=int, default=30)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.limit < 1 or args.shortlist < 5:
        parser.error("limit must be positive and shortlist at least five")
    sys.path.insert(0, str(args.fontid_root))
    from fontid.render import font_labels
    from fontid.synth import query_windows, to_tensor_array

    torch.set_num_threads(4)
    info = json.loads((args.index / "index.json").read_text())
    styles = info["styles"]
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    atlases = atlas_map(styles, args.atlas_dir)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])
    model = Encoder()
    model.load_state_dict(torch.load(args.pilot / "encoder.pt", map_location="cpu", weights_only=True))
    model.eval()
    train = set(json.loads((args.pilot / "results.json").read_text())["train_families"])

    # Choose real font files whose families were excluded from pilot training.
    by_family = collections.defaultdict(list)
    for i, style in enumerate(styles):
        by_family[norm(style["family_name"])].append(i)
    folders = sorted(args.fonts.iterdir())
    rng = np.random.default_rng(42)
    rng.shuffle(folders)
    queries = []
    used = set()
    for folder in folders:
        if len(queries) >= args.limit or not folder.is_dir() or folder.name in train:
            continue
        files = sorted(p for p in folder.glob("*") if p.suffix.lower() in (".ttf", ".otf") and "italic" not in p.name.lower())
        for path in sorted(files, key=lambda p: ("regular" not in p.name.lower(), p.name)):
            try:
                labels, cmap = font_labels(path)
                family = norm(labels["family_name"])
                matches = by_family.get(family, [])
                if not matches or family in used:
                    continue
                # A variable file's default face is usually Regular.
                expected = norm(labels["style_name"])
                exact = [i for i in matches if norm(styles[i]["style_name"]) == expected]
                if not exact:
                    continue
                text = ("RESEARCH", "LIBRARY", "Design", "Vector")[len(queries) % 4]
                if not all(ord(c) in cmap for c in text):
                    continue
                image = render_word(path, text)
                if image is None:
                    continue
                gray = degrade_word(image, rng)
                queries.append((folder.name, text, gray, exact[0]))
                used.add(family)
                break
            except (OSError, ValueError, KeyError):
                continue

    real = [
        ("research-force-heading", ROOT / "samples/fixtures/research_force_logo.jpeg", (40, 930, 1110, 1025), "RESEARCH FORCE"),
        ("research-force-tagline", ROOT / "samples/fixtures/research_force_logo.jpeg", (165, 1060, 980, 1105), "INDEPENDENT RESEARCH. ON THE RECORD."),
        ("lantern", ROOT / "samples/fixtures/lantern_voting/source.jpeg", (220, 825, 805, 900), "VOTING LIBRARY"),
    ]
    if args.wavestead:
        real.append(("wavestead", args.wavestead, (710, 245, 2110, 490), "Wavestead"))
    for name, path, box, text in real:
        with Image.open(path) as im:
            rgba = im.convert("RGBA")
            white = Image.new("RGBA", rgba.size, "white")
            gray = np.asarray(Image.alpha_composite(white, rgba).convert("L").crop(box)).copy()
        queries.append((name, text, gray, None))

    rows = []
    start = time.perf_counter()
    with torch.no_grad():
        for name, text, gray, truth in queries:
            border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
            light = 255 - gray if np.median(border) < 128 else gray
            windows = query_windows(light, info["input_h"], info["input_w"])
            v = session.run(["embedding"], {"image": to_tensor_array(windows)})[0].mean(0)
            v /= max(float(np.linalg.norm(v)), 1e-12)
            scores = np.einsum("nd,d->n", vectors, v)
            if not np.isfinite(scores).all():
                raise ValueError("Non-finite retrieval scores")
            shortlist = np.argsort(-scores)[:args.shortlist].tolist()
            parts = split_line(gray, text)
            glyph_scores = [None] * len(shortlist)
            if parts:
                query_vec = model(tensor([ink for _, ink in parts], "cpu"))
                for j, i in enumerate(shortlist):
                    location = atlases[i]
                    if not location:
                        continue
                    atlas = load_atlas(*location)
                    if any(c not in atlas for c, _ in parts):
                        continue
                    ref = model(tensor([atlas[c] for c, _ in parts], "cpu"))
                    glyph_scores[j] = float((query_vec * ref).sum(1).mean())
            glyph_order, combined = reorder(shortlist, glyph_scores)
            orders = {"fontid": shortlist, "glyph": [shortlist[j] for j in glyph_order],
                      "combined": [shortlist[j] for j in combined]}
            ranks = {}
            suggestions = {}
            fidelity = {}
            for method, order in orders.items():
                families = unique_families(order, styles)
                suggestions[method] = [styles[i]["family_name"] for i in families[:5]]
                location = atlases[order[0]]
                if location:
                    meta, ink = raw_atlas(*location)
                    fidelity[method] = word_fidelity(gray, atlas_word(meta, ink, text))
                else:
                    fidelity[method] = None
                ranks[method] = (next((r+1 for r, i in enumerate(families)
                                       if norm(styles[i]["family_name"]) == norm(styles[truth]["family_name"])), None)
                                 if truth is not None else None)
            rows.append({"name": name, "text": text, "labeled": truth is not None,
                         "split": parts is not None, "atlas_candidates": sum(x is not None for x in glyph_scores),
                         "ranks": ranks, "suggestions": suggestions, "word_fidelity": fidelity})
    labeled = [r for r in rows if r["labeled"]]
    summary = {}
    for method in ("fontid", "glyph", "combined"):
        summary[method] = {f"top{k}": sum(r["ranks"][method] is not None and r["ranks"][method] <= k for r in labeled)
                           for k in (1, 5)}
    active = [r for r in labeled if r["split"] and r["atlas_candidates"] > 0]
    active_counts = {method: {f"top{k}": sum(r["ranks"][method] is not None and r["ranks"][method] <= k
                                           for r in active) for k in (1, 5)}
                     for method in summary}
    paired_changes = {}
    for method in ("glyph", "combined"):
        paired_changes[method] = {}
        for k in (1, 5):
            hit = lambda r, m: r["ranks"][m] is not None and r["ranks"][m] <= k
            paired_changes[method][f"top{k}"] = {
                "wins": sum(not hit(r, "fontid") and hit(r, method) for r in labeled),
                "losses": sum(hit(r, "fontid") and not hit(r, method) for r in labeled)}
    paired = [r for r in labeled if all(r["word_fidelity"].values())]
    fidelity_summary = {method: {metric: float(np.mean([r["word_fidelity"][method][metric] for r in paired]))
                                 for metric in ("ink_iou", "aspect_error")}
                        for method in summary} if paired else {}
    result = {"styles": len(styles), "mapped_atlases": sum(a is not None for a in atlases),
              "shortlist": args.shortlist, "labeled_queries": len(labeled),
              "labeled_split": sum(r["split"] for r in labeled), "counts": summary,
              "active_queries": len(active), "active_counts": active_counts,
              "paired_changes_vs_fontid": paired_changes,
              "paired_word_fidelity_queries": len(paired), "paired_word_fidelity": fidelity_summary,
              "seconds": time.perf_counter()-start, "rows": rows,
              "scope": "Family ranks within the retrieved shortlist; uncovered slots stay fixed. Word fidelity uses approximate atlas spacing and a bounding-box fit. Real logos are unlabeled."}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
