"""Audit requested Adobe specimen characters and local Google font cmaps.

Adobe labels describe requested text and CSS range exclusions. They cannot
establish actual glyph coverage. Google coverage is read from one local face
per family. The report contains aggregate counts only.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import unicodedata

SAMPLES = {
    "ascii_letters": "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "digits": "0123456789",
    "ascii_punctuation": """!"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~""",
    "typographic_punctuation": "‘’“”–—…•",
    "latin_accents": "Ééàáâäãåæçèêëìíîïñòóôöõøœùúûüýÿß",
    "polish": "ĄĆĘŁŃÓŚŹŻąćęłńóśźż",
    "turkish": "ÇĞİÖŞÜçğıöşü",
    "vietnamese": "Tiếng Việt: Trường đại học",
    "greek": "Ελληνικά",
    "cyrillic": "Русский Українська",
    "arabic": "العربية",
    "hebrew": "עברית",
    "devanagari": "हिन्दी",
    "japanese": "日本語かなカナ",
    "korean": "한국어",
    "chinese": "中文漢字",
    "currency_math": "€£¥₹₩±×÷≠≤≥∞∑",
    "symbols": "←↑→↓★☆✓✗",
}


def characters(text):
    return {ord(c) for c in unicodedata.normalize("NFC", text) if not c.isspace()}


def audit_adobe(path):
    requested = Counter()
    excluded = Counter()
    samples = Counter()
    styles = 0
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            text = row.get("sample_text") or ""
            chars = characters(text)
            missing = characters(row.get("missing_chars") or "")
            styles += 1
            samples[text] += 1
            for name, sample in SAMPLES.items():
                wanted = characters(sample)
                if wanted <= chars:
                    requested[name] += 1
                    if wanted & missing:
                        excluded[name] += 1
    return {"styles": styles, "distinct_samples": len(samples),
            "groups": {name: {"requested_in_full": requested[name],
                              "css_exclusions_in_requested_group": excluded[name],
                              "actual_glyph_coverage": "unknown"} for name in SAMPLES}}


def audit_google(root):
    from fontTools.ttLib import TTFont, TTLibError

    counts = Counter()
    readable = 0
    skipped = 0
    for part in ("ofl", "apache", "ufl"):
        for directory in sorted((root / part).iterdir()):
            if not directory.is_dir():
                continue
            faces = sorted((p for p in directory.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                            and "italic" not in p.name.lower() and "oblique" not in p.name.lower()),
                           key=lambda p: ("regular" not in p.name.lower(), p.name))
            if not faces:
                skipped += 1
                continue
            try:
                with TTFont(faces[0], lazy=True) as font:
                    cmap = {cp for cp, glyph in (font.getBestCmap() or {}).items() if glyph != ".notdef"}
            except (OSError, TTLibError):
                skipped += 1
                continue
            readable += 1
            for name, sample in SAMPLES.items():
                if characters(sample) <= cmap:
                    counts[name] += 1
    return {"families_with_readable_face": readable, "skipped_directories": skipped,
            "groups": {name: {"sample_covered": counts[name], "sample": sample}
                       for name, sample in SAMPLES.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adobe-labels", type=Path)
    parser.add_argument("--google-root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.adobe_labels and not args.google_root:
        parser.error("Provide at least one input.")
    result = {}
    if args.adobe_labels:
        result["adobe"] = audit_adobe(args.adobe_labels)
    if args.google_root:
        result["google"] = audit_google(args.google_root)
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
