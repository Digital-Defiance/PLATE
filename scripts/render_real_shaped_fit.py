"""Render selected candidates from the real wordmark scale comparison."""
import argparse
import json
from contextlib import ExitStack
from pathlib import Path

from PIL import Image, ImageDraw

from scripts.bench_real_adaptive import normalize_height, read_crop, stretch_height
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer


def render(report, output):
    cases = json.loads(report.read_text())["cases"]
    width, height = 440, 132
    sheet = Image.new("RGB", (4*width, max(1, len(cases))*height), "white")
    draw = ImageDraw.Draw(sheet)
    with ExitStack() as stack:
        for row, case in enumerate(cases):
            query = normalize_height(read_crop(Path(case["image"])))
            panels = [("Source " + case["text"], query)]
            for method in ("pixel_fit", "shaped_width", "shaped_tracking"):
                result = case["methods"][method]
                entry = next(c for c in case["candidates"] if c["key"] == result["key"])
                shaper = stack.enter_context(Shaper(Path(entry["font_file"]), entry["face_index"]))
                raster = stack.enter_context(Rasterizer(Path(entry["font_file"]), entry["face_index"]))
                word = raster.render(shaper, case["text"], entry["axis_values"],
                                     result.get("tracking_em", 0.))
                word = normalize_height(word)
                scale = result.get("scale", 1.)
                word = stretch_height(word, max(1, round(word.shape[1]*scale)))
                panels.append((f'{method} {result["style"]} {result["iou"]:.3f}', word))
            factor = min(1., (width-24)/max(im.shape[1] for _, im in panels))
            for col, (label, mask) in enumerate(panels):
                x, y = col*width+12, row*height+6
                draw.text((x, y), label, fill="black")
                image = Image.fromarray(255-mask)
                image = image.resize((max(1, round(image.width*factor)), image.height))
                sheet.paste(image.convert("RGB"), (x, y+18))
    sheet.save(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    render(args.report, args.output)


if __name__ == "__main__":
    main()
