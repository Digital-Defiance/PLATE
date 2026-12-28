"""Build a compact character-coverage index from a Google Fonts checkout.

Requires fontTools. Only character-map membership is exported, never outlines.
Usage: python scripts/build_google_latin_coverage.py CHECKOUT CATALOG OUTPUT
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import re

# Inclusive ranges, in bitmap order. Keep in sync with google-coverage.ts.
RANGES = ((0x20, 0x24F), (0x1E00, 0x1EFF), (0x2000, 0x206F),
          (0x20A0, 0x20CF), (0x2100, 0x214F), (0x2190, 0x21FF),
          (0x25A0, 0x25FF))
POINTS = tuple(cp for lo, hi in RANGES for cp in range(lo, hi + 1))


def encode_coverage(codepoints: set[int]) -> str:
    bits = bytearray((len(POINTS) + 7) // 8)
    for i, cp in enumerate(POINTS):
        if cp in codepoints:
            bits[i // 8] |= 1 << (i % 8)
    return base64.b64encode(bits).decode("ascii")


def encode_unicode_ranges(codepoints: set[int]) -> str:
    """Encode consecutive Unicode ranges as unsigned variable length integers."""
    ranges = []
    for cp in sorted(codepoints):
        if ranges and cp == ranges[-1][1] + 1:
            ranges[-1][1] = cp
        else:
            ranges.append([cp, cp])
    data = bytearray()
    def write(value):
        while value >= 128:
            data.append((value & 127) | 128)
            value >>= 7
        data.append(value)
    previous = -1
    for start, end in ranges:
        write(start - previous - 1)
        write(end - start)
        previous = end
    return base64.b64encode(data).decode("ascii")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def build(root: Path, catalog: list[dict]) -> dict:
    from fontTools.ttLib import TTFont, TTLibError

    directories = {}
    for license_dir in ("ofl", "apache", "ufl"):
        for directory in (root / license_dir).iterdir():
            if directory.is_dir():
                directories[directory.name] = directory
    families = {}
    unicode_families = {}
    for row in catalog:
        family = row["family"]
        directory = directories.get(slug(family))
        if directory is None:
            continue
        coverage: set[int] = set()
        valid = False
        for file in sorted(directory.iterdir()):
            if file.suffix.lower() not in (".ttf", ".otf"):
                continue
            try:
                with TTFont(file, lazy=True) as font:
                    cmap = font.getBestCmap()
                    if cmap is not None:
                        coverage.update(cp for cp, glyph in cmap.items() if glyph != ".notdef")
                        valid = True
            except (OSError, TTLibError):
                continue
        if valid:
            families[family] = encode_coverage(coverage)
            unicode_families[family] = encode_unicode_ranges(coverage)
    return {"version": 1, "families": families, "unicode_families": unicode_families}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.checkout, json.loads(args.catalog.read_text()))
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"Indexed {len(result['families'])} families")


if __name__ == "__main__":
    main()
