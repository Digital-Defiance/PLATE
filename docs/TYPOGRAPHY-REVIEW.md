# Typography Atlas review

Open `out/typography-expanded-review.html` alongside the
`out/typography-expanded-adobe` directory. The explorer contains 3,535
controlled wordmark cases and 10,605 candidate fits.

Select a candidate and switch between Original and Rewrite. In Designer review,
choose a verdict, adjust the scale, origin or text if needed, and save. The
preview uses the referenced font when available on the computer. Download a
corrected SVG to inspect it in an editor.

Reviews are stored in the current browser when storage is available. Export
JSONL regularly to retain them and use Import reviews to restore them for the
same release. Each exported record includes the saved recipe and corrected SVG.

Convert exported reviews to a separate table with

```sh
python scripts/import_typography_reviews.py out/typography-expanded-adobe reviews.jsonl reviews.parquet
```

Analyze the controlled ranking with

```sh
python scripts/analyze_typography_benchmark.py out/typography-expanded-adobe
```

The source-family test split uses the same phrase pool as training. The
reported best-rewrite score is an oracle over the three retrieved candidates.
The corpus uses generated Google Fonts examples. Adobe entries provide catalog
metadata. Real-logo reviews and independent editor round trips remain open.
