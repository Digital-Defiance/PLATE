"""Render a visual comparison of the variable font benchmark cases."""
import argparse
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw

from scripts.bench_typographic_space import stretch
from scripts.bench_variable_space import render
from scripts.fit_variable_space import axes, discover, font_instance


def draw_comparison(root, report_path, output):
    report = json.loads(report_path.read_text())
    fonts = discover(root, report["seed"], report["queries"] + report["candidate_families"])
    by_family = {family: path for path, family, _ in fonts}
    sheet = Image.new("RGB", (1480, 38 + 270*len(report["cases"])), "white")
    draw = ImageDraw.Draw(sheet)
    for j, label in enumerate(("Source", "Pixel", "Descriptor", "Variable")):
        draw.text((j*370+12, 10), label, fill="black")
    for i, case in enumerate(report["cases"]):
        source_path = by_family[case["family"]]
        rng = random.Random(report["seed"]+i)
        values = [lo+(hi-lo)*rng.uniform(.2, .8) if tag in ("wght", "wdth", "opsz") else default
                  for tag, lo, default, hi in axes(source_path)]
        fonts_to_draw = [font_instance(source_path, values)]
        for method in ("pixel", "descriptor", "variable"):
            item = case[method]
            path = by_family[item["family"]]
            values = [item["axes"][tag] for tag, *_ in axes(path)] if method == "variable" else None
            fonts_to_draw.append(font_instance(path, values))
        for line, text in enumerate((case["original"], case["rewrite"])):
            images = []
            for j, font in enumerate(fonts_to_draw):
                ink = render(font, text)
                if j:
                    ink = stretch(ink, case[("pixel", "descriptor", "variable")[j-1]]["scale"])
                images.append(Image.fromarray(255-ink))
            factor = min(1, 340/max(im.width for im in images), 105/128)
            for j, image in enumerate(images):
                x, y = j*370+12, 38+i*270+line*130
                draw.text((x, y), text, fill="#555555")
                image = image.resize((round(image.width*factor), round(image.height*factor)))
                sheet.paste(image.convert("RGB"), (x, y+15))
    sheet.save(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    draw_comparison(args.root, args.report, args.output)


if __name__ == "__main__":
    main()
