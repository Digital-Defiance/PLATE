"""Build a local offline Adobe-style -> Free Google/OFL (+ variable) substitution table.

Uses the 126-feature ``typographic_space`` indexes plus the OFL-only category
classifications to map all 35,055 Adobe styles to:
  - Top static Google/OFL substitutes (unique families, category-compatible)
  - Top variable Google/OFL substitutes (Latin-deduped, Latin-name preferred,
    category-compatible)

Strictly local/private under ``out/`` (never copied into ``web/dist/``).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import time
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from scripts.logo_to_opensource import _latin_name_priority
from scripts.typographic_space import LAYOUT

_DEDUP_TOL = 0.012


def _load_index_raw(index_dir: Path, meta_file: str) -> Tuple[np.ndarray, np.ndarray, List[dict]]:
    with np.load(index_dir / "vectors.npz") as npz:
        vectors = npz["vectors"].astype(np.float32)
        scale = npz["scale"].astype(np.float32)
    metas = json.loads((index_dir / meta_file).read_text(encoding="utf-8"))
    return vectors, scale, metas


def _load_categories(cls_path: Optional[Path]) -> Tuple[List[str], List[dict]]:
    if not cls_path or not cls_path.exists():
        return [], []
    doc = json.loads(cls_path.read_text(encoding="utf-8"))
    styles = doc.get("styles", [])
    return [str(s.get("category", "")) for s in styles], styles


def _vectorized_distances_chunk(
    Q: np.ndarray,
    C: np.ndarray,
    scale: np.ndarray,
    layout_weight: float = 0.5,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute ``(total, layout, style)`` distances for batch ``Q (B,D)`` vs ``C (M,D)``.

    Matches ``scripts.typographic_space.distances`` exactly.
    """
    q_fin = np.isfinite(Q)
    c_fin = np.isfinite(C)
    # Broadcast: (B, M, D) can be large for M=8655, so callers pass small B (e.g. 16).
    valid = q_fin[:, None, :] & c_fin[None, :, :]
    q0 = np.where(q_fin, Q, 0.0)[:, None, :]
    c0 = np.where(c_fin, C, 0.0)[None, :, :]
    delta = np.minimum(np.abs(c0 - q0) / scale[None, None, :], 4.0)
    delta = np.where(valid, delta, 0.0)

    def group(a: int, b: int) -> np.ndarray:
        cnt = valid[:, :, a:b].sum(axis=2)
        q_cnt = np.maximum(q_fin[:, a:b].sum(axis=1), 1)[:, None]
        mean = delta[:, :, a:b].sum(axis=2) / np.maximum(cnt, 1)
        cov = cnt / q_cnt
        return np.where(cnt > 0, mean + (1.0 - cov), np.inf)

    layout = group(0, LAYOUT)
    style = group(LAYOUT, C.shape[1])
    total = layout_weight * layout + (1.0 - layout_weight) * style
    return total, layout, style


def _select_top_static(
    dists: np.ndarray,
    layout_d: np.ndarray,
    style_d: np.ndarray,
    c_vecs_72: np.ndarray,
    c_metas: Sequence[dict],
    c_cats: Sequence[str],
    q_cat: str,
    q_conf: float,
    top: int,
) -> List[dict]:
    order = np.argsort(dists, kind="stable")
    gate = bool(q_cat and q_conf >= 0.70 and c_cats)
    chosen_idx: List[int] = []
    chosen_vecs: List[np.ndarray] = []
    seen_fams = set()

    def try_pass(require_cat: bool) -> None:
        for pos_i, idx_np in enumerate(order):
            idx = int(idx_np)
            d = float(dists[idx])
            if not np.isfinite(d):
                break
            if idx in chosen_idx:
                continue
            if require_cat and c_cats[idx] != q_cat:
                continue
            m = c_metas[idx]
            fam_raw = str(m.get("family_name") or "")
            fam = fam_raw.casefold()
            if fam in seen_fams:
                continue
            vec = c_vecs_72[idx]
            dup = False
            for pos, prev in enumerate(chosen_vecs):
                if float(np.mean(np.abs(vec - prev))) < _DEDUP_TOL:
                    old_fam = str(c_metas[chosen_idx[pos]].get("family_name") or "")
                    if _latin_name_priority(fam_raw) < _latin_name_priority(old_fam):
                        seen_fams.discard(old_fam.casefold())
                        seen_fams.add(fam)
                        chosen_idx[pos] = idx
                        chosen_vecs[pos] = vec
                    dup = True
                    break
            if not dup:
                seen_fams.add(fam)
                chosen_idx.append(idx)
                chosen_vecs.append(vec)
                if len(chosen_idx) >= top:
                    # Upgrade names if a Latin-named clone ranks slightly behind.
                    for cand_np in order[pos_i + 1:min(len(order), pos_i + 200)]:
                        cand = int(cand_np)
                        if cand in chosen_idx or (require_cat and c_cats[cand] != q_cat):
                            continue
                        cm_fam = str(c_metas[cand].get("family_name") or "")
                        if cm_fam.casefold() in seen_fams:
                            continue
                        cv = c_vecs_72[cand]
                        for pos, prev in enumerate(chosen_vecs):
                            if float(np.mean(np.abs(cv - prev))) < _DEDUP_TOL:
                                old_fam = str(c_metas[chosen_idx[pos]].get("family_name") or "")
                                if _latin_name_priority(cm_fam) < _latin_name_priority(old_fam):
                                    seen_fams.discard(old_fam.casefold())
                                    seen_fams.add(cm_fam.casefold())
                                    chosen_idx[pos] = cand
                                    chosen_vecs[pos] = cv
                                break
                    return

    if gate:
        try_pass(True)
    if len(chosen_idx) < top:
        try_pass(False)

    out: List[dict] = []
    for idx in chosen_idx:
        m = c_metas[idx]
        out.append({
            "family": m.get("family_name", ""),
            "style": m.get("style_name", ""),
            "key": m.get("key", ""),
            "category": c_cats[idx] if c_cats else "",
            "distance": round(float(dists[idx]), 4),
            "layout": round(float(layout_d[idx]), 4),
            "style_dist": round(float(style_d[idx]), 4),
        })
    return out


def _select_top_variable(
    dists: np.ndarray,
    layout_d: np.ndarray,
    style_d: np.ndarray,
    v_vecs_72: np.ndarray,
    v_metas: Sequence[dict],
    v_cats: Sequence[str],
    q_cat: str,
    q_conf: float,
    top: int,
) -> List[dict]:
    order = np.argsort(dists, kind="stable")
    gate = bool(q_cat and q_conf >= 0.70 and v_cats)
    chosen_idx: List[int] = []
    chosen_vecs: List[np.ndarray] = []

    def try_pass(require_cat: bool) -> None:
        for pos_i, idx_np in enumerate(order):
            idx = int(idx_np)
            if not np.isfinite(dists[idx]):
                break
            if idx in chosen_idx:
                continue
            if require_cat and v_cats[idx] != q_cat:
                continue
            vec = v_vecs_72[idx]
            dup = False
            for pos, prev in enumerate(chosen_vecs):
                if float(np.mean(np.abs(vec - prev))) < _DEDUP_TOL:
                    old_p = _latin_name_priority(v_metas[chosen_idx[pos]].get("family", ""))
                    new_p = _latin_name_priority(v_metas[idx].get("family", ""))
                    if new_p < old_p:
                        chosen_idx[pos] = idx
                        chosen_vecs[pos] = vec
                    dup = True
                    break
            if not dup:
                chosen_idx.append(idx)
                chosen_vecs.append(vec)
                if len(chosen_idx) >= top:
                    # Upgrade names if a Latin-named clone ranks slightly behind.
                    for cand_np in order[pos_i + 1:min(len(order), pos_i + 120)]:
                        cand = int(cand_np)
                        if cand in chosen_idx or (require_cat and v_cats[cand] != q_cat):
                            continue
                        cv = v_vecs_72[cand]
                        for pos, prev in enumerate(chosen_vecs):
                            if float(np.mean(np.abs(cv - prev))) < _DEDUP_TOL:
                                old_p = _latin_name_priority(v_metas[chosen_idx[pos]].get("family", ""))
                                new_p = _latin_name_priority(v_metas[cand].get("family", ""))
                                if new_p < old_p:
                                    chosen_idx[pos] = cand
                                    chosen_vecs[pos] = cv
                                break
                    return

    if gate:
        try_pass(True)
    if len(chosen_idx) < top:
        try_pass(False)

    out: List[dict] = []
    for idx in chosen_idx:
        m = v_metas[idx]
        axes = [{"tag": a[0], "min": a[1], "default": a[2], "max": a[3]} for a in m.get("axes", [])]
        out.append({
            "family": m.get("family", ""),
            "category": v_cats[idx] if v_cats else "",
            "axes": axes,
            "distance": round(float(dists[idx]), 4),
            "layout": round(float(layout_d[idx]), 4),
            "style_dist": round(float(style_d[idx]), 4),
        })
    return out


def build_table(
    adobe_dir: Path,
    google_dir: Path,
    var_dir: Path,
    cls_dir: Path,
    out_dir: Path,
    top_static: int = 5,
    top_var: int = 3,
    batch_size: int = 16,
    limit: int = 0,
    layout_weight: float = 0.5,
) -> dict:
    t0 = time.perf_counter()
    A, _, a_metas = _load_index_raw(adobe_dir, "styles.json")
    G, g_scale, g_metas = _load_index_raw(google_dir, "styles.json")
    V, v_scale, v_metas = _load_index_raw(var_dir, "fonts.json")

    _, a_cls = _load_categories(cls_dir / "adobe.json")
    g_cats, _ = _load_categories(cls_dir / "google-static.json")
    v_cats, _ = _load_categories(cls_dir / "variable-ofl.json")
    g_vecs_72 = np.nan_to_num(G[:, :72], nan=-999.0).astype(np.float32)
    v_vecs_72 = np.nan_to_num(V[:, :72], nan=-999.0).astype(np.float32)

    n = len(A) if limit <= 0 else min(len(A), limit)
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / "adobe_to_ofl.sqlite"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("""
        CREATE TABLE substitutions (
            key TEXT PRIMARY KEY,
            slug TEXT,
            family_name TEXT,
            style_name TEXT,
            foundry TEXT,
            category TEXT,
            category_confidence REAL,
            width_class TEXT,
            weight_class TEXT,
            slant_class TEXT,
            tags_json TEXT,
            static_ofl_json TEXT,
            variable_ofl_json TEXT,
            best_static_family TEXT,
            best_static_dist REAL,
            best_var_family TEXT,
            best_var_dist REAL
        )
    """)

    rows_buf: List[tuple] = []
    # For variable fonts (M=584), larger chunks are fast; for static (M=8655), batch_size=16 keeps RAM ~65MB.
    static_dists_sum = 0.0
    var_dists_sum = 0.0
    cat_matched = 0
    for start in range(0, n, batch_size):
        end = min(n, start + batch_size)
        Q = A[start:end]
        gd, gl, gs = _vectorized_distances_chunk(Q, G, g_scale, layout_weight)
        vd, vl, vs = _vectorized_distances_chunk(Q, V, v_scale, layout_weight)
        for bi in range(end - start):
            i = start + bi
            am = a_metas[i]
            ac = a_cls[i] if i < len(a_cls) else {}
            q_cat = str(ac.get("category", ""))
            q_conf = float(ac.get("category_confidence", 0.0) or 0.0)
            st = _select_top_static(gd[bi], gl[bi], gs[bi], g_vecs_72, g_metas, g_cats, q_cat, q_conf, top_static)
            vr = _select_top_variable(vd[bi], vl[bi], vs[bi], v_vecs_72, v_metas, v_cats, q_cat, q_conf, top_var)
            if st:
                static_dists_sum += st[0]["distance"]
                if st[0]["category"] == q_cat:
                    cat_matched += 1
            if vr:
                var_dists_sum += vr[0]["distance"]
            rows_buf.append((
                am.get("key", ""),
                am.get("slug", ""),
                am.get("family_name", ""),
                am.get("style_name", ""),
                am.get("foundry", ""),
                q_cat,
                round(q_conf, 4),
                ac.get("width_class", ""),
                ac.get("weight_class", ""),
                ac.get("slant_class", ""),
                json.dumps(ac.get("tags", [])),
                json.dumps(st),
                json.dumps(vr),
                st[0]["family"] if st else "",
                st[0]["distance"] if st else None,
                vr[0]["family"] if vr else "",
                vr[0]["distance"] if vr else None,
            ))
        if len(rows_buf) >= 2000:
            conn.executemany("INSERT INTO substitutions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_buf)
            conn.commit()
            rows_buf.clear()
        if end % 2000 == 0 or end == n:
            elapsed = time.perf_counter() - t0
            print(f"  {end}/{n} ({elapsed:.1f}s, {end/max(elapsed,1e-3):.1f} styles/s)", flush=True)

    if rows_buf:
        conn.executemany("INSERT INTO substitutions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_buf)
        conn.commit()

    conn.execute("CREATE INDEX idx_family ON substitutions(family_name COLLATE NOCASE)")
    conn.execute("CREATE INDEX idx_style ON substitutions(style_name COLLATE NOCASE)")
    conn.execute("CREATE INDEX idx_slug ON substitutions(slug)")
    conn.execute("CREATE INDEX idx_category ON substitutions(category)")
    conn.commit()
    conn.close()

    dt = time.perf_counter() - t0
    summary = {
        "styles": n,
        "static_catalog_size": len(G),
        "variable_catalog_size": len(V),
        "avg_best_static_dist": round(static_dists_sum / max(n, 1), 4),
        "avg_best_var_dist": round(var_dists_sum / max(n, 1), 4),
        "category_match_rate": round(cat_matched / max(n, 1), 4),
        "db_path": str(db_path),
        "db_bytes": db_path.stat().st_size,
        "seconds": round(dt, 2),
        "note": "Local/private Adobe-derived table; do not publish to web/dist/.",
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def lookup(db_path: Path, query: str, limit: int = 10) -> List[dict]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    q = f"%{query}%"
    rows = conn.execute(
        """
        SELECT key, family_name, style_name, category, category_confidence,
               width_class, weight_class, slant_class, tags_json,
               static_ofl_json, variable_ofl_json
        FROM substitutions
        WHERE style_name LIKE ? OR family_name LIKE ?
        ORDER BY CASE WHEN style_name = ? COLLATE NOCASE THEN 0
                      WHEN family_name = ? COLLATE NOCASE THEN 1
                      ELSE 2 END, length(style_name)
        LIMIT ?
        """,
        (q, q, query, query, limit),
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        out.append({
            "key": r["key"],
            "family_name": r["family_name"],
            "style_name": r["style_name"],
            "category": r["category"],
            "confidence": r["category_confidence"],
            "tags": json.loads(r["tags_json"]),
            "static_ofl": json.loads(r["static_ofl_json"]),
            "variable_ofl": json.loads(r["variable_ofl_json"]),
        })
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build")
    pb.add_argument("--adobe-dir", type=Path, default=Path("out/adobe-typographic-space-v1"))
    pb.add_argument("--google-dir", type=Path, default=Path("out/typographic-space-google-v1"))
    pb.add_argument("--var-dir", type=Path, default=Path("out/typographic-variable-index-full"))
    pb.add_argument("--cls-dir", type=Path, default=Path("out/typographic-classifications"))
    pb.add_argument("--out", type=Path, default=Path("out/adobe-to-ofl-table"))
    pb.add_argument("--batch-size", type=int, default=16)
    pb.add_argument("--limit", type=int, default=0)

    pl = sub.add_parser("lookup")
    pl.add_argument("query")
    pl.add_argument("--db", type=Path, default=Path("out/adobe-to-ofl-table/adobe_to_ofl.sqlite"))
    pl.add_argument("--limit", type=int, default=5)

    args = p.parse_args()
    if args.cmd == "build":
        print(json.dumps(build_table(
            args.adobe_dir, args.google_dir, args.var_dir, args.cls_dir, args.out,
            batch_size=args.batch_size, limit=args.limit,
        ), indent=2))
    else:
        print(json.dumps(lookup(args.db, args.query, args.limit), indent=2))


if __name__ == "__main__":
    main()
