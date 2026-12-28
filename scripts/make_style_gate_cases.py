"""Make paired synthetic uniform/mixed wordmarks for a style-gate experiment."""
import argparse
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

CANDIDATES = ('inter/Inter[opsz,wght].ttf', 'roboto/Roboto[wdth,wght].ttf',
              'sourcesans3/SourceSans3[wght].ttf', 'sourceserif4/SourceSerif4[opsz,wght].ttf',
              'barlow/Barlow-Regular.ttf', 'barlow/Barlow-Bold.ttf')
SOURCES = {
    'development': ('lato/Lato-Regular.ttf', 'lato/Lato-Bold.ttf', 'lato/Lato-Italic.ttf',
                    'ibmplexserif/IBMPlexSerif-Regular.ttf'),
    'holdout': ('andika/Andika-Regular.ttf', 'andika/Andika-Bold.ttf', 'andika/Andika-Italic.ttf',
                'playfairdisplay/PlayfairDisplay[wght].ttf'),
}
WORDS = {
    'development': ('Harbor Signal', 'Cobalt River', 'Mosaic North', 'Summit Atlas',
                    'Silver Motion', 'Orchard Studio', 'Prism Valley', 'Vector Market',
                    'Lumen Circuit', 'Pioneer Field', 'Crescent Point', 'Solar Bridge'),
    'holdout': ('Amber Station', 'Copper Grove', 'Beacon Ridge', 'Delta Harbor',
                'Cedar Lantern', 'Quartz Meadow', 'Polar Garden', 'Willow Crest',
                'Ember Coast', 'Nova Trail', 'Stone Compass', 'Pearl Summit'),
}


def make(font_root, output):
    output.mkdir(parents=True, exist_ok=False)
    (output / 'images').mkdir()
    root = font_root / 'ofl'
    candidates = [str((root / p).resolve()) for p in CANDIDATES]
    rows = []
    for partition, source_names in SOURCES.items():
        fonts = [ImageFont.truetype(str(root / p), 72) for p in source_names]
        kinds = ['weight', 'italic', 'family'] * 4
        random.Random(714 if partition == 'development' else 1714).shuffle(kinds)
        for pair, (words, kind) in enumerate(zip(WORDS[partition], kinds, strict=True)):
            left, right = words.split()
            for label, second in [('uniform', 0), ('mixed', {'weight': 1, 'italic': 2, 'family': 3}[kind])]:
                image = Image.new('L', (1200, 180), 255)
                draw = ImageDraw.Draw(image)
                x, baseline = 10, 110
                draw.text((x, baseline), left, font=fonts[0], fill=0, anchor='ls')
                x += round(draw.textlength(left, font=fonts[0]))
                boundary = x + 10
                draw.text((x+20, baseline), right, font=fonts[second], fill=0, anchor='ls')
                bounds = ImageOps.invert(image).getbbox()
                image = image.crop(bounds)
                image = image.point(lambda value: 0 if value < 235 else 255)
                boundary -= bounds[0]
                name = f'{partition}-{pair:02d}-{label}'
                path = output / 'images' / (name + '.png')
                image.save(path)
                rows.append({'id': name, 'partition': partition, 'label': label, 'change': kind,
                             'text': words, 'parts': [left, right], 'boundary': boundary,
                             'image': str(path.resolve()), 'source_fonts': [source_names[0], source_names[second]]})
    (output / 'manifest.json').write_text(json.dumps({'candidates': candidates, 'cases': rows}, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('font_root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    make(args.font_root, args.output)

if __name__ == '__main__':
    main()
