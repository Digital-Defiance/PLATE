# Shape completion performance

The degraded Research Force fixture exposed expensive neighbour searches,
morphology and contour extraction. A 35-second partial profile recorded over
1.1 million calls to `touches`, about 12 seconds in SciPy dilation, and 9.5 seconds
in `try_complete`. These are cumulative times from an interrupted run, and
nested timings overlap.

The implementation now filters candidate neighbours by bounding box before
performing the existing pixel test. It uses OpenCV for binary dilation with
the same kernels and zero border, and traces contours within the occupied
rectangle before restoring their original coordinates.

Focused tests compare candidate selection, dilation and contours against the
previous operations. All 16 sample SVGs from `plate bench samples` remained
byte-identical. A rendered overlap sample was visually inspected. The clean
Research Force trace also remained byte-identical.

In an isolated test, 60 sparse masks took 0.057 s for full-canvas contour
extraction and 0.009 s for cropped extraction. A separate dilation test on
60 masks of 800 × 900 pixels took 0.661 s with SciPy and 0.005 s with OpenCV.
Timings depend on mask size, density and machine load.

## Reproduction

Generate the inputs with `python -m scripts.make_real_logo_variants /tmp/plate-variants-new`.
Then trace the clean and half-resolution versions with the same preset.

```sh
plate trace /tmp/plate-variants-new/clean/source-0.png --preset logo -o /tmp/clean.svg
plate trace /tmp/plate-variants-new/half/source-0.png --preset logo -o /tmp/half.svg
```

The half-resolution input can take a long time. For a bounded partial profile,
run `python -m cProfile -s cumulative .venv/bin/plate trace INPUT --preset logo -o /tmp/profile.svg`
and interrupt if necessary. This benchmark uses a PNG enlarged back to the
original dimensions and measures a particularly fragmented input.

The optimized native half-resolution trace completed in 176.9 s while tests
were running. Earlier versions exceeded 60 s and 150 s in separate runs, so
the exact end-to-end speedup is unknown. The rendered result still loses much
of the small lettering and contains edge artifacts. Performance improvements
preserve the current tracing decisions and do not recover lost detail.

The milestone rerun completed the clean Research Force trace in 7.6 seconds
and the half-resolution trace in 167.22 seconds. Both exited successfully.
The latter ran alongside the test suite and browser work, so these timings
include contention. The degraded trace remains a workflow bottleneck.
