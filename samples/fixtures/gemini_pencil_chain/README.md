# Glossy pencil, chain and cloud

Jessica supplied `source.jpeg` from her Desktop on 2026-11-19 and requested its
inclusion as a PLATE benchmark. Original filename:
`Gemini_Generated_Image_kudbddkudbddkudb.jpeg`. The source is preserved byte for
byte (SHA-256 `6f624e85a0c79164e5c106f64caf9c69cdcd66ef53d441ded135ffd6cc0f8c71`).
It is 1024×1024, with an opaque white background, glossy blue/cyan shading,
interlocking links, a diagonal pencil, seven circuit terminals and small gold marks.

Jessica subsequently supplied `gemini.alternate.svg`, explicitly identified as
Gemini's simplified rendering. It is also preserved byte for byte (SHA-256
`9c894a46bdd46849bed75b520af3b013c98a00ea67286f67bf32cda00aaacfc4`). Its 512×512
composition changes the pencil, links and layout and has six rather than seven
terminals. Rounded rectangles, stroked paths and round caps/joins are useful
structural hints; it is **not** a pixel or exact-object oracle for the JPEG.

**Permission/provenance:** owner-supplied files included at Jessica's request for
PLATE's benchmark. Generation details and upstream rights have not been
independently verified. No CC0/public-domain or MIT licence is asserted for these
files or the derived reconstruction. This is why they live here rather than in
the CC0/public-domain drop-in slot in `samples/real/`.

## Contents

- `source.jpeg`: immutable raster input. Never replace it with a render of a reference.
- `gemini.alternate.svg`: supplied simplified redesign; structural ideas only.
- `clean.reference.svg`: an independent image-specific redraw, authored by
  `scripts/make_gemini_pencil_reference.py`, with crisp path geometry and 14 real
  SVG gradients sampled from the JPEG. It is a user deliverable and visual
  reference, **not PLATE output, the original vector master, or an exact structural oracle**.
  It simplifies shading/highlights and differs from the source geometry. Its
  lower global SSIM is recorded rather than concealed.
  Jessica reviewed and accepted this clean SVG as a good visual result on 2026-11-19.
- `palette-recipe.toml`: the earlier source-sampled 13-colour tracing recipe.
  This retains cyan and gold but still yields flat bands and wavy edges.
- `baseline.json`: measured diagnostics for four PLATE variants, plain VTracer,
  and the clean redraw. Automatic engine revision: `ba69edb6a2abffed039b23de394f1ea9dcd8200c`.
  Runtime fields are observations, not deterministic test expectations.

## Reproduce

```sh
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python scripts/bench_gemini_pencil.py
```

This writes all automatic SVGs, PNG renders, `results.json` and a self-contained
`comparison.html` under `out/gemini-pencil-benchmark/`. Plain VTracer remains the
control. The Gemini alternate appears in the visual report but is excluded from
pixel metrics because its layout differs.

Regenerate only the image-specific redraw with:

```sh
.venv/bin/python scripts/make_gemini_pencil_reference.py
```

Detailed metrics, limitations and outstanding quality goals:
[`docs/GEMINI-PENCIL-BENCHMARK.md`](../../../docs/GEMINI-PENCIL-BENCHMARK.md).
