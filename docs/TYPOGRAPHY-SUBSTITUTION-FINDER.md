# Font Substitute Finder

The PLATE web shell includes a standalone finder at `substitutions.html`.
Choose a benchmarked Google font and style to compare its measured alternatives.
Switch between the original sample and changed text to inspect the same fit with
different wording. The lettering editor can open the finder in a new tab and
receive a selected Google font, weight and style. The existing fitter then
fits it to the selected lettering.

## Evidence and limits

The index is derived from the [Typography Substitution Benchmark](https://doi.org/10.5281/zenodo.25516797)
release 1.0.0-rc.2 core tables. It contains 170 source families with at least
one eligible alternative. Each preview uses a representative measured case.
Scores are mean ink intersection-over-union across cases in which the candidate
was retrieved in the top three. A higher score means more overlap in these
tests. Scores are conditional on retrieval and sample counts can be small.
The finder does not establish the original font of an uploaded image. It
includes Google catalog families only. Adobe catalog metadata is not used as
visual substitution evidence here.

Previews are cropped and resized. Attribution and license information is in
`web/fonts/substitutions/NOTICE.txt`. Original annotations and generated
materials are CC BY 4.0 to the extent Digital Defiance holds rights. Font designs
retain their respective rights.

The finder loads its index and previews from the PLATE site. Applying a Google
font uses the editor's existing Google Fonts loader, which contacts Google for
the font files. The selected image and text are not sent by the finder.

## Build and refresh

From the repository root, with Pillow and PyArrow installed, run the following
with a **new** output directory:

    python scripts/build_substitution_finder.py out/typography-v1.0.0-rc.2-core /tmp/plate-substitutions

Review the generated index, previews and notice before replacing
`web/fonts/substitutions`. Build the site from `web` with `npm run build`.
The build copies the finder and its assets into `dist`.
