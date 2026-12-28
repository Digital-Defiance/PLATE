"""Prepare a private manifest for PLATE's existing blinded browser review."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image

from scripts.bench_fontid_real_wordmarks import read_crop, source_cases
from scripts.bench_fontid_robustness import normalize, select_fonts

REWRITES = {
    "research-force-heading": "RESEARCH STUDIO",
    "research-force-tagline": "INDEPENDENT RESEARCH. ON THE RECORD TODAY.",
    "lantern-heading": "LANTERNS",
    "lantern-line": "VOTING ARCHIVE",
    "wavestead": "Wavestead Studio",
}


def candidate_face(hit, local, reference):
    """Resolve the exact local file and weight recorded by the benchmark."""
    name = hit["family"]
    if name == "VAG Rounded (supplied reference)":
        path, weight = reference, 900
    else:
        face = hit.get("face")
        base = local.get(normalize(name))
        if not face or not base:
            return None
        path, weight = base.parent / face["file"], face["weight"]
    if not path or not path.is_file():
        return None
    if weight is None:
        from fontTools.ttLib import TTFont
        with TTFont(str(path), lazy=True) as font:
            weight = font["OS/2"].usWeightClass if "OS/2" in font else 400
    return {"name": name, "path": str(path.resolve()), "weight": str(weight), "style": "normal",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def build(report_path, font_root, wavestead, reference, output):
    report = json.loads(report_path.read_text())
    if not report.get("multi_style"):
        raise ValueError("Use a multi-style benchmark report")
    cases = {name: (path, box, curved) for name, path, box, _, curved in source_cases(wavestead)}
    hits = [hit for row in report["cases"] for hit in row.get("review_candidates", row["reranked_top5"]) if hit.get("face")]
    wanted = {normalize(hit["family"]) for hit in hits}
    local = dict(select_fonts(font_root, wanted, len(wanted), 714)) if wanted else {}
    if output.exists():
        raise ValueError("Output directory must be new")
    output.mkdir(parents=True, mode=0o700)
    manifest, omitted = [], []
    for row in report["cases"]:
        label = row["case"]
        path, box, curved = cases[label]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["source_sha256"]:
            raise ValueError(f"Source changed for {label}")
        candidates = []
        for hit in row.get("review_candidates", row["reranked_top5"]):
            candidate = candidate_face(hit, local, reference)
            if candidate:
                candidates.append(candidate)
            if len(candidates) == 3:
                break
        if len(candidates) < 3:
            omitted.append(label)
            continue
        gray = read_crop(path, box, curved, label == "wavestead")
        crop = output / f"{label}.png"
        Image.fromarray(gray).save(crop)
        manifest.append({"image": str(crop.resolve()), "region": [0, 0, gray.shape[1], gray.shape[0]],
                         "text": row["text"], "rewrite": REWRITES[label], "candidates": candidates})
    (output / "manifest.json").write_text(json.dumps({"cases": manifest}, indent=2) + "\n")
    (output / "omitted.json").write_text(json.dumps(omitted, indent=2) + "\n")
    return len(manifest), omitted


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "font-root", "wavestead", "reference-font", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    count, omitted = build(a.report, a.font_root, a.wavestead, a.reference_font, a.output)
    print(f"Prepared {count} cases; omitted {omitted}")
