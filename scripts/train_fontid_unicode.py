"""Train FontID with supplemental glyph sampling in a temporary source copy."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def stage(font_id, target, rate):
    if not 0 <= rate <= 1:
        raise ValueError("unicode rate must be between zero and one")
    shutil.copytree(font_id / "fontid", target / "fontid",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(font_id / "train.py", target / "train.py")
    shutil.copy2(Path(__file__).with_name("fontid_unicode_sampling.py"),
                 target / "fontid" / "_plate_unicode_sampling.py")
    synth = target / "fontid" / "synth.py"
    with synth.open("a", encoding="utf-8") as stream:
        stream.write("\nfrom ._plate_unicode_sampling import install as _plate_install\n")
        stream.write(f"_plate_install(globals(), {rate!r})\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font-id", type=Path, required=True, help="FontID directory containing train.py")
    parser.add_argument("--unicode-rate", type=float, default=0.35,
                        help="fraction of generated strings mixed with supplemental characters")
    args, training_args = parser.parse_known_args()
    if training_args[:1] == ["--"]:
        training_args = training_args[1:]
    if not 0 <= args.unicode_rate <= 1:
        parser.error("--unicode-rate must be between zero and one")
    with tempfile.TemporaryDirectory(prefix="plate-fontid-train-") as temporary:
        target = Path(temporary)
        stage(args.font_id.resolve(), target, args.unicode_rate)
        return subprocess.call([sys.executable, str(target / "train.py"), *training_args])


if __name__ == "__main__":
    sys.exit(main())
