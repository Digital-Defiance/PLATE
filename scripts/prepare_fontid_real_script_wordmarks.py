"""Rasterize reviewed Commons wordmarks without fetching external SVG resources."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image
import numpy as np


def rasterize(data):
    import cairosvg

    root = ET.fromstring(data)
    for node in root.iter():
        for key, value in node.attrib.items():
            if key.endswith("href") and not value.startswith("#"):
                raise ValueError("External or embedded SVG resources are not supported")
    if any(node.tag.split("}")[-1] in ("text", "image", "script", "foreignObject") for node in root.iter()):
        raise ValueError("Use outlined wordmarks without embedded resources")
    png = cairosvg.svg2png(bytestring=data, output_width=1200)
    with Image.open(io.BytesIO(png)) as image:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        background.alpha_composite(rgba)
        gray = np.array(background.convert("L"))
    ys, xs = np.where(gray < 235)
    if not len(xs):
        raise ValueError("Empty wordmark")
    crop = gray[ys.min():ys.max()+1, xs.min():xs.max()+1]
    dark = float(np.percentile(crop[crop < 235], 5))
    if dark >= 250:
        raise ValueError("Low contrast")
    return np.clip((crop.astype(float) - dark) * 255 / (255 - dark), 0, 255).astype(np.uint8)


def prepare(source, manifest, output):
    cases = json.loads(manifest.read_text())
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for key, record in cases.items():
        data = (source / record["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"Source hash mismatch: {key}")
        gray = rasterize(data)
        name = key + ".png"
        Image.fromarray(gray).save(output / name)
        rows.append({"id": key, "group": record["group"], "text": record["text"], "image": name,
                     "source_page": record["page"], "license": record["license"],
                     "license_url": record.get("license_url", ""), "artist": record["artist"]})
    (output / "manifest.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.source, args.manifest, args.output)
