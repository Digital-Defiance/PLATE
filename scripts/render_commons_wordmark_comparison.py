"""Render local previews of the browser shortlist winners. Requires fontTools."""
import argparse
import json
import re
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont, ImageOps


def winner_difference(case):
    methods = case["methods"]
    combined, glyph = methods["combined"], methods["glyph_equal_cost"]
    if not combined or not glyph:
        return None
    return combined[0]["score"] - glyph[0]["score"]


def preview_font(face, text):
    font = ImageFont.truetype(face["path"], 100)
    if face.get("variation"):
        with TTFont(face["path"], lazy=True) as tt:
            if "fvar" in tt:
                axes = tt["fvar"].axes
                values = dict(re.findall(r'"([^"]+)"\s+(-?[0-9.]+)', face["variation"]))
                font.set_variation_by_axes([float(values.get(a.axisTag, a.defaultValue)) for a in axes])
    box = font.getbbox(text)
    image = Image.new("L", (max(1, box[2] - box[0]), max(1, box[3] - box[1])), 255)
    ImageDraw.Draw(image).text((-box[0], -box[1]), text, font=font, fill=0)
    return image


def tight(image):
    box = ImageOps.invert(image.convert("L")).getbbox()
    return image.crop(box) if box else image


def render(manifest_path, results_path, output):
    manifest = json.loads(manifest_path.read_text())
    results = json.loads(results_path.read_text())["cases"]
    if len(manifest) != len(results):
        raise ValueError("Manifest and result counts differ")
    output.mkdir(parents=True, exist_ok=False)
    for start in range(0, len(results), 8):
        chunk = results[start:start + 8]
        sheet = Image.new("RGB", (1350, len(chunk) * 120), "white")
        draw = ImageDraw.Draw(sheet)
        for n, case in enumerate(chunk):
            entry = manifest[start + n]
            if entry["text"] != case["text"]:
                raise ValueError("Manifest and result order differ")
            faces = {f["key"]: f for f in entry["faces"]}
            with Image.open(entry["image"]) as source:
                source = tight(source.convert("L"))
            panels = [("Source  " + case["text"], source)]
            for method, label in (("combined", "Combined"), ("glyph_equal_cost", "Glyph")):
                fits = case["methods"][method]
                if fits:
                    fit = fits[0]
                    panels.append((f"{label}  {fit['family']}  {fit['score']:.3f}",
                                   tight(preview_font(faces[fit["key"]], case["text"]))))
                else:
                    panels.append((label + " unavailable", Image.new("L", (1, 1), 255)))
            for col, (label, image) in enumerate(panels):
                x, y = col * 450 + 10, n * 120 + 8
                draw.text((x, y), label, fill="black")
                scale = min(72 / max(1, image.height), 425 / max(1, image.width))
                preview = image.resize((max(1, round(image.width * scale)),
                                        max(1, round(image.height * scale))), Image.Resampling.LANCZOS)
                sheet.paste(preview.convert("RGB"), (x, y + 23))
        sheet.save(output / f"contact-{start // 8 + 1}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "results", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    render(args.manifest, args.results, args.output)
