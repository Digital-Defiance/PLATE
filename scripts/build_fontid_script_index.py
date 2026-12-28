"""Build optional script reference shards using the shipped FontID encoder.

Requires the FontID training environment and HarfBuzz/FreeType bindings.
Only local Google font files matching the shipped index are used.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from scripts.audit_font_character_coverage import characters
from scripts.bench_fontid_robustness import normalize
from scripts.build_unicode_font_corpus import TEXTS
from scripts.train_fontid_lowres_pilot import embed_batches, make_model, verify_index_encoder, windows

GROUPS = ("greek", "cyrillic", "arabic", "hebrew", "devanagari", "japanese", "korean", "chinese")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(root, styles):
    from fontTools.ttLib import TTFont, TTLibError

    by_name = {}
    for i, style in enumerate(styles):
        by_name.setdefault(normalize(style["family_name"]), []).append(i)
    selected = {}
    for part in ("ofl", "apache", "ufl"):
        for directory in sorted((root / part).iterdir()):
            if not directory.is_dir():
                continue
            key = normalize(directory.name)
            if key not in by_name:
                continue
            files = sorted((p for p in directory.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                            and "italic" not in p.name.lower() and "oblique" not in p.name.lower()),
                           key=lambda p: ("regular" not in p.name.lower(), p.name))
            choices = []
            for path in files:
                try:
                    with TTFont(path, lazy=True) as font:
                        names = {normalize(font["name"].getDebugName(n) or "") for n in (1, 16)}
                        if key not in names:
                            continue
                        cmap = {cp for cp, glyph in (font.getBestCmap() or {}).items() if glyph != ".notdef"}
                        weight = font["OS/2"].usWeightClass if "OS/2" in font else 400
                        choices.append((abs(weight - 400), path.name, path, cmap))
                except (OSError, TTLibError, KeyError):
                    continue
            if choices:
                _, _, path, cmap = min(choices, key=lambda c: (c[0], c[1]))
                indices = by_name[key]
                # Label the reference with the closest available regular style.
                style = min(indices, key=lambda i: (
                    not styles[i]["style_name"].casefold().endswith((" regular", " normal")),
                    len(styles[i]["style_name"]), i))
                selected[key] = (path, cmap, style, part)
    return selected, len(by_name)


def render_batch(path, texts):
    result = subprocess.run([sys.executable, "-m", "scripts.render_font_reference", str(path)],
                            input=json.dumps(texts).encode(), capture_output=True, timeout=30, check=True)
    with np.load(io.BytesIO(result.stdout), allow_pickle=False) as data:
        return {name: data[name].copy() for name in data.files}


def source_records(root, selected, used):
    from fontTools.ttLib import TTFont

    records = []
    for path, _, style, license_dir in selected.values():
        if style not in used:
            continue
        with TTFont(path, lazy=True) as font:
            names = font["name"]
            records.append({"style_index": style, "font_file": path.relative_to(root).as_posix(),
                            "sha256": digest(path), "license_directory": license_dir,
                            "copyright": names.getDebugName(0), "license": names.getDebugName(13),
                            "license_url": names.getDebugName(14)})
    return sorted(records, key=lambda row: row["style_index"])


def run(args):
    import torch

    torch.set_num_threads(4)
    info = json.loads((args.index / "index.json").read_text())
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = make_model(checkpoint["config"])
    model.load_state_dict(checkpoint["embedder"])
    del checkpoint
    error = verify_index_encoder(model, args.index)
    model.to(args.device).eval()
    selected, total = collect(args.fonts, info["styles"])
    args.out.mkdir(parents=True, exist_ok=False)
    groups = {g: {"style_indices": [], "vectors": []} for g in args.groups}
    failures = []
    for number, (key, (path, cmap, style, license_dir)) in enumerate(sorted(selected.items()), 1):
        requested = {f"{group}_{i}": text for group in args.groups for i, text in enumerate(TEXTS[group])
                     if characters(text) <= cmap}
        # Require both reference strings for every included group.
        requested = {name: text for name, text in requested.items()
                     if all(characters(t) <= cmap for t in TEXTS[name.rsplit("_", 1)[0]])}
        if not requested:
            continue
        try:
            images = render_batch(path, requested)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            failures.append({"family": key, "error": type(exc).__name__})
            continue
        for group in args.groups:
            names = [f"{group}_{i}" for i in range(len(TEXTS[group]))]
            if not all(name in images for name in names):
                continue
            vectors = embed_batches(model, [windows(images[name]) for name in names], args.device).numpy()
            groups[group]["style_indices"].append(style)
            groups[group]["vectors"].extend(vectors)
        if number % 200 == 0:
            print(f"Processed {number}/{len(selected)} font families", flush=True)
    manifest = {"version": 1, "dim": info["dim"], "words_per_style": 2,
                "encoder_sha256": digest(args.index / "embedder.onnx"),
                "index_sha256": digest(args.index / "index.json"), "groups": {},
                "scope": "Google Fonts local files, one upright near-regular face per family",
                "indexed_families": total, "source_families": len(selected), "render_failures": failures,
                "checkpoint_onnx_max_error": error}
    for group, data in groups.items():
        if not data["style_indices"]:
            continue
        array = np.asarray(data["vectors"], dtype="<f2")
        filename = group + ".f16.bin"
        array.tofile(args.out / filename)
        manifest["groups"][group] = {"file": filename, "style_indices": data["style_indices"]}
    used = {i for entry in manifest["groups"].values() for i in entry["style_indices"]}
    (args.out / "sources.json").write_text(json.dumps(source_records(args.fonts, selected, used),
                                                    ensure_ascii=False, separators=(",", ":")) + "\n")
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(json.dumps({g: len(v["style_indices"]) for g, v in manifest["groups"].items()}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("fonts", "index", "checkpoint", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--groups", nargs="+", choices=GROUPS, default=list(GROUPS))
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    args = parser.parse_args()
    if args.out.exists() or len(set(args.groups)) != len(args.groups):
        parser.error("Output must be new and groups must be unique")
    run(args)


if __name__ == "__main__":
    main()
