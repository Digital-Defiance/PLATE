"""Store and search compact glyph silhouettes for candidate retrieval."""
import argparse
import json
from pathlib import Path

import numpy as np

from scripts.font_shape_finder import CHARS, describe, read_atlas
from scripts.typographic_space import resolve_key


def encode(shapes, height=12, width=6):
    """Average blocks of the 24 by 12 glyph masks and quantize to four bits."""
    if height < 1 or width < 1 or 24 % height or 12 % width or (height*width) % 2:
        raise ValueError("Dimensions must divide 24 by 12 and have even area")
    prefix = shapes.shape[:-2]
    small = shapes.reshape(*prefix, height, 24//height, width, 12//width).mean(axis=(-3, -1))
    q = np.rint(small / 17).clip(0, 15).astype(np.uint8).reshape(*prefix, height*width)
    return (q[..., 0::2] << 4) | q[..., 1::2]


def decode(packed):
    q = np.empty((*packed.shape[:-1], packed.shape[-1]*2), np.uint8)
    q[..., 0::2] = packed >> 4
    q[..., 1::2] = packed & 15
    return q


def distances(query, query_widths, packed, widths):
    """Compare quantized masks and ink widths over shared characters."""
    q = decode(query)
    result = []
    for start in range(0, len(packed), 128):
        p = decode(packed[start:start+128])
        w = widths[start:start+128]
        valid = (w > 0) & (query_widths[None] > 0)
        count = valid.sum(axis=1)
        overlap = np.minimum(p, q[None]).sum(axis=-1)
        union = np.maximum(p, q[None]).sum(axis=-1)
        iou = overlap / np.maximum(union, 1)
        width_error = np.abs(w-query_widths) / np.maximum(np.maximum(w, query_widths), 1e-6)
        score = ((1-iou + .35*width_error)*valid).sum(axis=1) / np.maximum(count, 1)
        result.extend(np.where(count >= 20, score, np.inf))
    return np.array(result)


def build(source, output, height=12, width=6):
    if output.exists():
        raise ValueError("Output already exists")
    with np.load(source / "shapes.npz") as data:
        shapes, widths = data["shapes"], data["widths"]
    packed = np.concatenate([encode(shapes[i:i+128], height, width) for i in range(0, len(shapes), 128)])
    meta = json.loads((source / "styles.json").read_text())
    if len(meta) != len(widths):
        raise ValueError("Index length mismatch")
    output.mkdir(parents=True)
    np.savez_compressed(output / "glyphs.npz", packed=packed, widths=widths)
    (output / "styles.json").write_text(json.dumps(meta, ensure_ascii=False))
    (output / "schema.json").write_text(json.dumps({"height": height, "width": width, "bits": 4,
                                                  "characters": CHARS}))
    return len(meta)


def search(atlas, name, index, top=20):
    schema = json.loads((index / "schema.json").read_text())
    if schema["characters"] != CHARS or schema["bits"] != 4:
        raise ValueError("Glyph schema mismatch")
    doc, glyphs = read_atlas(atlas, resolve_key(atlas, name))
    shape, widths = describe(doc, glyphs)
    q = encode(shape, schema["height"], schema["width"])
    with np.load(index / "glyphs.npz") as data:
        scores = distances(q, widths, data["packed"], data["widths"])
    meta = json.loads((index / "styles.json").read_text())
    order = np.argsort(scores, kind="stable")[:max(0, top)]
    return [{**meta[i], "distance": float(scores[i])} for i in order if np.isfinite(scores[i])]


def rerank(atlas, name, index, candidate_atlas, text, shortlist=50, top=3):
    """Rank retrieved styles by the supplied text using atlas composition."""
    from scripts.bench_typographic_space import compose, iou, stretch

    if top < 1 or shortlist < top:
        raise ValueError("Shortlist must be at least the positive result count")
    doc, glyphs = read_atlas(atlas, resolve_key(atlas, name))
    reference = compose(doc, glyphs, text)
    if reference is None:
        raise ValueError("Reference atlas lacks characters in the requested text")
    results = []
    for candidate in search(atlas, name, index, shortlist):
        cd, cg = read_atlas(candidate_atlas, candidate["key"])
        image = compose(cd, cg, text)
        if image is None:
            continue
        scale = float(np.clip(reference.shape[1] / image.shape[1], .8, 1.25))
        results.append({**candidate, "text_iou": iou(reference, stretch(image, scale)),
                        "estimated_horizontal_scale": scale})
    results.sort(key=lambda r: (-r["text_iou"], r["distance"]))
    distinct, seen = [], set()
    for result in results:
        family = result["family_name"].casefold()
        if family in seen:
            continue
        seen.add(family)
        distinct.append(result)
        if len(distinct) == top:
            break
    return distinct


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("index")
    b.add_argument("source", type=Path, help="Existing font shape index")
    b.add_argument("output", type=Path)
    b.add_argument("--height", type=int, default=12)
    b.add_argument("--width", type=int, default=6)
    m = sub.add_parser("match")
    m.add_argument("atlas", type=Path)
    m.add_argument("name")
    m.add_argument("index", type=Path)
    m.add_argument("--top", type=int, default=20)
    m.add_argument("--text", help="Rerank against this text using the candidate atlases")
    m.add_argument("--candidate-atlas", type=Path)
    m.add_argument("--shortlist", type=int, default=50)
    args = p.parse_args()
    if args.command == "index":
        print(json.dumps({"styles": build(args.source, args.output, args.height, args.width)}))
    elif args.text is not None:
        if args.candidate_atlas is None:
            p.error("--candidate-atlas is required with --text")
        print(json.dumps(rerank(args.atlas, args.name, args.index, args.candidate_atlas,
                                args.text, args.shortlist, args.top), indent=2))
    else:
        print(json.dumps(search(args.atlas, args.name, args.index, args.top), indent=2))


if __name__ == "__main__":
    main()
