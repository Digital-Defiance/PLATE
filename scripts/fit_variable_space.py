"""Fit supported variable font axes to a typographic descriptor."""
import argparse
import json
import random
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.optimize import minimize

from scripts.font_shape_finder import CHARS, read_atlas
from scripts.typographic_space import describe, distances


def table_data(path, wanted):
    data = Path(path).read_bytes()
    if len(data) < 12 or data[:4] == b"ttcf":
        raise ValueError("Expected a single OpenType font")
    count = struct.unpack_from(">H", data, 4)[0]
    if 12 + 16*count > len(data):
        raise ValueError("Invalid font directory")
    for i in range(count):
        tag, _, start, length = struct.unpack_from(">4sIII", data, 12 + 16*i)
        if tag == wanted:
            if start + length > len(data):
                raise ValueError("Invalid font table")
            return data[start:start+length]
    return b""


def latin_coverage(path):
    """Read Unicode cmap formats 4 and 12 to exclude missing glyphs."""
    data = table_data(path, b"cmap")
    if len(data) < 4:
        return set()
    count = struct.unpack_from(">H", data, 2)[0]
    found = set()
    try:
        for i in range(count):
            platform, encoding, off = struct.unpack_from(">HHI", data, 4+8*i)
            if platform != 0 and not (platform == 3 and encoding in (1, 10)):
                continue
            fmt = struct.unpack_from(">H", data, off)[0]
            if fmt == 12:
                groups = struct.unpack_from(">I", data, off+12)[0]
                for j in range(groups):
                    start, end, glyph = struct.unpack_from(">III", data, off+16+12*j)
                    found.update(c for c in CHARS if start <= ord(c) <= end and glyph+ord(c)-start != 0)
            elif fmt == 4:
                segments = struct.unpack_from(">H", data, off+6)[0] // 2
                end_pos = off+14
                start_pos = end_pos+2*segments+2
                delta_pos = start_pos+2*segments
                range_pos = delta_pos+2*segments
                for j in range(segments):
                    end = struct.unpack_from(">H", data, end_pos+2*j)[0]
                    start = struct.unpack_from(">H", data, start_pos+2*j)[0]
                    delta = struct.unpack_from(">h", data, delta_pos+2*j)[0]
                    ro = struct.unpack_from(">H", data, range_pos+2*j)[0]
                    for c in CHARS:
                        code = ord(c)
                        if start <= code <= end:
                            glyph = ((code+delta) & 65535) if not ro else struct.unpack_from(
                                ">H", data, range_pos+2*j+ro+2*(code-start))[0]
                            if ro and glyph:
                                glyph = (glyph+delta) & 65535
                            if glyph:
                                found.add(c)
    except struct.error as error:
        raise ValueError("Invalid cmap") from error
    return found


def axes(path):
    """Read fvar axis tags and bounds in FreeType axis order."""
    data = table_data(path, b"fvar")
    if not data:
        return []
    if len(data) < 16:
        raise ValueError("Invalid fvar table")
    _, _, offset, _, count, size, _, _ = struct.unpack_from(">8H", data)
    if size < 20 or offset + count*size > len(data):
        raise ValueError("Invalid axis records")
    result = []
    for j in range(count):
        name, lo, default, hi = struct.unpack_from(">4siii", data, offset + j*size)
        if not lo <= default <= hi:
            raise ValueError("Invalid axis bounds")
        result.append((name.decode("ascii"), lo/65536, default/65536, hi/65536))
    return result


def font_instance(path, values=None):
    if len(latin_coverage(path)) < 20:
        raise ValueError("Insufficient Latin glyph coverage")
    font = ImageFont.truetype(str(path), 100)
    axis = axes(path)
    if values is not None:
        if len(values) != len(axis):
            raise ValueError("Axis count mismatch")
        font.set_variation_by_axes(list(values))
    return font


def glyph_atlas(font, coverage=None):
    """Render glyphs into the same cap and baseline coordinates as an atlas."""
    _, top, _, bottom = font.getbbox("H", anchor="ls")
    if bottom <= top:
        raise ValueError("No cap height")
    scale = 50 / (bottom-top)
    glyphs = {}
    for c in CHARS:
        if coverage is not None and c not in coverage:
            continue
        left, top, right, bottom = font.getbbox(c, anchor="ls")
        if right <= left or bottom <= top:
            continue
        image = Image.new("L", (right-left+4, bottom-top+4), 0)
        ImageDraw.Draw(image).text((2-left, 2-top), c, font=font, fill=255, anchor="ls")
        ink = np.asarray(image)
        matrix = np.array([[scale, 0, 0], [0, scale, 84 + (top-2)*scale]], np.float32)
        glyphs[c] = cv2.warpAffine(ink, matrix, (max(1, round(ink.shape[1]*scale)), 128),
                                   flags=cv2.INTER_LINEAR)
    return {"band": {"cap": 50, "baseline": 84, "h": 128}}, glyphs


def font_vector(path, values=None):
    doc, glyphs = glyph_atlas(font_instance(path, values), latin_coverage(path))
    return describe(doc, glyphs)


def discover(root, seed, limit=None):
    """Find distinct variable families with complete Latin coverage."""
    paths = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".ttf", ".otf") and "[" in p.name)
    random.Random(seed).shuffle(paths)
    seen, fonts = set(), []
    for path in paths:
        try:
            if not axes(path) or len(latin_coverage(path)) != len(CHARS):
                continue
            font = font_instance(path)
            family = font.getname()[0].casefold()
            if family in seen:
                continue
            vector = font_vector(path)
        except (ValueError, OSError, AttributeError):
            continue
        seen.add(family)
        fonts.append((path.resolve(), family, vector))
        if limit is not None and len(fonts) >= limit:
            break
    return fonts


def optimize(path, target, scale, max_iterations=35, max_evaluations=300, layout_weight=0.5):
    axis = axes(path)
    if not axis:
        raise ValueError("Font has no variation axes")
    default = np.array([a[2] for a in axis])
    lo = np.array([a[1] for a in axis])
    hi = np.array([a[3] for a in axis])
    span = hi-lo
    active = span > 0
    if not active.any():
        raise ValueError("Font has no adjustable axes")
    def unpack(x):
        v = default.copy()
        v[active] = lo[active] + x * span[active]
        return v
    initial = (default[active]-lo[active])/span[active]
    best = [float("inf"), default.copy()]
    def objective(x):
        v = unpack(x)
        vector = font_vector(path, v)
        score = float(distances(target, vector[None], scale, layout_weight)[0][0])
        # A small regularizer favors the default when measurements are similar.
        score += 0.01 * float(np.mean((x-initial)**2))
        if score < best[0]:
            best[:] = [score, v.copy()]
        return score
    initial_score = objective(initial)
    result = minimize(objective, initial, method="Powell", bounds=[(0, 1)]*len(initial),
                      options={"maxiter": max_iterations, "maxfev": max_evaluations,
                               "xtol": 0.015, "ftol": 0.002})
    objective(result.x)
    return {"axes": {a[0]: float(v) for a, v in zip(axis, best[1])},
            "values": best[1].tolist(), "default_score": initial_score,
            "score": best[0], "evaluations": int(result.nfev)+2}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("font", type=Path)
    p.add_argument("atlas", type=Path)
    p.add_argument("key")
    p.add_argument("index", type=Path, help="Descriptor index containing vectors.npz")
    args = p.parse_args()
    from scripts.typographic_space import load_index
    _, scale, _ = load_index(args.index)
    doc, glyphs = read_atlas(args.atlas, args.key)
    print(json.dumps(optimize(args.font, describe(doc, glyphs), scale), indent=2))


if __name__ == "__main__":
    main()
