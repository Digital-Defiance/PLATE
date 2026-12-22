"""Prepare a local, versioned typography release candidate. Never uploads data."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def prepare(source: Path, output: Path, version: str, include_adobe: bool = False):
    if output.exists() or output.resolve().is_relative_to(source.resolve()):
        raise ValueError("Output must be a new directory outside the source")
    manifest = json.loads((source / "manifest.json").read_text())
    shutil.copytree(source, output)
    if not include_adobe:
        for name in ("adobe_catalog.parquet", "schema/adobe_catalog.json"):
            (output / name).unlink(missing_ok=True)
    # The source's gallery and documentation describe the pilot, so replace them.
    tools = output / "tools"
    tools.mkdir(exist_ok=True)
    for name in ("validate_typography_release.py", "score_typography_release.py",
                 "analyze_typography_benchmark.py", "build_typography_explorer.py",
                 "typography_explorer.html", "import_typography_reviews.py",
                 "export_typography_release.py", "prepare_typography_release.py"):
        shutil.copy2(HERE / name, tools / name)
    shutil.copy2(ROOT / "LICENSE", output / "LICENSE-MIT")
    (output / "LICENSE").write_text(
        "# License scope\n\nTools are MIT licensed; see LICENSE-MIT. "
        "Third-party font designs and names retain their respective rights. "
        "A dataset license for original annotations and generated assets has not yet been selected. "
        "See PUBLICATION.md before redistribution.\n")
    (output / "CITATION.cff").write_text(
        'cff-version: 1.2.0\nmessage: "Please cite the dataset version used."\n'
        'title: "Digital Defiance Typography Substitution Benchmark"\n'
        f'version: {version}\ntype: dataset\nauthors:\n  - name: Digital Defiance\n')
    catalog = ("The separate Adobe catalog contains metadata and source links only. "
               "Its redistribution basis requires review.\n" if include_adobe else
               "This package excludes the Adobe catalog.\n")
    (output / "README.md").write_text(
        "---\ntask_categories:\n  - image-to-image\ntags:\n  - typography\n  - font-matching\n---\n\n"
        "# Digital Defiance Typography Substitution Benchmark\n\n"
        f"Local release candidate {version}. Synthetic Latin wordmarks and fitted editable text alternatives. "
        "See manifest.json for file checksums and schema/ for table definitions.\n\n"
        "Install requirements with `python -m pip install -r requirements.txt`. "
        "Run `python tools/validate_typography_release.py .`, "
        "`python tools/score_typography_release.py .` and "
        "`python tools/analyze_typography_benchmark.py .`. "
        "Build a review interface with `python tools/build_typography_explorer.py . ../review.html`. "
        "Export reviews as JSONL and import with "
        "`python tools/import_typography_reviews.py . reviews.jsonl reviews.parquet`.\n\n"
        "## Method and limitations\n\n"
        "Source families are held out across splits. Candidate families may occur in both. "
        "Whole-word x/y scaling is fitted on original text and reused for rewrites. "
        "Ink IoU uses threshold 160. PNG previews use Pillow and SVG rendering depends on installed fonts. "
        "The phrase pool is shared across splits. Human judgments, real-logo evaluation and independent "
        "editor round trips remain outstanding. Google font files are referenced by hash and upstream URL.\n\n"
        + catalog + "\nSee LICENSE and PUBLICATION.md for rights and release status.\n")
    (output / "PUBLICATION.md").write_text(
        "# Publication checklist\n\n"
        "- Verify upstream font licenses, attribution and permission for generated assets.\n"
        "- Review the provenance and redistribution basis of any included Adobe metadata. "
        "No Adobe font binaries or specimens are included.\n"
        "- Select and record a license for original annotations and generated assets. "
        "Consider CC BY 4.0 for rights held by the publisher.\n"
        "- Review the dataset card, validation output and limitations. Obtain publisher approval.\n"
        "- Publish to a dataset host and archive the approved version with a DOI.\n")
    (output / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## {version}\n\nExpanded synthetic substitution pilot with review and scoring tools.\n")
    files = {}
    for path in sorted(output.rglob("*")):
        if path.is_file() and path != output / "manifest.json":
            files[str(path.relative_to(output))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output / "manifest.json").write_text(json.dumps(
        {"version": version, "seed": manifest.get("seed"), "sha256": files}, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--version", default="1.0.0-rc.2")
    parser.add_argument("--include-adobe", action="store_true")
    args = parser.parse_args()
    prepare(args.source, args.output, args.version, args.include_adobe)


if __name__ == "__main__":
    main()
