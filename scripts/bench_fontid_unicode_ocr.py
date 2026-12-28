"""Render Latin samples for the bundled English OCR worker and summarize readings.

Run prepare with Pillow and fontTools, then use web/smoke/font-ocr-preprocessing.mjs
to read the images. The benchmark uses local Google font files and never exports
font outlines. It measures OCR only, not font identification.
"""
import argparse
import base64
import io
import json
from pathlib import Path
import random
import unicodedata

from scripts.bench_google_latin_coverage import SAMPLES
from scripts.build_google_latin_coverage import slug

WORDS = {k: v for k, v in SAMPLES.items() if k != "ascii"}
WORDS["ascii"] = SAMPLES["ascii"]


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1] + 1, row[j] + 1, row[j-1] + (x != y)))
        row = nxt
    return row[-1]


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def prepare(root: Path, output: Path, count: int, seed: int) -> None:
    from fontTools.ttLib import TTFont, TTLibError
    from PIL import Image, ImageDraw, ImageFont

    folders = sorted(p for part in ("ofl", "apache", "ufl")
                     for p in (root / part).iterdir() if p.is_dir())
    random.Random(seed).shuffle(folders)
    needed = {ord(c) for word in WORDS.values() for c in word if not c.isspace()}
    selected = 0
    with output.open("x") as stream:
        for folder in folders:
            files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                           and "italic" not in p.name.lower() and "oblique" not in p.name.lower())
            if not files:
                continue
            files.sort(key=lambda p: ("regular" not in p.name.lower(), p.name))
            path = files[0]
            try:
                with TTFont(path, lazy=True) as font:
                    cmap = font.getBestCmap() or {}
                    if any(c not in cmap or cmap[c] == ".notdef" for c in needed):
                        continue
            except (OSError, TTLibError):
                continue
            for language, word in WORDS.items():
                for size in (24, 48):
                    face = ImageFont.truetype(str(path), size)
                    l, t, r, b = face.getbbox(word)
                    image = Image.new("L", (r-l+32, b-t+32), 255)
                    ImageDraw.Draw(image).text((16-l, 16-t), word, fill=0, font=face)
                    buf = io.BytesIO()
                    image.save(buf, "PNG")
                    stream.write(json.dumps({"family": folder.name, "language": language,
                                             "word": word, "size": size,
                                             "image": base64.b64encode(buf.getvalue()).decode()},
                                            ensure_ascii=False) + "\n")
            selected += 1
            if selected >= count:
                break
    if selected < count:
        print(f"Only {selected} families covered every sample")


def summarize(path: Path) -> dict:
    groups = {}
    for line in path.read_text().splitlines():
        item = json.loads(line)
        key = (item["language"], item["size"], item.get("ocr_language", ""))
        ref, read = normalize(item["word"]), normalize(item["reading"])
        edits, chars, exact, count = groups.get(key, (0, 0, 0, 0))
        groups[key] = (edits + distance(ref, read), chars + len(ref), exact + (ref == read), count + 1)
    return {f"{lang}/{size}px" + (f"/{ocr}" if ocr else ""): {"queries": count, "cer": edits / max(1, chars),
                                 "exact": exact / max(1, count)}
            for (lang, size, ocr), (edits, chars, exact, count) in sorted(groups.items())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("checkout", type=Path)
    prep.add_argument("output", type=Path)
    prep.add_argument("--families", type=int, default=12)
    prep.add_argument("--seed", type=int, default=714)
    summary = sub.add_parser("summarize")
    summary.add_argument("readings", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        if args.families < 1:
            parser.error("--families must be positive")
        prepare(args.checkout, args.output, args.families, args.seed)
    else:
        print(json.dumps(summarize(args.readings), indent=2))


if __name__ == "__main__":
    main()
