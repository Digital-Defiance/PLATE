"""Validate a Digital Defiance typography release and summarize its scores."""
import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def validate(root):
    import pyarrow.parquet as pq

    manifest = json.loads((root / "manifest.json").read_text())
    for name, expected in manifest["sha256"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError(f"Invalid manifest path: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch: {name}")

    tables = {name: pq.read_table(root / (name + ".parquet")).to_pylist()
              for name in ("fonts", "cases", "fits", "evaluations")}
    fonts = {row["font_id"]: row for row in tables["fonts"]}
    cases = {row["case_id"]: row for row in tables["cases"]}
    fits = {row["fit_id"]: row for row in tables["fits"]}
    for name, index in (("fonts", fonts), ("cases", cases), ("fits", fits)):
        if len(index) != len(tables[name]):
            raise ValueError(f"Duplicate IDs in {name}")

    def asset(name):
        if name not in manifest["sha256"]:
            raise ValueError(f"Unlisted asset: {name}")
        return root / name

    splits = {}
    for case in cases.values():
        source = fonts[case["source_font_id"]]
        family = source["family"].casefold()
        if splits.setdefault(family, case["split"]) != case["split"]:
            raise ValueError(f"Family appears in multiple splits: {family}")
        for key in ("source_png", "degraded_png", "rewrite_reference_png"):
            asset(case[key])

    for fit in fits.values():
        case = cases[fit["case_id"]]
        if fit["candidate_font_id"] == case["source_font_id"]:
            raise ValueError("Source font used as substitute")
        fonts[fit["candidate_font_id"]]
        for key, text_key in (("svg", "original_text"), ("rewrite_svg", "rewrite_text")):
            svg = ET.parse(asset(fit[key]))
            text = svg.find(".//{http://www.w3.org/2000/svg}text")
            if text is None or text.text != case[text_key]:
                raise ValueError(f"Missing or incorrect live text in {fit[key]}")
        asset(fit["png"])
        asset(fit["rewrite_png"])

    evaluations = tables["evaluations"]
    if len(evaluations) != len(fits) or {r["fit_id"] for r in evaluations} != set(fits):
        raise ValueError("Evaluations must correspond one-to-one with fits")
    for row in evaluations:
        if not all(0 <= row[key] <= 1 for key in ("original_ink_iou", "rewrite_ink_iou")):
            raise ValueError("Invalid IoU score")
    return {"version": manifest["version"], "fonts": len(fonts), "cases": len(cases),
            "fits": len(fits), "mean_original_ink_iou": sum(r["original_ink_iou"] for r in evaluations) / len(evaluations),
            "mean_rewrite_ink_iou": sum(r["rewrite_ink_iou"] for r in evaluations) / len(evaluations)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.release), indent=2))


if __name__ == "__main__":
    main()
