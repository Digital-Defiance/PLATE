"""Render local source and candidate comparisons from a real wordmark report."""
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
from scripts.bench_typographic_space import compose
from scripts.font_shape_finder import read_atlas


def render(report, atlas, output):
    cases = json.loads(report.read_text())["cases"]
    cell_width, row_height = 440, 136
    sheet = Image.new("RGB", (4*cell_width, max(1, len(cases))*row_height), "white")
    draw = ImageDraw.Draw(sheet)
    for n, case in enumerate(cases):
        query = normalize_height(read_crop(Path(case["image"])))
        panels = [("Source: " + case["text"], query)]
        for candidate in case["methods"]["adaptive"]["alternatives"]:
            doc, glyphs = read_atlas(atlas, candidate["key"])
            track = float(doc.get("track") or 4) + candidate["tracking_delta"]*float(doc["band"]["cap"])
            word = compose({**doc, "track": track}, glyphs, case["text"])
            _, scale = fit_score(query, word)
            word = normalize_height(word)
            word = stretch_height(word, max(1, round(word.shape[1]*scale)))
            panels.append((candidate["style"] + f'  {candidate["fit"]:.3f}', word))
        factor = min(1, (cell_width-24) / max(im.shape[1] for _, im in panels))
        for j, (label, mask) in enumerate(panels):
            x, y = j*cell_width+12, n*row_height+10
            draw.text((x, y), label, fill="black")
            image = Image.fromarray(255-mask)
            image = image.resize((max(1, round(image.width*factor)), max(1, round(image.height*factor))))
            sheet.paste(image.convert("RGB"), (x, y+22))
    sheet.save(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "atlas", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    render(args.report, args.atlas, args.output)


if __name__ == "__main__":
    main()
