"""Rebuild the pinned Commons wordmark pilot from local PNGs or thumbnails."""
import argparse
import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize_thumbnail(data):
    """Composite onto white and crop to the nonwhite lettering bounds."""
    with Image.open(io.BytesIO(data)) as source:
        rgba = source.convert("RGBA")
    background = Image.new("RGBA", rgba.size, "white")
    background.alpha_composite(rgba)
    gray = background.convert("L")
    ys, xs = np.where(np.asarray(gray) < 235)
    if not len(xs):
        raise ValueError("Empty or white-on-white thumbnail")
    return gray.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def build(manifest_path, output, source_dir=None, download=False):
    if (source_dir is None) == (not download):
        raise ValueError("Choose exactly one of source_dir or download")
    manifest = json.loads(manifest_path.read_text())
    cases = manifest["cases"]
    ids = [row["id"] for row in cases]
    if len(set(ids)) != len(ids) or any(not re.fullmatch(r"[0-9]{3}", key) for key in ids):
        raise ValueError("Invalid or duplicate case IDs")
    output.mkdir(parents=True, exist_ok=False)
    (output / "png").mkdir()
    for row in cases:
        relative = Path("png") / (row["id"] + ".png")
        if row["image"] != str(relative):
            raise ValueError("Unexpected image path")
        if download:
            url = row["thumbnail_url"]
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme != "https" or parsed.hostname != "thumb.wikimedia.org":
                raise ValueError("Unexpected thumbnail host")
            request = urllib.request.Request(url, headers={"User-Agent": "PLATEResearch/1.0 (local typography evaluation)"})
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read(5_000_001)
            if len(data) > 5_000_000 or digest(data) != row["thumbnail_sha256"]:
                raise ValueError("Thumbnail size or hash mismatch")
            image = normalize_thumbnail(data)
            time.sleep(3)
        else:
            with Image.open(source_dir / relative) as source:
                image = source.convert("L")
        if image.size != (row["width"], row["height"]) or digest(image.tobytes()) != row["pixel_sha256"]:
            raise ValueError("Normalized image mismatch: " + row["id"])
        image.save(output / relative)
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-dir", type=Path)
    source.add_argument("--download", action="store_true")
    args = parser.parse_args()
    build(args.manifest, args.output, args.source_dir, args.download)
