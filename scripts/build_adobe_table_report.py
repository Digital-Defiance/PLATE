"""Generate a local, self-contained HTML summary/browser for ``adobe_to_ofl.sqlite``.

Strictly local/private under ``out/adobe-to-ofl-table/summary.html`` (never copy
into ``web/dist/``).
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import sqlite3
from typing import Dict, List

CLASSIC_QUERIES = (
    "Adobe Garamond Pro Regular",
    "Futura PT Book",
    "Helvetica Neue LT Pro",
    "Avenir Next LT Pro Demi",
    "Acumin Pro Thin",
    "Acumin Pro Regular",
    "Neue Haas Grotesk Display Pro",
    "Minion Pro Regular",
    "Myriad Pro Regular",
    "Adobe Caslon Pro Regular",
    "Baskerville",
    "DIN",
    "Rockwell",
    "Bodoni",
    "Optima",
    "Courier",
)


def _bar_rows(counts: List[tuple], color: str) -> str:
    if not counts:
        return ""
    mx = max(v for _, v in counts) or 1
    out = []
    for label, val in counts:
        pct = 100.0 * val / mx
        out.append(
            f'<div class="bar-row"><span class="bar-lbl">{html.escape(str(label))}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct:.1f}%;background:{color}"></div></div>'
            f'<span class="bar-val">{val:,}</span></div>'
        )
    return "\n".join(out)


def build_report(db_path: Path, out_html: Path) -> dict:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    total = conn.execute("SELECT COUNT(*) FROM substitutions").fetchone()[0]
    summary_path = db_path.parent / "summary.json"
    stats = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}

    cats = [(r[0] or "Unknown", r[1]) for r in conn.execute(
        "SELECT category, COUNT(*) c FROM substitutions GROUP BY category ORDER BY c DESC"
    ).fetchall()]
    widths = [(r[0] or "Unknown", r[1]) for r in conn.execute(
        "SELECT width_class, COUNT(*) c FROM substitutions GROUP BY width_class ORDER BY c DESC"
    ).fetchall()]
    weights = [(r[0] or "Unknown", r[1]) for r in conn.execute(
        "SELECT weight_class, COUNT(*) c FROM substitutions GROUP BY weight_class ORDER BY c DESC"
    ).fetchall()]

    classic_rows: List[dict] = []
    seen_keys = set()
    for q in CLASSIC_QUERIES:
        r = conn.execute(
            """
            SELECT * FROM substitutions
            WHERE style_name LIKE ? OR family_name LIKE ?
            ORDER BY CASE WHEN style_name = ? COLLATE NOCASE THEN 0
                          WHEN style_name LIKE ? THEN 1 ELSE 2 END, length(style_name)
            LIMIT 1
            """,
            (f"%{q}%", f"%{q}%", q, f"{q}%"),
        ).fetchone()
        if r and r["key"] not in seen_keys:
            seen_keys.add(r["key"])
            classic_rows.append({
                "family": r["family_name"],
                "style": r["style_name"],
                "cat": r["category"],
                "conf": r["category_confidence"],
                "tags": json.loads(r["tags_json"]),
                "static": json.loads(r["static_ofl_json"])[:3],
                "var": json.loads(r["variable_ofl_json"])[:3],
            })

    # Sample 400 well-matched unique families across all categories for interactive search.
    sample_rows = conn.execute(
        """
        SELECT family_name, style_name, category, width_class, weight_class,
               static_ofl_json, variable_ofl_json, best_static_dist
        FROM substitutions
        WHERE best_static_dist IS NOT NULL
        GROUP BY family_name
        ORDER BY best_static_dist ASC
        LIMIT 400
        """
    ).fetchall()
    sample_data = []
    for r in sample_rows:
        st = json.loads(r["static_ofl_json"])[:3]
        vr = json.loads(r["variable_ofl_json"])[:3]
        sample_data.append({
            "s": r["style_name"],
            "c": r["category"],
            "w": f"{r['width_class']} / {r['weight_class']}",
            "st": [f"{x['family']} ({x['distance']:.2f})" for x in st],
            "vr": [f"{x['family']} ({x['distance']:.2f})" for x in vr],
        })
    conn.close()

    def render_classic(rows: List[dict]) -> str:
        trs = []
        for r in rows:
            st_s = ", ".join(f"<b>{html.escape(x['family'])}</b> <span class='muted'>({x['distance']:.2f})</span>" for x in r["static"])
            vr_s = ", ".join(f"<b>{html.escape(x['family'])}</b> <span class='muted'>({x['distance']:.2f})</span>" for x in r["var"])
            tags = " ".join(f"<span class='tag'>{html.escape(t)}</span>" for t in r["tags"][:4])
            trs.append(
                f"<tr><td><strong>{html.escape(r['style'])}</strong><div class='tags'>{tags}</div></td>"
                f"<td>{html.escape(r['cat'])} <span class='muted'>{r['conf']:.2f}</span></td>"
                f"<td>{st_s}</td><td>{vr_s}</td></tr>"
            )
        return "\n".join(trs)

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PLATE — Local Adobe → Free OFL Substitution Table</title>
<style>
  body {{ font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; background: #0f172a; color: #e2e8f0; }}
  main {{ max-width: 1180px; margin: 0 auto; padding: 28px 20px 60px; }}
  h1 {{ margin: 0 0 6px; font-size: 26px; }}
  .warn {{ display:inline-block; background:#3f1d2e; color:#fda4af; padding:4px 10px; border-radius:999px; font-size:12px; margin-bottom:18px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:12px; margin:16px 0 24px; }}
  .kpi {{ background:#1e293b; border:1px solid #334155; border-radius:10px; padding:14px 16px; }}
  .kpi .v {{ font-size:24px; font-weight:700; color:#38bdf8; }}
  .kpi .l {{ color:#94a3b8; font-size:12px; margin-top:2px; }}
  .grid3 {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:14px; margin-bottom:26px; }}
  .card {{ background:#1e293b; border:1px solid #334155; border-radius:10px; padding:14px 16px; }}
  .card h2 {{ margin:0 0 10px; font-size:15px; color:#f1f5f9; }}
  .bar-row {{ display:grid; grid-template-columns:96px 1fr 58px; align-items:center; gap:8px; margin:5px 0; font-size:12px; }}
  .bar-track {{ background:#0f172a; height:8px; border-radius:4px; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:4px; }}
  .bar-val {{ text-align:right; color:#94a3b8; font-variant-numeric:tabular-nums; }}
  table {{ width:100%; border-collapse:collapse; background:#1e293b; border:1px solid #334155; border-radius:10px; overflow:hidden; }}
  th, td {{ padding:10px 12px; border-bottom:1px solid #334155; text-align:left; vertical-align:top; font-size:13px; }}
  th {{ background:#0f172a; color:#94a3b8; font-weight:600; }}
  .muted {{ color:#94a3b8; font-size:12px; }}
  .tags {{ margin-top:4px; display:flex; flex-wrap:wrap; gap:4px; }}
  .tag {{ background:#0f172a; border:1px solid #334155; padding:1px 6px; border-radius:999px; font-size:11px; color:#cbd5e1; }}
  input[type=search] {{ width:100%; max-width:420px; padding:8px 12px; border-radius:8px; border:1px solid #334155; background:#0f172a; color:#f8fafc; margin:10px 0 12px; font-size:14px; }}
</style>
</head>
<body>
<main>
  <h1>Adobe → Free Google/OFL Substitution Table</h1>
  <div class="warn">LOCAL ONLY — Adobe-derived lookup under out/; never publish to web/dist/</div>
  <div class="kpis">
    <div class="kpi"><div class="v">{total:,}</div><div class="l">Adobe styles indexed</div></div>
    <div class="kpi"><div class="v">{stats.get('static_catalog_size', 8655):,}</div><div class="l">Static Google/OFL targets</div></div>
    <div class="kpi"><div class="v">{stats.get('variable_catalog_size', 584):,}</div><div class="l">Variable OFL targets</div></div>
    <div class="kpi"><div class="v">{100.0 * float(stats.get('category_match_rate', 0)):.1f}%</div><div class="l">Category match rate</div></div>
    <div class="kpi"><div class="v">{float(stats.get('avg_best_static_dist', 0)):.3f}</div><div class="l">Avg best static dist</div></div>
    <div class="kpi"><div class="v">{db_path.stat().st_size / (1024*1024):.1f} MB</div><div class="l">SQLite size (Latin-deduped)</div></div>
  </div>
  <div class="grid3">
    <div class="card"><h2>Predicted Category (OFL-only model)</h2>{_bar_rows(cats, '#38bdf8')}</div>
    <div class="card"><h2>Width Class</h2>{_bar_rows(widths, '#a78bfa')}</div>
    <div class="card"><h2>Weight Class</h2>{_bar_rows(weights, '#34d399')}</div>
  </div>
  <h2>Classic Face Spot-Checks (descriptor-only, zero name matching)</h2>
  <table>
    <thead><tr><th>Adobe Style</th><th>Category</th><th>Top Static Google/OFL</th><th>Top Variable OFL</th></tr></thead>
    <tbody>{render_classic(classic_rows)}</tbody>
  </table>
  <h2 style="margin-top:28px;">Closest-Match Explorer (top 400 unique families)</h2>
  <input id="q" type="search" placeholder="Filter by family, style, category, or OFL substitute…">
  <table>
    <thead><tr><th>Adobe Style</th><th>Category</th><th>Width / Weight</th><th>Static Google/OFL</th><th>Variable OFL</th></tr></thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<script>
const DATA = {json.dumps(sample_data, separators=(",", ":"))};
const tbody = document.getElementById("rows");
const input = document.getElementById("q");
function render() {{
  const q = input.value.trim().toLowerCase();
  const hits = DATA.filter(r => !q || (r.s + " " + r.c + " " + r.w + " " + r.st.join(" ") + " " + r.vr.join(" ")).toLowerCase().includes(q)).slice(0, 80);
  tbody.innerHTML = hits.map(r =>
    `<tr><td><strong>${{r.s}}</strong></td><td>${{r.c}}</td><td class="muted">${{r.w}}</td><td>${{r.st.join(", ")}}</td><td>${{r.vr.join(", ")}}</td></tr>`
  ).join("");
}}
input.addEventListener("input", render);
render();
</script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(page, encoding="utf-8")
    return {"html": str(out_html), "bytes": out_html.stat().st_size, "classic": len(classic_rows), "explorer": len(sample_data)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Path("out/adobe-to-ofl-table/adobe_to_ofl.sqlite"))
    p.add_argument("--out", type=Path, default=Path("out/adobe-to-ofl-table/summary.html"))
    args = p.parse_args()
    print(json.dumps(build_report(args.db, args.out), indent=2))


if __name__ == "__main__":
    main()
