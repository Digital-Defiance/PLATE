# Real-artwork regression fixtures

| file | what it is | what it guards |
|---|---|---|
| `research_force_logo.jpeg` | The Research Force logo (1170x1207 JPEG) | `tests/test_research_force_logo.py` |
| `gemini_pencil_chain/` | Owner-provided glossy pencil/chain/cloud JPEG, alternate Gemini SVG and independent clean reconstruction | `scripts/bench_gemini_pencil.py`; `tests/test_gemini_pencil_benchmark.py` |
| `lantern_voting/` | Owner-authorized Lantern voting JPEG, source ray measurements and manually cleaned vector reference | `scripts/bench_lantern_voting.py`; `tests/test_lantern_voting_benchmark.py` |

**Research Force licence:** included with the logo owner's permission as a regression fixture for PLATE.
It is *not* covered by this repository's MIT licence; do not reuse it outside PLATE's tests.

**Pencil/chain provenance and permission:** supplied for this benchmark at Jessica's request;
no MIT or CC0 licence is asserted. See [the case README](gemini_pencil_chain/README.md).

**Lantern voting provenance and permission:** Jessica authorized inclusion on 2026-12-19;
artwork is not relicensed under MIT. See [the case README](lantern_voting/README.md).

The Research Force logo is the image that found most of the `smooth` preset work (see
`docs/BAKEOFF.md`): wobbly outlines from JPEG ringing, faceted 14-gon arcs, a 2 px tagline that
vanished, and dark specks pinched off the tapering gaps between the book's page lines. The test
runs `--preset smooth --set upscale=2` and checks fidelity, that no extra or missing pieces
appear (bake-off `topology`), and that the tagline periods and the dot in the V survive.
