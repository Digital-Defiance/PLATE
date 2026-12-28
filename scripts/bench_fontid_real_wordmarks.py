"""Compare FontID and text-template rankings on annotated real wordmarks.

The Wavestead reference is a supplied substitution, not verified authorship.
All output stays local. Requires the separate FontID Python environment.
"""
import argparse
import hashlib
from functools import lru_cache
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.bench_fontid_robustness import font_info, normalize, select_fonts
from scripts.bench_fontid_text_rerank import canonical, ink_bounds, similarity
from scripts.train_fontid_lowres_pilot import render, windows
from scripts.evaluate_fontid_independent import GALLERY_WORDS

ROOT = Path(__file__).resolve().parents[1]
TRACKING = (0, .04, .08, .12, .18, .24, .32, -.04)


def source_cases(wavestead=None):
    cases = [
        ("research-force-heading", ROOT / "samples/fixtures/research_force_logo.jpeg",
         (40, 930, 1110, 1025), "RESEARCH FORCE", False),
        ("research-force-tagline", ROOT / "samples/fixtures/research_force_logo.jpeg",
         (165, 1060, 980, 1105), "INDEPENDENT RESEARCH. ON THE RECORD.", False),
        ("lantern-heading", ROOT / "samples/fixtures/lantern_voting/source.jpeg",
         None, "LANTERN", True),
        ("lantern-line", ROOT / "samples/fixtures/lantern_voting/source.jpeg",
         (220, 825, 805, 900), "VOTING LIBRARY", False),
    ]
    if wavestead:
        cases.append(("wavestead", wavestead, (710, 245, 2110, 490), "Wavestead", False))
    return cases


def read_crop(path, box, curved=False, remove_teal=False):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        rgb = np.asarray(Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB"))
    if curved:
        # Same annotated polar coordinates as bench_lantern_voting.unroll_heading.
        theta = np.deg2rad(np.linspace(-146, -34, 800))
        radius = np.linspace(408, 272, 200)[:, None]
        x = (512 + radius * np.cos(theta)).astype(np.float32)
        y = (512 + radius * np.sin(theta)).astype(np.float32)
        rgb = cv2.remap(rgb, x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT,
                        borderValue=(255, 255, 255))
    else:
        l, t, r, b = box
        if not (0 <= l < r <= rgb.shape[1] and 0 <= t < b <= rgb.shape[0]):
            raise ValueError(f"Invalid crop for {path}")
        rgb = rgb[t:b, l:r].copy()
    if remove_teal:
        rgb = rgb.copy()
        r, g, b = (rgb[:, :, i].astype(int) for i in range(3))
        rgb[(g > r + 30) & (g > b - 15)] = 255
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    if np.median(border) < 128:
        gray = 255 - gray
    lo, hi = np.percentile(gray, [1, 99])
    if hi <= lo:
        raise ValueError("Crop has no contrast")
    return np.clip((gray.astype(float) - lo) * 255 / (hi - lo), 0, 255).astype(np.uint8)


@lru_cache(maxsize=512)
def variation_axes(path):
    from fontTools.ttLib import TTFont
    with TTFont(str(path), lazy=True) as font:
        if "fvar" not in font:
            return ()
        return tuple((a.axisTag, a.minValue, a.defaultValue, a.maxValue) for a in font["fvar"].axes)


def face_variants(path):
    """Use up to four local weights from the same family, including variable axes."""
    axes = variation_axes(path)
    if any(tag == "wght" for tag, *_ in axes):
        _, low, _, high = next(a for a in axes if a[0] == "wght")
        return [(path, w) for w in (400, 600, 700, 900) if low <= w <= high] or [(path, None)]
    family, _ = font_info(path)
    siblings = sorted((p for p in path.parent.iterdir()
                       if p.suffix.lower() in (".ttf", ".otf") and
                       not any(s in p.name.lower() for s in ("italic", "oblique"))),
                      key=lambda p: (p != path, "bold" not in p.name.lower(), p.name))
    faces = []
    for p in siblings:
        try:
            if font_info(p)[0] == family:
                faces.append((p, None))
        except (OSError, ValueError, KeyError):
            continue
        if len(faces) == 4:
            break
    return faces or [(path, None)]


@lru_cache(maxsize=512)
def load_face(path, size, weight):
    font = ImageFont.truetype(str(path), size)
    if weight is not None:
        axes = variation_axes(path)
        font.set_variation_by_axes([weight if tag == "wght" else default for tag, _, default, _ in axes])
    return font


def tracked_word(path, text, tracking, size=96, weight=None):
    font = load_face(path, size, weight)
    advance = font.getlength(text) + max(0, len(text)-1) * size * tracking
    canvas = Image.new("L", (max(4, round(advance)) + size * 2, size * 3), 255)
    draw = ImageDraw.Draw(canvas)
    for i, char in enumerate(text):
        x = size + font.getlength(text[:i+1]) - font.getlength(char) + i * size * tracking
        draw.text((x, size), char, font=font, fill=0)
    return np.asarray(canvas)


def fit_template(query, path, text, multi_style=False):
    best = None
    try:
        faces = face_variants(path) if multi_style else [(path, None)]
    except (ValueError, OSError, KeyError):
        faces = [(path, None)]
    for face, weight in faces:
        for tracking in TRACKING:
            try:
                gray = tracked_word(face, text, tracking, weight=weight)
                score = similarity(query, canonical(gray))
            except (ValueError, OSError):
                continue
            if best is None or score > best[0]:
                best = (score, tracking, gray, {"file": face.name, "weight": weight})
    return best


def rerank_slots(order, scores):
    """Keep catalog positions for candidates without a local font file."""
    slots = [i for i, family in enumerate(order) if family in scores]
    ranked = sorted((order[i] for i in slots), key=lambda f: (-scores[f], order.index(f)))
    result = list(order)
    for slot, family in zip(slots, ranked):
        result[slot] = family
    return result


def run(args):
    import onnxruntime as ort

    if bool(args.wavestead) != bool(args.reference_font):
        raise ValueError("Supply both Wavestead image and reference font, or neither")
    info = json.loads((args.index / "index.json").read_text())
    styles = [normalize(s["family_name"]) for s in info["styles"]]
    names, ids = np.unique(styles, return_inverse=True)
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), options, providers=["CPUExecutionProvider"])

    def embed(gray):
        batch = windows(gray).astype(np.float32) / 127.5 - 1
        v = session.run(["embedding"], {"image": batch})[0].mean(0)
        return v / max(float(np.linalg.norm(v)), 1e-12)

    local = dict(select_fonts(args.font_root, set(names), len(names), args.seed))
    display = {}
    for s in info["styles"]:
        display.setdefault(normalize(s["family_name"]), s["family_name"])
    ref_name = "suppliedvagrounded"
    ref_rank_vector = None
    if args.reference_font:
        v = np.stack([embed(render(args.reference_font, word)) for word in GALLERY_WORDS]).mean(0)
        ref_rank_vector = v / max(float(np.linalg.norm(v)), 1e-12)
        display[ref_name] = "VAG Rounded (supplied reference)"
    args.out.mkdir(parents=True, exist_ok=False)
    results, panels = [], []
    for label, path, box, words, curved in source_cases(args.wavestead):
        gray = read_crop(path, box, curved, label == "wavestead")
        query = canonical(gray)
        if query is None:
            raise ValueError(f"No ink in {label}")
        scores = np.einsum("nd,d->n", vectors, embed(gray))
        best = np.full(len(names), -np.inf, dtype=np.float32)
        np.maximum.at(best, ids, scores)
        values = {str(n): float(v) for n, v in zip(names, best)}
        if label == "wavestead" and ref_rank_vector is not None:
            values[ref_name] = float(np.dot(ref_rank_vector, embed(gray)))
            local[ref_name] = args.reference_font
        order = sorted(values, key=lambda n: (-values[n], n))
        short = order[:args.shortlist]
        fitted = {n: fit_template(query, local[n], words, args.multi_style and n != ref_name) for n in short if n in local}
        fitted = {n: fit for n, fit in fitted.items() if fit and np.isfinite(fit[0])}
        ranked = rerank_slots(short, {n: fit[0] for n, fit in fitted.items()})
        reference = None
        if label == "wavestead" and ref_rank_vector is not None:
            ref_fit = fitted.get(ref_name) or fit_template(query, args.reference_font, words)
            reference = {"label": display[ref_name], "catalog_rank": order.index(ref_name)+1,
                         "reranked_position": ranked.index(ref_name)+1 if ref_name in ranked else None,
                         "template_score": ref_fit[0] if ref_fit else None}
        top = [{"family": display.get(n, n), "embedding_score": values[n],
                "template_score": fitted[n][0] if n in fitted else None,
                "face": fitted[n][3] if n in fitted else None} for n in ranked[:5]]
        review_candidates = [{"family": display.get(n, n), "template_score": fitted[n][0],
                              "face": fitted[n][3]} for n in sorted(fitted, key=lambda n: (-fitted[n][0], short.index(n)))[:3]]
        results.append({"case": label, "text": words, "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "covered_slots": len(fitted), "baseline_top5": [display.get(n, n) for n in order[:5]],
                        "reranked_top5": top, "review_candidates": review_candidates, "supplied_reference": reference})
        panels.append((label, gray, [(display.get(n, n), fitted[n][2]) for n in ranked if n in fitted][:3]))
    # Local inspection only. No font files are copied.
    sheet = Image.new("RGB", (1100, len(panels)*210), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (label, gray, fits) in enumerate(panels):
        y = i*210
        draw.text((8, y+3), label + " · source", fill="black")
        im = Image.fromarray(gray).convert("RGB")
        im.thumbnail((1080, 72))
        sheet.paste(im, (8, y+20))
        for j, (name, template) in enumerate(fits):
            x = j*365 + 8
            draw.text((x, y+98), name[:50], fill="black")
            im = Image.fromarray(ink_bounds(template)).convert("RGB")
            im.thumbnail((350, 80))
            sheet.paste(im, (x, y+115))
    sheet.save(args.out / "comparison.png")
    report = {"scope": "Real annotated crops with known transcription. Original font identities are unverified. "
                       "VAG Rounded is a supplied substitution reference added to the gallery for Wavestead only. "
                       "Template scores are exploratory and depend on local regular faces.",
              "shortlist": args.shortlist, "multi_style": args.multi_style, "cases": results}
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "font-root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--wavestead", type=Path)
    parser.add_argument("--reference-font", type=Path)
    parser.add_argument("--multi-style", action="store_true", help="Compare up to four local weights per family")
    parser.add_argument("--shortlist", type=int, default=20)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    if args.shortlist < 5:
        parser.error("shortlist must be at least five")
    print(json.dumps(run(args), indent=2))
