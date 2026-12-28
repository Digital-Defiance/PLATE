"""Prepare local font files and crop images for the Chromium fitting comparison.

Requires fontTools. The output references local font files and should stay local.
"""
import argparse
import json
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageOps


def local_font_path(recorded, root):
    path = Path(recorded or "")
    if path.is_file():
        return path
    for index, part in enumerate(path.parts):
        if part in ("ofl", "apache", "ufl"):
            candidate = root.joinpath(*path.parts[index:])
            if candidate.is_file():
                return candidate
    return None


def export_cases(report, atlas, font_root, output):
    output.mkdir(parents=True, exist_ok=False)
    cases = []
    for row in json.loads(report.read_text())["cases"]:
        if row["condition"] != "clean":
            continue
        with Image.open(row["image"]) as source:
            image = source.convert("L")
        border = [image.getpixel((x, y)) for y in (0, image.height - 1) for x in range(image.width)]
        if sum(border) / len(border) < 128:
            image = ImageOps.invert(image)
        image = ImageOps.expand(image, border=max(12, round(image.height * .12)), fill=255)
        image_path = output / f"crop-{len(cases)}.png"
        image.save(image_path)
        faces, methods = {}, {}
        for method in ("combined", "glyph_equal_cost"):
            keys = []
            for candidate in row[method]["top"]:
                key = candidate["key"]
                if key not in faces:
                    document = json.loads((atlas / f"{key}.json").read_text())
                    path = local_font_path(document.get("font_path"), font_root)
                    if path is None:
                        continue
                    with TTFont(path, lazy=True, fontNumber=int(document.get("face_index") or 0)) as font:
                        axes = list(font["fvar"].axes) if "fvar" in font else []
                        cmap = font.getBestCmap() or {}
                    coords = document.get("coords") or [axis.defaultValue for axis in axes]
                    variation = ", ".join(f'"{axis.axisTag}" {value}' for axis, value in zip(axes, coords))
                    faces[key] = {"key": key, "family": candidate["family"], "path": str(path.resolve()),
                                  "variation": variation,
                                  "missing": sorted(c for c in set(row["text"]) if not c.isspace() and ord(c) not in cmap)}
                keys.append(key)
            methods[method] = keys
        cases.append({"text": row["text"], "image": str(image_path.resolve()),
                      "faces": list(faces.values()), "methods": methods})
    (output / "manifest.json").write_text(json.dumps(cases, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "atlas", "font_root", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    export_cases(args.report, args.atlas, args.font_root, args.output)


if __name__ == "__main__":
    main()
