"""Add conservatively extracted supplemental specimens to a copy of FontID atlases.

Requires the external plate-fontid/font_id package. Source atlases are never
modified. Only single-line, H-anchored specimens with clear token gaps qualify.
"""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

import cv2
import numpy as np


def token_boxes(gray, text):
    """Return token x bounds and H baseline/height, or reject ambiguous layouts."""
    tokens = text.split()
    if len(tokens) < 3 or tokens[0] != "H" or tokens[-1] != "H":
        raise ValueError("expected H anchors")
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink = mask > 0
    occupied = np.where(ink.any(axis=0))[0]
    if not len(occupied):
        raise ValueError("empty image")
    gaps = [(int(a + 1), int(b)) for a, b in zip(occupied, occupied[1:]) if b > a + 1]
    if len(tokens) == 3:
        # The middle glyph may contain wide internal gaps, as in an ellipsis.
        # Each H anchor must occupy a continuous run of columns.
        if len(gaps) < 2:
            raise ValueError("too few token gaps")
        left, right = gaps[0], gaps[-1]
        chosen = [left, right]
    else:
        chosen = None
    gaps.sort(key=lambda pair: pair[1] - pair[0], reverse=True)
    if len(gaps) < len(tokens) - 1:
        raise ValueError("too few token gaps")
    if chosen is None:
        chosen = gaps[:len(tokens) - 1]
        if len(gaps) > len(chosen) and (chosen[-1][1] - chosen[-1][0]) < 1.25 * (gaps[len(chosen)][1] - gaps[len(chosen)][0]):
            raise ValueError("ambiguous token gaps")
    chosen.sort()
    starts = [int(occupied[0])] + [b for _, b in chosen]
    ends = [a for a, _ in chosen] + [int(occupied[-1]) + 1]
    boxes = list(zip(starts, ends))
    anchors = []
    for a, b in (boxes[0], boxes[-1]):
        ys = np.where(ink[:, a:b].any(axis=1))[0]
        anchors.append((int(ys[0]), int(ys[-1]) + 1))
    height = min(b - a for a, b in anchors)
    if height < 5 or max(abs(anchors[0][i] - anchors[1][i]) for i in (0, 1)) > 0.15 * height:
        raise ValueError("anchors are not on one baseline")
    return tokens, boxes, float(np.mean([b for _, b in anchors])), float(np.mean([b-a for a, b in anchors]))


def band_token(gray, box, baseline, cap_height, band_h, band_baseline, cap):
    a, b = box
    scale = cap / cap_height
    ys = np.where((gray[:, a:b] < 200).any(axis=1))[0]
    if not len(ys) or (ys[0] - baseline) * scale + band_baseline < 1 or (ys[-1] - baseline) * scale + band_baseline >= band_h - 1:
        raise ValueError("token exceeds atlas band")
    pad = 3
    matrix = np.array([[scale, 0, pad - a * scale],
                       [0, scale, band_baseline - baseline * scale]], dtype=np.float32)
    return cv2.warpAffine(255 - gray, matrix, (max(1, math.ceil((b-a)*scale) + 2*pad), band_h),
                          flags=cv2.INTER_LINEAR, borderValue=0)


def augment(base, dataset, output, font_id, approved=None, accept_unverified=False):
    sys.path.insert(0, str(font_id))
    from fontid.common import (BAND_H, BASELINE, CAP, Glyph, Word, load_atlas, save_atlas)

    if output.exists() or base == output or base in output.parents:
        raise ValueError("output must be a new directory outside the base")
    output.mkdir(parents=True)
    shutil.copytree(base / "atlas", output / "atlas")
    with (base / "index.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fields, index = reader.fieldnames, {row["key"]: row for row in reader}
    counts = {"styles_updated": 0, "specimens_used": 0, "specimens_rejected": 0, "no_base": 0}
    rejected = []
    candidates = []
    approvals = set()
    if approved:
        with approved.open(encoding="utf-8", newline="") as stream:
            approvals = {(r["style"], r["specimen_set"]) for r in csv.DictReader(stream)
                         if "status" not in r or r["status"] == "approved"}
    with (dataset / "specimens.csv").open(encoding="utf-8", newline="") as stream:
        from itertools import groupby
        rows = csv.DictReader(stream)
        for (slug, css), group in groupby(rows, key=lambda r: (r["slug"], r["css_family"])):
            rows_for_style = list(group)
            key = f"{slug}__{css}"
            if not all(c.isalnum() or c in "._-" for c in key) or not (base / "atlas" / f"{key}.json").is_file():
                counts["no_base"] += 1
                continue
            atlas = load_atlas(base / "atlas", key)
            glyphs = dict(atlas.glyphs)
            words = list(atlas.words)
            changed = False
            for row in rows_for_style:
                name = row["specimen_set"]
                if name == "latin":
                    continue
                try:
                    gray = cv2.imread(str(dataset / row["image_path"]), cv2.IMREAD_GRAYSCALE)
                    if gray is None:
                        raise ValueError("unreadable image")
                    tokens, boxes, baseline, height = token_boxes(gray, row["sample_text"])
                    missing = set(row.get("missing_chars") or "")
                    if "H" in missing:
                        raise ValueError("anchor excluded by CSS")
                    additions, new_words = {}, []
                    for token, box in zip(tokens[1:-1], boxes[1:-1]):
                        if any(c in missing for c in token):
                            continue
                        if name == "kerning":
                            if token not in {w.text for w in words}:
                                new_words.append(Word(token, band_token(gray, box, baseline, height, BAND_H, BASELINE, CAP), []))
                        elif len(token) == 1 and token not in glyphs:
                            additions[token] = Glyph(token, band_token(gray, box, baseline, height, BAND_H, BASELINE, CAP), None)
                    if not additions and not new_words:
                        raise ValueError("no new usable tokens")
                    accepted = accept_unverified or (key, name) in approvals
                    candidates.append((key, name, row["image_path"], "accepted" if accepted else "review"))
                    if not accepted:
                        continue
                    glyphs.update(additions)
                    words.extend(new_words)
                    counts["specimens_used"] += 1
                    changed = True
                except (ValueError, OSError) as error:
                    counts["specimens_rejected"] += 1
                    rejected.append((key, name, str(error)))
            if changed:
                # Publish each atlas only after all three files have been written.
                with tempfile.TemporaryDirectory(dir=output) as temporary:
                    tmp = Path(temporary)
                    save_atlas(tmp, key, list(glyphs.values()), words, atlas.track, atlas.space,
                               atlas.glyph_ok, atlas.meta)
                    doc_path = tmp / f"{key}.json"
                    doc = json.loads(doc_path.read_text(encoding="utf-8"))
                    doc["look"] = atlas.meta.get("look", "")
                    doc["supplemental_specimens"] = True
                    doc_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                    for suffix in (".json", ".g.png", ".w.png"):
                        os.replace(tmp / (key + suffix), output / "atlas" / (key + suffix))
                if key in index:
                    index[key]["n_glyphs"] = str(len(glyphs))
                    index[key]["n_words"] = str(len(words))
                counts["styles_updated"] += 1
    with (output / "index.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(index.values())
    with (output / "specimen-review.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("style", "specimen_set", "reason"))
        writer.writerows(rejected)
    with (output / "specimen-candidates.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("style", "specimen_set", "image_path", "status"))
        writer.writerows(candidates)
    (output / "specimen-summary.json").write_text(json.dumps(counts, indent=2) + "\n")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "dataset", "out", "font-id"):
        parser.add_argument("--" + name, type=lambda p: Path(p).expanduser().resolve(), required=True)
    parser.add_argument("--approved", type=Path,
                        help="CSV with style and specimen_set; if status exists, only 'approved' rows are used")
    parser.add_argument("--accept-unverified", action="store_true",
                        help="Include candidates without manual review; CSS ranges cannot verify glyphs")
    args = parser.parse_args()
    print(json.dumps(augment(args.base, args.dataset, args.out, args.font_id,
                             args.approved, args.accept_unverified), indent=2))


if __name__ == "__main__":
    main()
