"""Compare scored browser runs on coordinate-preserving logo variants."""
import argparse
import html
import json
import os
from pathlib import Path


def summarize(folders, output):
    runs = []
    cards = []
    for folder in folders:
        data = json.loads((folder / "scored.json").read_text())
        rows = []
        for case in data["cases"]:
            score = case.get("text_vs_reference", {}).get("iou")
            row = {"case": case["case"], "ocr": case.get("initial", {}).get("words", ""),
                   "exact_ocr": case["ocr_exact"], "manual_fallback": case.get("manualFallback", False),
                   "font": case.get("corrected", {}).get("family"), "iou": score,
                   "error": case.get("error")}
            rows.append(row)
            esc = lambda value: html.escape(str(value), quote=True)
            images = []
            for kind in ("source", "reference", "text", "overlay"):
                file = folder / f"{case['case']}-{kind}.png"
                if file.exists():
                    url = os.path.relpath(file, output)
                    images.append(f"<figure><figcaption>{kind}</figcaption><img src='{esc(url)}'></figure>")
            label = case.get("inputVariant", folder.name)
            cards.append(f"<section><h2>{esc(label)} · {esc(case['case'])}</h2>"
                         f"<p>OCR: {esc(row['ocr'])} · Exact: {row['exact_ocr']} · "
                         f"Font: {esc(row['font'])} · IoU: {esc(score)}</p>"
                         f"<article>{''.join(images)}</article></section>")
        runs.append({"variant": data["cases"][0].get("inputVariant", folder.name) if data["cases"] else folder.name,
                     "cases": rows})
    output.mkdir(parents=True, exist_ok=False)
    (output / "summary.json").write_text(json.dumps(runs, ensure_ascii=False, indent=2) + "\n")
    page = """<!doctype html><meta charset="utf-8"><title>PLATE raster stress test</title>
<style>body{font:16px system-ui;max-width:1200px;margin:2rem auto}section{border-top:1px solid #ccc}
article{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}figure{margin:0}
img{max-width:100%;background:white}figcaption{font-weight:bold}</style>
<h1>Raster stress test</h1><p>Source is the input variant. Reference is the clean crop.
Blue is source ink, pink replacement, purple overlap. Text fits may use corrected transcription.</p>"""
    (output / "review.html").write_text(page + "".join(cards))
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    summarize(args.folders, args.out)
