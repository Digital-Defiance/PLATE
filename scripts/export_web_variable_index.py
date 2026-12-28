"""Export a compact, public-safe Google/OFL variable-font index for browser matching.

Reads ``out/typographic-variable-index-full`` (100% Google Fonts OFL, zero Adobe data),
strips local filesystem paths, optionally attaches Google Fonts categories from
``web/fonts/google-catalog.json``, and writes:
  - ``variable-index.json`` (metadata, axis ranges, scaler, feature names)
  - ``variable-vectors.f16.bin`` (584 x 126 float16 descriptor matrix, ~147 KB)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

import numpy as np


def _load_categories(catalog_path: Path | None) -> Dict[str, str]:
    if not catalog_path or not catalog_path.exists():
        return {}
    return {
        entry["family"].casefold(): entry.get("category", "")
        for entry in json.loads(catalog_path.read_text())
    }


def _load_predicted_categories(cls_path: Path | None) -> Dict[str, str]:
    if not cls_path or not cls_path.exists():
        return {}
    doc = json.loads(cls_path.read_text(encoding="utf-8"))
    out: Dict[str, str] = {}
    for row in doc.get("styles", []):
        fam = (row.get("family_name") or "").casefold()
        cat = str(row.get("category") or "")
        if fam and cat:
            out[fam] = cat
    return out


def export_web_index(
    src_dir: Path,
    out_dir: Path,
    catalog_path: Path | None = None,
    classifications_path: Path | None = None,
) -> dict:
    features = json.loads((src_dir / "features.json").read_text())
    fonts_raw = json.loads((src_dir / "fonts.json").read_text())
    instances_path = src_dir / "instances.json"
    instances_raw = json.loads(instances_path.read_text()) if instances_path.exists() else None
    with np.load(src_dir / "vectors.npz") as npz:
        vectors = npz["vectors"].astype(np.float32)
        scale = npz["scale"].astype(np.float32)

    expected_rows = len(instances_raw) if instances_raw is not None else len(fonts_raw)
    if vectors.shape != (expected_rows, len(features)):
        raise ValueError(f"Shape mismatch: vectors {vectors.shape} vs {expected_rows}x{len(features)}")

    categories = _load_categories(catalog_path)
    predicted = _load_predicted_categories(classifications_path)
    backfilled = 0
    fonts_clean: List[dict] = []
    for entry in fonts_raw:
        fam = entry.get("family", "")
        if "adobe" in fam.casefold():
            raise ValueError(f"Unexpected non-OFL entry: {fam}")
        cat = categories.get(fam.casefold(), "")
        if not cat and fam.casefold() in predicted:
            cat = predicted[fam.casefold()]
            backfilled += 1
        fonts_clean.append({
            "family": fam,
            "category": cat,
            "axes": [
                {"tag": a[0], "min": float(a[1]), "default": float(a[2]), "max": float(a[3])}
                for a in entry.get("axes", [])
            ],
        })

    out_dir.mkdir(parents=True, exist_ok=True)
    if instances_raw is not None:
        # Place each font's primary (default) instance at row 0..count-1 so
        # row i == font i's default vector, followed by non-default axis presets.
        first_row_for_font: Dict[int, int] = {}
        for r, inst in enumerate(instances_raw):
            f_idx = int(inst["font_index"])
            if f_idx not in first_row_for_font:
                first_row_for_font[f_idx] = r
        missing = [f_idx for f_idx in range(len(fonts_clean)) if f_idx not in first_row_for_font]
        if missing:
            raise ValueError(f"Missing primary instance for font indices: {missing[:10]}")
        primary_rows = [first_row_for_font[f_idx] for f_idx in range(len(fonts_clean))]
        primary_set = set(primary_rows)
        extra_rows = [r for r in range(len(instances_raw)) if r not in primary_set]
        order = primary_rows + extra_rows
        vectors = vectors[order]
        instances_raw = [instances_raw[r] for r in order]

    bin_path = out_dir / "variable-vectors.f16.bin"
    vectors.astype(np.float16).tofile(bin_path)

    meta = {
        "schema": "plate-typographic-variable-v1",
        "source": "Google Fonts OFL only (no Adobe data, no font binaries)",
        "count": len(fonts_clean),
        "vector_count": int(vectors.shape[0]),
        "dim": len(features),
        "layout_dims": 66,
        "features": features,
        "scale": [round(float(x), 6) for x in scale],
        "vectors_file": bin_path.name,
        "dtype": "float16",
        "fonts": fonts_clean,
    }
    if instances_raw is not None:
        meta["instances"] = [
            {
                "f": int(inst["font_index"]),
                "a": {str(k): round(float(v), 1) for k, v in inst.get("preset", {}).items()},
            }
            for inst in instances_raw
        ]
    meta_path = out_dir / "variable-index.json"
    meta_path.write_text(json.dumps(meta, separators=(",", ":")), encoding="utf-8")

    return {
        "count": len(fonts_clean),
        "instances": int(vectors.shape[0]),
        "dim": len(features),
        "categories_backfilled_ofl": backfilled,
        "json_bytes": meta_path.stat().st_size,
        "bin_bytes": bin_path.stat().st_size,
        "total_bytes": meta_path.stat().st_size + bin_path.stat().st_size,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--src", type=Path, default=Path("out/typographic-variable-index-full"))
    p.add_argument("--catalog", type=Path, default=Path("web/fonts/google-catalog.json"))
    p.add_argument("--classifications", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("out/web-variable-index"))
    args = p.parse_args()
    print(json.dumps(export_web_index(args.src, args.out, args.catalog, args.classifications), indent=2))


if __name__ == "__main__":
    main()
