"""Copy a private FontID index and record the family each style should be matched as.

"X" and "X Variable" are separate Adobe listings of one design, and the Variable listing often
has styles the other lacks. A style present in both is ranked once, as "X", and records both
listings so both can be shown. Styles found in only one listing keep that listing.
A style from an Adobe family whose full name belongs to a font-file family, such as "Montserrat
Alternates Light" filed under "Montserrat", is matched as that family and records its Adobe page.
Both cases need similar embeddings. Vectors, order, names and the model are unchanged.
Requires styles from Adobe to carry "source": "adobe".
"""
import argparse
import json
import re
import shutil
from pathlib import Path

import numpy as np


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())


def base_name(family):
    return family[:-8] if family.endswith("variable") and len(family) > 10 else family


DEFAULT_WORDS = {"variable", "pro", "std", "regular", "roman", "default", "normal", "upright", "book"}


def words(value):
    return re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", value or "").lower())


def style_key(style):
    """The style's own words, so "Acumin Pro Bold Italic" and "Bold Italic" agree."""
    left = words(style["style_name"])
    for word in words(style["family_name"]):
        if word in left:
            left.remove(word)
    return tuple(sorted(w for w in left if w not in DEFAULT_WORDS))


def match_families(styles, vectors, min_similarity=.9, min_style_similarity=.8):
    """Return {style index: metadata}. "match_family" is the family to rank the style as.
    "adobe_listings" are the Adobe pages carrying it; "twin" marks a Variable listing."""
    vectors = np.asarray(vectors, np.float32)
    vectors = vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    families = [normalized(s["family_name"]) for s in styles]
    names = [normalized(s["style_name"]) for s in styles]
    members, files, owner = {}, {}, {}
    for i, (style, family) in enumerate(zip(styles, families)):
        members.setdefault(family, []).append(i)
        if style.get("source") != "adobe":
            files.setdefault(family, []).append(i)
            owner.setdefault(names[i], i)

    def similarity(a, b):
        return float(np.einsum("ad,bd->ab", vectors[a], vectors[b]).max())

    def listing(family, **extra):
        first = styles[members[family][0]]
        return {"family_name": first["family_name"], "slug": first["slug"], **extra}

    twins = {}
    for family, rows in members.items():
        base = base_name(family)
        if base != family and base in members and similarity(rows, members[base]) >= min_similarity:
            twins[family] = base
    both = {}  # style index -> (plain family, variable family), only for styles in both listings
    for variable, base in twins.items():
        plain = {}
        for i in members[base]:
            plain.setdefault(style_key(styles[i]), []).append(i)
        for i in members[variable]:
            same = [j for j in plain.get(style_key(styles[i]), [])
                    if similarity([i], [j]) >= min_style_similarity]
            for j in [i, *same] if same else []:
                both[j] = (base, variable)

    result = {}
    for i, (style, family) in enumerate(zip(styles, families)):
        target = family
        if style.get("source") == "adobe":
            same = owner.get(names[i])
            if same is not None and families[same] != family and len(names[i]) > 5 \
                    and similarity([i], [same]) >= min_similarity:
                target = families[same]
            else:
                # The longest font-file family that extends this family's name and starts the style name.
                prefix = next((names[i][:n] for n in range(len(names[i]), len(family), -1)
                               if names[i][:n] in files and names[i].startswith(base_name(family))), None)
                if prefix and similarity([i], files[prefix]) >= min_similarity:
                    target = prefix
        entry = {}
        if target != family:
            entry = {"match_family": listing(target), "adobe_listings": [listing(family)]}
        elif i in both:
            plain, variable = both[i]
            if family != plain:
                entry["match_family"] = listing(plain)
            on_adobe = any(styles[j].get("source") == "adobe" for j in members[plain])
            entry["adobe_listings"] = [*([listing(plain)] if on_adobe else []), listing(variable, twin=True)]
        if entry:
            result[i] = entry
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new directory")
    info = json.loads((args.index / "index.json").read_text())
    if not any(s.get("source") == "adobe" for s in info["styles"]):
        parser.error('No style is marked "source": "adobe"')
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(info["num_styles"], info["dim"])
    matches = match_families(info["styles"], vectors)
    for i, match in matches.items():
        info["styles"][i].update(match)
    args.out.mkdir(parents=True)
    for name in ("embedder.onnx", "index.f16.bin"):
        shutil.copy2(args.index / name, args.out / name)
    (args.out / "index.json").write_text(json.dumps(info, ensure_ascii=False))
    print(json.dumps({"styles": len(info["styles"]), "matched_as_another_family": sum("match_family" in m for m in matches.values()),
                      "in_plain_and_variable_listings": sum(
                          any(x.get("twin") for x in m["adobe_listings"]) for m in matches.values())}))


if __name__ == "__main__":
    main()
