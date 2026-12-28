"""Render frozen original-text fits on original and rewritten words."""
import argparse
import json
from contextlib import ExitStack
from pathlib import Path

from PIL import Image, ImageDraw

from scripts.bench_typographic_space import stretch
from scripts.font_shape_finder import CHARS
from scripts.resolve_atlas_fonts import resolve
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer


def render(report, atlas, font_root, output):
    cases = json.loads(report.read_text())["cases"][:4]
    width, height = 320, 110
    sheet = Image.new("RGB", (5*width, max(1, 2*len(cases))*height), "white")
    draw = ImageDraw.Draw(sheet)
    with ExitStack() as stack:
        fonts = {}

        def get(key):
            if key not in fonts:
                doc = json.loads((atlas / (key + ".json")).read_text())
                entry = resolve(doc, font_root, CHARS)
                if entry["file_status"] != "renderable":
                    raise ValueError("Font unavailable: " + key)
                path, index = Path(entry["font_file"]), entry["face_index"]
                shaper = stack.enter_context(Shaper(path, index))
                raster = stack.enter_context(Rasterizer(path, index))
                fonts[key] = shaper, raster, entry["axis_values"]
            return fonts[key]

        for row, case in enumerate(cases):
            for line, text in enumerate((case["original"], case["rewrite"])):
                shaper, raster, axes = get(case["source_key"])
                panels = [("Source " + text, raster.render(shaper, text, axes))]
                for method in ("pixel_fitted_scale", "pixel_shaped_scale",
                               "layout_shaped_scale", "shaped_tracking"):
                    fit = case[method]
                    shaper, raster, axes = get(fit["key"])
                    word = raster.render(shaper, text, axes, fit.get("tracking_em", 0.))
                    panels.append((method, stretch(word, fit["scale"])))
                factor = min(1., (width-24)/max(im.shape[1] for _, im in panels))
                for col, (label, mask) in enumerate(panels):
                    x, y = col*width+12, (2*row+line)*height+6
                    draw.text((x, y), label, fill="black")
                    image = Image.fromarray(255-mask)
                    image = image.resize((max(1, round(image.width*factor)), image.height))
                    sheet.paste(image.convert("RGB"), (x, y+16))
    sheet.save(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "atlas", "font_root", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    render(args.report, args.atlas, args.font_root, args.output)


if __name__ == "__main__":
    main()
