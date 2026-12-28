"""Single-command local logo font matcher & open-source variable-font fitter.

Runs the full local workflow on one logo/wordmark crop:
  1. FontID + 6.9 MB descriptor fusion + atlas-composited pixel verifier (Adobe + static Google)
  2. Static Google/OFL substitute handoff (balanced / layout / style)
  3. Optional Google/OFL variable-font axis optimization + pixel-overlap overlays
  4. Self-contained local HTML report with copy-paste CSS ``font-variation-settings``

All Adobe-derived caches, indexes, and overlays remain local under ``out/``.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import time
from typing import List, Optional, Sequence

from PIL import Image

from scripts import logo_to_opensource as lto
from scripts import rerank_from_atlases as rfa
from scripts.build_atlas_verifier_report import _data_uri, _fmt_css


def _check_var_fonts_accessible(variable_space: Optional[Path]) -> bool:
    if not variable_space or not (variable_space / "fonts.json").exists():
        return False
    try:
        fonts = json.loads((variable_space / "fonts.json").read_text())
        if not fonts:
            return False
        sample = Path(fonts[0]["path"])
        return sample.exists()
    except (OSError, ValueError, KeyError):
        return False


def _lookup_table_entry(table_path: Optional[Path], atlas_key: str) -> Optional[dict]:
    if not table_path or not table_path.exists() or not atlas_key:
        return None
    import sqlite3

    conn = sqlite3.connect(str(table_path))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT category, category_confidence, width_class, weight_class, slant_class, "
            "tags_json, static_ofl_json, variable_ofl_json FROM substitutions WHERE key = ?",
            (atlas_key,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return {
        "category": row["category"],
        "confidence": row["category_confidence"],
        "width_class": row["width_class"],
        "weight_class": row["weight_class"],
        "slant_class": row["slant_class"],
        "tags": json.loads(row["tags_json"]),
        "static_ofl": json.loads(row["static_ofl_json"]),
        "variable_ofl": json.loads(row["variable_ofl_json"]),
    }


def write_single_report(
    out_path: Path,
    case: dict,
    adobe_overlay: Path,
    var_overlay: Optional[Path],
    var_matches: List[dict],
    table_entry: Optional[dict] = None,
) -> Path:
    top_a = case["top_adobe_matches"][0] if case.get("top_adobe_matches") else {}
    tags_html = ""
    if table_entry:
        pills = "".join(
            f'<span style="display:inline-block;background:#e0f2fe;color:#0369a1;padding:1px 7px;border-radius:999px;font-size:11px;margin-right:4px;">{html.escape(t)}</span>'
            for t in table_entry.get("tags", [])[:6]
        )
        tags_html = (
            f'<div style="margin-top:4px;font-size:12px;">Classification: '
            f'<strong>{html.escape(table_entry.get("category",""))}</strong> '
            f'({table_entry.get("confidence",0):.2f}) {pills}</div>'
        )
    adobe_rows = "".join(
        f"<tr><td>#{i+1}</td><td><strong>{html.escape(m['family_name'])}</strong> / {html.escape(m['style_name'])}</td>"
        f"<td>{m['score']:.3f}</td><td>emb#{m['embedding_rank']}</td><td>tr={m['tracking']:+.2f} sp={m['space_scale']:.2f}</td></tr>"
        for i, m in enumerate(case.get("top_adobe_matches", []))
    )
    gf_rows = []
    for mode in ("balanced", "layout", "style"):
        items = ", ".join(
            f"{html.escape(s['style_name'])} ({s['distance']:.2f})"
            for s in case.get("google_substitutes_from_top1", {}).get(mode, [])[:4]
        )
        gf_rows.append(f"<tr><th>{mode.title()}</th><td>{items}</td></tr>")

    var_rows = ""
    for i, vm in enumerate(var_matches):
        css = _fmt_css(vm.get("axes", {}))
        score_str = f"{vm['score']:.3f}" if "score" in vm else f"d={vm.get('distance', 0):.3f}"
        ncc_str = f"ncc={vm['ncc']:.3f} · soft={vm['soft']:.3f}" if "ncc" in vm else "default-axis rank"
        var_rows += (
            f"<tr><td>#{i+1}</td><td><strong>{html.escape(vm['family'])}</strong></td>"
            f"<td>{score_str}</td><td>{ncc_str}</td><td><pre>{html.escape(css)}</pre></td></tr>"
        )

    adobe_uri = _data_uri(adobe_overlay)
    var_uri = _data_uri(var_overlay) if var_overlay and var_overlay.exists() else ""
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PLATE Font Match — {html.escape(case['text'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 28px; color: #18181b; background: #fafafa; line-height: 1.45; }}
  h1 {{ margin: 0 0 6px; font-size: 22px; }}
  h2 {{ margin: 24px 0 8px; font-size: 16px; border-bottom: 1px solid #e4e4e7; padding-bottom: 4px; }}
  .note {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 8px 12px; border-radius: 6px; font-size: 12px; margin: 10px 0 18px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e4e4e7; font-size: 13px; margin-bottom: 12px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid #e4e4e7; text-align: left; vertical-align: top; }}
  th {{ background: #f4f4f5; }}
  pre {{ margin: 0; font-size: 11px; background: #f4f4f5; padding: 4px 6px; border-radius: 4px; white-space: pre-wrap; }}
  img {{ max-width: 100%; height: auto; border: 1px solid #e4e4e7; border-radius: 6px; background: #fff; }}
</style>
</head>
<body>
  <h1>PLATE Font Match: &ldquo;{html.escape(case['text'])}&rdquo;</h1>
  <div>Top Adobe atlas: <strong>{html.escape(top_a.get('family_name','none'))}</strong> / {html.escape(top_a.get('style_name',''))} (fit {top_a.get('score',0):.3f})</div>
  {tags_html}
  <div class="note">Private local report · Adobe-derived caches, indexes, and overlays stay under <code>out/</code>. No <code>.ttf</code>/<code>.otf</code> or draft font clones generated.</div>
  <h2>Adobe Atlas Verification (source=red, atlas=blue, overlap=dark)</h2>
  {f'<p><img src="{adobe_uri}" alt="Adobe atlas overlay"></p>' if adobe_uri else ''}
  <table><thead><tr><th>Rank</th><th>Family / Style</th><th>Fit</th><th>FontID</th><th>Spacing</th></tr></thead><tbody>{adobe_rows}</tbody></table>
  <h2>Static Google Fonts OFL Substitutes</h2>
  <table><tbody>{''.join(gf_rows)}</tbody></table>
  <h2>Variable Google Fonts OFL Substitutes</h2>
  {f'<p><img src="{var_uri}" alt="Variable font overlay"></p>' if var_uri else ''}
  <table><thead><tr><th>Rank</th><th>Family</th><th>Score</th><th>Detail</th><th>CSS</th></tr></thead><tbody>{var_rows}</tbody></table>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def run_match(args) -> dict:
    t0 = time.perf_counter()
    box = list(args.box) if args.box else None
    lto_args = lto.parse_args([
        "--index", str(args.index),
        "--atlas-dir", *[str(d) for d in args.atlas_dir],
        "--descriptors", str(args.descriptors),
        "--google-space", str(args.google_space),
        *(["--variable-space", str(args.variable_space)] if args.variable_space else []),
        "--image", str(args.image),
        "--text", args.text,
        *(["--box", *map(str, box)] if box else []),
        "--out", str(args.out),
        "--shortlist", str(args.shortlist),
        "--embed-pool", str(args.embed_pool),
        "--keep-embed", str(args.keep_embed),
        "--global-desc", str(args.global_desc),
        "--top", str(args.top),
        "--subs-top", str(args.subs_top),
    ])
    report = lto.run_pipeline(lto_args)
    case = report["cases"][0]

    var_matches: List[dict] = []
    var_overlay_path: Optional[Path] = None
    var_optimized = False

    if (
        not args.skip_varopt
        and case.get("top_adobe_matches")
        and _check_var_fonts_accessible(args.variable_space)
    ):
        from scripts.bench_fontid_real_wordmarks import read_crop
        from scripts.font_shape_finder import read_atlas
        from scripts.optimize_logo_axes import _load_categories, search_dedup
        from scripts.render_varopt_overlays import fit_var_to_crop
        from scripts.typographic_space import describe

        top_a = case["top_adobe_matches"][0]
        atlas_subdir = args.atlas_dir[0] / "atlas"
        doc, glyphs = read_atlas(atlas_subdir, top_a["atlas_key"])
        target_vec = describe(doc, glyphs)
        cats = _load_categories(args.catalog) if args.catalog else {}
        hits = search_dedup(
            target_vec,
            args.variable_space,
            top=args.var_top,
            shortlist=args.var_shortlist,
            evaluations=args.evaluations,
            categories=cats,
        )
        with Image.open(args.image) as im:
            crop_box = tuple(box) if box else (0, 0, im.width, im.height)
        gray = read_crop(args.image, crop_box, curved=False, remove_teal=False)
        for hit in hits:
            fit = fit_var_to_crop(gray, args.text, hit)
            if fit is None:
                continue
            var_matches.append({
                "family": hit["family"],
                "axes": hit["axes"],
                "descriptor_init": hit["initial_distance"],
                "descriptor_opt": hit["score"],
                **fit,
            })
        var_matches.sort(key=lambda e: -e["score"])
        if var_matches:
            var_optimized = True
            var_overlay_path = args.out / "varopt-overlays.png"
            panel_entries = [
                {
                    "style_name": e["family"],
                    "family_name": e["family"],
                    "source": "var",
                    "embedding_rank": f"d{e['descriptor_opt']:.2f}",
                    "score": e["score"],
                    "char_score": None,
                    "tracking": e["tracking"],
                    "space_scale": e["space_scale"],
                    "canvas": e["canvas"],
                }
                for e in var_matches[:4]
            ]
            rfa.render_comparison_sheet([(f"{args.image.stem}: {args.text!r} (tuned OFL)", gray, panel_entries)], var_overlay_path)
    else:
        for v in case.get("variable_substitutes_from_top1", []):
            axis_defaults = {a[0]: float(a[2]) for a in v.get("axis_ranges", [])}
            var_matches.append({
                "family": v["family"],
                "distance": v["distance"],
                "axes": axis_defaults,
            })

    top_adobe = case["top_adobe_matches"][0] if case.get("top_adobe_matches") else None
    table_entry = _lookup_table_entry(args.ofl_table, top_adobe.get("atlas_key", "")) if top_adobe else None
    report_html = write_single_report(
        args.out / "report.html",
        case,
        args.out / "adobe-overlays.png",
        var_overlay_path,
        var_matches,
        table_entry=table_entry,
    )
    summary = {
        "case": case["case"],
        "text": args.text,
        "top_adobe": top_adobe,
        "classification": table_entry,
        "var_optimized": var_optimized,
        "top_variable": [{k: v for k, v in e.items() if k != "canvas"} for e in var_matches[:args.var_top]],
        "report_html": str(report_html),
        "seconds": round(time.perf_counter() - t0, 2),
    }
    (args.out / "match-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image", type=Path, required=True)
    p.add_argument("--text", type=str, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--box", type=int, nargs=4, metavar=("L", "T", "R", "B"))
    p.add_argument("--index", type=Path, default=Path("out/fontid-full-styles-1/candidate-index"))
    p.add_argument("--atlas-dir", type=Path, action="append")
    p.add_argument("--descriptors", type=Path, default=Path("out/atlas-rerank-v2/descriptors.npz"))
    p.add_argument("--google-space", type=Path, default=Path("out/typographic-space-google-v1"))
    p.add_argument("--variable-space", type=Path, default=Path("out/typographic-variable-index-full"))
    p.add_argument("--ofl-table", type=Path, default=Path("out/adobe-to-ofl-table/adobe_to_ofl.sqlite"))
    p.add_argument("--catalog", type=Path, default=Path("web/fonts/google-catalog.json"))
    p.add_argument("--shortlist", type=int, default=60)
    p.add_argument("--embed-pool", type=int, default=800)
    p.add_argument("--keep-embed", type=int, default=25)
    p.add_argument("--global-desc", type=int, default=10)
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--subs-top", type=int, default=5)
    p.add_argument("--var-top", type=int, default=3)
    p.add_argument("--var-shortlist", type=int, default=8)
    p.add_argument("--evaluations", type=int, default=60)
    p.add_argument("--skip-varopt", action="store_true")
    args = p.parse_args(argv)
    if not args.atlas_dir:
        args.atlas_dir = [Path("out/fontid-full-styles-1/atlases")]
    return args


def main() -> None:
    print(json.dumps(run_match(parse_args()), indent=2))


if __name__ == "__main__":
    main()
