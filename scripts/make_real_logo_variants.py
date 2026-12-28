"""Make coordinate-preserving raster stress inputs for the local browser benchmark."""
import argparse
import io
import json
from pathlib import Path

from PIL import Image


SOURCES = ("samples/fixtures/research_force_logo.jpeg", "samples/fixtures/lantern_voting/source.jpeg")
CONDITIONS = ("clean", "jpeg35", "half", "quarter")


def degrade(image, condition):
    image = image.convert("RGB")
    if condition == "clean":
        return image.copy()
    if condition == "jpeg35":
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=35)
        buf.seek(0)
        with Image.open(buf) as decoded:
            return decoded.convert("RGB")
    if condition in ("half", "quarter"):
        factor = 2 if condition == "half" else 4
        small = image.resize((max(1, image.width // factor), max(1, image.height // factor)),
                             Image.Resampling.LANCZOS)
        return small.resize(image.size, Image.Resampling.BICUBIC)
    raise ValueError(f"Unknown condition: {condition}")


def make(root, output):
    output.mkdir(parents=True, exist_ok=False)
    for condition in CONDITIONS:
        folder = output / condition
        folder.mkdir()
        files = {}
        for i, source in enumerate(SOURCES):
            name = f"source-{i}.png"
            with Image.open(root / source) as image:
                degrade(image, condition).save(folder / name)
            files[source] = name
        (folder / "manifest.json").write_text(json.dumps({"condition": condition, "files": files}, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    make(Path(__file__).resolve().parents[1], args.output)
