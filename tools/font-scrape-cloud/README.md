# PLATE cloud font collection

A private Cloudflare Worker starts one Chromium container. The container uses
the Adobe scraper's preview handling and shares a page-start throttle and font
request spacing across its browser pages. Each successful family is saved as
an independent ZIP in R2. An interrupted run can be restarted with the same
seed and run name to skip saved ZIPs.

Set `PLATE_CLOUD_URL` to your deployed Worker URL and `PLATE_FONTID_ROOT` to your local plate-fontid checkout. Configure the Cloudflare account through `CLOUDFLARE_ACCOUNT_ID` or Wrangler login.

## Browse collection

Browse mode takes a JSON array of page numbers and saves one verified loaded
preview per family. Each page is checkpointed in R2. Use a dedicated run name
for browse data. The exporter produces a separate FontID scrape directory
and deduplicates family slugs across pages.

For repeated local imports, use the incremental sync command while the
container runs or after it finishes.

~~~bash
"$FONT_PYTHON" -B "$CLOUD_TOOLS/sync_browse.py" \
  "$PLATE_CLOUD_URL" browse-catalog-1 \
  out/fontid-browse-sync
~~~

R2 holds the immutable page checkpoints. The local `browse.sqlite` records
which pages have been imported and deduplicates families by slug. Each sync
downloads only new pages and atomically refreshes `labels.csv`. Run it again
to pick up progress. The full-style SQLite collection remains separate.

~~~bash
python3 -c 'import json; print(json.dumps(list(range(1, 232))))' > /tmp/plate-browse-seed.json
python3 -B "$CLOUD_TOOLS/cloud.py" seed browse-catalog-1 --file /tmp/plate-browse-seed.json
python3 -B "$CLOUD_TOOLS/cloud.py" run browse-catalog-1 --mode browse
python3 -B "$CLOUD_TOOLS/cloud.py" status browse-catalog-1
"$FONT_PYTHON" -B "$CLOUD_TOOLS/export_browse.py" \
  "$PLATE_CLOUD_URL" browse-catalog-1 /tmp/plate-browse-export
~~~

The 231-page estimate uses 5,524 families and 24 cards per page. Catalog
changes can affect the last page. Review skipped cards in each page's
`page.json` and rerun missing pages under the same run name. The exporter
requires a new output directory. Browse data contains one default style per
family and can be passed to `prepare_glyphs.py --scrape`. It does not mark
families as fully collected in the existing SQLite database.

## Seed and run

Use the Python environment in `plate-fontid/.venv` for `dataset.py`. Stop the
local scraper before taking the final seed and starting the cloud run to avoid
duplicate requests. Set the control token from the private file created during
deployment. Keep this token private.

```bash
export PLATE_CLOUD_TOKEN="$(cat /tmp/plate-cloud-control-token)"
CLOUD_TOOLS="$PWD/tools/font-scrape-cloud"
FONT_PYTHON=$PLATE_FONTID_ROOT/.venv/bin/python3
DATASET=$PLATE_FONTID_ROOT/adobe_fonts_dataset

"$FONT_PYTHON" -B "$CLOUD_TOOLS/dataset.py" seed "$DATASET" /tmp/plate-cloud-seed.json
python3 -B "$CLOUD_TOOLS/cloud.py" seed collection-1 --file /tmp/plate-cloud-seed.json
python3 -B "$CLOUD_TOOLS/cloud.py" run collection-1 --workers 5
python3 -B "$CLOUD_TOOLS/cloud.py" status collection-1
```

The seed is computed from a SQLite backup, including the scraper's variable
family recovery migration. The shared page-start cap defaults to 300/hour.
For example, use `run collection-1 --workers 10 --max-per-hour 450` to set
ten browser workers and a 450/hour cap. The page-start delay and jitter remain
in effect. A denial or 429 stops further work. The cap counts page attempts,
including retries, and its rolling window resets when the container restarts.
Review status errors before restarting a stopped run. Use `stop collection-1`
to terminate an active run.

Changing the cap requires a new run invocation. To resume an interrupted run,
use the same run name and specimen set. Saved family checkpoints are skipped.
Deploy the updated container before using `--max-per-hour`.

When the browser itself fails (a screenshot timeout, a crash), the runner closes
that worker's browser, opens a new one and tries the family once more. A denial
or 429 still stops the run without a retry. `runner.py` is copied into the
container image, so changes to it take effect only after the next deploy.

## Merge

With the local scraper stopped, merge the completed checkpoints. This can be
run again after additional cloud work completes.

```bash
"$FONT_PYTHON" -B "$CLOUD_TOOLS/dataset.py" merge "$DATASET" \
  "$PLATE_CLOUD_URL" collection-1
```

The importer backs up the database, skips already completed families, writes
images under `images/cloud/<run>/<family>/`, replaces partial style records
for imported families, and regenerates labels.csv and labels.jsonl. A backup
covers SQLite metadata. Existing images are retained.

## Quality review

The FontID parser can audit exported images before atlas preparation.

```bash
"$FONT_PYTHON" -B "$CLOUD_TOOLS/audit.py" "$DATASET" \
  --fontid $PLATE_FONTID_ROOT/font_id --output /tmp/font-quality.csv \
  --curated /tmp/font-curated
```

The report flags unreadable images, exact pixel duplicates and styles with too
few trusted glyphs. The optional `--curated` directory must be new. It contains
only unique specimens that pass the glyph check, with their original labels
and image paths. Images are hard-linked where possible. The source dataset is
unchanged. Use this directory as the `--scrape` input to `prepare_glyphs.py`.
Review flagged styles and sample previews before training.
The parser can still use word crops for some styles with touching letters.
Variable axis coordinates are retained in labels.csv. The current FontID export
does not include those coordinates in its browser model metadata.

## Supplemental specimens

The original Latin collection remains in `labels.csv`. Supplemental images are
linked to existing styles by slug, CSS family and exact axis coordinates.
`specimens.csv` lists all linked specimens. A repeat merge skips existing
style/set pairs. Unknown or mismatched styles are counted and skipped.

Deploy the updated Worker and container before starting a new run. Wait for
any active run to finish and merge it first. From `tools/font-scrape-cloud`,
with the environment variables described above configured, deploy using
`npx wrangler deploy`. This builds the Docker image specified in
`wrangler.jsonc`. Keep the existing Worker, R2 bucket and control token.

Run a small pilot first. The following creates a seed from styles missing
punctuation, then limits it to five families.

```bash
"$FONT_PYTHON" -B "$CLOUD_TOOLS/dataset.py" seed "$DATASET" /tmp/punctuation-all.json --specimen punctuation
python3 -c 'import json; print(json.dumps(json.load(open("/tmp/punctuation-all.json"))[:5]))' > /tmp/punctuation-pilot.json
python3 -B "$CLOUD_TOOLS/cloud.py" seed punctuation-pilot-1 --file /tmp/punctuation-pilot.json
python3 -B "$CLOUD_TOOLS/cloud.py" run punctuation-pilot-1 --workers 5 --specimen punctuation
python3 -B "$CLOUD_TOOLS/cloud.py" status punctuation-pilot-1
```

After the run finishes, stop the local scraper and merge.

```bash
"$FONT_PYTHON" -B "$CLOUD_TOOLS/dataset.py" merge "$DATASET" "$PLATE_CLOUD_URL" punctuation-pilot-1 --specimen punctuation
```

For a full pass, seed again without truncation and use a fresh run name.
Repeat for `ascii-punctuation-1`, `ascii-punctuation-2`, `ellipsis`,
`extended-latin`, `extended-latin-2`, `symbols` or `kerning` as needed.
Run names bind to a specimen definition, including its text. Reuse the
same name to resume a run. Browse mode remains Latin-only.

### Training review

CSS Unicode ranges indicate possible exclusions, and cannot verify that a
preview used the intended font. Inspect candidate images for fallback before
approving them. The adapter only accepts single-line specimens with matching
H anchors and clearly separated tokens. Rejections are recorded for review.

From the PLATE root, using the FontID Python environment, create a new review
directory. `BASE_ATLASES` is the existing FontID data directory containing
`atlas/` and `index.csv`.

```bash
"$FONT_PYTHON" -m scripts.augment_fontid_atlases \
  --base "$BASE_ATLASES" --dataset "$DATASET" \
  --font-id "$PLATE_FONTID_ROOT/font_id" --out /tmp/fontid-review
```

Inspect `specimen-candidates.csv` and the referenced images under `$DATASET`.
Mark reviewed rows `approved` in a copy of that CSV. Re-run with
`--approved /path/to/reviewed.csv` and a new output directory. The adapter
copies the original atlases and adds approved glyphs and kerning words. It
preserves the original style fingerprints. The optional training launcher
copies FontID source to a temporary directory and enables sampling of available
supplemental characters. It leaves the original FontID checkout unchanged.

```bash
"$FONT_PYTHON" -m scripts.train_fontid_unicode \
  --font-id "$PLATE_FONTID_ROOT/font_id" --unicode-rate 0.35 -- \
  --data /path/to/approved-atlases --out /path/to/runs/unicode-smoke \
  --steps 2000 --eval-every 500
```

The rate applies to generated glyph strings where extra characters exist.
Compare held-out accuracy against the original model before deploying.
No model is trained by the merge itself. Complex scripts and shaping need a
separate collection and training approach.
