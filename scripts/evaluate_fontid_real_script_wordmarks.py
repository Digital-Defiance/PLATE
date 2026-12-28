"""Compare fixed and script-reference retrieval on real wordmarks.

No original font identities are known. Shaped local font renderings supply a
visual similarity proxy for substitutions, not an identification accuracy.
"""
import argparse
from collections import defaultdict
import hashlib
import html
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

from scripts.bench_fontid_robustness import normalize
from scripts.bench_fontid_text_rerank import canonical, similarity
from scripts.build_fontid_script_index import render_batch
from scripts.evaluate_fontid_script_index import load_shards
from scripts.train_fontid_lowres_pilot import embed_batches, make_model, verify_index_encoder, windows


def order_candidates(vector, fixed, style_ids, styles, refs):
    """Rank the same reference-backed families with both retrieval methods."""
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        reference_scores = (refs @ vector).max(axis=1)
        fixed_scores = fixed @ vector
    if not np.isfinite(reference_scores).all() or not np.isfinite(fixed_scores).all():
        raise ValueError("Non-finite retrieval scores")
    families = {normalize(styles[i]["family_name"]) for i in style_ids}
    best = defaultdict(lambda: -np.inf)
    for i, style in enumerate(styles):
        family = normalize(style["family_name"])
        if family in families:
            best[family] = max(best[family], float(fixed_scores[i]))
    fixed_order = sorted(style_ids, key=lambda i: (-best[normalize(styles[i]["family_name"])], i))
    reference_order = [style_ids[i] for i in np.argsort(-reference_scores, kind="stable")]
    return fixed_order, reference_order


def render_candidates(root, sources, cases):
    from fontTools.ttLib import TTFont

    result = {}
    for style, source in sources.items():
        path = root / source["font_file"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f"Font source changed: {path}")
        with TTFont(path, lazy=True) as font:
            cmap = {cp for cp, glyph in (font.getBestCmap() or {}).items() if glyph != ".notdef"}
        wanted = {c["id"]: c["text"] for c in cases if set(map(ord, c["text"].replace(" ", ""))) <= cmap}
        if not wanted:
            continue
        try:
            rendered = render_batch(path, wanted)
        except (subprocess.SubprocessError, OSError, ValueError):
            rendered = {}
        for key, image in rendered.items():
            result[(style, key)] = image
    return result


def review_html(rows, images, crops, output):
    sections = []
    for row in rows:
        key = row["id"]
        target = "data:image/png;base64," + encode_image(crops / row["image"])
        license_name = html.escape(row["license"])
        if row.get("license_url"):
            license_name = f"<a href='{html.escape(row['license_url'], quote=True)}'>{license_name}</a>"
        sections.append(f"<h2>{html.escape(key)} · {html.escape(row['text'])}</h2>"
                        f"<p><img src='{target}' alt='Target'></p>"
                        f"<p><a href='{html.escape(row['source_page'], quote=True)}'>Source and license</a> "
                        f"· {html.escape(row['artist'])} · {license_name}</p>")
        for method in ("fixed", "reference"):
            cards = []
            for item in row[method][:3]:
                image = images.get((item["style_index"], key))
                if image is None:
                    picture = "<p>Glyphs unavailable</p>"
                else:
                    import base64
                    import io
                    buf = io.BytesIO()
                    Image.fromarray(image).save(buf, format="PNG")
                    picture = "<img src='data:image/png;base64," + base64.b64encode(buf.getvalue()).decode() + "'>"
                cards.append(f"<div>{picture}<p>{html.escape(item['family'])} "
                             f"({item['visual_score']:.3f})</p></div>")
            sections.append(f"<h3>{method}</h3><section>{''.join(cards)}</section>")
    page = ("<!doctype html><meta charset='utf-8'><title>Wordmark comparison</title>"
            "<style>body{font:16px system-ui;max-width:1100px;margin:2em auto}"
            "section{display:flex;gap:1em}section div{width:30%}img{max-width:300px;max-height:100px;"
            "background:white;border:1px solid #ccc}h2{margin-top:2em}</style>"
            "<h1>Real wordmark substitutions</h1><p>Visual proxy scores are not font identities. "
            "Targets were rasterized, cropped and contrast-normalized. "
            "Artwork attribution is linked for each target.</p>" + "".join(sections))
    (output / "review.html").write_text(page)


def encode_image(path):
    import base64
    return base64.b64encode(path.read_bytes()).decode("ascii")


def run(args):
    import torch

    torch.set_num_threads(4)
    info = json.loads((args.index / "index.json").read_text())
    manifest, shards = load_shards(args.references, info)
    from scripts.build_fontid_script_index import digest
    if manifest["encoder_sha256"] != digest(args.index / "embedder.onnx") or manifest["index_sha256"] != digest(args.index / "index.json"):
        raise ValueError("Reference index does not match shipped model")
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = make_model(checkpoint["config"])
    model.load_state_dict(checkpoint["embedder"])
    del checkpoint
    error = verify_index_encoder(model, args.index)
    model.to(args.device).eval()
    styles = info["styles"]
    fixed = np.fromfile(args.index / "index.f16.bin", dtype="<f2").reshape(len(styles), info["dim"]).astype(np.float32)
    fixed /= np.maximum(np.linalg.norm(fixed, axis=1, keepdims=True), 1e-12)
    cases = json.loads((args.crops / "manifest.json").read_text())
    sources = {r["style_index"]: r for r in json.loads((args.references / "sources.json").read_text())}
    gray = []
    for case in cases:
        with Image.open(args.crops / case["image"]) as image:
            gray.append(np.array(image.convert("L")))
    vectors = embed_batches(model, [windows(im) for im in gray], args.device).numpy()
    by_group = defaultdict(list)
    for case in cases:
        by_group[case["group"]].append(case)
    images = {}
    for group, group_cases in by_group.items():
        print(f"Rendering {group} candidates", flush=True)
        selected = {i: sources[i] for i in shards[group][0]}
        images.update(render_candidates(args.fonts, selected, group_cases))
    rows = []
    for case, target, vector in zip(cases, gray, vectors):
        indices, refs = shards[case["group"]]
        fixed_order, ref_order = order_candidates(vector, fixed, indices, styles, refs)
        query = canonical(target)
        scores = {i: (similarity(query, canonical(images[(i, case["id"])]))
                      if (i, case["id"]) in images else -1.) for i in indices}
        def entries(order):
            return [{"style_index": i, "family": styles[i]["family_name"], "visual_score": float(scores[i]),
                     "renderable": (i, case["id"]) in images} for i in order[:5]]
        oracle = max(scores.values())
        rows.append({**case, "candidates": len(indices),
                     "renderable_candidates": sum((i, case["id"]) in images for i in indices),
                     "oracle": float(oracle), "fixed": entries(fixed_order), "reference": entries(ref_order)})
    summary = {}
    for method in ("fixed", "reference"):
        summary[method] = {"top1_mean": float(np.mean([r[method][0]["visual_score"] for r in rows])),
                           "top5_best_mean": float(np.mean([max(v["visual_score"] for v in r[method]) for r in rows])),
                           "top1_renderable": sum(r[method][0]["renderable"] for r in rows)}
    summary["oracle_mean"] = float(np.mean([r["oracle"] for r in rows]))
    summary["wordmarks"] = len(rows)
    report = {"summary": summary, "encoder_onnx_max_error": error, "rows": rows,
              "scope": "Real wordmark substitutions. No verified original font identities. "
                       "Visual proxy uses shaped regular-face raster correlation and aspect penalty. "
                       "Both rankings use the same script-reference-backed families."}
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    review_html(rows, images, args.crops, args.out)
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoint", "index", "references", "fonts", "crops", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output directory must be new")
    run(args)


if __name__ == "__main__":
    main()
