"""Run the Chromium fitter in small batches to limit font memory use."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path


def batches(entry, size):
    if size < 1:
        raise ValueError("Batch size must be positive")
    wanted = list(dict.fromkeys(key for keys in entry["methods"].values() for key in keys))
    faces = {face["key"]: face for face in entry["faces"]}
    if any(key not in faces for key in wanted):
        raise ValueError("Missing face in manifest")
    for start in range(0, len(wanted), size):
        keys = set(wanted[start:start + size])
        yield {**entry, "faces": [faces[k] for k in wanted[start:start + size]],
               "methods": {name: [k for k in group if k in keys] for name, group in entry["methods"].items()}}


def merge(parts, text, methods):
    groups = {name: {} for name in methods}
    missing = {}
    detected = []
    for part in parts:
        if part["text"] != text:
            raise ValueError("Batch transcription mismatch")
        detected.append(part["lineDetected"])
        for item in part["missing"]:
            missing[item["key"]] = item
        for name, fits in part["methods"].items():
            for fit in fits:
                groups[name][fit["key"]] = fit
    return {"text": text, "lineDetected": all(detected), "missing": list(missing.values()),
            "methods": {name: sorted(fits.values(), key=lambda f: -f["score"]) for name, fits in groups.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--full-mask", action="store_true", help="Fit all ink without line detection masking")
    args = parser.parse_args()
    web = Path(__file__).resolve().parents[1] / "web"
    entries = json.loads(args.manifest.read_text())
    results = []
    with tempfile.TemporaryDirectory(prefix="plate-browser-batches-") as tmp:
        source, output = Path(tmp) / "input.json", Path(tmp) / "output.json"
        for entry in entries:
            parts = []
            for batch in batches(entry, args.batch_size):
                source.write_text(json.dumps([batch], ensure_ascii=False))
                command = ["node", "smoke/width-browser-fit.mjs", str(source), str(output)]
                if args.full_mask:
                    command.append("--full-mask")
                subprocess.run(command,
                               cwd=web, check=True)
                parts.extend(json.loads(output.read_text())["cases"])
            results.append(merge(parts, entry["text"], entry["methods"]))
    args.output.write_text(json.dumps({"cases": results, "scope": "Independent small Chromium batches."},
                                     ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
