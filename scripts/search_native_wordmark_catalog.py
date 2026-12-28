"""Search indexed local font instances using shaped, tracked native raster fits.

This is a research benchmark. It requires local HarfBuzz and FreeType.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from scripts.bench_real_adaptive import fit_score, normalize_height, read_crop
from scripts.fit_variable_space import axes as font_axes
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer

TRACKING = (0., -.04, .04, -.08, .08)


def resolve_font(recorded, root):
    path = Path(recorded)
    if path.is_file():
        return path
    for i, part in enumerate(path.parts):
        if part in ("ofl", "apache", "ufl"):
            candidate = root.joinpath(*path.parts[i:])
            if candidate.is_file():
                return candidate
    return None


def coordinates(axis, values):
    if values and len(values) != len(axis):
        raise ValueError("Axis coordinate count mismatch")
    return {tag: float(value) for (tag, _, default, _), value in
            zip(axis, values or [a[2] for a in axis], strict=True)}


def diverse_top(rows, limit, per_family=2):
    if limit < 1 or per_family < 1:
        raise ValueError("Limits must be positive")
    counts, result = defaultdict(int), []
    for row in sorted(rows, key=lambda r: (-r["score"], r["key"])):
        family = row["family"].casefold()
        if counts[family] >= per_family:
            continue
        counts[family] += 1
        result.append(row)
        if len(result) == limit:
            break
    return result


def search(manifest, atlas, index, font_root, limit=30):
    entries = json.loads(manifest.read_text())["cases"]
    styles = json.loads((index / "styles.json").read_text())
    groups, missing = defaultdict(list), []
    for style in styles:
        doc = json.loads((atlas / (style["key"] + ".json")).read_text())
        path = resolve_font(doc["font_path"], font_root)
        if path is None:
            missing.append(style["key"])
            continue
        groups[(path, doc.get("face_index") or 0)].append((style, doc.get("coords")))
    queries = [(r["text"], normalize_height(read_crop(Path(r["image"])))) for r in entries]
    results = {text: [] for text, _ in queries}
    if len(results) != len(queries):
        raise ValueError("Duplicate transcriptions")
    errors = 0
    for (path, face_index), instances in groups.items():
        try:
            axis = font_axes(path)
            with Shaper(path, face_index) as shaper, Rasterizer(path, face_index, size=100) as raster:
                for style, coords in instances:
                    values = coordinates(axis, coords)
                    for text, query in queries:
                        try:
                            best = None
                            for tracking in TRACKING:
                                word = raster.render(shaper, text, values, tracking)
                                score, scale = fit_score(query, word)
                                if best is None or score > best["score"]:
                                    best = {"score": score, "scale": scale, "tracking_em": tracking}
                            results[text].append({"key": style["key"], "family": style["family_name"],
                                                  "path": str(path), "face_index": face_index,
                                                  "axes": values, **best})
                        except (ValueError, RuntimeError):
                            errors += 1
        except (ValueError, RuntimeError):
            errors += len(instances) * len(queries)
    return {"cases": {text: diverse_top(rows, limit) for text, rows in results.items()},
            "missing_fonts": missing, "failed_instance_queries": errors,
            "indexed_styles": len(styles), "tracking_grid": TRACKING,
            "notes": "Native shaped ink IoU with bounded width scaling. Indexed axes only; "
                     "no continuous axis optimization. Top two styles per family."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "atlas", "index", "font_root", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    report = search(args.manifest, args.atlas, args.index, args.font_root, args.limit)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
