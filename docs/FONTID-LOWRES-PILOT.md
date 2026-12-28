# Low-resolution FontID pilot

The pilot fine-tunes the last ResNet block and embedding head against frozen
clean-word embeddings. Earlier layers and batch-normalization statistics stay
fixed. Training mixes clean words with reduced resolution, JPEG, blur and
rotation. Both models rank against the same shipped index.

The checkpoint matched the shipped ONNX encoder in a CPU comparison
(maximum absolute difference below 0.000001). The training script also checks
checkpoint/ONNX compatibility before future runs.

## Results

The run used 320 training families, 200 steps, batch size 16 and seed 213 on
Apple MPS. Validation and test families came from the original checkpoint's
held-out families and were excluded from pilot training. There were 26
validation and 27 test families, with four new words per family.

| Test condition | Baseline top-1 | Pilot top-1 | Change, 95% family bootstrap |
|---|---:|---:|---:|
| Clean | 76.9% | 72.2% | −4.6 pp [−14.8, +4.6] |
| Small | 54.6% | 61.1% | +6.5 pp [−0.9, +13.9] |
| Tiny | 2.8% | 2.8% | 0.0 pp [−3.7, +3.7] |
| JPEG | 50.0% | 55.6% | +5.6 pp [−1.9, +13.0] |
| Blur | 43.5% | 42.6% | −0.9 pp [−8.3, +5.6] |
| Rotation | 68.5% | 66.7% | −1.9 pp [−8.3, +4.6] |

The small/JPEG gains are uncertain and clean accuracy decreased. Keep the
current model deployed. The pilot is local under `out/fontid-lowres-pilot-v1`.

The original advisory threshold also needs caution. On these genuinely
held-out families it accepted only 5 of 648 known queries, of which 2 were
correct, and accepted 26 of 648 catalog-excluded queries. The earlier
calibration was based on families the original model may have trained on.
A large ranking gap is therefore an advisory, and does not establish identity
or a calibrated probability. Real-logo performance remains unmeasured.

## Reproduce

Use a separate environment with PyTorch, timm, ONNX Runtime, NumPy, Pillow,
OpenCV and fontTools. Supply a checkpoint matching the index encoder and a
local Google Fonts checkout. From the repository root run

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.train_fontid_lowres_pilot \
  --checkpoint "$FONT_CHECKPOINT" --index web/fonts/fontid \
  --fonts "$FONT_ROOT" --out out/fontid-lowres-pilot-v1 \
  --families 320 --steps 200 --batch 16 --seed 213 --device mps
python -m scripts.summarize_fontid_lowres_pilot out/fontid-lowres-pilot-v1/results.json \
  --output out/fontid-lowres-pilot-v1/summary.json
```

The output directory must be new. No model is exported or deployed by this
workflow. Further tuning needs a fresh evaluation set and clean-text retention
checks.

## Second pilot with clean-text preservation

The second run adds an 8× clean-embedding cosine preservation loss on every
training batch. It uses the same 320 training families, seed, 200 steps and
batch size as the first pilot. The comparison uses four new words on the
same 27 original-checkpoint test families. Those families informed the
decision to run this follow-up, so this is exploratory evidence.

| Condition | Original | Pilot 1 | Pilot 2 |
|---|---:|---:|---:|
| Clean | 75.9% | 71.3% | 73.1% |
| Small | 50.0% | 52.8% | 55.6% |
| Tiny | 0.0% | 1.9% | 0.9% |
| JPEG | 47.2% | 56.5% | 52.8% |
| Blur | 47.2% | 43.5% | 45.4% |
| Rotation | 71.3% | 67.6% | 68.5% |

Pilot 2's clean change versus the original was −2.8 percentage points
[−8.3, +1.9]. Its small-text change was +5.6 points [+0.9, +11.1].
The intervals resample families. The clean preservation loss reduced the
observed clean drop relative to pilot 1, with considerable uncertainty.
Keep the original model deployed pending independent evaluation.

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.train_fontid_lowres_pilot \
  --checkpoint "$FONT_CHECKPOINT" --index web/fonts/fontid \
  --fonts "$FONT_ROOT" --out out/fontid-lowres-pilot-v2 \
  --families 320 --steps 200 --batch 16 --seed 213 --device mps \
  --clean-weight 8 --compare-pilot out/fontid-lowres-pilot-v1/pilot.pt --eval-words v2
python -m scripts.summarize_fontid_lowres_pilot out/fontid-lowres-pilot-v2/results.json \
  --output out/fontid-lowres-pilot-v2/summary.json
```
