"""Attach local font paths and variation coordinates to a wordmark report."""
import argparse
import json
from pathlib import Path

from PIL import ImageFont

from scripts.fit_variable_space import axes, latin_coverage
from scripts.font_shape_finder import CHARS


def resolve(doc, root, text):
    recorded = Path(doc.get("font_path") or "")
    path = recorded if recorded.is_file() else None
    if path is None:
        for i, part in enumerate(recorded.parts):
            if part in ("ofl", "apache", "ufl"):
                candidate = root.joinpath(*recorded.parts[i:])
                if candidate.is_file():
                    path = candidate
                    break
    if path is None:
        return {"file_status": "unavailable"}
    try:
        if not {c for c in text if c in CHARS} <= latin_coverage(path):
            return {"file_status": "missing glyphs"}
        axis = axes(path)
        coords = doc.get("coords") or [a[2] for a in axis]
        if len(coords) != len(axis) or any(not a[1] <= v <= a[3] for a, v in zip(axis, coords)):
            return {"file_status": "invalid coordinates"}
        font = ImageFont.truetype(str(path), 64, index=int(doc.get("face_index") or 0))
        if axis:
            font.set_variation_by_axes(coords)
        notices = [p.name for p in path.parent.iterdir()
                   if p.is_file() and p.name.upper() in ("OFL.TXT", "LICENSE.TXT", "UFL.TXT", "LICENSE")]
        return {"file_status": "renderable", "font_file": str(path.resolve()),
                "face_index": int(doc.get("face_index") or 0),
                "axis_values": {a[0]: v for a, v in zip(axis, coords)}, "license_files": sorted(notices)}
    except (OSError, ValueError, AttributeError):
        return {"file_status": "unrenderable"}


def enrich(report, atlas, root):
    cache = {}
    for case in report["cases"]:
        groups = [case["exhaustive"]] + [m["alternatives"] for m in case["methods"].values()]
        for group in groups:
            for item in group:
                key = item["key"]
                cache_key = (key, case["text"])
                if cache_key not in cache:
                    doc = json.loads((atlas / (key + ".json")).read_text())
                    cache[cache_key] = resolve(doc, root, case["text"])
                item.update(cache[cache_key])
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "atlas", "font_root", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    report = enrich(json.loads(args.report.read_text()), args.atlas, args.font_root)
    args.output.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
