"""Score frozen intrinsic-style predictions on a small Commons logo review."""
import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts.bench_intrinsic_style import predict
from scripts.glyph_style_evidence import describe, difference


def digest(data):
    return hashlib.sha256(data).hexdigest()


def render_source(svg, size):
    from cairosvg.surface import PNGSurface

    def deny(url, resource_type):
        raise ValueError('External SVG resources are not allowed')

    return PNGSurface.convert(bytestring=svg, output_width=size[0], output_height=size[1], url_fetcher=deny)


def mask_crop(image, review):
    rgba = image.convert('RGBA')
    bg = Image.new('RGBA', rgba.size, 'white')
    bg.alpha_composite(rgba)
    rgb = np.asarray(bg.convert('RGB'))
    gray = np.asarray(bg.convert('L'))
    if review['mask'] == 'neutral':
        ink = (rgb.max(axis=2) - rgb.min(axis=2) < 35) & (rgb.max(axis=2) < 180)
    elif review['mask'] == 'dark':
        ink = gray < 180
    else:
        raise ValueError('Unknown mask')
    mask = Image.fromarray(np.where(ink, 0, 255).astype(np.uint8))
    return mask.crop(tuple(review['box']))


def evaluate(manifest, root, model, previews=None, render_missing=False):
    rows, panels = [], []
    for entry in manifest['sources']:
        ident = entry['id']
        if len(ident) != 3 or not ident.isdigit():
            raise ValueError('Invalid source identifier')
        svg = (root / 'sources' / (ident + '.svg')).read_bytes()
        if digest(svg) != entry['sha256']:
            raise ValueError(f'SVG hash mismatch: {ident}')
        review = entry['review']
        if review['label'] == 'excluded':
            continue
        image_path = root / 'images' / (ident + '.png')
        if not image_path.exists() and render_missing:
            png = render_source(svg, entry['render_size'])
            with Image.open(io.BytesIO(png)) as rendered:
                if digest(rendered.convert('RGBA').tobytes()) != entry['rgba_sha256']:
                    raise ValueError(f'Render differs from pinned pixels: {ident}')
            image_path.parent.mkdir(parents=True, exist_ok=True)
            image_path.write_bytes(png)
        with Image.open(image_path) as source:
            rgba = source.convert('RGBA')
            if digest(rgba.tobytes()) != entry['rgba_sha256']:
                raise ValueError(f'Image hash mismatch: {ident}')
            mask = mask_crop(rgba, review)
        x = review['boundary'] - review['box'][0]
        if not 0 < x < mask.width:
            raise ValueError('Boundary outside crop')
        left = describe(np.asarray(mask.crop((0, 0, x, mask.height))))
        right = describe(np.asarray(mask.crop((x, 0, mask.width, mask.height))))
        diff = difference(left, right)
        probability = float(predict(model, [diff])[0]) if diff is not None else None
        rows.append({'id': ident, 'title': entry['title'], 'label': review['label'],
                     'difference': diff, 'probability': probability,
                     'suggested_mixed': probability >= .5 if probability is not None else None})
        panels.append((entry['title'], mask, x))
    if previews and panels:
        sheet = Image.new('RGB', (1000, 150*len(panels)), '#eee')
        draw = ImageDraw.Draw(sheet)
        for i, (title, mask, x) in enumerate(panels):
            y = i*150
            draw.text((10, y+5), title, fill='black')
            scale = min(970/mask.width, 110/mask.height)
            thumb = mask.resize((max(1, round(mask.width*scale)), max(1, round(mask.height*scale))))
            sheet.paste(thumb.convert('RGB'), (10, y+25))
            draw.line((10+round(x*scale), y+25, 10+round(x*scale), y+25+thumb.height), fill='red', width=2)
        sheet.save(previews)
    return {'note': 'Single-reviewer spot check with supplied boundaries; no gain model evaluated.',
            'cases': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'root', 'model_results', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--previews', type=Path)
    parser.add_argument('--render-missing', action='store_true')
    args = parser.parse_args()
    model = json.loads(args.model_results.read_text())['models']['intrinsic']
    result = evaluate(json.loads(args.manifest.read_text()), args.root, model, args.previews, args.render_missing)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
