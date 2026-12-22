"""Build a local, searchable HTML explorer from a typography release."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import quote


def build(release, output):
    import pyarrow.parquet as pq

    data = {name: pq.read_table(release / (name + ".parquet")).to_pylist()
            for name in ("fonts", "cases", "fits", "evaluations")}
    catalog = release / "adobe_catalog.parquet"
    data["adobe"] = pq.read_table(catalog).to_pylist() if catalog.exists() else []
    data["release_id"] = hashlib.sha256((release / "manifest.json").read_bytes()).hexdigest()[:20]
    for fit in data["fits"]:
        fit["svg_template"] = (release / fit["svg"]).read_text(encoding="utf-8")
        fit["rewrite_template"] = (release / fit["rewrite_svg"]).read_text(encoding="utf-8")
    template = Path(__file__).with_name("typography_explorer.html").read_text()
    import os
    base = quote(os.path.relpath(release.resolve(), output.parent.resolve()), safe="/.") + "/"
    # Escape script delimiters in data originating in catalog metadata.
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    output.write_text(template.replace("__DATA__", encoded).replace("__BASE__", json.dumps(base)), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.release, args.output)


if __name__ == "__main__":
    main()
