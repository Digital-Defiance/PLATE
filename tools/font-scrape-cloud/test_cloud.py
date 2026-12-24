import argparse
import io
import os
import sys
import unittest
from unittest.mock import patch

import cloud


class CloudCliTests(unittest.TestCase):
    def test_run_sends_worker_count_and_shared_cap(self):
        with patch.object(cloud, "BASE", "https://example.invalid"), \
             patch.dict(os.environ, {"PLATE_CLOUD_TOKEN": "test"}), \
             patch.object(sys, "argv", ["cloud.py", "run", "pilot", "--workers", "10",
                                       "--max-per-hour", "450", "--specimen", "punctuation"]), \
             patch.object(cloud.urllib.request, "urlopen", return_value=io.BytesIO(b"Accepted")) as request:
            cloud.main()
        url = request.call_args.args[0].full_url
        self.assertIn("workers=10", url)
        self.assertIn("max_per_hour=450", url)
        self.assertIn("specimen=punctuation", url)

    def test_rejects_nonpositive_cap(self):
        with self.assertRaises(argparse.ArgumentTypeError):
            cloud.positive_int("0")


if __name__ == "__main__":
    unittest.main()
