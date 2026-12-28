"""Build a local, shaped Unicode text corpus from a Google Fonts checkout.

Each image has an explicit transcription and source font hash. Family splits
are shared across every script and size. Requires HarfBuzz and FreeType Python
bindings, fontTools, numpy and Pillow. No Adobe specimens are read.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

import numpy as np
from PIL import Image

from scripts.audit_font_character_coverage import characters

TEXTS = {
    "ascii_punctuation": ("Research & Co. (2026)", "A/B: 50% + 10!"),
    "typographic_punctuation": ("“Research & Co.” — 50%", "It’s a ‘quoted’ line…"),
    "latin_accents": ("École, façade, cœur", "Größe, niño, voilà"),
    "polish": ("Zażółć gęślą jaźń", "Łódź, książka, źródło"),
    "turkish": ("İstanbul, ışık, öğüt", "Çığ, şüphe, güzel"),
    "vietnamese": ("Tiếng Việt: Trường đại học", "Đường phố, Nguyễn"),
    "greek": ("Ελληνικά γράμματα", "Αθήνα, Καλημέρα"),
    "cyrillic": ("Русский текст", "Українська мова"),
    "arabic": ("اللغة العربية", "مكتبة الأبحاث"),
    "hebrew": ("עברית מחקר", "ספרייה ציבורית"),
    "devanagari": ("हिन्दी भाषा", "अनुसंधान पुस्तकालय"),
    "japanese": ("日本語かなカナ", "研究図書館"),
    "korean": ("한국어 도서관", "연구 기록"),
    "chinese": ("中文漢字", "研究圖書館"),
    "currency_math": ("€£¥₹₩", "±×÷≠≤≥∞∑"),
    "symbols": ("←↑→↓★☆", "✓✗•→"),
}

EVAL_TEXTS = {
    "ascii_words": ("Public Archive", "Signal Studio"),
    "ascii_punctuation": ("No. 7: 25% off!", "Price = 3 + 4"),
    "typographic_punctuation": ("“Public Archive” — 2025", "A reader’s guide…"),
    "latin_accents": ("Crème brûlée, Noël", "Niño, Fuß, Ångström"),
    "polish": ("Próba książki", "Święto Łodzi"),
    "turkish": ("Özgür düşünce", "İğne ve çiçek"),
    "vietnamese": ("Thư viện thành phố", "Học tập suốt đời"),
    "greek": ("Δημόσια βιβλιοθήκη", "Πράσινο φως"),
    "cyrillic": ("Городская библиотека", "Науковий запис"),
    "arabic": ("مكتبة المدينة", "كتاب جديد"),
    "hebrew": ("ספר העיר", "מחקר ציבורי"),
    "devanagari": ("नगर पुस्तकालय", "नई जानकारी"),
    "japanese": ("公共図書館", "新しい研究"),
    "korean": ("시립 도서관", "새로운 연구"),
    "chinese": ("公共圖書館", "城市研究"),
    "currency_math": ("₹50 + €20", "∑ ≤ ∞"),
    "symbols": ("★ → ✓", "← ☆ ✗"),
}


def family_key(family):
    return unicodedata.normalize("NFC", family).casefold().strip()


def family_split(family, seed):
    value = int.from_bytes(hashlib.sha256(f"{seed}:{family_key(family)}".encode()).digest()[:4], "big") % 100
    return "train" if value < 80 else "validation" if value < 90 else "test"


def index_key(family):
    return re.sub(r"[^a-z0-9]", "", family.casefold())


def build(root, output, limit, seed, index=None, holdouts=None, excluded=None):
    from fontTools.ttLib import TTFont, TTLibError

    output.mkdir(parents=True, exist_ok=False)
    (output / "images").mkdir()
    directories = sorted((p for part in ("ofl", "apache", "ufl") for p in (root / part).iterdir() if p.is_dir()),
                         key=lambda p: hashlib.sha256(f"{seed}:{p.name}".encode()).digest())
    texts_by_group = dict(TEXTS)
    if index is not None:
        texts_by_group["ascii_words"] = ("Research Library", "Harbor Records")
    indexed = {index_key(s["family_name"]) for s in index["styles"]} if index else None
    held = {index_key(n) for n in holdouts} if holdouts is not None else set()
    evaluation_only = excluded is not None
    excluded = {index_key(n) for n in excluded} if evaluation_only else set()
    ordered = sorted(held, key=lambda n: hashlib.sha256(f"{seed}:{n}".encode()).digest())
    eval_split = {name: ("validation" if i % 2 == 0 else "test") for i, name in enumerate(ordered)}
    counts = {group: 0 for group in texts_by_group}
    train_counts = {group: 0 for group in texts_by_group}
    seen = {group: set() for group in texts_by_group}
    failures = []
    with (output / "manifest.jsonl").open("w", encoding="utf-8") as manifest:
        for directory in directories:
            faces = sorted((p for p in directory.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                            and "italic" not in p.name.lower() and "oblique" not in p.name.lower()),
                           key=lambda p: ("regular" not in p.name.lower(), p.name))
            if not faces:
                continue
            path = faces[0]
            try:
                with TTFont(path, lazy=True) as font:
                    family = font["name"].getDebugName(16) or font["name"].getDebugName(1) or directory.name
                    cmap = {cp for cp, glyph in (font.getBestCmap() or {}).items() if glyph != ".notdef"}
            except (OSError, TTLibError, KeyError):
                continue
            key = index_key(family)
            if indexed is not None and key not in indexed:
                continue
            if evaluation_only and (key in excluded or key in held):
                continue
            is_held = key in held
            split = ("test" if evaluation_only else eval_split[key] if is_held
                     else "train" if indexed is not None else family_split(family, seed))
            digest = None
            for group, training_texts in texts_by_group.items():
                texts = EVAL_TEXTS[group] if is_held or evaluation_only else training_texts
                if (not is_held and train_counts[group] >= limit) or family_key(family) in seen[group]:
                    continue
                if not all(characters(text) <= cmap for text in texts):
                    continue
                rendered = []
                for text in texts:
                    try:
                        result = subprocess.run([sys.executable, "-m", "scripts.render_shaped_text", str(path), text],
                                                capture_output=True, timeout=20, check=True)
                        rendered.append(np.load(io.BytesIO(result.stdout), allow_pickle=False))
                    except (subprocess.SubprocessError, OSError, ValueError):
                        failures.append({"family": family, "group": group})
                        break
                if len(rendered) != len(texts):
                    continue
                counts[group] += 1
                if not is_held:
                    train_counts[group] += 1
                seen[group].add(family_key(family))
                digest = digest or hashlib.sha256(path.read_bytes()).hexdigest()
                for number, (text, image) in enumerate(zip(texts, rendered)):
                    for size in (36, 72):
                        scale = size / 72
                        picture = Image.fromarray(image)
                        if size != 72:
                            picture = picture.resize((max(1, round(picture.width * scale)),
                                                      max(1, round(picture.height * scale))), Image.Resampling.LANCZOS)
                        name = f"{group}-{counts[group]:05d}-{number}-{size}.png"
                        picture.save(output / "images" / name)
                        record = {"family": family, "font_file": str(path.relative_to(root)), "font_sha256": digest,
                                  "source": "google-fonts", "license_directory": path.relative_to(root).parts[0],
                                  "group": group, "text": text, "size_px": size, "render_size_px": 72,
                                  "split": split, "original_holdout": is_held, "image": "images/" + name}
                        manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
            if indexed is None and all(n >= limit for n in train_counts.values()):
                break
    summary = {"families_per_group": counts, "training_families_per_group": (
                   {} if evaluation_only else train_counts),
               "render_failures": failures, "seed": seed,
               "scope": "One face per family. Synthetic images. Verify source licenses before redistribution."}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--families-per-group", type=int, default=8)
    parser.add_argument("--seed", type=int, default=714)
    parser.add_argument("--index", type=Path, help="FontID index for a train and original holdout corpus")
    parser.add_argument("--holdouts", type=Path, help="JSON list of original checkpoint holdout family names")
    parser.add_argument("--exclude-manifest", type=Path,
                        help="Build supplemental evaluation only, excluding all families in this manifest")
    args = parser.parse_args()
    if args.families_per_group < 1:
        parser.error("--families-per-group must be positive")
    if bool(args.index) != bool(args.holdouts):
        parser.error("--index and --holdouts must be supplied together")
    if args.exclude_manifest and not args.index:
        parser.error("--exclude-manifest requires --index and --holdouts")
    index = json.loads(args.index.read_text()) if args.index else None
    holdouts = json.loads(args.holdouts.read_text()) if args.holdouts else None
    excluded = ({json.loads(line)["family"] for line in args.exclude_manifest.read_text().splitlines() if line}
                if args.exclude_manifest else None)
    print(json.dumps(build(args.checkout, args.output, args.families_per_group, args.seed, index, holdouts, excluded)
                     ["families_per_group"], indent=2))
