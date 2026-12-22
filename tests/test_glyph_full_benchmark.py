"""Optional checks for the separate font benchmark environment."""
import importlib.util
import unittest

HAS_DEPS = all(importlib.util.find_spec(name) is not None for name in ("torch", "onnxruntime"))
if HAS_DEPS:
    import numpy as np
    from scripts.bench_glyph_full_index import atlas_word, reorder, split_line, unique_families, word_fidelity


@unittest.skipUnless(HAS_DEPS, "requires the separate font benchmark environment")
class FullGlyphBenchmarkTests(unittest.TestCase):
    def test_reranking_preserves_uncovered_slots(self):
        glyph, combined = reorder([9, 8, 7, 6], [0.1, None, 0.9, 0.2])
        self.assertEqual(glyph, [2, 1, 3, 0])
        self.assertEqual(combined[1], 1)
        self.assertEqual(sorted(combined), [0, 1, 2, 3])

    def test_split_rejects_unmatched_transcription(self):
        image = np.full((30, 50), 255, np.uint8)
        image[5:25, 5:12] = 0
        image[5:25, 25:35] = 0
        self.assertEqual([c for c, _ in split_line(image, "AB")], ["A", "B"])
        self.assertIsNone(split_line(image, "ABC"))

    def test_family_deduplication_keeps_first_style(self):
        styles = [{"family_name": name} for name in ("A Sans", "A-Sans", "Other")]
        self.assertEqual(unique_families([1, 0, 2], styles), [1, 2])

    def test_word_render_and_missing_character(self):
        ink = np.array([[0, 255, 0, 255, 0], [0, 255, 0, 255, 0]], np.uint8)
        meta = {"glyphs": [{"c": "A", "x0": 1, "x1": 2, "gap": 1}],
                "space": 2, "track": 1}
        rendered = atlas_word(meta, ink, "AA")
        self.assertEqual(rendered.shape, (2, 3))
        self.assertIsNone(atlas_word(meta, ink, "AB"))
        source = np.pad(255 - rendered, 5, constant_values=255)
        self.assertEqual(word_fidelity(source, rendered)["ink_iou"], 1.0)
