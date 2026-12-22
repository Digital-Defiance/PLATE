"""Build a small, attributed PLATE finder index from measured benchmark fits."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageChops


def preview_pair(root, case, fit, reference, rewrite):
    source_name = "rewrite_reference_png" if rewrite else "source_png"
    candidate_name = "rewrite_png" if rewrite else "png"
    with Image.open(root / case[source_name]) as src, Image.open(root / fit[candidate_name]) as dst:
        candidate = dst.convert("L")
        source = Image.new("L", candidate.size, 255)
        offset = (round(fit["origin_x"] - reference["origin_x"]),
                  round(fit["origin_y"] - reference["origin_y"]))
        source.paste(src.convert("L"), offset)
    white = Image.new("L", source.size, 255)
    boxes = [ImageChops.difference(im, white).getbbox() for im in (source, candidate)]
    boxes = [b for b in boxes if b]
    if not boxes:
        return Image.new("L", (640, 80), 255)
    box = (max(0, min(b[0] for b in boxes) - 3), max(0, min(b[1] for b in boxes) - 3),
           min(source.width, max(b[2] for b in boxes) + 3),
           min(source.height, max(b[3] for b in boxes) + 3))
    pair = [im.crop(box) for im in (source, candidate)]
    scale = min(304 / pair[0].width, 68 / pair[0].height)
    size = (max(1, round(pair[0].width * scale)), max(1, round(pair[0].height * scale)))
    canvas = Image.new("L", (640, 80), 255)
    for i, im in enumerate(pair):
        im = im.resize(size, Image.Resampling.LANCZOS)
        canvas.paste(im, (i * 320 + (320 - size[0]) // 2, (80 - size[1]) // 2))
    return canvas


def build(root, output, catalog_path):
    import pyarrow.parquet as pq
    if output.exists():
        raise ValueError("Output directory must be new")
    def table(name):
        return pq.read_table(root / (name + ".parquet")).to_pylist()
    catalog = {r["family"].casefold(): r["family"] for r in json.loads(catalog_path.read_text())}
    fonts = {r["font_id"]: r for r in table("fonts")}
    cases = {r["case_id"]: r for r in table("cases")}
    scores = {r["fit_id"]: r for r in table("evaluations")}
    fits = table("fits")
    reference = {f["case_id"]: f for f in fits if f["rank"] == 1}
    pairs = defaultdict(lambda: defaultdict(list))
    for fit in fits:
        source = fonts[cases[fit["case_id"]]["source_font_id"]]
        candidate = fonts[fit["candidate_font_id"]]
        if (source["family"].casefold() not in catalog or candidate["family"].casefold() not in catalog
                or source["family"].casefold() == candidate["family"].casefold()):
            continue
        pairs[source["font_id"]][candidate["font_id"]].append(fit)
    (output / "previews").mkdir(parents=True)
    rows = []
    for source_id, candidates in pairs.items():
        source = fonts[source_id]
        ranked = []
        for candidate_id, examples in candidates.items():
            mean = sum(scores[f["fit_id"]]["original_ink_iou"] for f in examples) / len(examples)
            rewrite = sum(scores[f["fit_id"]]["rewrite_ink_iou"] for f in examples) / len(examples)
            representative = min(examples, key=lambda f: (abs(scores[f["fit_id"]]["original_ink_iou"] - mean), f["fit_id"]))
            ranked.append((mean, len(examples), candidate_id, rewrite, representative))
        ranked.sort(key=lambda r: (-r[0], -r[1], r[2]))
        sheet = Image.new("L", (640, 640), 255)
        choices = []
        for slot, (mean, count, candidate_id, rewrite, fit) in enumerate(ranked[:4]):
            candidate, case = fonts[candidate_id], cases[fit["case_id"]]
            for mode in (0, 1):
                pair = preview_pair(root, case, fit, reference[fit["case_id"]], bool(mode))
                sheet.paste(pair, (0, (slot * 2 + mode) * 80))
            choices.append({"family": catalog[candidate["family"].casefold()], "style": candidate["style"],
                            "original_iou": round(mean, 4), "rewrite_iou": round(rewrite, 4),
                            "cases": count, "sample": case["original_text"], "rewrite": case["rewrite_text"]})
        if not choices:
            continue
        sheet.save(output / "previews" / (source_id + ".webp"), lossless=True, method=4)
        rows.append({"id": source_id, "family": catalog[source["family"].casefold()],
                     "style": source["style"], "choices": choices})
    rows.sort(key=lambda r: r["family"].casefold())
    (output / "index.json").write_text(json.dumps({"version": "1.0.0-rc.2", "rows": rows},
                                                ensure_ascii=False, separators=(",", ":")) + "\n")
    (output / "NOTICE.txt").write_text(
        "Measured previews from Digital Defiance Typography Substitution Benchmark 1.0.0-rc.2\n"
        "https://doi.org/10.5281/zenodo.25516797\n"
        "Original annotations and generated materials: CC BY 4.0 to the extent Digital Defiance holds rights.\n"
        "https://creativecommons.org/licenses/by/4.0/\n"
        "Previews cropped and resized. Google Fonts designs retain their respective rights.\n"
        "Scores average only the cases where a candidate was retrieved among the top three.\n")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--catalog", type=Path, default=Path("web/fonts/google-catalog.json"))
    args = parser.parse_args()
    print("Source families:", build(args.release, args.output, args.catalog))


if __name__ == "__main__":
    main()
