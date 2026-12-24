# Font identification

The Google catalog is searchable immediately. Automatic identification requires
the trained FontID export from `plate-fontid`.

After training on Google data and exporting `web_model`, build with

```bash
PLATE_FONTID_MODEL=/Volumes/Code/plate-fontid/web_model npm --prefix web run build
uv build --wheel --out-dir web/dist
```

The directory must contain `embedder.onnx`, `index.json` and
`index.f16.bin`, or `index.i8.bin` when `index.json` says `"vectors": "int8"`.
Alternatively place those files in `web/fonts/fontid/` for
the build to pick up automatically. Without them, the page offers local font
fitting and explains that identification is unavailable.

The model and index are copied into the published site, where anyone can
download them. The index covers 41,326 styles and includes vectors computed from
Adobe Fonts specimen images, with a link to each Adobe Fonts page. It contains no
specimen images or font files. See `docs/LEGAL.md`. Google
font files load on demand from Google Fonts when a user selects a Google match.
