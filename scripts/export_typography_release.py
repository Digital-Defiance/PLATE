"""Build a local typography substitution research release from Google Fonts OFL files.

Requires Pillow, NumPy and PyArrow. Font binaries are never included.
"""
import argparse
import functools
import hashlib
import json
import math
import random
import shutil
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = 72
PADDING = 12
PHRASES = ("RESEARCH FORCE", "Vector Studio", "Bright Avenue", "Library North",
           "AV Studio", "Independent Type", "West Harbor", "Open Record")
REWRITES = ("Research Archive 2027", "Vector Avenue", "Bright Office & Co.",
            "Library South 24", "AV To Wa 123", "Independent Types", "West Harbor Café",
            "Open Record No. 7")
EXTRA_PHRASES = (
    ("AVATAR WAVE", "AVATAR Works 24"),
    ("To Wa Yo", "Type Workshop"),
    ("Office affinity", "Office official 2027"),
    ("Café Lumière", "Café façade 42"),
    ("North & South", "North Harbor & Co."),
    ("0123456789", "Room 204: Open"),
    ("Quiet Quartz", "Quartz Avenue"),
    ("BOLD SIGNAL", "SIGNAL Studio"),
    ("Minimum Width", "Minimum Width 12"),
    ("Round Door", "Round Door Works"),
    ("Paper & Ink", "Paper & Ink 2028"),
    ("Silver Thread", "Silver Thread Co."),
    ("Field Notes", "Field Notes No. 9"),
    ("Wide Open", "Wide Open House"),
    ("Visual Rhythm", "Visual Rhythm Lab"),
    ("Harbor Light", "Harbor Light North"),
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identifier(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def catalog(root, limit, seed):
    if root.name != "ofl":
        raise ValueError("Expected the Google Fonts ofl directory")
    folders = sorted(p for p in root.iterdir() if p.is_dir())
    random.Random(seed).shuffle(folders)
    fonts = []
    for folder in folders:
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                       and "italic" not in p.name.lower())
        if not files:
            continue
        path = sorted(files, key=lambda p: ("regular" not in p.name.lower(), p.name))[0]
        try:
            font = ImageFont.truetype(str(path), SIZE)
            family, style = font.getname()
            if not all(font.getmask(c).getbbox() for c in "AaV7"):
                continue
        except (OSError, ValueError):
            continue
        fonts.append({"font_id": identifier(folder.name + ":" + digest(path)),
                      "family": family, "style": style, "slug": folder.name,
                      "sha256": digest(path), "source_url": f"https://github.com/google/fonts/tree/main/ofl/{folder.name}",
                      "license_group": "OFL", "path": path, "font": font})
        if len(fonts) == limit:
            break
    return fonts


def bounds(font, text):
    return font.getbbox(text, anchor="ls")


@functools.lru_cache(maxsize=100000)
def supports(font, text):
    missing = font.getmask("\U0010ffff")
    missing_signature = (missing.size, bytes(missing))
    for char in set(text) - {" "}:
        glyph = font.getmask(char)
        if (glyph.size, bytes(glyph)) == missing_signature:
            return False
    return True


def mask(font, text, size, origin):
    image = Image.new("L", size, 255)
    ImageDraw.Draw(image).text(origin, text, font=font, fill=0, anchor="ls")
    return image


def fitted_mask(font, text, sx, sy, size, origin):
    left, top, right, bottom = bounds(font, text)
    glyph = mask(font, text, (right-left+4, bottom-top+4), (2-left, 2-top))
    width = max(1, round(glyph.width * sx))
    height = max(1, round(glyph.height * sy))
    glyph = glyph.resize((width, height), Image.Resampling.LANCZOS)
    canvas = Image.new("L", size, 255)
    x = round(origin[0] + (left-2)*sx)
    y = round(origin[1] + (top-2)*sy)
    canvas.paste(glyph, (x, y))
    return canvas


def overlap(a, b):
    x, y = np.asarray(a) < 160, np.asarray(b) < 160
    return float(np.count_nonzero(x & y) / max(1, np.count_nonzero(x | y)))


def canvas_geometry(source, candidate, words, sx, sy):
    boxes = []
    for word in words:
        boxes.append(bounds(source, word))
        left, top, right, bottom = bounds(candidate, word)
        boxes.append((left*sx-3*sx, top*sy-3*sy, right*sx+3*sx, bottom*sy+3*sy))
    left = math.floor(min(b[0] for b in boxes)) - PADDING
    top = math.floor(min(b[1] for b in boxes)) - PADDING
    right = math.ceil(max(b[2] for b in boxes)) + PADDING
    bottom = math.ceil(max(b[3] for b in boxes)) + PADDING
    return (right-left, bottom-top), (-left, -top)


def svg_text(text, family, style, size, origin, sx=1, sy=1):
    italic = "italic" in style.lower() or "oblique" in style.lower()
    weights = {"thin": 100, "extralight": 200, "light": 300, "medium": 500,
               "semibold": 600, "bold": 700, "extrabold": 800, "black": 900}
    normalized = style.lower().replace(" ", "").replace("italic", "").replace("oblique", "")
    weight = weights.get(normalized, 400)
    transform = f"translate({origin[0]} {origin[1]}) scale({sx:.8f} {sy:.8f})"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}" '
            f'viewBox="0 0 {size[0]} {size[1]}"><text x="0" y="0" '
            f'transform="{transform}" font-family={quoteattr(family)} '
            f'font-style="{ "italic" if italic else "normal" }" '
            f'font-weight="{weight}" font-size="{SIZE}" fill="black">{escape(text)}</text></svg>\n')


def gallery(cases, fits, evaluations, fonts):
    font_names = {font["font_id"]: font["family"] for font in fonts}
    scores = {row["fit_id"]: row for row in evaluations}
    sections = []
    for case in cases:
        cards = []
        for fit in (row for row in fits if row["case_id"] == case["case_id"]):
            score = scores[fit["fit_id"]]
            name = escape(font_names[fit["candidate_font_id"]])
            cards.append(
                f'<article><h3>{name}</h3><p>Original IoU {score["original_ink_iou"]:.3f} '
                f'· Rewrite IoU {score["rewrite_ink_iou"]:.3f}</p>'
                f'<img src="{fit["png"]}" alt="Fitted original">'
                f'<img src="{fit["rewrite_png"]}" alt="Fitted rewrite">'
                f'<a href="{fit["svg"]}">Editable SVG</a></article>')
        prefix = "assets/" + case["case_id"] + "/"
        sections.append(
            f'<section><h2>{escape(case["original_text"])}</h2>'
            f'<p>Rewrite: {escape(case["rewrite_text"])}</p>'
            f'<div class="row"><article><h3>Source</h3>'
            f'<img src="{prefix}source.png" alt="Source lettering">'
            f'<img src="{prefix}rewrite-reference.png" alt="Source rewrite">'
            f'</article>{"".join(cards)}</div></section>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<title>Typography substitution gallery</title><style>'
            'body{font:16px system-ui;margin:2rem;color:#222;background:#f5f5f5}'
            '.row{display:flex;gap:1rem;flex-wrap:wrap}article{background:white;padding:1rem;'
            'border:1px solid #ccc;max-width:340px}img{display:block;max-width:100%;height:auto;'
            'margin:.5rem 0}section{margin:2rem 0}</style>'
            '<h1>Typography substitution gallery</h1>'
            '<p>Source and rewrite appear in the first card. Candidates follow in rank order.</p>'
            + "".join(sections) + '</html>\n')


def build(output, fonts_root, count, seed, phrases_per_family=1):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if output.exists():
        raise ValueError("Output directory must be new")
    fonts = catalog(fonts_root, count, seed)
    if len(fonts) < 4:
        raise ValueError("At least four usable OFL families are required")
    output.mkdir(parents=True)
    (output / "assets").mkdir()
    font_rows = [{k: v for k, v in f.items() if k not in ("font", "path")} for f in fonts]
    cases, fits, evaluations = [], [], []
    phrase_pairs = list(zip(PHRASES, REWRITES)) + list(EXTRA_PHRASES)
    if not 1 <= phrases_per_family <= len(phrase_pairs):
        raise ValueError(f"phrases_per_family must be between 1 and {len(phrase_pairs)}")
    # Cache small previews to select a shortlist before the full-resolution fit.
    previews = {}
    if phrases_per_family > 1:
        for original, _ in phrase_pairs[:phrases_per_family]:
            previews[original] = np.stack([
                np.asarray(fitted_mask(f["font"], original,
                    90 / max(1, bounds(f["font"], original)[2] - bounds(f["font"], original)[0]),
                    26 / max(1, bounds(f["font"], original)[3] - bounds(f["font"], original)[1]),
                    (96, 32), (3, 29)), dtype=np.float32) < 160
                for f in fonts])
    jobs = [(index, source, original, rewrite)
            for index, source in enumerate(fonts)
            for original, rewrite in (
                [(PHRASES[index % len(PHRASES)], REWRITES[index % len(REWRITES)])]
                if phrases_per_family == 1 else phrase_pairs[:phrases_per_family])]
    for index, source, original, rewrite in jobs:
        if not supports(source["font"], original + rewrite):
            continue
        source_font = source["font"]
        case_id = identifier(source["font_id"] + original)
        split = "test" if index % 5 == 0 else "train"
        folder = output / "assets" / case_id
        folder.mkdir()
        left, top, right, bottom = bounds(source_font, original)
        ranked = []
        candidates = fonts
        if previews:
            masks = previews[original].reshape(len(fonts), -1)
            source_index = index
            intersection = np.count_nonzero(masks & masks[source_index], axis=1)
            union = np.count_nonzero(masks | masks[source_index], axis=1)
            similarity = intersection / np.maximum(1, union)
            similarity[source_index] = -1
            candidates = [fonts[i] for i in np.argsort(-similarity, kind="stable")[:12]]
        for candidate in candidates:
            if candidate["font_id"] == source["font_id"]:
                continue
            if not supports(candidate["font"], original + rewrite):
                continue
            candidate_font = candidate["font"]
            l, t, r, b = bounds(candidate_font, original)
            if r <= l or b <= t:
                continue
            sx, sy = (right-left)/(r-l), (bottom-top)/(b-t)
            size, origin = canvas_geometry(source_font, candidate_font, [original], sx, sy)
            target = mask(source_font, original, size, origin)
            fitted = fitted_mask(candidate_font, original, sx, sy, size, origin)
            score = overlap(target, fitted) - .05 * abs(math.log(sx / sy))
            ranked.append((score, candidate, sx, sy))
        ranked.sort(key=lambda item: (-item[0], item[1]["font_id"]))
        for rank, (_, candidate, sx, sy) in enumerate(ranked[:3], 1):
            size, origin = canvas_geometry(source_font, candidate["font"], [original, rewrite], sx, sy)
            prefix = f"assets/{case_id}"
            target = mask(source_font, original, size, origin)
            new_target = mask(source_font, rewrite, size, origin)
            fitted = fitted_mask(candidate["font"], original, sx, sy, size, origin)
            new_fit = fitted_mask(candidate["font"], rewrite, sx, sy, size, origin)
            if rank == 1:
                target.save(folder / "source.png")
                new_target.save(folder / "rewrite-reference.png")
                target.filter(ImageFilter.GaussianBlur(.65)).save(folder / "degraded.png")
                cases.append({"case_id": case_id, "source_font_id": source["font_id"],
                              "original_text": original, "rewrite_text": rewrite, "split": split,
                              "source_png": prefix + "/source.png", "degraded_png": prefix + "/degraded.png",
                              "rewrite_reference_png": prefix + "/rewrite-reference.png"})
            stem = f"candidate-{rank}"
            fitted.save(folder / (stem + ".png"))
            new_fit.save(folder / (stem + "-rewrite.png"))
            (folder / (stem + ".svg")).write_text(svg_text(original, candidate["family"], candidate["style"],
                                                          size, origin, sx, sy), encoding="utf-8")
            (folder / (stem + "-rewrite.svg")).write_text(svg_text(rewrite, candidate["family"], candidate["style"],
                                                                  size, origin, sx, sy), encoding="utf-8")
            fit_id = identifier(case_id + candidate["font_id"])
            fits.append({"fit_id": fit_id, "case_id": case_id, "candidate_font_id": candidate["font_id"],
                         "rank": rank, "scale_x": sx, "scale_y": sy, "origin_x": origin[0], "origin_y": origin[1],
                         "svg": prefix + "/" + stem + ".svg", "rewrite_svg": prefix + "/" + stem + "-rewrite.svg",
                         "png": prefix + "/" + stem + ".png", "rewrite_png": prefix + "/" + stem + "-rewrite.png"})
            evaluations.append({"fit_id": fit_id, "original_ink_iou": overlap(target, fitted),
                                "rewrite_ink_iou": overlap(new_target, new_fit), "reviewer_verdict": None})
    for name, rows in (("fonts", font_rows), ("cases", cases), ("fits", fits), ("evaluations", evaluations)):
        table = pa.Table.from_pylist(rows)
        pq.write_table(table, output / (name + ".parquet"), compression="zstd")
        (output / "schema").mkdir(exist_ok=True)
        (output / "schema" / (name + ".json")).write_text(
            json.dumps({field.name: str(field.type) for field in table.schema}, indent=2) + "\n")
    (output / "tools").mkdir()
    for name in ("export_typography_release.py", "validate_typography_release.py"):
        shutil.copy2(Path(__file__).with_name(name), output / "tools" / name)
    (output / "requirements.txt").write_text("numpy\nPillow\npyarrow\n")
    (output / "gallery.html").write_text(gallery(cases, fits, evaluations, font_rows), encoding="utf-8")
    (output / "README.md").write_text(
        "---\ntask_categories:\n  - image-to-image\ntags:\n  - typography\n  - font-matching\n---\n\n"
        "# Digital Defiance Typography Substitution Benchmark\n\n"
        "Local release candidate. Synthetic Latin wordmarks rendered from Google Fonts OFL files. "
        "Source families are split by case. Each candidate excludes the source face. "
        "Fits use bounding-box scaling on original wording and retain the same transform for rewrites. "
        "PNG previews use Pillow; SVG text requires the referenced font and may render differently. "
        "Scores are binary ink intersection-over-union at threshold 160. "
        "No human judgments have been collected. Font files are referenced by upstream URL and SHA-256. "
        "Review upstream license and generated asset permissions before public distribution.\n\n"
        "## Use\n\nInstall dependencies with `python -m pip install -r requirements.txt`, then run "
        "`python tools/validate_typography_release.py .`. Tables join on font_id, case_id and fit_id. "
        "Asset paths are relative to this directory. Font binaries are available from the upstream "
        "sources and must match the recorded SHA-256 for exact reproduction.\n\n"
        "## Scope and limitations\n\nThis is a synthetic Latin pilot. It contains no independently "
        "reviewed real logos, Adobe specimens or human votes. The test split holds out source families. "
        "Candidate fonts may occur in either split. The fitting algorithm scales the entire word "
        "independently in x and y, with a penalty for distortion. Rewrites reuse that transform. "
        "Pillow previews approximate SVG rendering. Browser and Illustrator round trips require "
        "separate verification. See PUBLICATION.md for publication status.\n",
        encoding="utf-8")
    (output / "CITATION.cff").write_text(
        'cff-version: 1.2.0\nmessage: "Please cite the dataset version used."\n'
        'title: "Digital Defiance Typography Substitution Benchmark"\n'
        'version: 0.1.0\ntype: dataset\nauthors:\n  - name: Digital Defiance\n',
        encoding="utf-8")
    (output / "PUBLICATION.md").write_text(
        "# Publication review\n\n"
        "This local candidate contains generated examples from the Google Fonts OFL directory. "
        "Verify each upstream license and the rights to distribute the generated assets before release. "
        "No Adobe specimens or font binaries are included.\n\n"
        "The PLATE code license applies to the exporter. A dataset license and publisher approval "
        "remain to be recorded before public distribution.\n",
        encoding="utf-8")
    manifest = {str(p.relative_to(output)): digest(p) for p in sorted(output.rglob("*")) if p.is_file()}
    (output / "manifest.json").write_text(json.dumps({"version": "0.1.0", "seed": seed,
                                                      "sha256": manifest}, indent=2) + "\n")
    return len(cases), len(fits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--families", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--phrases-per-family", type=int, default=1)
    args = parser.parse_args()
    if args.families < 4:
        parser.error("--families must be at least four")
    cases, fits = build(args.out, args.fonts, args.families, args.seed, args.phrases_per_family)
    print(f"Created {cases} cases and {fits} fits in {args.out}")


if __name__ == "__main__":
    main()
