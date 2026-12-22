"""Package a typography candidate for review as a versioned release."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path


def package(source, output):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if output.exists():
        raise ValueError("Output directory must be new")
    shutil.copytree(source, output)
    tools = output / "tools"
    for name in ("score_typography_release.py", "build_typography_explorer.py",
                 "typography_explorer.html", "package_typography_release.py"):
        shutil.copy2(Path(__file__).with_name(name), tools / name)
    catalog = pq.read_table(output / "adobe_catalog.parquet").to_pylist()
    specimens = [{"specimen_id": row["specimen_id"], "family_slug": row["family_slug"],
                  "style": row["style"], "text": row["sample_text"], "axes_json": row["axes_json"],
                  "source_url": row["source_url"], "captured_at": row["captured_at"],
                  "image_path": None} for row in catalog]
    table = pa.Table.from_pylist(specimens)
    pq.write_table(table, output / "specimens.parquet", compression="zstd")
    (output / "schema" / "specimens.json").write_text(
        json.dumps({f.name: str(f.type) for f in table.schema}, indent=2) + "\n")
    (output / "examples").mkdir()
    notebook = {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "cells": [
            {"cell_type": "markdown", "id": "intro", "metadata": {},
             "source": ["# Explore the typography benchmark\n", "Run from the release root after installing requirements.txt."]},
            {"cell_type": "code", "id": "load", "metadata": {}, "execution_count": None, "outputs": [],
             "source": ["import pyarrow.parquet as pq\n", "from pathlib import Path\n",
                        "root = Path('.') if Path('fits.parquet').exists() else Path('..')\n",
                        "fits = pq.read_table(root / 'fits.parquet').to_pylist()\n",
                        "scores = pq.read_table(root / 'evaluations.parquet').to_pylist()\n",
                        "scores[:3]"]},
            {"cell_type": "code", "id": "preview", "metadata": {}, "execution_count": None, "outputs": [],
             "source": ["from IPython.display import display, Image\n", "display(Image(filename=str(root / fits[0]['png'])))"]},
        ]}
    (output / "examples" / "explore.ipynb").write_text(json.dumps(notebook, indent=2) + "\n")
    (output / "LICENSE").write_text(
        "# License scope\n\n"
        "The release tools in tools/ are distributed under the MIT License in LICENSE-MIT. "
        "Third-party font designs, names, and materials retain their respective rights. "
        "No Adobe font binaries or specimen images are distributed in this package. "
        "The dataset's original annotations and generated assets await a publication license decision. "
        "See PUBLICATION.md before redistribution.\n")
    shutil.copy2(Path(__file__).resolve().parents[1] / "LICENSE", output / "LICENSE-MIT")
    (output / "CHANGELOG.md").write_text(
        "# Changelog\n\n## 1.0.0-rc.1\n\n"
        "Release candidate with 100 synthetic source cases, 300 fitted alternatives, "
        "11,817 Adobe metadata records, editable SVGs, a gallery, explorer, scoring tool and notebook.\n")
    (output / "README.md").write_text(
        "---\ntask_categories:\n  - image-to-image\ntags:\n  - typography\n  - font-matching\n---\n\n"
        "# Digital Defiance Typography Substitution Benchmark\n\n"
        "Version 1.0.0-rc.1 is a local release candidate for studying editable font substitutions. "
        "It includes 100 synthetic wordmark cases, 300 fitted alternatives and an Adobe Fonts metadata catalog.\n\n"
        "Open `gallery.html` for visual comparisons or `atlas.html` for the interactive explorer.\n\n"
        "## Tables\n\n"
        "- `fonts.parquet` describes the Google Fonts source and candidate faces with SHA-256 hashes.\n"
        "- `specimens.parquet` contains Adobe specimen metadata and axis coordinates. Image paths are null.\n"
        "- `adobe_catalog.parquet` contains the full Adobe metadata records and provenance.\n"
        "- `cases.parquet` links original and rewritten text to reference PNGs and source fonts.\n"
        "- `fits.parquet` records candidate fonts, transforms and editable SVG and PNG paths.\n"
        "- `evaluations.parquet` records original and rewritten ink IoU by fit ID.\n\n"
        "## Reproduce and validate\n\n"
        "Install dependencies with `python -m pip install -r requirements.txt`. "
        "Run `python tools/validate_typography_release.py .` and "
        "`python tools/score_typography_release.py .`. The scoring tool recomputes the 600 "
        "original and rewrite measurements from the PNGs. See examples/explore.ipynb for Python usage.\n\n"
        "## Method and limitations\n\n"
        "Source families are split into train and test. Candidate fonts can appear in both. "
        "The fitter scales whole words to bounding boxes and penalizes distortion. "
        "Rewrites retain the fitted transform. Ink IoU uses a grayscale threshold of 160. "
        "PNG previews use Pillow and SVG rendering depends on the installed font. "
        "The pilot covers Latin text and has no human judgments or verified application round trips. "
        "Adobe records supply metadata for reference. Synthetic fits use Google Fonts.\n\n"
        "## Rights and citation\n\n"
        "See LICENSE, LICENSE-MIT and PUBLICATION.md for scope and publication status. "
        "CITATION.cff identifies the release candidate. Font files are obtained from the upstream "
        "sources and must match the recorded hashes for exact reproduction.\n")
    (output / "PUBLICATION.md").write_text(
        "# Publication review\n\n"
        "The Adobe catalog contains family and style metadata, source links and recorded axes. "
        "It excludes scraped images and font binaries. The catalog's publication basis and "
        "the upstream licenses for generated examples should be documented before external release. "
        "A dataset license for original annotations and generated assets remains to be selected. "
        "No public hosting or DOI has been created.\n")
    citation = output / "CITATION.cff"
    citation.write_text(citation.read_text().replace("version: 0.1.0", "version: 1.0.0-rc.1"))
    from build_typography_explorer import build
    build(output, output / "atlas.html")
    manifest = {"version": "1.0.0-rc.1", "seed": 42, "sha256": {}}
    for path in sorted(output.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            manifest["sha256"][str(path.relative_to(output))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.source, args.output)


if __name__ == "__main__":
    main()
