"""Render source, indexed and tuned instances for the variable-font pilot."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from scripts.bench_real_adaptive import (
    fit_score,
    normalize_height,
    read_crop,
    stretch_height,
)
from scripts.fit_real_variable import TextRenderer


def render(report, output):
    rows = []
    for case in json.loads(report.read_text())["cases"]:
        query = normalize_height(read_crop(Path(case["image"])))
        for candidate in case["candidates"]:
            renderer = TextRenderer(Path(candidate["font_file"]), case["text"], candidate.get("face_index", 0))
            if not renderer.axis:
                continue
            panels = [("Source: " + case["text"], query)]
            for name in ("baseline", "optimized"):
                fit = candidate[name]
                values = [fit["axes"][a[0]] for a in renderer.axis]
                word = renderer.compose(renderer.run(values), fit["tracking_em"])
                word = normalize_height(word)
                _, scale = fit_score(query, word)
                word = stretch_height(word, max(1, round(word.shape[1]*scale)))
                panels.append((f'{candidate["style"]} {name} {fit["fit"]:.3f}', word))
            rows.append(panels)
    width, height = 440, 110
    sheet = Image.new("RGB", (3*width, max(1, len(rows))*height), "white")
    draw = ImageDraw.Draw(sheet)
    for row, panels in enumerate(rows):
        factor = min(1., (width-24)/max(im.shape[1] for _, im in panels))
        for col, (label, mask) in enumerate(panels):
            x, y = col*width+12, row*height+8
            draw.text((x, y), label, fill="black")
            image = Image.fromarray(255-mask)
            image = image.resize((max(1, round(image.width*factor)), max(1, round(image.height*factor))))
            sheet.paste(image.convert("RGB"), (x, y+20))
    sheet.save(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    render(args.report, args.output)


if __name__ == "__main__":
    main()
