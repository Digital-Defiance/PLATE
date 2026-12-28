"""Render a batch in a child process so a bad native font cannot crash the indexer."""
import json
from pathlib import Path
import sys

import numpy as np

from scripts.render_shaped_text import render_shaped


def main():
    path = Path(sys.argv[1])
    texts = json.load(sys.stdin)
    images = {name: render_shaped(path, text) for name, text in texts.items()}
    np.savez(sys.stdout.buffer, **images)


if __name__ == "__main__":
    main()
