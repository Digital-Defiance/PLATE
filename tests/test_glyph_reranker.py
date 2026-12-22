"""Optional training-environment checks. Core PLATE does not require PyTorch."""
import importlib.util
import unittest

HAS_TORCH = importlib.util.find_spec("torch") is not None
if HAS_TORCH:
    import numpy as np
    import torch
    from scripts.train_glyph_reranker import Encoder, degrade


@unittest.skipUnless(HAS_TORCH, "requires the separate training environment")
class GlyphRerankerTests(unittest.TestCase):
    def test_embedding_is_normalized(self):
        output = Encoder()(torch.zeros(2, 1, 48, 48))
        self.assertEqual(tuple(output.shape), (2, 96))
        self.assertTrue(torch.allclose(output.norm(dim=1), torch.ones(2), atol=1e-5))

    def test_degradation_is_reproducible_and_bounded(self):
        source = np.zeros((48, 48), dtype=np.uint8)
        source[8:40, 20:28] = 255
        a = degrade(source, np.random.default_rng(4))
        b = degrade(source, np.random.default_rng(4))
        self.assertTrue(np.array_equal(a, b))
        self.assertEqual(a.shape, source.shape)
        self.assertEqual(a.dtype, np.uint8)
