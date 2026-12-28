"""Render baseline and axis-tuned winners on real wordmark crops."""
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
    sheet = Image.new("RGB", (3*width, max(1, len(cases))*height), "white")
    draw = ImageDraw.Draw(sheet)
    with ExitStack() as stack:
        for row, case in enumerate(cases):
            query = normalize_height(read_crop(Path(case["image"])))
            panels = [("Source " + case["text"], query)]
            for field, label in (("baseline_winner", "Indexed"),
                                 ("tuned_winner", "Axis fit")):
                item = next(x for x in case["candidates"] if x["key"] == case[field])
                fit = item["baseline" if field == "baseline_winner" else "tuned"]
                path = Path(item["font_file"])
                shaper = stack.enter_context(Shaper(path, item["face_index"]))
                raster = stack.enter_context(Rasterizer(path, item["face_index"]))
                word = raster.render(shaper, case["text"], fit["axes"], fit["tracking_em"])
                word = normalize_height(word, query.shape[0])
                word = stretch_height(word, max(1, round(word.shape[1]*fit["scale"])))
                panels.append((f'{label} {item["style"]} {fit["fit"]:.3f}', word))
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
