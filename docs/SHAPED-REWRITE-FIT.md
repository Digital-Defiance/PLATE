# Shaped text and unseen rewrites

The local experiment measures actual OpenType advances with HarfBuzz and
renders the resulting glyph IDs and positions with FreeType. Both libraries
are optional for these research scripts. The core editor is unchanged.

## Results

The run used 48 source families and 192 disjoint candidate families, with
one indexed style per family. Eight phrase pairs repeat across source
families. All selection and horizontal fitting use the original phrase only.
The rewrite is rendered after the choices and scales are frozen.

| Method | Original IoU | Rewrite IoU | Rewrite width error |
| --- | ---: | ---: | ---: |
| Pixel selection and pixel scale | 0.6105 | 0.5161 | 1.55% |
| Same selection, shaped scale | 0.5904 | 0.5222 | 1.27% |
| Layout-aware selection, shaped scale | 0.6014 | 0.5250 | 1.31% |
| Shaped tracking fitted to original | 0.5863 | 0.5063 | 1.29% |
| Axis tuning on the top 20 pixel candidates | 0.6268 | 0.4565 | 4.79% |

Width error is absolute relative error in the shaped advance after horizontal
scaling. Layout-aware selection scores original shaped-scale IoU minus 0.1
times the absolute log width ratio. Scales are bounded to 0.8–1.25.
The layout-aware method reduced mean rewrite width error by 0.24 percentage
points versus the pixel baseline. The paired bootstrap interval for the
difference was −0.57 to +0.03 percentage points. The experiment therefore
does not establish a reliable width improvement from changing selection.
Shaped tracking improved width error by 0.27 percentage points, but its
paired interval was −0.60 to +0.06 percentage points and rewrite IoU fell
from 0.5161 to 0.5063. It is not supported as a general replacement for scale
fitting by this run. Tracking was estimated on the original text, bounded to
±0.08 em, and carried unchanged into rewrites. It won on 24 cases and lost on
19, with five ties.

Tuning variable axes on the original phrase increased its IoU by 0.0139.
Rewrite IoU increased by 0.0097, while rewrite width error rose by 0.32
percentage points. The paired family interval for the rewrite-IoU change was
−0.0136 to +0.0356. There were 13 rewrite wins, 12 losses, and 23 ties.
Axis tuning changed the selected font in 14 of 48 cases. The rewrite result
does not show a reliable improvement.

The same benchmark was run with eight phrase pairs held out from the earlier
experiment and a new family split. On this split, rewrite IoU fell from
0.4742 to 0.4625 after axis tuning. The paired interval was −0.0391 to
+0.0147, with 15 wins, 16 losses, and 17 ties. Rewrite width error improved
from 5.37% to 4.96%. Together, the phrase splits give mixed IoU results and
no reliable evidence that tuning axes on the original predicts better
rewrite shapes.

The shaped-scale methods improved rewrite IoU in this run, while reducing
original IoU. Source font metrics are known in this synthetic experiment.
For an unknown wordmark, source advances cannot be measured directly from
the crop. The test also shares a small phrase pool and candidate catalog.
It does not establish real-logo or multilingual performance.

## Reproduce

```sh
python -m scripts.bench_shaped_rewrites /Volumes/Code/plate-fontid/fontid_data/atlas out/typographic-space-google-v1 /Volumes/Code/plate-fontid/google-fonts out/shaped-rewrites-new.json
python -m scripts.bench_axis_rewrite_holdout /Volumes/Code/plate-fontid/fontid_data/atlas out/typographic-space-google-v1 /Volumes/Code/plate-fontid/google-fonts out/axis-rewrite-new.json
python -m scripts.bench_axis_rewrite_holdout /Volumes/Code/plate-fontid/fontid_data/atlas out/typographic-space-google-v1 /Volumes/Code/plate-fontid/google-fonts out/axis-rewrite-unseen-phrases-new.json --phrase-set unseen --seed 2026
python -m scripts.render_shaped_rewrites out/shaped-rewrites-new.json /Volumes/Code/plate-fontid/fontid_data/atlas /Volumes/Code/plate-fontid/google-fonts out/shaped-rewrites-new.png
```

Set `PLATE_HARFBUZZ` and `PLATE_FREETYPE` to shared-library paths if automatic
discovery fails. The optional integration test accepts
`PLATE_TEST_VARIABLE_FONT` pointing to a local variable font.

The local [scale and tracking results](../out/shaped-rewrites-v2.json),
[shared phrase report](../out/axis-rewrite-holdout-v1.json),
[unseen phrase report](../out/axis-rewrite-unseen-phrases-v1.json), and
[comparison sheet](../out/shaped-rewrites-comparison-v2.png) are available.
The sheet shows the first four cases in seeded order.
