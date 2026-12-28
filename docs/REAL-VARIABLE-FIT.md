# Real wordmark variable-font fitting

This pilot fits local font files to four annotated wordmark crops. It takes
the three distinct families returned by the fixed-500 retrieval experiment.
The punctuation-bearing fifth crop remains excluded by the upstream Latin
index. The pilot does not search the full variable-font catalog.

## Method

Both the indexed control and tuned instance use the same Pillow/FreeType
Latin renderer, tracking grid (−0.08 to +0.08 em), and horizontal scale
bounded to 0.8–1.25. Each glyph is positioned using pair advances. This
renderer does not perform full OpenType shaping. The source and candidate
are normalized to a common ink height and compared by binary ink IoU.
Axis search starts at the indexed coordinates, tests five positions across
each axis, then refines locally at two step sizes. It retains the control
when no trial improves its score. The tracking grid is rechecked at each
axis setting. Static fonts serve as unchanged controls.

## Results

Seven of the 12 candidate instances have variation axes. Four of those seven
improved on the source crop. Mean variable-candidate IoU rose from 0.6667 to
0.6819. The winning style stayed the same for all four crops.

| Crop | Winning style | Indexed IoU | Tuned IoU |
| --- | --- | ---: | ---: |
| RESEARCH FORCE | Dongle Bold | 0.5587 | 0.5587 |
| LANTERN | Hahmlet Black | 0.7384 | 0.7384 |
| VOTING LIBRARY | IBM Plex Sans JP Bold | 0.7808 | 0.7808 |
| Wavestead | Winky Rough Bold | 0.7983 | 0.7983 |

The largest individual gain was Noto Sans Sinhala SemiBold on RESEARCH FORCE,
from 0.3867 to 0.4299. The tuned instance still ranked below the winner.
Several best tracking or scale values reach the allowed bounds.

These scores measure fit to the same crop used for optimization. There is no
independent font identity or rewrite image ground truth. The sample cannot
establish that tuned instances generalize to new text. Editor ranking remains
unchanged. A larger held-out crop and rewrite evaluation is needed before
deployment.

## Reproduction

```sh
python -m scripts.fit_real_variable out/adaptive-real-wordmarks-resolved-v1.json out/real-variable-fit-new.json
python -m scripts.render_real_variable out/real-variable-fit-new.json out/real-variable-fit-new.png
```

[Local results](../out/real-variable-fit-v1.json) include axis coordinates,
tracking, scale, and local font paths. The [comparison sheet](../out/real-variable-fit-comparison-v1.png)
shows source, indexed, and tuned renderings for each variable candidate.
