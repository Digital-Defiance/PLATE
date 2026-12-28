"""Export a compact, public-safe static Google Fonts OFL index for browser matching.

Reads ``out/typographic-space-google-v1`` (100% Google Fonts OFL, zero Adobe data),
filters strictly to families loadable via ``web/fonts/google-catalog.json``,
deduplicates identical multi-script clones on ``[:72]``, attaches OFL-only categories,
parses CSS ``weight`` + ``style`` per static cut, and writes int8-quantized vectors:
  - ``static-ofl-index.json`` (families, styles, scaler, int8 row/col quantization scale)
  - ``static-ofl-vectors.i8.bin`` (~550-750 KB raw, ~220-290 KB gzipped)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import numpy as np

from scripts.logo_to_opensource import _latin_name_priority

_WEIGHT_TOKENS: Tuple[Tuple[str, int], ...] = (
    ("extrablack", 900),
    ("ultrablack", 900),
    ("heavy", 900),
    ("black", 900),
    ("extrabold", 800),
    ("ultrabold", 800),
    ("semibold", 600),
    ("demibold", 600),
    ("bold", 700),
    ("medium", 500),
    ("extralight", 200),
    ("ultralight", 200),
    ("thin", 100),
    ("hairline", 100),
    ("light", 300),
    ("regular", 400),
    ("book", 400),
    ("normal", 400),
)


def parse_static_variant(style_name: str, variants: List[str]) -> Tuple[str, str]:
    """Map a style name to the closest ``(weight, style)`` supported by Google Fonts CSS2."""
    low = re.sub(r"[\s_-]+", "", (style_name or "").casefold())
    is_italic = "italic" in low or "oblique" in low
    target_w = 400
    for tok, w in _WEIGHT_TOKENS:
        if tok in low:
            target_w = w
            break
    avail: List[Tuple[int, bool]] = []
    for v in variants or ["400"]:
        m = re.match(r"^(\d{3})(i?)$", str(v))
        if m:
            avail.append((int(m.group(1)), bool(m.group(2))))
    if not avail:
        return str(target_w), ("italic" if is_italic else "normal")
    same_slant = [a for a in avail if a[1] == is_italic] or avail
    best = min(same_slant, key=lambda a: abs(a[0] - target_w))
    return str(best[0]), ("italic" if best[1] else "normal")


def export_static_ofl_index(
    src_dir: Path,
    catalog_path: Path,
    out_dir: Path,
    classifications_path: Optional[Path] = None,
    dedup_tol: float = 0.008,
) -> dict:
    features = json.loads((src_dir / "features.json").read_text(encoding="utf-8"))
    styles_raw = json.loads((src_dir / "styles.json").read_text(encoding="utf-8"))
    with np.load(src_dir / "vectors.npz") as npz:
        vectors = npz["vectors"].astype(np.float32)
        scale = npz["scale"].astype(np.float32)

    catalog: Dict[str, dict] = {
        e["family"].casefold(): e
        for e in json.loads(catalog_path.read_text(encoding="utf-8"))
    }
    pred_cats: Dict[str, str] = {}
    if classifications_path and classifications_path.exists():
        doc = json.loads(classifications_path.read_text(encoding="utf-8"))
        for row in doc.get("styles", []):
            k = row.get("key", "")
            c = str(row.get("category", ""))
            if k and c:
                pred_cats[k] = c

    # Filter strictly to catalog-loadable Google Fonts and collapse exact multi-script clones.
    kept_indices: List[int] = []
    kept_vecs_72: List[np.ndarray] = []
    kept_entries: List[dict] = []

    for idx, meta in enumerate(styles_raw):
        fam_raw = str(meta.get("family_name") or "")
        if "adobe" in fam_raw.casefold():
            raise ValueError(f"Unexpected non-OFL entry: {fam_raw}")
        cat_entry = catalog.get(fam_raw.casefold())
        if cat_entry is None:
            continue
        canon_fam = str(cat_entry["family"])
        cat_label = str(cat_entry.get("category") or pred_cats.get(meta.get("key", ""), "") or "")
        weight, slant = parse_static_variant(meta.get("style_name", ""), cat_entry.get("variants", []))
        v72 = np.nan_to_num(vectors[idx, :72], nan=-999.0)

        dup_pos = -1
        for pos, prev in enumerate(kept_vecs_72):
            if float(np.mean(np.abs(v72 - prev))) < dedup_tol:
                dup_pos = pos
                break
        rec = {
            "family": canon_fam,
            "style_name": str(meta.get("style_name") or canon_fam),
            "category": cat_label,
            "weight": weight,
            "style": slant,
        }
        if dup_pos >= 0:
            if _latin_name_priority(canon_fam) < _latin_name_priority(kept_entries[dup_pos]["family"]):
                kept_indices[dup_pos] = idx
                kept_vecs_72[dup_pos] = v72
                kept_entries[dup_pos] = rec
        else:
            kept_indices.append(idx)
            kept_vecs_72.append(v72)
            kept_entries.append(rec)

    sub_vecs = vectors[np.array(kept_indices, dtype=np.int32)]

    # Compact int8 quantization: -128 encodes NaN; [-127..127] encodes normalized (x - center) / q_step.
    with np.errstate(invalid="ignore"):
        center = np.nan_to_num(np.nanmedian(sub_vecs, axis=0)).astype(np.float32)
        max_abs = np.nanmax(np.abs(sub_vecs - center), axis=0)
    q_step = np.maximum(np.nan_to_num(max_abs) / 127.0, 1e-4).astype(np.float32)

    q_mat = np.full(sub_vecs.shape, -128, dtype=np.int8)
    finite = np.isfinite(sub_vecs)
    scaled = np.clip(np.rint((np.where(finite, sub_vecs, center) - center) / q_step), -127, 127).astype(np.int8)
    q_mat = np.where(finite, scaled, np.int8(-128))

    # Deduplicate family table to keep JSON compact.
    fam_list: List[str] = []
    fam_cats: List[str] = []
    fam_to_id: Dict[str, int] = {}
    compact_styles: List[list] = []
    for rec in kept_entries:
        fk = rec["family"]
        if fk not in fam_to_id:
            fam_to_id[fk] = len(fam_list)
            fam_list.append(fk)
            fam_cats.append(rec["category"])
        # [family_id, weight_int, is_italic_0_or_1]
        compact_styles.append([
            fam_to_id[fk],
            int(rec["weight"]),
            1 if rec["style"] == "italic" else 0,
        ])

    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = out_dir / "static-ofl-vectors.i8.bin"
    q_mat.tofile(bin_path)

    notice_path = out_dir / "NOTICE.txt"
    notice_path.write_text(
        "Static Google Fonts OFL typographic descriptor index.\n"
        "Derived strictly from open-source Google Fonts (OFL/Apache-2.0); contains zero Adobe data and zero font outlines.\n",
        encoding="utf-8",
    )

    meta_doc = {
        "schema": "plate-typographic-static-ofl-v1",
        "source": "Google Fonts OFL/Apache catalog only (zero Adobe data, zero font binaries)",
        "count": len(compact_styles),
        "family_count": len(fam_list),
        "dim": len(features),
        "layout_dims": 66,
        "features": features,
        "scale": [round(float(x), 6) for x in scale],
        "q_center": [round(float(x), 6) for x in center],
        "q_step": [round(float(x), 6) for x in q_step],
        "nan_sentinel": -128,
        "vectors_file": bin_path.name,
        "dtype": "int8",
        "families": fam_list,
        "categories": fam_cats,
        "styles": compact_styles,
    }
    meta_path = out_dir / "static-ofl-index.json"
    meta_path.write_text(json.dumps(meta_doc, separators=(",", ":")), encoding="utf-8")

    return {
        "styles": len(compact_styles),
        "families": len(fam_list),
        "dim": len(features),
        "json_bytes": meta_path.stat().st_size,
        "bin_bytes": bin_path.stat().st_size,
        "total_bytes": meta_path.stat().st_size + bin_path.stat().st_size,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--src", type=Path, default=Path("out/typographic-space-google-v1"))
    p.add_argument("--catalog", type=Path, default=Path("web/fonts/google-catalog.json"))
    p.add_argument("--classifications", type=Path, default=Path("out/typographic-classifications/google-static.json"))
    p.add_argument("--out", type=Path, default=Path("web/fonts/static-ofl"))
    args = p.parse_args()
    print(json.dumps(export_static_ofl_index(args.src, args.catalog, args.out, args.classifications), indent=2))


if __name__ == "__main__":
    main()
