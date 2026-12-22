"""Download browse checkpoints into a separate FontID scrape dataset."""
import argparse
import csv
import io
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import quote

from dataset import fetch


def font_metadata(record):
    # Adobe's cards include a JSON list of styles in their text content.
    label = record.get("family_label", "")
    try:
        styles, _ = json.JSONDecoder().raw_decode(label.lstrip())
    except (ValueError, TypeError):
        styles = []
    if isinstance(styles, list):
        for style in styles:
            if (style.get("webId") == record.get("webid")
                    and str(style.get("webFontWeight")) == str(record.get("weight"))
                    and style.get("webFontStyle") == record.get("style")):
                return {
                    "family_name": style.get("typographicFamily") or style.get("family", ""),
                    "style_name": style.get("name", ""),
                    "foundry": style.get("foundry", ""),
                }
    return {"family_name": record["slug"].replace("-", " ").title(),
            "style_name": record.get("style", ""), "foundry": ""}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("run")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.run):
        parser.error("Invalid run name")
    if args.output.exists():
        parser.error("Output must be a new directory")
    args.output.mkdir(parents=True)
    rows, seen, cursor = [], set(), None
    while True:
        suffix = "?cursor=" + quote(cursor, safe="") if cursor else ""
        manifest = json.loads(fetch(args.base, "manifest/" + args.run + suffix))
        for key in sorted(manifest["keys"]):
            if not re.fullmatch(r"page-\d{5}\.zip", key):
                raise ValueError("Unexpected checkpoint name")
            payload = fetch(args.base, f"results/{args.run}/{key}")
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                page = json.loads(archive.read("page.json"))
                for record in page["records"]:
                    slug = record["slug"]
                    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
                        raise ValueError("Invalid family slug")
                    if slug in seen:
                        continue
                    name = f"{slug}.png"
                    if record["image_path"] != name:
                        raise ValueError("Invalid image path")
                    image = args.output / "images" / slug / "preview.png"
                    image.parent.mkdir(parents=True, exist_ok=True)
                    image.write_bytes(archive.read(name))
                    rows.append({
                        "slug": slug, "css_family": "preview", **font_metadata(record),
                        "image_path": str(image.relative_to(args.output)),
                        "sample_text": record["text"], "missing_chars": "",
                        "axes": json.dumps({"weight": record.get("weight")}),
                    })
                    seen.add(slug)
        cursor = manifest.get("cursor")
        if not cursor:
            break
    fields = ["slug", "css_family", "family_name", "style_name", "foundry",
              "image_path", "sample_text", "missing_chars", "axes"]
    with (args.output / "labels.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Exported {len(rows)} distinct family previews to {args.output}")


if __name__ == "__main__":
    main()
