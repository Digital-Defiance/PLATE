# Typography benchmark release plan

## Local candidates

- `out/typography-v1.0.0-rc.2` includes the separate Adobe metadata catalog.
- `out/typography-v1.0.0-rc.2-core` excludes the Adobe catalog.
- Both contain 3,535 synthetic cases and 10,605 fitted alternatives. Neither has been published.
- Review the files and hashes in each manifest. The expanded review HTML from the pilot is tied to that pilot's manifest. Build a new review HTML for the candidate being reviewed.

From a Python environment with the release requirements installed:

```sh
python -m pip install -r out/typography-v1.0.0-rc.2-core/requirements.txt
python out/typography-v1.0.0-rc.2-core/tools/validate_typography_release.py out/typography-v1.0.0-rc.2-core
python out/typography-v1.0.0-rc.2-core/tools/score_typography_release.py out/typography-v1.0.0-rc.2-core
python out/typography-v1.0.0-rc.2-core/tools/analyze_typography_benchmark.py out/typography-v1.0.0-rc.2-core
python out/typography-v1.0.0-rc.2-core/tools/build_typography_explorer.py out/typography-v1.0.0-rc.2-core out/typography-rc2-review.html
```

The review page stores judgments locally when browser storage is available. Export JSONL for backup and import it against the same release with `tools/import_typography_reviews.py`. Keep reviewer identities and consent separate from the public table.

## Publication gates

1. Review every upstream font license and generated asset provenance. Preserve required notices and attribution where applicable. SVGs reference fonts without embedding font binaries.
2. Review Adobe metadata separately with counsel. The absence of images and binaries reduces what is distributed, but does not settle contract, database, or other rights. Adobe's general terms contain an AI/ML restriction in section 17. Whether those terms apply to logged-out access and whether a proposed use is permitted depend on facts and law. Keep the catalog and any Adobe-derived weights private until reviewed. The core candidate's synthetic fits use Google Fonts, but verify the full provenance of ranking and training dependencies before describing it as Adobe-independent.
3. Choose a license for original material the publisher controls. CC BY 4.0 is a possible attribution-based dataset license; CC0 is another option for maximal reuse. Neither grants third-party rights. MIT covers the tools. Record the decision and update the dataset card, license scope and manifest before publishing.
4. Collect independent designer reviews and check SVG rendering in Illustrator. Record disagreements and application versions. Obtain permission before adding real logos.
5. Publish the approved dataset to a Hugging Face dataset repository with its card, Parquet tables, assets, tools and checksums. Archive the same version on Zenodo for a version DOI. Link the DOI, source repository and review demo from the project website. Verify downloads from a clean environment.
6. Record the release tag, DOI and exact manifest hash. Use a new version when data changes.

## Next research milestone

Test whether a substitution remains useful after editing the wording. The pilot's top-ranked candidate lost to another candidate on rewritten text in 291 of 714 test cases. The best-of-three result is an oracle upper bound.

Freeze a new evaluation set with disjoint source families and unseen phrase templates. Compare the current original-word fit, a rewrite-aware ranking method that uses only information available at selection time, and the oracle. Report original and rewrite IoU, distortion, rank changes, timing and per-family confidence intervals. Keep the rewrite text hidden from the ranker unless the user actually supplies it. Add blind designer preferences and a permission-cleared real-logo set, with separate results for curves, scripts, weights and low-resolution inputs. Test that edits survive SVG and Illustrator round trips.

## References

- Hugging Face dataset cards: https://huggingface.co/docs/hub/datasets-cards
- Zenodo publishing: https://help.zenodo.org/docs/get-started/quickstart/
- Zenodo versions: https://help.zenodo.org/docs/deposit/manage-versions/
- Creative Commons data guidance: https://creativecommons.org/faq/
- Adobe general terms: https://www.adobe.com/legal/terms-2.html
