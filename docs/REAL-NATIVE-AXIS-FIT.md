# Native axis fitting on real wordmarks

The three fixed-500 candidates for each of four wordmark crops were rendered
with HarfBuzz and FreeType. Both indexed and tuned fits profiled the same five
tracking settings and horizontal size fit. Variable axes were then searched
against the source crop with a bounded grid and local refinement.

All seven variable candidate instances improved their score on the crop used
for fitting. Their mean IoU rose from 0.6594 to 0.6780. Across all 12
candidates, including five static instances, mean IoU rose from 0.6648 to
0.6756. The winning family stayed the same on all four crops.

This is an in-sample result. Four crops provide no independent font identity
or rewrite truth, and only the three retrieved candidates per crop were
searched. The improvement shows that axis tuning can help a candidate adapt
to one raster. It does not establish that the tuned setting generalizes to
other words.

## Reproduction

```sh
python -m scripts.fit_real_axes_shaped out/adaptive-real-wordmarks-resolved-v1.json out/real-wordmark-native-axis-fit-new.json
python -m scripts.render_real_axes_shaped out/real-wordmark-native-axis-fit-new.json out/real-wordmark-native-axis-fit-new.png
```

[Local results](../out/real-wordmark-native-axis-fit-v1.json) and
[comparison sheet](../out/real-wordmark-native-axis-fit-comparison-v1.png)
record the indexed and tuned axes per candidate.
