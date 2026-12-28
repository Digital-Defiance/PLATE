"""Export native finalists for the split-fit browser comparison.

Requires fontTools, as does the existing width-browser exporter.
"""
import argparse
import json
from pathlib import Path

from fontTools.ttLib import TTFont


def export(directory, native_path):
    search = json.loads(native_path.read_text())
    entries = json.loads((directory / 'search-input.json').read_text())['cases']
    output = []
    for entry in entries:
        text, faces = entry['text'], []
        for row in search['cases'][text]:
            if row['face_index'] != 0:
                continue
            with TTFont(row['path'], lazy=True, fontNumber=0) as font:
                cmap = font.getBestCmap() or {}
            missing = sorted(c for c in set(text) if not c.isspace() and ord(c) not in cmap)
            if missing:
                continue
            variation = ', '.join(f'"{key}" {value}' for key, value in row['axes'].items())
            faces.append({'key': row['key'], 'family': row['family'], 'path': row['path'],
                          'variation': variation, 'missing': []})
        image = directory / 'padded' / Path(entry['image']).name
        output.append({'text': text, 'image': str(image.resolve()), 'faces': faces,
                       'methods': {'native': [face['key'] for face in faces]}})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('native', type=Path)
    args = parser.parse_args()
    result = export(args.directory, args.native)
    (args.directory / 'browser-input.json').write_text(json.dumps(result, indent=2) + '\n')

if __name__ == '__main__':
    main()
