# Rewrite-aware ranking experiment

The experiment predicts rewrite ink IoU from the original reference image, each
candidate's original render and its scale. The features include original IoU,
scale distortion, projections, tolerant overlap and local overlap. Ridge
regression is fitted on training source families only. No rewritten text,
rewrite render, source identity or test labels are available to the ranker.

On 714 held-out cases from 40 source families:

| Method | Original IoU | Rewrite IoU |
|---|---:|---:|
| Original rank one | .58058 | .47777 |
| Image-feature ridge | .57746 | .47806 |
| Scale and original IoU ridge | — | .47833 |
| Best of three, oracle | — | .50237 |

The image-feature ranker improved mean rewrite IoU by .00028. A 2,000-draw
source-family bootstrap gave a 95% interval of [-.00313, .00359], conditional
on the trained model. It won on 75 cases, lost on 89 and tied on 550. There is
no evidence here to justify deploying it. The oracle sees the rewrite reference
and is not a deployable ranker.

The experiment uses clean synthetic originals and three preselected candidates.
Candidate fonts can occur in both splits and phrase templates overlap. It does
not establish performance on logos, OCR errors or unseen scripts. The next
step is independent human preference collection and evaluation on
permission-cleared real wordmarks.

Reproduce with Python, NumPy, Pillow and PyArrow

```sh
python scripts/bench_rewrite_ranker.py out/typography-v1.0.0-rc.2-core --out out/typography-rewrite-ranker.json
```

## Blinded review

Open [the prepared review](../out/typography-blind-review/index.html).
The packet contains 60 held-out cases, half selected for high oracle regret
and half randomly sampled from the remainder. Candidate order is randomized.
The review hides font identities and ranks. Each candidate shows the original
wording above the rewritten wording. Compare with the two reference images,
choose A, B, C, none or skip, and export votes as JSONL.

Keep `out/typography-blind-review-key.json` away from reviewers until voting
ends. Decode one reviewer's export with

```sh
python scripts/score_blind_typography_review.py out/typography-v1.0.0-rc.2-core out/typography-blind-review-key.json votes.jsonl
```

The sample deliberately overrepresents high-regret cases. Preference counts
cannot estimate population preferences. Collect multiple independent reviews
and report agreement and results by sampling stratum before making claims.
Browser storage is local and may be unavailable. Export votes before closing.
