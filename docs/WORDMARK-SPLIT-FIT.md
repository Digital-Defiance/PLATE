# Suggested splits and replacement fit

This pilot tests three reviewed wordmarks using the experimental boundary
suggestion snapped to a nearby empty column. The text division is supplied by
the researcher. It is not inferred by OCR. All comparisons use the same
binary ink mask and Chromium renderer.

| Wordmark | Whole IoU | Split, same face | Split, separate faces |
|---|---:|---:|---:|
| aeromexico | 0.618 | 0.661 | 0.686 |
| macOS Big Sur | 0.697 | 0.799 | 0.857 |
| Mercedes Benz | 0.520 | 0.678 | 0.693 |

The same-face control uses the whole-word winner, independently fitting each
part. Separate faces are selected from each part's native-search finalists.
Mercedes Benz was labeled uniform and is a false boundary. Its large gain
shows why an in-sample IoU increase alone cannot justify a split. Aeromexico's
striped treatment is still missing from the rendered font. Visual quality and
font consistency require review. These are development examples.

[Comparison sheet](../out/wordmark-split-fit-v2/comparison-controlled-sheet.png)
and [scores](../out/wordmark-split-fit-v2/comparison-controlled/summary.json)
are local. The earlier `comparison` directory uses line detection and is
invalid for striped text. Use `comparison-controlled` for the full-mask result.

Reproduce from the repository root, using a new output directory and local
font data. The native search requires HarfBuzz and FreeType. The browser
export requires fontTools, which may be installed in a separate Python.

```sh
python -m scripts.prepare_wordmark_split_fit out /tmp/plate-split-fit
python -m scripts.search_native_wordmark_catalog \
  /tmp/plate-split-fit/search-input.json "$GOOGLE_ATLAS" \
  out/compact-glyph-space-v1 "$GOOGLE_FONTS" /tmp/plate-split-fit/native.json
python3 -m scripts.export_split_fit_browser /tmp/plate-split-fit /tmp/plate-split-fit/native.json
python -m scripts.run_wordmark_browser_batches /tmp/plate-split-fit/browser-input.json \
  /tmp/plate-split-fit/browser-results.json --batch-size 1 --full-mask
cd web
node smoke/compare-wordmark-runs.mjs /tmp/plate-split-fit/annotations.json \
  /tmp/plate-split-fit/browser-input.json /tmp/plate-split-fit/browser-results.json \
  /tmp/plate-split-fit/comparison --full-mask --same-face-control
```

Chromium may require local process permissions. Batch size one was used after
the larger batch crashed. The native search reported eight failed
instance/query renders and no missing font paths. No editor behavior changed.
