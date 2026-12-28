"""Build a self-contained private local HTML report for the atlas verifier & variable-font fits."""
from __future__ import annotations

import argparse
import base64
import html
import json
from pathlib import Path


def _data_uri(path: Path) -> str:
    if not path.exists():
        return ""
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _fmt_css(axes: dict) -> str:
    parts = [f'"{k}" {v:.1f}' for k, v in axes.items()]
    return "font-variation-settings: " + ", ".join(parts) + ";"


def build_report(args) -> Path:
    same = json.loads(args.ablation.read_text()) if args.ablation and args.ablation.exists() else {}
    oos = json.loads(args.oos.read_text()) if args.oos and args.oos.exists() else {}
    logos = []
    for p in args.logo_results:
        if p.exists():
            logos.extend(json.loads(p.read_text()).get("cases", []))
    varpix = json.loads(args.varopt_pixels.read_text()) if args.varopt_pixels and args.varopt_pixels.exists() else {"cases": []}
    var_by_case = {c["case"]: c for c in varpix.get("cases", [])}

    rows_html = []
    for c in logos:
        cid = c["case"]
        top_a = c["top_adobe_matches"][0] if c.get("top_adobe_matches") else {}
        gf_bal = ", ".join(f"{html.escape(s['style_name'])} ({s['distance']:.2f})" for s in c.get("google_substitutes_from_top1", {}).get("balanced", [])[:3])
        vc = var_by_case.get(cid, {})
        vm = vc.get("matches", [])
        top_v = vm[0] if vm else {}
        css = _fmt_css(top_v.get("axes", {})) if top_v else ""
        rows_html.append(f"""
        <tr>
          <td><strong>{html.escape(c['text'])}</strong><br><span class="muted">{html.escape(cid)}</span></td>
          <td><strong>{html.escape(top_a.get('family_name',''))}</strong> / {html.escape(top_a.get('style_name',''))}<br>
              <span class="muted">fit={top_a.get('score',0):.3f} · emb#{top_a.get('embedding_rank','?')}</span></td>
          <td>{gf_bal}</td>
          <td><strong>{html.escape(top_v.get('family',''))}</strong><br>
              <span class="muted">pixel={top_v.get('score',0):.3f} · ncc={top_v.get('ncc',0):.3f} · soft={top_v.get('soft',0):.3f} · tr={top_v.get('tracking',0):+.2f}</span>
              <pre>{html.escape(css)}</pre></td>
        </tr>""")

    adobe_uri = _data_uri(args.adobe_overlay)
    wavestead_uri = _data_uri(args.wavestead_overlay)
    var_uri = _data_uri(args.varopt_overlay)

    s_m = same.get("metrics", {})
    o_m = oos.get("metrics", {})
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PLATE Atlas Verifier &amp; Variable-Font Substitute Report (Local/Private)</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 28px; color: #18181b; background: #fafafa; line-height: 1.45; }}
  h1 {{ margin: 0 0 6px; font-size: 24px; }}
  h2 {{ margin: 28px 0 10px; font-size: 18px; border-bottom: 1px solid #e4e4e7; padding-bottom: 4px; }}
  .note {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 10px 14px; border-radius: 6px; margin: 12px 0 20px; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin: 14px 0; }}
  .card {{ background: #fff; border: 1px solid #e4e4e7; border-radius: 8px; padding: 14px; }}
  .kpi {{ font-size: 26px; font-weight: 700; margin: 4px 0; }}
  .muted {{ color: #71717a; font-size: 12px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e4e4e7; border-radius: 8px; overflow: hidden; font-size: 13px; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e4e4e7; text-align: left; vertical-align: top; }}
  th {{ background: #f4f4f5; font-weight: 600; }}
  pre {{ margin: 6px 0 0; padding: 6px 8px; background: #f4f4f5; border-radius: 4px; font-size: 11px; white-space: pre-wrap; word-break: break-word; }}
  img {{ max-width: 100%; height: auto; border: 1px solid #e4e4e7; border-radius: 6px; background: #fff; }}
</style>
</head>
<body>
  <h1>PLATE Atlas Verifier &amp; Open-Source Substitute Report</h1>
  <div class="muted">Local, private report · No `.ttf`/`.otf` font files or draft font clones generated from Adobe specimens.</div>
  <div class="note"><strong>Privacy notice:</strong> Adobe-derived caches, indexes, and overlays stay local under <code>out/</code> until counsel reviews terms and rights. Original logo font identities remain unverified.</div>

  <div class="grid">
    <div class="card">
      <div class="muted">Same-specimen ablation (150 queries, 41,511 styles)</div>
      <div class="kpi">{s_m.get('fontid',{}).get('fam_top1',0)*100:.1f}% → {s_m.get('word_plus_char',{}).get('fam_top1',0)*100:.1f}%</div>
      <div class="muted">Family top-1 · Top-5: {s_m.get('fontid',{}).get('fam_top5',0)*100:.1f}% → {s_m.get('word_plus_char',{}).get('fam_top5',0)*100:.1f}% · Recall: {same.get('shortlist_family_recall',0)*100:.1f}%</div>
    </div>
    <div class="card">
      <div class="muted">Unconfounded out-of-source FreeType → Adobe ({oos.get('queries', 264)} queries, 32,389 styles)</div>
      <div class="kpi">{o_m.get('fontid',{}).get('top1',0)*100:.1f}% → {o_m.get('fused_k60',{}).get('top1',0)*100:.1f}%</div>
      <div class="muted">Top-1 · Top-5: {o_m.get('fontid',{}).get('top5',0)*100:.1f}% → {o_m.get('fused_k60',{}).get('top5',0)*100:.1f}% · Recall: {o_m.get('fused_k60',{}).get('recall',0)*100:.1f}%</div>
    </div>
    <div class="card">
      <div class="muted">Local Adobe → Free OFL database &amp; classifier</div>
      <div class="kpi">35,055 styles</div>
      <div class="muted">97.9% category match · 95.9% OFL CV · 584 variable OFL (105 Serif) · <a href="adobe-to-ofl-table/summary.html">Browse table</a></div>
    </div>
  </div>

  <h2>Real-logo results &amp; copy-paste CSS</h2>
  <table>
    <thead><tr><th>Logo crop</th><th>Top verified Adobe atlas</th><th>Top static Google/OFL (balanced)</th><th>Top pixel-verified variable OFL</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>

  <h2>Adobe atlas pixel overlays (source=red, atlas=blue, overlap=dark)</h2>
  {f'<p><img src="{adobe_uri}" alt="Adobe overlays"></p>' if adobe_uri else ''}
  {f'<p><img src="{wavestead_uri}" alt="Wavestead Adobe overlay"></p>' if wavestead_uri else ''}

  <h2>Tuned Google OFL variable-font pixel overlays</h2>
  {f'<p><img src="{var_uri}" alt="Variable OFL overlays"></p>' if var_uri else ''}
</body>
</html>
"""
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(doc, encoding="utf-8")
    return args.out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ablation", type=Path, default=Path("out/atlas-rerank-v3-fused/ablation.json"))
    p.add_argument("--oos", type=Path, default=Path("out/atlas-rerank-oos-v4-unconfounded/out-of-source.json"))
    p.add_argument("--logo-results", type=Path, action="append", required=True)
    p.add_argument("--varopt-pixels", type=Path, default=Path("out/logo-to-opensource-v7-varopt-overlays/varopt-pixel-scores.json"))
    p.add_argument("--adobe-overlay", type=Path, default=Path("out/logo-to-opensource-v3-varfull/adobe-overlays.png"))
    p.add_argument("--wavestead-overlay", type=Path, default=Path("out/logo-to-opensource-v3-varfull-wavestead/adobe-overlays.png"))
    p.add_argument("--varopt-overlay", type=Path, default=Path("out/logo-to-opensource-v7-varopt-overlays/varopt-overlays.png"))
    p.add_argument("--out", type=Path, default=Path("out/atlas-verifier-summary.html"))
    args = p.parse_args()
    out = build_report(args)
    print(f"Saved {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
