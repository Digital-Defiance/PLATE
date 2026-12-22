"""Recompute release ink-overlap scores from the bundled PNGs."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def score(root):
    import pyarrow.parquet as pq

    cases = {r["case_id"]: r for r in pq.read_table(root / "cases.parquet").to_pylist()}
    fits = pq.read_table(root / "fits.parquet").to_pylist()
    expected = {r["fit_id"]: r for r in pq.read_table(root / "evaluations.parquet").to_pylist()}
    first = {r["case_id"]: r for r in fits if r["rank"] == 1}
    errors = []
    for fit in fits:
        case = cases[fit["case_id"]]
        reference_fit = first[fit["case_id"]]
        offset = (round(fit["origin_x"] - reference_fit["origin_x"]),
                  round(fit["origin_y"] - reference_fit["origin_y"]))
        for source_key, fit_key, metric in (
            ("source_png", "png", "original_ink_iou"),
            ("rewrite_reference_png", "rewrite_png", "rewrite_ink_iou"),
        ):
            with Image.open(root / fit[fit_key]) as rendered, Image.open(root / case[source_key]) as source:
                target = Image.new("L", rendered.size, 255)
                target.paste(source.convert("L"), offset)
                a = np.asarray(target) < 160
                b = np.asarray(rendered.convert("L")) < 160
                measured = float(np.count_nonzero(a & b) / max(1, np.count_nonzero(a | b)))
                errors.append(abs(measured - expected[fit["fit_id"]][metric]))
    return {"measurements": len(errors), "max_absolute_error": max(errors, default=0),
            "mean_absolute_error": float(np.mean(errors)) if errors else 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(args.release), indent=2))


if __name__ == "__main__":
    main()
