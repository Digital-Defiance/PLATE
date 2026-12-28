# Local shape matching prototype

The prototype compares normalized Latin glyph rasters from the FontID atlases.
It ranks font-file candidates by per-glyph overlap and ink width. It can weight
characters by their frequency in a supplied text and estimate a bounded global
horizontal scale. It does not yet implement a compact typographic descriptor
space or variable-axis optimization.

## Use

From the repository root, using the project Python environment

```sh
python scripts/font_shape_finder.py index /Volumes/Code/plate-fontid/fontid_data out/font-shape-index-new
python scripts/font_shape_finder.py match out/fontid-full-styles-1/atlases/atlas skippy-sharp__pynt-n4 out/font-shape-index-new --text 'Skippy Sharp' --top 5
python scripts/font_shape_finder.py draft out/fontid-full-styles-1/atlases/atlas skippy-sharp__pynt-n4 /tmp/shape-draft.svg
```

The output index directory must be new. The local index built for this session
is in `out/font-shape-index-v1`. The index uses font-file atlases marked as
quality-approved. Verify the source font licenses before redistribution.
The `drafts` command exports local SVG contact sheets and a manifest to a new
directory. It does not create installable fonts. A session export was stopped
early and its output is incomplete.

## Limits and next experiment

Ink bounds do not include side bearings or reliable advance widths. The scale
estimate ignores shaping and kerning. A text-specific match requires every
requested Latin letter or digit to be present. Spaces carry no measurements.
Punctuation and other scripts are not included in the prototype.

A compact descriptor index should be evaluated against the raster matcher and
the existing rewrite benchmark. Keep layout and style scores separate.
Estimate advance widths from shaped strings or actual font metrics where
available, and label atlas-derived estimates as such. Variable-axis search is
a separate stage and must use axes actually present in each candidate font.
Evaluate held-out families and unseen text, with a fixed-font baseline,
rewrite fit, line breaks, distortion and human review.

Keep Adobe-derived materials local pending rights and terms review. The
prototype does not grant rights to source designs or publish any data.
