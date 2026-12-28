"""Build local low-resolution shape drafts and rank font-file substitutes from atlases."""
import argparse
import csv
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import cv2
import numpy as np

CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
H, W = 24, 12


def read_atlas(directory, key):
    if not key or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in key):
        raise ValueError("Invalid atlas key")
    doc = json.loads((directory / (key + ".json")).read_text())
    gray = cv2.imread(str(directory / (key + ".g.png")), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError("Unreadable atlas")
    band = doc["band"]
    if gray.shape[0] != band["h"] or band["cap"] <= 0:
        raise ValueError("Invalid band")
    glyphs = {}
    for item in doc["glyphs"]:
        a, b = item["x0"], item["x1"]
        if 0 <= a < b <= gray.shape[1]:
            ink = 255 - gray[:, a:b]
            ys, xs = np.where(ink >= 80)
            if len(xs):
                glyphs[item["c"]] = ink[:, xs.min():xs.max() + 1]
    return doc, glyphs


def describe(doc, glyphs):
    """Keep the baseline and relative height; record width separately from shape."""
    cap = float(doc["band"]["cap"])
    baseline = float(doc["band"]["baseline"])
    shapes = np.zeros((len(CHARS), H, W), np.uint8)
    widths = np.zeros(len(CHARS), np.float32)
    for i, c in enumerate(CHARS):
        if c not in glyphs:
            continue
        ink = glyphs[c]
        # Map the common band [-1.5 cap, +0.9 cap] relative to the baseline.
        top = baseline - 1.5 * cap
        bottom = baseline + 0.9 * cap
        lo, hi = max(0, int(round(top))), min(ink.shape[0], int(round(bottom)))
        if hi <= lo:
            continue
        # Warp to a shared baseline coordinate system even for nonstandard bands.
        matrix = np.array([[W / ink.shape[1], 0, 0],
                           [0, H / (bottom - top), -top * H / (bottom - top)]], np.float32)
        shapes[i] = cv2.warpAffine(ink, matrix, (W, H), flags=cv2.INTER_AREA)
        widths[i] = ink.shape[1] / cap
    return shapes, widths


def distances(query, candidates, min_common=20, weights=None):
    """Mean per-character soft IoU distance plus relative width difference."""
    qs, qw = query
    cs, cw = candidates
    valid = (cw > 0) & (qw[None, :] > 0)
    count = valid.sum(axis=1)
    # Sum per-character overlap to give narrow punctuation/letters equal weight.
    overlap = np.minimum(cs, qs[None]).sum(axis=(2, 3), dtype=np.float32)
    union = np.maximum(cs, qs[None]).sum(axis=(2, 3), dtype=np.float32)
    iou = overlap / np.maximum(union, 1)
    width_error = np.abs(cw - qw) / np.maximum(np.maximum(cw, qw), 1e-6)
    if weights is None:
        weights = np.ones(len(CHARS), np.float32)
    weighted = valid * weights[None, :]
    score = ((1 - iou + 0.35 * width_error) * weighted).sum(axis=1) / np.maximum(weighted.sum(axis=1), 1)
    return np.where(count >= min_common, score, np.inf), count


def build_index(directory, out):
    """Only use font-file atlases as candidates. Caller verifies their licenses."""
    if out.exists():
        raise ValueError("Output already exists")
    with (directory / "index.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    meta, shapes, widths, rejected = [], [], [], 0
    for row in rows:
        if row.get("source") != "font-file" or row.get("glyph_ok") != "1":
            continue
        try:
            doc, glyphs = read_atlas(directory / "atlas", row["key"])
            s, w = describe(doc, glyphs)
            if np.count_nonzero(w) < 20:
                raise ValueError("Insufficient coverage")
        except (ValueError, OSError, KeyError, json.JSONDecodeError):
            rejected += 1
            continue
        meta.append({k: row.get(k, "") for k in ("key", "family_name", "style_name")})
        shapes.append(s)
        widths.append(w)
    if not meta:
        raise ValueError("No eligible font-file atlases")
    out.mkdir(parents=True)
    (out / "styles.json").write_text(json.dumps(meta, ensure_ascii=False))
    np.savez(out / "shapes.npz", shapes=np.stack(shapes), widths=np.stack(widths))
    return {"styles": len(meta), "rejected": rejected}


def rank(query, shapes, widths, meta, top, text=None):
    weights = None
    min_common = 20
    if text is not None:
        if not text or any(c not in CHARS and not c.isspace() for c in text):
            raise ValueError("Text must contain Latin letters or digits supported by the current atlas")
        weights = np.array([text.count(c) for c in CHARS], np.float32)
        required = weights > 0
        if not required.any() or np.any(query[1][required] <= 0):
            raise ValueError("Reference lacks one or more requested characters")
        min_common = 1
    results = []
    for start in range(0, len(meta), 128):
        stop = min(start + 128, len(meta))
        candidate_widths = widths[start:stop]
        scales = np.ones(stop - start, np.float32)
        if weights is not None:
            # Estimate a single horizontal scale from ink widths in the requested text.
            # This is provisional because atlas widths exclude kerning and side bearings.
            target = float(query[1] @ weights)
            totals = candidate_widths @ weights
            scales = np.clip(target / np.maximum(totals, 1e-6), 0.8, 1.25)
        score, count = distances(query, (shapes[start:stop], candidate_widths * scales[:, None]),
                                 min_common, weights)
        if weights is not None:
            complete = (widths[start:stop, required] > 0).all(axis=1)
            score = np.where(complete, score, np.inf)
            score += 0.1 * np.abs(np.log(scales))
            count = np.full_like(count, int(required.sum()))
        results.extend((float(s), int(n), meta[start + i], float(scales[i])) for i, (s, n) in enumerate(zip(score, count))
                       if np.isfinite(s))
    results.sort(key=lambda r: (r[0], r[2]["key"]))
    distinct, seen = [], set()
    for s, n, m, scale in results:
        family = m["family_name"].casefold()
        if family in seen:
            continue
        seen.add(family)
        fit = {"estimated_horizontal_scale": round(scale, 3)} if weights is not None else {}
        distinct.append({"distance": round(s, 5), "common_characters": n, **fit, **m})
        if len(distinct) == top:
            break
    return distinct


def draft_svg(doc, glyphs):
    """A coarse, non-installable SVG contact sheet for local inspection."""
    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    def tag(t):
        return "{" + ns + "}" + t
    chars = [c for c in CHARS if c in glyphs]
    root = ET.Element(tag("svg"), {"viewBox": f"0 0 800 {max(1, (len(chars)+9)//10)*94}"})
    ET.SubElement(root, tag("title")).text = doc.get("style_name", "Shape draft")
    for i, c in enumerate(chars):
        x, y = (i % 10) * 80, (i // 10) * 94
        ink = (glyphs[c] >= 128).astype(np.uint8) * 255
        contours, _ = cv2.findContours(ink, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        paths = []
        scale = min(0.52, 68 / ink.shape[1], 70 / ink.shape[0])
        for contour in contours:
            if cv2.contourArea(contour) < 1:
                continue
            points = cv2.approxPolyDP(contour, 1.0, True)[:, 0, :]
            if len(points) < 3:
                continue
            paths.append("M" + " L".join(f"{x+6+px*scale:.1f},{y+3+py*scale:.1f}" for px, py in points) + " Z")
        if paths:
            ET.SubElement(root, tag("path"), {"d": " ".join(paths), "fill-rule": "evenodd"})
        ET.SubElement(root, tag("text"), {"x": str(x + 6), "y": str(y + 86), "font-size": "12"}).text = c
    return ET.tostring(root, encoding="unicode")


def export_drafts(directory, out):
    """Export local reference sheets for quality-approved styles, recording omissions."""
    if out.exists():
        raise ValueError("Output already exists")
    out.mkdir(parents=True)
    with (directory / "index.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    counts = {"exported": 0, "skipped": 0}
    with (out / "manifest.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("key", "family_name", "style_name", "status"))
        for row in rows:
            try:
                if row.get("glyph_ok") != "1":
                    raise ValueError("quality")
                doc, glyphs = read_atlas(directory / "atlas", row["key"])
                if not glyphs:
                    raise ValueError("empty")
                (out / (row["key"] + ".svg")).write_text(draft_svg(doc, glyphs))
            except (ValueError, OSError, KeyError):
                counts["skipped"] += 1
                writer.writerow((row.get("key"), row.get("family_name"), row.get("style_name"), "skipped"))
                continue
            counts["exported"] += 1
            writer.writerow((row["key"], row.get("family_name"), row.get("style_name"), "exported"))
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("index")
    b.add_argument("font_file_atlases", type=Path)
    b.add_argument("output", type=Path)
    m = sub.add_parser("match")
    m.add_argument("reference_atlas", type=Path, help="Directory containing key.json and key.g.png")
    m.add_argument("key")
    m.add_argument("index", type=Path)
    m.add_argument("--top", type=int, default=10)
    m.add_argument("--text", help="Rank using the characters in this text")
    d = sub.add_parser("draft")
    d.add_argument("atlas", type=Path)
    d.add_argument("key")
    d.add_argument("output", type=Path)
    e = sub.add_parser("drafts")
    e.add_argument("atlas_dataset", type=Path)
    e.add_argument("output", type=Path)
    args = p.parse_args()
    if args.command == "index":
        print(json.dumps(build_index(args.font_file_atlases, args.output)))
    elif args.command == "drafts":
        print(json.dumps(export_drafts(args.atlas_dataset, args.output)))
    elif args.command == "draft":
        doc, glyphs = read_atlas(args.atlas, args.key)
        args.output.write_text(draft_svg(doc, glyphs))
    else:
        if args.top < 1:
            p.error("--top must be positive")
        doc, glyphs = read_atlas(args.reference_atlas, args.key)
        if not doc.get("glyph_ok"):
            p.error("Reference atlas failed glyph quality check")
        with np.load(args.index / "shapes.npz") as data:
            meta = json.loads((args.index / "styles.json").read_text())
            try:
                result = rank(describe(doc, glyphs), data["shapes"], data["widths"], meta, args.top, args.text)
            except ValueError as error:
                p.error(str(error))
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
