# Cloud FontID merge 1

The `missing-families-1` R2 run was merged into the local full-style dataset.
The importer backed up SQLite before importing. The 158 HTTP 404 responses
from the cloud run were left unimported.

The 155 imported families contained 1,409 styles. The glyph audit classified
1,105 as usable, 271 for review, 28 as duplicate images and 5 as segmentation
errors. All 1,105 usable styles produced atlases. The index builder skipped
91 overlapping style identities and added 1,014 styles across 126 new family
names. The candidate contains 17,230 styles and preserves the previous 16,216
vectors and model unchanged.

Artifacts live under `out/fontid-cloud-merge-1`. The candidate is private and
has not been published to the website. The original index remains available
at `out/fontid-adobe-preview`.

## Rebuild and validate

Run from the PLATE root using the FontID Python environment. The output
directory for the index must be new.

```bash
FONT_PYTHON=${PLATE_FONTID_ROOT}/.venv/bin/python3
FONTID_ROOT=${PLATE_FONTID_ROOT}/font_id
WORK=out/fontid-cloud-merge-1

"$FONT_PYTHON" -B scripts/extend_fontid_index.py \
  --previous out/fontid-adobe-preview --data "$WORK/atlases" \
  --out "$WORK/candidate-index" --fontid-root "$FONTID_ROOT"

"$FONT_PYTHON" -B scripts/validate_fontid_indexes.py \
  --previous out/fontid-adobe-preview --candidate "$WORK/candidate-index" \
  --fontid-root "$FONTID_ROOT" --google-fonts ${PLATE_FONTID_ROOT}/google-fonts \
  --staging "$WORK/staging" --output "$WORK/validation.json"
```

The validation sampled 60 independently typeset Google font queries. Both
indexes ranked the correct family first for 47 and in the top five for 56.
For 30 short crops from the newly collected Adobe specimens, the candidate
ranked 19 first and 24 in the top five. These Adobe crops reuse the source
specimens used to build the index and only provide a sanity check. They do
not establish accuracy on unseen artwork.
