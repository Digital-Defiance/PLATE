"""Extract 126-feature typographic-space vectors for Adobe atlases and classify styles.

Provides two capabilities:
  1. ``build-space``: Multiprocess extraction of ``typographic_space.describe()`` vectors
     across an atlas directory (e.g. ``out/fontid-full-styles-1/atlases`` -> 35k styles).
  2. ``classify``: Rule-based typographic classification (category, width, weight,
     contrast, slant, x-height, geometric/humanist cues) purely from numeric features,
     with validation against ``web/fonts/google-catalog.json`` for Google/OFL indexes.

All Adobe-derived outputs stay strictly local under ``out/`` (never shipped to ``web/dist/``).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import time
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from scipy.optimize import minimize

from scripts.font_shape_finder import CHARS, read_atlas
from scripts.typographic_space import FEATURES, describe, fit_scaler

_IDX = {name: i for i, name in enumerate(FEATURES)}
_UPPER_REF = [c for c in "ABCDEFGHKLMNOPQRSTUVWXYZ" if c in CHARS]
_LOWER_REF = [c for c in "abcdefghklmnoprstuvxyz" if c in CHARS]
_MONO_TEST = [c for c in "iIljtWMmw" if c in CHARS]
_MODEL_CLASSES = ("Sans Serif", "Serif", "Monospace")


def _augment_features(X: np.ndarray) -> np.ndarray:
    """Append scale-invariant monospace width CV, I/H ratio, and stroke ratio."""
    mono_cols = [_IDX["ink_width_" + c] for c in _MONO_TEST]
    mw = X[:, mono_cols]
    with np.errstate(invalid="ignore", divide="ignore"):
        m_std = np.nanstd(mw, axis=1)
        m_mean = np.nanmean(mw, axis=1)
        w_cv = np.where(m_mean > 1e-4, m_std / m_mean, np.nan)
        w_i = X[:, _IDX["ink_width_I"]]
        w_h = X[:, _IDX["ink_width_H"]]
        ih = np.where(w_h > 1e-4, w_i / w_h, np.nan)
        vs = X[:, _IDX["vertical_stroke"]]
        hs = X[:, _IDX["horizontal_stroke"]]
        hv = np.where((vs > 1e-4) & (hs > 1e-4), np.log(vs / hs), np.nan)
    return np.column_stack([X, w_cv, ih, hv]).astype(np.float32)


def train_ofl_category_model(
    index_dir: Path,
    catalog_path: Path,
    meta_file: str = "styles.json",
    reg: float = 25.0,
) -> dict:
    """Train a tiny L2-regularized multinomial logistic model strictly on Google/OFL data.

    Reports 5-fold family-grouped cross-validation accuracy (zero family leakage).
    """
    with np.load(index_dir / "vectors.npz") as npz:
        X_raw = npz["vectors"].astype(np.float32)
    metas = json.loads((index_dir / meta_file).read_text(encoding="utf-8"))
    catalog = {
        e["family"].casefold(): e.get("category", "")
        for e in json.loads(catalog_path.read_text(encoding="utf-8"))
    }
    y_str = np.array([catalog.get((m.get("family_name") or m.get("family") or "").casefold(), "") for m in metas])
    mask = np.isin(y_str, _MODEL_CLASSES)
    X_aug = _augment_features(X_raw[mask])
    y = np.array([_MODEL_CLASSES.index(c) for c in y_str[mask]], dtype=np.int64)
    fams = np.array([(m.get("family_name") or m.get("family") or "").casefold() for m, ok in zip(metas, mask) if ok])

    def fit_one(X_tr: np.ndarray, y_tr: np.ndarray):
        med = np.nan_to_num(np.nanmedian(X_tr, axis=0))
        Xi = np.where(np.isfinite(X_tr), X_tr, med)
        mu = Xi.mean(axis=0)
        sd = np.maximum(Xi.std(axis=0), 1e-4)
        Xs = np.clip((Xi - mu) / sd, -5.0, 5.0).astype(np.float64)
        n, d = Xs.shape
        K = len(_MODEL_CLASSES)
        Y = np.eye(K)[y_tr]

        def loss_grad(w: np.ndarray):
            W = w[:d * K].reshape(d, K)
            b = w[d * K:]
            logits = Xs @ W + b
            logits -= logits.max(axis=1, keepdims=True)
            P = np.exp(logits)
            P /= P.sum(axis=1, keepdims=True)
            loss = -np.log(np.maximum(P[np.arange(n), y_tr], 1e-12)).mean() + 0.5 * reg / n * (W * W).sum()
            diff = (P - Y) / n
            gW = Xs.T @ diff + reg / n * W
            gb = diff.sum(axis=0)
            return float(loss), np.r_[gW.ravel(), gb]

        res = minimize(loss_grad, np.zeros(d * K + K), jac=True, method="L-BFGS-B", options={"maxiter": 250})
        return res.x[:d * K].reshape(d, K), res.x[d * K:], med, mu, sd

    # 5-fold family-grouped CV
    uniq_fams = sorted(set(fams))
    rng = np.random.default_rng(42)
    perm = rng.permutation(len(uniq_fams))
    fold_of = {uniq_fams[i]: int(perm[i] % 5) for i in range(len(uniq_fams))}
    folds = np.array([fold_of[f] for f in fams])
    cv_preds = np.zeros_like(y)
    with np.errstate(all="ignore"):
        for f in range(5):
            tr, te = folds != f, folds == f
            W, b, med, mu, sd = fit_one(X_aug[tr], y[tr])
            Xt = np.clip((np.where(np.isfinite(X_aug[te]), X_aug[te], med) - mu) / sd, -5.0, 5.0)
            cv_preds[te] = (Xt @ W + b).argmax(axis=1)
        W_full, b_full, med_full, mu_full, sd_full = fit_one(X_aug, y)

    cv_acc = float((cv_preds == y).mean())
    conf: Dict[str, int] = {}
    for t, p in zip(y, cv_preds):
        if t != p:
            k = f"{_MODEL_CLASSES[t]}->{_MODEL_CLASSES[p]}"
            conf[k] = conf.get(k, 0) + 1

    return {
        "schema": "plate-ofl-category-logreg-v1",
        "source": "Google Fonts OFL catalog only (zero Adobe data)",
        "classes": list(_MODEL_CLASSES),
        "dim": int(X_aug.shape[1]),
        "reg": float(reg),
        "cv_5fold_family_accuracy": round(cv_acc, 4),
        "cv_confusion": dict(sorted(conf.items(), key=lambda x: -x[1])),
        "evaluated_styles": int(len(y)),
        "evaluated_families": int(len(uniq_fams)),
        "med": [round(float(x), 6) for x in med_full],
        "mu": [round(float(x), 6) for x in mu_full],
        "sd": [round(float(x), 6) for x in sd_full],
        "W": [[round(float(v), 6) for v in row] for row in W_full],
        "b": [round(float(v), 6) for v in b_full],
    }


def predict_category_batch(vectors: np.ndarray, model: dict) -> Tuple[List[str], np.ndarray]:
    """Predict ``(category, confidence)`` for a batch of 126-feature vectors."""
    X_aug = _augment_features(vectors.astype(np.float32))
    med = np.asarray(model["med"], dtype=np.float64)
    mu = np.asarray(model["mu"], dtype=np.float64)
    sd = np.asarray(model["sd"], dtype=np.float64)
    W = np.asarray(model["W"], dtype=np.float64)
    b = np.asarray(model["b"], dtype=np.float64)
    classes = list(model["classes"])
    with np.errstate(all="ignore"):
        Xs = np.clip((np.where(np.isfinite(X_aug), X_aug, med) - mu) / sd, -5.0, 5.0)
        logits = Xs @ W + b
        logits -= logits.max(axis=1, keepdims=True)
        P = np.exp(logits)
        P /= P.sum(axis=1, keepdims=True)
    idx = P.argmax(axis=1)
    conf = P.max(axis=1)
    return [classes[int(i)] for i in idx], conf.astype(np.float32)


def _safe(vec: np.ndarray, name: str) -> Optional[float]:
    i = _IDX.get(name)
    if i is None or i >= len(vec):
        return None
    v = float(vec[i])
    return v if np.isfinite(v) else None


def _median_widths(vec: np.ndarray, chars: Sequence[str]) -> Optional[float]:
    vals = []
    for c in chars:
        v = _safe(vec, "ink_width_" + c)
        if v is not None and v > 0:
            vals.append(v)
    return float(np.median(vals)) if len(vals) >= 3 else None


def _width_cv(vec: np.ndarray, chars: Sequence[str]) -> Optional[float]:
    vals = []
    for c in chars:
        v = _safe(vec, "ink_width_" + c)
        if v is not None and v > 0:
            vals.append(v)
    if len(vals) < 5:
        return None
    arr = np.asarray(vals, dtype=np.float32)
    mean = float(arr.mean())
    return float(arr.std() / mean) if mean > 1e-6 else None


def classify_vector(vec: np.ndarray, style_name: str = "") -> Dict[str, object]:
    """Classify one 126-feature typographic descriptor vector.

    Returns primary ``category`` (``Serif``, ``Slab Serif``, ``Sans Serif``,
    ``Monospace``) plus ``width_class``, ``weight_class``, ``contrast_class``,
    ``slant_class``, ``x_height_class``, ``tags``, and key numeric ``metrics``.
    """
    flare = _safe(vec, "terminal_flare")
    stroke = _safe(vec, "stroke")
    v_stroke = _safe(vec, "vertical_stroke")
    h_stroke = _safe(vec, "horizontal_stroke")
    slant = _safe(vec, "slant")
    density = _safe(vec, "density")
    xh = _safe(vec, "x_height")
    w_up = _median_widths(vec, _UPPER_REF)
    w_lo = _median_widths(vec, _LOWER_REF)
    w_cv = _width_cv(vec, _MONO_TEST)

    contrast = (v_stroke / h_stroke) if (v_stroke and h_stroke and h_stroke > 1e-4) else None
    hv_ratio = (h_stroke / v_stroke) if (v_stroke and h_stroke and v_stroke > 1e-4) else None

    # Monospace: narrow + wide letters have nearly identical ink width.
    is_mono = w_cv is not None and w_cv <= 0.16

    # Serif vs slab vs sans from terminal flare + horizontal/vertical stroke ratio.
    # For very heavy weights, serifs merge visually into the stem; threshold accounts for flare.
    if flare is not None and flare >= 1.07:
        if hv_ratio is not None and hv_ratio >= 0.72 and (stroke is None or stroke < 0.24):
            category = "Slab Serif"
        else:
            category = "Serif"
    elif flare is not None and flare >= 0.96 and contrast is not None and contrast >= 1.85:
        category = "Serif"
    else:
        category = "Sans Serif"

    if is_mono:
        primary = "Monospace"
    else:
        primary = category

    # Width class from median uppercase/lowercase ink width (in cap units).
    w_ref = w_up if w_up is not None else w_lo
    if w_ref is None:
        width_class = "unknown"
    elif w_ref < 0.56:
        width_class = "condensed"
    elif w_ref < 0.66:
        width_class = "narrow"
    elif w_ref < 0.80:
        width_class = "normal"
    elif w_ref < 0.94:
        width_class = "wide"
    else:
        width_class = "extended"

    # Weight class from vertical stroke / ridge stroke (in cap units).
    st_ref = v_stroke if v_stroke is not None else stroke
    if st_ref is None:
        weight_class = "unknown"
    elif st_ref < 0.085:
        weight_class = "thin"
    elif st_ref < 0.125:
        weight_class = "light"
    elif st_ref < 0.175:
        weight_class = "regular"
    elif st_ref < 0.215:
        weight_class = "medium"
    elif st_ref < 0.265:
        weight_class = "bold"
    else:
        weight_class = "heavy"

    # Stroke contrast class.
    if contrast is None:
        contrast_class = "unknown"
    elif contrast < 1.25:
        contrast_class = "low-contrast"
    elif contrast < 1.85:
        contrast_class = "moderate-contrast"
    else:
        contrast_class = "high-contrast"

    # Slant class.
    if slant is None:
        slant_class = "unknown"
    elif abs(slant) >= 0.11:
        slant_class = "italic"
    else:
        slant_class = "upright"

    # x-height class.
    if xh is None:
        xh_class = "unknown"
    elif xh < 0.64:
        xh_class = "low-x"
    elif xh <= 0.75:
        xh_class = "normal-x"
    else:
        xh_class = "tall-x"

    # Geometric cue: circular 'O' fill/variance close to ideal circle + low contrast + sans.
    o_var_x = _safe(vec, "O_var_x")
    o_var_y = _safe(vec, "O_var_y")
    is_geometric = (
        primary == "Sans Serif"
        and contrast_class == "low-contrast"
        and o_var_x is not None
        and o_var_y is not None
        and abs(o_var_x - o_var_y) < 0.025
        and o_var_x >= 0.115
    )

    tags: List[str] = [primary.lower().replace(" ", "-")]
    if is_mono and category != "Sans Serif":
        tags.append(category.lower().replace(" ", "-"))
    if width_class not in ("normal", "unknown"):
        tags.append(width_class)
    if weight_class != "unknown":
        tags.append(weight_class)
    if contrast_class == "high-contrast":
        tags.append("high-contrast")
    elif contrast_class == "low-contrast" and primary == "Sans Serif":
        tags.append("monoline")
    if slant_class == "italic":
        tags.append("italic")
    if is_geometric:
        tags.append("geometric")
    if xh_class == "tall-x":
        tags.append("tall-x")
    elif xh_class == "low-x":
        tags.append("low-x")

    return {
        "category": primary,
        "base_category": category,
        "width_class": width_class,
        "weight_class": weight_class,
        "contrast_class": contrast_class,
        "slant_class": slant_class,
        "x_height_class": xh_class,
        "is_mono": bool(is_mono),
        "is_geometric": bool(is_geometric),
        "tags": tags,
        "metrics": {
            "flare": round(flare, 3) if flare is not None else None,
            "stroke": round(st_ref, 3) if st_ref is not None else None,
            "contrast": round(contrast, 3) if contrast is not None else None,
            "width_ref": round(w_ref, 3) if w_ref is not None else None,
            "width_cv": round(w_cv, 3) if w_cv is not None else None,
            "slant": round(slant, 3) if slant is not None else None,
            "x_height": round(xh, 3) if xh is not None else None,
            "density": round(density, 3) if density is not None else None,
        },
    }


def _describe_one(task: Tuple[Path, dict]) -> Optional[Tuple[dict, np.ndarray]]:
    atlas_subdir, row = task
    key = row.get("key", "")
    try:
        doc, glyphs = read_atlas(atlas_subdir, key)
        vec = describe(doc, glyphs)
        if np.isfinite(vec[:len(CHARS)]).sum() < 20:
            return None
        meta = {
            "key": key,
            "slug": row.get("slug", ""),
            "family_name": row.get("family_name", ""),
            "style_name": row.get("style_name", ""),
            "foundry": row.get("foundry", ""),
            "source": row.get("source", ""),
        }
        return meta, vec.astype(np.float32)
    except (OSError, ValueError, KeyError):
        return None


def build_space_index(atlas_dir: Path, out_dir: Path, workers: int = 6, limit: int = 0) -> dict:
    t0 = time.perf_counter()
    atlas_subdir = atlas_dir / "atlas"
    csv_path = atlas_dir / "index.csv"
    tasks: List[Tuple[Path, dict]] = []
    seen = set()
    with csv_path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if str(row.get("glyph_ok", "1")) != "1":
                continue
            k = row.get("key", "")
            if not k or k in seen:
                continue
            seen.add(k)
            tasks.append((atlas_subdir, row))
    if limit > 0:
        tasks = tasks[:limit]

    metas: List[dict] = []
    vecs: List[np.ndarray] = []
    with ProcessPoolExecutor(max_workers=max(1, workers)) as pool:
        for i, res in enumerate(pool.map(_describe_one, tasks, chunksize=64), 1):
            if res is not None:
                m, v = res
                metas.append(m)
                vecs.append(v)
            if i % 5000 == 0:
                print(f"  {i}/{len(tasks)} ({time.perf_counter() - t0:.1f}s)", flush=True)

    if not vecs:
        raise ValueError("No valid atlases extracted")
    mat = np.stack(vecs).astype(np.float32)
    _, scale = fit_scaler(mat)

    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_dir / "vectors.npz", vectors=mat, scale=scale)
    (out_dir / "styles.json").write_text(json.dumps(metas, ensure_ascii=False), encoding="utf-8")
    (out_dir / "features.json").write_text(json.dumps(FEATURES), encoding="utf-8")

    dt = time.perf_counter() - t0
    return {
        "styles": len(metas),
        "attempted": len(tasks),
        "features": int(mat.shape[1]),
        "vectors_bytes": (out_dir / "vectors.npz").stat().st_size,
        "seconds": round(dt, 2),
        "out": str(out_dir),
    }


def classify_index(
    index_dir: Path,
    out_path: Path,
    meta_file: str = "styles.json",
    catalog_path: Optional[Path] = None,
    model_path: Optional[Path] = None,
) -> dict:
    feats = json.loads((index_dir / "features.json").read_text(encoding="utf-8"))
    if feats != FEATURES:
        raise ValueError("Feature schema mismatch")
    with np.load(index_dir / "vectors.npz") as npz:
        vectors = npz["vectors"].astype(np.float32)
    metas = json.loads((index_dir / meta_file).read_text(encoding="utf-8"))
    if len(metas) != len(vectors):
        raise ValueError("Metadata/vector count mismatch")

    model = json.loads(model_path.read_text(encoding="utf-8")) if (model_path and model_path.exists()) else None
    model_preds: Optional[List[str]] = None
    model_confs: Optional[np.ndarray] = None
    if model is not None:
        model_preds, model_confs = predict_category_batch(vectors, model)

    catalog: Dict[str, str] = {}
    if catalog_path and catalog_path.exists():
        for entry in json.loads(catalog_path.read_text(encoding="utf-8")):
            catalog[entry["family"].casefold()] = entry.get("category", "")

    rows: List[dict] = []
    cat_counts: Dict[str, int] = {}
    width_counts: Dict[str, int] = {}
    weight_counts: Dict[str, int] = {}
    tag_counts: Dict[str, int] = {}

    eval_total = 0
    eval_correct = 0
    eval_confusion: Dict[str, int] = {}
    filled_uncat = []

    for i, (meta, vec) in enumerate(zip(metas, vectors)):
        fam = meta.get("family_name") or meta.get("family") or ""
        style = meta.get("style_name") or fam
        cls = classify_vector(vec, style_name=style)
        if model_preds is not None and model_confs is not None:
            mcat = model_preds[i]
            mconf = float(model_confs[i])
            cls["rule_category"] = cls["category"]
            cls["category"] = mcat
            cls["category_confidence"] = round(mconf, 4)
            tags = [t for t in cls["tags"] if t not in ("serif", "slab-serif", "sans-serif", "monospace")]  # type: ignore[union-attr]
            base_tag = mcat.lower().replace(" ", "-")
            # Preserve slab-serif nuance when rule agrees it's slab and model agrees it's serif.
            if mcat == "Serif" and cls["base_category"] == "Slab Serif":
                tags.insert(0, "slab-serif")
            tags.insert(0, base_tag)
            cls["tags"] = tags
        rec = {
            "key": meta.get("key", ""),
            "slug": meta.get("slug", ""),
            "family_name": fam,
            "style_name": style,
            **cls,
        }
        cat = str(cls["category"])
        wc = str(cls["width_class"])
        wtc = str(cls["weight_class"])
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        width_counts[wc] = width_counts.get(wc, 0) + 1
        weight_counts[wtc] = weight_counts.get(wtc, 0) + 1
        for t in cls["tags"]:  # type: ignore[union-attr]
            tag_counts[t] = tag_counts.get(t, 0) + 1

        if catalog:
            gt = catalog.get(fam.casefold(), "")
            rec["catalog_category"] = gt
            if gt in ("Serif", "Sans Serif", "Monospace"):
                pred = "Serif" if cat in ("Serif", "Slab Serif") else cat
                eval_total += 1
                if pred == gt:
                    eval_correct += 1
                else:
                    k = f"{gt}->{pred}"
                    eval_confusion[k] = eval_confusion.get(k, 0) + 1
            elif not gt:
                filled_uncat.append({
                    "family": fam,
                    "predicted": cat,
                    "confidence": cls.get("category_confidence"),
                    "tags": cls["tags"],
                })
        rows.append(rec)

    summary = {
        "count": len(rows),
        "model_used": model["schema"] if model else "rule-only",
        "categories": dict(sorted(cat_counts.items(), key=lambda x: -x[1])),
        "widths": dict(sorted(width_counts.items(), key=lambda x: -x[1])),
        "weights": dict(sorted(weight_counts.items(), key=lambda x: -x[1])),
        "top_tags": dict(sorted(tag_counts.items(), key=lambda x: -x[1])[:15]),
    }
    if eval_total:
        summary["catalog_eval"] = {
            "evaluated": eval_total,
            "correct": eval_correct,
            "accuracy": round(eval_correct / eval_total, 4),
            "confusion": dict(sorted(eval_confusion.items(), key=lambda x: -x[1])),
            "uncategorized_filled": len(filled_uncat),
            "uncategorized_sample": filled_uncat[:15],
        }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"summary": summary, "styles": rows}, ensure_ascii=False),
        encoding="utf-8",
    )
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build-space")
    pb.add_argument("--atlas-dir", type=Path, default=Path("out/fontid-full-styles-1/atlases"))
    pb.add_argument("--out", type=Path, default=Path("out/adobe-typographic-space-v1"))
    pb.add_argument("--workers", type=int, default=6)
    pb.add_argument("--limit", type=int, default=0)

    pt = sub.add_parser("train-model")
    pt.add_argument("--index", type=Path, default=Path("out/typographic-space-google-v1"))
    pt.add_argument("--catalog", type=Path, default=Path("web/fonts/google-catalog.json"))
    pt.add_argument("--meta-file", default="styles.json")
    pt.add_argument("--reg", type=float, default=25.0)
    pt.add_argument("--out", type=Path, default=Path("out/typographic-classifications/ofl-category-model.json"))

    pc = sub.add_parser("classify")
    pc.add_argument("--index", type=Path, required=True)
    pc.add_argument("--meta-file", default="styles.json")
    pc.add_argument("--catalog", type=Path, default=Path("web/fonts/google-catalog.json"))
    pc.add_argument("--model", type=Path, default=None)
    pc.add_argument("--out", type=Path, required=True)

    args = p.parse_args()
    if args.cmd == "build-space":
        print(json.dumps(build_space_index(args.atlas_dir, args.out, args.workers, args.limit), indent=2))
    elif args.cmd == "train-model":
        model = train_ofl_category_model(args.index, args.catalog, args.meta_file, args.reg)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(model, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in model.items() if k not in ("med", "mu", "sd", "W", "b")}, indent=2))
    else:
        print(json.dumps(classify_index(args.index, args.out, args.meta_file, args.catalog, args.model), indent=2))


if __name__ == "__main__":
    main()
