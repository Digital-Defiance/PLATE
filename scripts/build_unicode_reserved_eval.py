"""Reserve a deterministic subset of pilot training families for new-word evaluation."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

from scripts.audit_font_character_coverage import characters
from scripts.bench_fontid_robustness import normalize
from scripts.build_unicode_font_corpus import EVAL_TEXTS


def reserved_family(name, seed):
    digest = hashlib.sha256(f"{seed}:{normalize(name)}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 5 == 0


def build(root, manifest, output, seed):
    from fontTools.ttLib import TTFont

    rows = [json.loads(line) for line in manifest.read_text().splitlines() if line]
    selected = [r for r in rows if r["split"] == "train" and reserved_family(r["family"], seed)]
    families = sorted({normalize(r["family"]) for r in selected})
    output.mkdir(parents=True, exist_ok=False)
    (output / "images").mkdir()
    (output / "reserved-families.json").write_text(json.dumps(families, indent=2) + "\n")
    seen = set()
    failures = []
    with (output / "manifest.jsonl").open("w", encoding="utf-8") as target:
        for row in selected:
            key = (normalize(row["family"]), row["group"])
            if key in seen:
                continue
            seen.add(key)
            path = root / row["font_file"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["font_sha256"]:
                raise ValueError(f"Font changed: {path}")
            with TTFont(path, lazy=True) as font:
                cmap = {cp for cp, glyph in (font.getBestCmap() or {}).items() if glyph != ".notdef"}
            texts = EVAL_TEXTS[row["group"]]
            if not all(characters(text) <= cmap for text in texts):
                failures.append({"family": row["family"], "group": row["group"], "reason": "missing glyph"})
                continue
            images = []
            for text in texts:
                try:
                    result = subprocess.run([sys.executable, "-m", "scripts.render_shaped_text", str(path), text],
                                            capture_output=True, timeout=20, check=True)
                    images.append(np.load(io.BytesIO(result.stdout), allow_pickle=False))
                except (subprocess.SubprocessError, OSError, ValueError):
                    break
            if len(images) != len(texts):
                failures.append({"family": row["family"], "group": row["group"], "reason": "render failed"})
                continue
            for i, (text, image) in enumerate(zip(texts, images)):
                for size in (36, 72):
                    picture = Image.fromarray(image)
                    if size != 72:
                        picture = picture.resize((max(1, round(picture.width / 2)),
                                                  max(1, round(picture.height / 2))), Image.Resampling.LANCZOS)
                    name = f"{len(seen):05d}-{i}-{size}.png"
                    picture.save(output / "images" / name)
                    item = {**row, "text": text, "size_px": size, "split": "test", "image": "images/" + name}
                    target.write(json.dumps(item, ensure_ascii=False) + "\n")
    (output / "summary.json").write_text(json.dumps({"seed": seed, "reserved_families": len(families),
                                                    "skipped": failures}, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "manifest", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    build(args.root, args.manifest, args.output, args.seed)


if __name__ == "__main__":
    main()
