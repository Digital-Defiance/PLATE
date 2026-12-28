"""Fetch pinned, attributed Commons wordmarks for local evaluation.

Downloads stop on rate limiting. Run again later to resume. Trademark rights
may apply independently of the copyright license recorded by Commons.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

AGENT = "PLATEResearch/1.0 (info@digitaldefiance.org)"


def fetch(manifest, output):
    records = json.loads(manifest.read_text())
    output.mkdir(parents=True, exist_ok=True)
    for key, record in records.items():
        if record["file"] != key + ".svg" or "/" in key or "\\" in key:
            raise ValueError("Invalid source filename")
        url = record["source_url"]
        if not url.startswith("https://upload.wikimedia.org/"):
            raise ValueError("Unexpected source host")
        path = output / record["file"]
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"]:
            continue
        request = urllib.request.Request(url, headers={"User-Agent": AGENT})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read(2_000_001)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise RuntimeError("Source rate limited the download. Resume later.") from error
            raise
        if len(data) > 2_000_000 or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"Source hash mismatch: {key}")
        path.write_bytes(data)
        time.sleep(3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    fetch(args.manifest, args.output)
