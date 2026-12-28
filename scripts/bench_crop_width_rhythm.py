"""Compare width-rhythm and glyph shortlists on annotated wordmark crops.

The crop is the visual target. Widths come from separated components or a
conservative projection alignment. Unsupported lettering uses glyph fallback.
"""
import argparse
import json
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.bench_real_adaptive import (
    coarse_word,
    fit_score,
    normalize_height,
    read_crop,
    tight,
)
from scripts.bench_typographic_space import compose
from scripts.compact_glyph_space import decode
from scripts.font_shape_finder import CHARS, read_atlas

CONDITIONS = ("clean", "jpeg35", "half", "quarter", "blur")


def glyph_transcription(text):
    """Remove punctuation absent from the atlas, rejecting other unsupported characters."""
    cleaned = "".join(char for char in text if not unicodedata.category(char).startswith("P"))
    cleaned = " ".join(cleaned.split())
    if not cleaned or any(char not in CHARS and not char.isspace() for char in cleaned):
        return None
    return cleaned


def degrade_ink(image, condition):
    """Apply a repeatable raster degradation before thresholding."""
    if condition == "clean":
        return image.copy()
    if condition == "blur":
        return cv2.GaussianBlur(image, (5, 5), 1.2)
    if condition == "jpeg35":
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 35])
        if not ok:
            raise ValueError("JPEG encoding failed")
        return cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)
    if condition in ("half", "quarter"):
        scale = 0.5 if condition == "half" else 0.25
        height, width = image.shape
        small = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))),
                           interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)
    raise ValueError(f"Unknown condition: {condition}")


def read_stressed_crop(path, condition):
    """Degrade the grayscale crop before extracting its ink mask."""
    if condition == "clean":
        return read_crop(path)
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        gray = np.asarray(Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("L"))
    gray = degrade_ink(gray, condition)
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    if np.median(border) < 128:
        gray = 255 - gray
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    return tight(ink)


def component_widths(image, text):
    """Return normalized ink widths when every text character is separable."""
    chars = [char for char in text if not char.isspace()]
    if not chars or any(char not in CHARS for char in chars):
        return None, "transcription contains unsupported punctuation or characters"
    count, _, stats, _ = cv2.connectedComponentsWithStats((image >= 128).astype(np.uint8), 8)
    del count
    boxes = sorted((tuple(map(int, row)) for row in stats[1:] if row[4] >= 3), key=lambda row: row[0])
    if len(boxes) != len(chars):
        return None, f"found {len(boxes)} ink components for {len(chars)} letters"
    cap_height = float(np.median([box[3] for box in boxes]))
    if cap_height <= 0:
        return None, "could not estimate letter height"
    return np.asarray([box[2] / cap_height for box in boxes], dtype=np.float32), None


def aligned_widths(image, text, font_widths):
    """Align ink columns to the transcription and return widths for Latin glyphs.

    Dynamic programming balances expected character widths with the ink crossed
    at each boundary. Spaces and punctuation participate in alignment and are
    excluded from the returned width measurements.
    """
    if not glyph_transcription(text) or not any(c in CHARS for c in text):
        return None, "unsupported transcription"
    if any(c not in CHARS and not c.isspace() and not unicodedata.category(c).startswith("P") for c in text):
        return None, "unsupported transcription"
    text = " ".join(text.split())
    height, width = image.shape
    if width < len(text) or height < 2:
        return None, "crop is too small for alignment"
    # Limit the search width while retaining the original height for ink costs.
    if width > 700:
        image = cv2.resize(image, (700, height), interpolation=cv2.INTER_AREA)
    ink = image >= 128
    projection = ink.sum(axis=0).astype(np.float64) / height
    width = len(projection)
    if not projection.any():
        return None, "no ink for alignment"
    priors = []
    for char in text:
        if char in CHARS:
            values = font_widths[:, CHARS.index(char)]
            values = values[values > 0]
            if not len(values):
                return None, "character absent from width index"
            priors.append(float(np.median(values)) + 0.07)
        elif char.isspace():
            priors.append(0.45)
        else:
            priors.append(0.20)
    expected = np.asarray(priors) * width / sum(priors)
    mass = np.r_[0., np.cumsum(projection)]
    boundary = np.zeros(width + 1)
    boundary[1:width] = np.minimum(projection[:-1], projection[1:])
    previous = np.full(width + 1, np.inf)
    previous[0] = 0.
    back = []
    for char, target in zip(text, expected):
        current = np.full(width + 1, np.inf)
        parent = np.full(width + 1, -1, dtype=np.int32)
        for start in np.flatnonzero(np.isfinite(previous)):
            low = max(1, round(target * 0.35))
            high = max(low, round(target * 2.2))
            ends = np.arange(start + low, min(width, start + high) + 1)
            if not len(ends):
                continue
            lengths = ends - start
            ink_mass = mass[ends] - mass[start]
            cost = ((lengths / target - 1) / 0.5) ** 2
            if char.isspace():
                cost += 12 * ink_mass / lengths
            else:
                cost = np.where(ink_mass > 0, cost, np.inf)
            cost += previous[start] + 6 * boundary[ends]
            better = cost < current[ends]
            current[ends[better]] = cost[better]
            parent[ends[better]] = start
        previous = current
        back.append(parent)
    if not np.isfinite(previous[width]):
        return None, "no feasible alignment"
    end = width
    segments = []
    for char, parent in zip(reversed(text), reversed(back)):
        start = int(parent[end])
        if start < 0:
            return None, "incomplete alignment"
        if char in CHARS:
            occupied = np.flatnonzero(projection[start:end])
            if not len(occupied):
                return None, "empty aligned letter"
            segments.append(float(occupied[-1] - occupied[0] + 1))
        end = start
    # Large width errors or many cuts through ink make the alignment unreliable.
    if previous[width] / len(text) > 0.65:
        return None, "alignment cost too high"
    return np.asarray(segments[::-1], dtype=np.float32), None


def width_rhythm_scores(candidate_widths, text, observed_widths):
    """Score normalized per-letter ink widths; lower is a closer rhythm."""
    chars = [char for char in text if not char.isspace()]
    indices = np.asarray([CHARS.index(char) for char in chars], dtype=np.intp)
    selected = candidate_widths[:, indices]
    valid = (selected > 0).all(axis=1)
    observed = np.asarray(observed_widths, dtype=np.float32)
    observed = observed / max(float(observed.mean()), 1e-8)
    normalized = selected / np.maximum(selected.mean(axis=1, keepdims=True), 1e-8)
    scores = np.mean(np.abs(normalized - observed[None, :]), axis=1)
    return np.where(valid, scores, np.inf)


def merge_shortlists(glyph_order, width_order, glyph_top=500, width_top=2500):
    """Stable union of glyph and width-rhythm style rankings."""
    result = []
    seen = set()
    for index in list(glyph_order[:glyph_top]) + list(width_order[:width_top]):
        index = int(index)
        if index not in seen:
            seen.add(index)
            result.append(index)
    return result


def _ranked_atlas_fits(indices, metadata, atlas, query, text, tracking):
    scores = []
    for index in indices:
        row = metadata[int(index)]
        try:
            document, glyphs = read_atlas(atlas, row["key"])
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            continue
        best = 0.0
        best_tracking = 0.0
        for delta in tracking:
            adjusted = {
                **document,
                "track": float(document.get("track") or 4) + delta * float(document["band"]["cap"]),
            }
            candidate = compose(adjusted, glyphs, text)
            if candidate is None:
                continue
            score, _ = fit_score(query, candidate)
            if score > best:
                best, best_tracking = score, float(delta)
        if best:
            scores.append({"index": int(index), "key": row["key"], "family": row["family_name"],
                           "style": row["style_name"], "fit": float(best),
                           "tracking_delta": best_tracking})
    scores.sort(key=lambda row: (-row["fit"], row["index"]))
    distinct, families = [], set()
    for row in scores:
        family = row["family"].casefold()
        if family in families:
            continue
        families.add(family)
        distinct.append(row)
        if len(distinct) == 3:
            break
    return {"scored": len(indices), "top": distinct}


def _clean_winner_fit(result, metadata, atlas, clean_query, text, tracking):
    """Measure the selected style against the clean crop with tracking refitted."""
    if not result["top"]:
        return None
    winner = result["top"][0]
    fitted = _ranked_atlas_fits([winner["index"]], metadata, atlas, clean_query, text, tracking)
    return fitted["top"][0]["fit"] if fitted["top"] else None


def evaluate(manifest, atlas, index, glyph_top=500, width_top=2500,
             tracking=(-0.04, 0.0, 0.04), conditions=("clean",), align=False):
    entries = json.loads(manifest.read_text())["cases"]
    metadata = json.loads((index / "styles.json").read_text())
    schema = json.loads((index / "schema.json").read_text())
    with np.load(index / "glyphs.npz") as data:
        masks, widths = decode(data["packed"]), data["widths"]
    cases, omitted = [], []
    for entry in entries:
        text = entry["text"]
        image = read_crop(Path(entry["image"]))
        glyph_text = glyph_transcription(text)
        if glyph_text is None:
            omitted.append({"text": text, "image": entry["image"],
                            "reason": "transcription has no supported glyph rendering"})
            continue
        clean_query = normalize_height(image)
        for condition in conditions:
            stressed = image if condition == "clean" else read_stressed_crop(Path(entry["image"]), condition)
            query = normalize_height(stressed) if stressed is not None else None
            if query is None:
                omitted.append({"text": text, "image": entry["image"], "condition": condition,
                                "reason": "no ink remains after degradation"})
                continue
            observed, reason = component_widths(stressed, text)
            mode = "combined" if observed is not None else "glyph_fallback"
            alignment_reason = None
            if observed is None and align:
                observed, alignment_reason = aligned_widths(stressed, text, widths)
                if observed is not None:
                    mode = "aligned_combined"
                    reason = None
            glyph_scores = np.full(len(metadata), -np.inf, dtype=np.float32)
            for i in range(len(metadata)):
                word = coarse_word(masks[i], widths[i], glyph_text, schema["height"], schema["width"])
                if word is not None:
                    glyph_scores[i] = fit_score(query, word)[0]
            glyph_order = np.argsort(-glyph_scores, kind="stable")
            ranked_glyph_ids = [int(i) for i in glyph_order if np.isfinite(glyph_scores[i])]
            glyph_ids = ranked_glyph_ids[:glyph_top]
            glyph_result = _ranked_atlas_fits(glyph_ids, metadata, atlas, query, glyph_text, tracking)
            combined_result = glyph_result
            width_ranks = {}
            if observed is not None:
                rhythm_scores = width_rhythm_scores(widths, glyph_text, observed)
                width_order = np.argsort(rhythm_scores, kind="stable")
                width_ids = [int(i) for i in width_order if np.isfinite(rhythm_scores[i])][:width_top]
                combined_ids = merge_shortlists(glyph_ids, width_ids, glyph_top, width_top)
                combined_result = _ranked_atlas_fits(combined_ids, metadata, atlas, query, glyph_text, tracking)
                width_ranks = {
                    row["family"]: int(np.flatnonzero(width_order == row["index"])[0]) + 1
                    for row in combined_result["top"]
                }
            equal_cost = (glyph_result if combined_result is glyph_result else
                          _ranked_atlas_fits(ranked_glyph_ids[:combined_result["scored"]], metadata,
                                             atlas, query, glyph_text, tracking))
            cases.append({
                "text": text, "glyph_text": glyph_text, "image": entry["image"], "condition": condition,
                "mode": mode,
                "width_unavailable_reason": reason,
                "alignment_failure": alignment_reason,
                "component_widths_over_median_height": observed.tolist() if observed is not None else None,
                "glyph_only": glyph_result, "combined": combined_result, "glyph_equal_cost": equal_cost,
                "selected_clean_fit": {
                    "glyph_only": _clean_winner_fit(glyph_result, metadata, atlas, clean_query, glyph_text, tracking),
                    "combined": _clean_winner_fit(combined_result, metadata, atlas, clean_query, glyph_text, tracking),
                    "glyph_equal_cost": _clean_winner_fit(equal_cost, metadata, atlas, clean_query, glyph_text, tracking),
                },
                "width_rank_of_combined_winner": width_ranks,
            })
    return {
        "method": "union of coarse glyph-shape and segmented crop width-rhythm retrieval",
        "glyph_top": glyph_top,
        "width_top": width_top,
        "tracking_grid": list(tracking),
        "conditions": list(conditions),
        "projection_alignment": align,
        "cases": cases,
        "omitted": omitted,
        "notes": "Width rhythm requires one connected component per letter. Glyph fallback removes unsupported "
                 "punctuation from the candidate transcription while retaining the crop's ink. Stress conditions "
                 "are applied to grayscale crops before thresholding and approximate image degradation.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("atlas", type=Path)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--glyph-top", type=int, default=500)
    parser.add_argument("--width-top", type=int, default=2500)
    parser.add_argument("--conditions", nargs="+", choices=CONDITIONS, default=["clean"])
    parser.add_argument("--align", action="store_true", help="Try projection alignment when components do not match")
    args = parser.parse_args()
    report = evaluate(args.manifest, args.atlas, args.index, args.glyph_top, args.width_top,
                      conditions=args.conditions, align=args.align)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"evaluated": len(report["cases"]), "omitted": report["omitted"],
                      "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
