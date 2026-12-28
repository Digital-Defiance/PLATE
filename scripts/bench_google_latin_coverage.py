"""Audit the Google family coverage index against representative text.

This measures cmap coverage across a family's faces, not OCR, shaping or
font identification accuracy. Unknown characters remain unknown.
"""
import argparse
import base64
import json
from pathlib import Path
import unicodedata

from scripts.build_google_latin_coverage import POINTS

SAMPLES = {
    "ascii": "VOTING LIBRARY 0123456789",
    "punctuation": "“Research & Co.” — 50% (€20)",
    "french": "École, façade, cœur",
    "spanish": "¡Información útil! ¿Qué tal?",
    "german": "Größe, Äpfel, Öl",
    "polish": "Zażółć gęślą jaźń",
    "vietnamese": "Tiếng Việt: Trường đại học",
    "turkish": "İstanbul, ışık, öğüt",
}


def audit(index: dict, text: str) -> dict:
    positions = {cp: i for i, cp in enumerate(POINTS)}
    chars = set(ord(c) for c in unicodedata.normalize("NFC", text) if not c.isspace())
    unknown = sorted(chars - positions.keys())
    covered = missing = 0
    for encoded in index["families"].values():
        bits = base64.b64decode(encoded, validate=True)
        if len(bits) != (len(POINTS) + 7) // 8:
            raise ValueError("Invalid coverage bitmap")
        if any(not (bits[positions[cp] // 8] & (1 << (positions[cp] % 8)))
               for cp in chars if cp in positions):
            missing += 1
        elif not unknown:
            covered += 1
    return {"covered": covered, "missing": missing,
            "unknown": len(index["families"]) - covered - missing,
            "out_of_scope": [f"U+{cp:04X}" for cp in unknown]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    index = json.loads(args.index.read_text())
    print(json.dumps({"families": len(index["families"]),
                      "samples": {name: audit(index, text) for name, text in SAMPLES.items()}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
