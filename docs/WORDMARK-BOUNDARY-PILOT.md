# Wordmark boundary pilot

`scripts/detect_wordmark_runs.py` suggests at most one horizontal boundary from
connected-component RGB, grayscale tone and approximate stroke measurements.
It assumes dark ink on a light background and composites transparency onto
white. Touching letters, light ink, textured backgrounds, and multiple changes
can defeat it. Components are not necessarily characters. Its score is a
heuristic, not a probability. Use suggestions for review only.

Run `python -m scripts.detect_wordmark_runs image.png` to inspect candidates.
The real pilot can be reproduced with
`python -m scripts.evaluate_real_wordmark_boundaries out out/commons-multirun-pilot-v1/boundary-evaluation.json`.
The four selected positives and 22 selected uniform controls were inspected
during development. Three positives were localized within the 3% width
tolerance and no controls split. Google play was missed. These are development
examples and do not establish real-world accuracy.

The synthetic benchmark accepts a local Google Fonts root and a new output
directory. For example

```
python -m scripts.bench_wordmark_run_boundaries /path/to/google-fonts /tmp/boundary-holdout --font-set holdout --seed 1981
```

The separate font set localized 40/40 tone changes, 18/40 weight changes and
20/40 font changes. It split 2/40 uniform controls and localized four weight
changes incorrectly. These are clean rendered examples with two separated
segments and known boundaries. The color examples vary grayscale tone, while
an RGB unit test covers equal-luminance colors. Real photographs, antialiasing
and custom lettering need independent validation. Font changes mean different
font files and can include related styles.

Keep the existing whole-word fitting path. Offer a boundary as an optional
review hypothesis and compare split versus whole fits on a common raster mask.
The next useful evidence is a separately annotated real set, including uniform
marks and ambiguous cases, with review of false positives and localization.

## Additional local review

The remaining local Commons images were reviewed by one person before running
the detector on them. Of 66 images, two were labeled as clear treatment changes,
55 as uniform and nine as ambiguous. Neither clear change was detected, and
none of the uniform marks split. Aeromexico changes texture, which the current
features do not measure. macOS Big Sur has a subtler weight change than the
threshold accepts. These labels are subjective, and the corpus was used in prior
font-fitting work, so this is not an independent external validation.

Reproduce the [review page](../out/wordmark-boundary-reviewed-v1.html) and
[results](../out/wordmark-boundary-reviewed-v1.json) with

```
python -m scripts.evaluate_reviewed_boundaries docs/wordmark-boundary-review-v1.json out out/wordmark-boundary-reviewed-v1.json --review-html out/wordmark-boundary-reviewed-v1.html
```

The frozen annotations include image hashes. Ambiguous cases are excluded from
recall and false-split rates. Avoid tuning on these results and then reporting
them as held-out performance. A second reviewer and a larger sample with clear
changes are needed before changing the editor workflow.

## Texture and stroke experiment

`scripts/experiment_wordmark_boundaries.py` adds two independent proposals.
Texture measures repeated vertical ink runs per column. Stroke measures
distance-transform ridge widths on either side of a sufficiently wide gap,
requiring consistent direction across halves. The combined experiment prefers
the original detector, then texture, then stroke.

On the additional reviewed set, the combination localized 2/2 changes and
split 1/55 uniform marks. The texture proposal found aeromexico, and the stroke
proposal found macOS Big Sur. Mercedes Benz was the false split. The examples
informed the experiment and cannot validate generalization.

On the previously generated synthetic font set, the combination localized
106/120 changes with four wrong locations and 2/40 uniform false splits, versus
78/120, four wrong locations and 2/40 for the original detector. That set has
also been examined during development. The clean synthetic tone cases do not
test striped textures. [Full results](../out/wordmark-boundary-experiment-v1.json)
include both synthetic sets and per-case predictions.

Reproduce with

```
python -m scripts.bench_boundary_experiment out docs/wordmark-boundary-review-v1.json out/wordmark-boundary-experiment-v1.json
```

Keep the experiment separate from editor behavior. New independently annotated
examples should test both false splits and localization before adopting it.
