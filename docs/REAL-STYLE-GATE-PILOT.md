# Real-logo style pilot

Nine source SVGs were retrieved from Wikimedia Commons with source URLs,
credits, license labels, restrictions and hashes preserved in the
[source manifest](real-style-gate-sources-v1.json). The host rate-limited
downloads during the batch. The rate-limited files were not retried.
Commons license labels are recorded as supplied. Trademark rights may apply.

Only two marks were suitable for this horizontal two-run spot check.
[Amazon.com](https://commons.wikimedia.org/wiki/File:Amazon.com-Logo.svg)
was labeled mixed for the weight change between `amazon` and `.com`.
[FedEx](https://commons.wikimedia.org/wiki/File:FedEx_Wordmark.svg)
was labeled uniform in style despite its color change. Other files were
excluded for connected scripts, multiple lines, repeated wordmarks or short
text. The annotations are subjective and the boundaries are supplied manually.

The frozen intrinsic-only model scored Amazon 0.972 and FedEx 0.490 for
mixed style. At the existing 0.5 cutoff both labels matched, with FedEx close
to the threshold. These two selected examples cannot establish accuracy.
The gain model and automatic boundary detection were not evaluated here.

[Review masks](../out/real-style-gate-v1/review.png) and
[scores](../out/real-style-gate-v1/results.json) are local. Reproduce with

```sh
python -m scripts.score_real_style_pilot docs/real-style-gate-sources-v1.json \
  out/real-style-gate-v1 out/style-gate-v1/intrinsic-results.json \
  /tmp/real-style-results.json --previews /tmp/real-style-review.png
```

The script verifies source SVG and rendered pixel hashes. `--render-missing`
can restore missing PNGs from the pinned local SVGs when CairoSVG is available.
Rendering differences are rejected. The next useful study needs more distinct
brands, independently reviewed labels and predeclared inclusion criteria.
