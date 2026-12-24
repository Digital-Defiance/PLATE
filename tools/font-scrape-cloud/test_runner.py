"""Unit tests for cloud runner reliability and specimen filtering helpers."""
import asyncio
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


def _ensure_playwright_stub():
    if "playwright.async_api" in sys.modules:
        return
    try:
        import playwright.async_api  # noqa: F401
    except ModuleNotFoundError:
        pkg = types.ModuleType("playwright")
        async_api = types.ModuleType("playwright.async_api")
        async_api.Error = type("Error", (Exception,), {})
        async_api.TimeoutError = type("TimeoutError", (async_api.Error,), {})
        async_api.Page = object
        async_api.async_playwright = None
        pkg.async_api = async_api
        sys.modules["playwright"] = pkg
        sys.modules["playwright.async_api"] = async_api


_ensure_playwright_stub()

import runner  # noqa: E402
import scrape_adobe_fonts as af  # noqa: E402


class FakePlaywrightCM:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, exc_type, exc, tb):
        return False


class RunnerTests(unittest.TestCase):
    def test_specimen_binding_rejects_changed_or_legacy_runs(self):
        import urllib.error

        def missing(key, data=None):
            if key.endswith("specimen-set.json"):
                raise urllib.error.HTTPError("http://data.internal", 404, "missing", {}, None)
            return b'["old.zip"]'

        with patch.object(runner, "storage", missing):
            with self.assertRaisesRegex(ValueError, "legacy"):
                runner.bind_specimen_set("old", "punctuation")
        with patch.object(runner, "storage", return_value=b'{"name":"latin","text":"ABC"}'):
            with self.assertRaisesRegex(ValueError, "changed"):
                runner.bind_specimen_set("run", "latin")

    def test_present_char_count_ignores_whitespace_and_counts_covered_chars(self):
        self.assertEqual(af.present_char_count(af.DEFAULT_TEXT, ""), 62)
        all_caps_missing = "abcdefghijklmnopqrstuvwxyz0123456789"
        self.assertEqual(af.present_char_count(af.DEFAULT_TEXT, all_caps_missing), 26)
        self.assertEqual(af.present_char_count("A B C", "AB"), 1)
        self.assertEqual(af.present_char_count("ABC", "ABC"), 0)

    def test_unclip_css_adds_padding_and_line_height(self):
        self.assertIn("padding: 24px 32px !important;", af.UNCLIP_CSS)
        self.assertIn("line-height: 1.8 !important;", af.UNCLIP_CSS)
        self.assertIn("padding: 24px 32px; line-height: 1.8;", af.VARIABLE_SPECIMENS_JS)

    def test_classify_error_kinds(self):
        self.assertEqual(runner.classify_error(af.StopScraping("403")), "blocked")
        self.assertEqual(runner.classify_error(af.RateLimited(10)), "blocked")
        self.assertEqual(runner.classify_error(af.Gone("404")), "gone")
        self.assertEqual(runner.classify_error(af.NoStyleCards("none")), "empty")
        self.assertEqual(runner.classify_error(af.Transient("timeout")), "transient")
        self.assertEqual(runner.classify_error(RuntimeError("boom")), "error")

    def test_build_status_preserves_resumed_totals(self):
        payload = runner.build_status("running", already_completed=900, done=5, total=3913, errors=[])
        self.assertEqual(payload["completed"], 905)
        self.assertEqual(payload["total"], 3913)
        self.assertEqual(payload["resumed_from"], 900)
        self.assertEqual(payload["session_completed"], 5)
        self.assertEqual(payload["errors"], [])

    def test_cleanup_family_dir_only_removes_target_slug(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "images" / "alpha"
            sibling = root / "images" / "beta"
            target.mkdir(parents=True)
            sibling.mkdir(parents=True)
            (target / "a.png").write_bytes(b"a")
            (sibling / "b.png").write_bytes(b"b")
            runner.cleanup_family_dir(root, "alpha")
            self.assertFalse(target.exists())
            self.assertTrue((sibling / "b.png").exists())

    def test_collect_resumes_retries_transient_classifies_empty_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            urls = [
                "https://fonts.adobe.com/fonts/done-one",
                "https://fonts.adobe.com/fonts/retry-me",
                "https://fonts.adobe.com/fonts/empty-one",
            ]
            statuses = []
            saved_zips = []
            attempts = {}
            captured_args = {}
            throttle_events = []

            def fake_storage(key, data=None):
                if key == "r1/seed.json":
                    return json.dumps(urls).encode()
                if key == "r1/results":
                    return json.dumps(["done-one.zip"]).encode()
                if key == "r1/status.json":
                    statuses.append(json.loads(data.decode()))
                    return b"Saved"
                if key.startswith("r1/results/") and data is not None:
                    saved_zips.append(key)
                    return b"Saved"
                raise AssertionError(f"Unexpected storage call: {key}")

            class FakeRobots:
                def __init__(self, _ua):
                    pass

                def allowed(self, _url):
                    return True

            class FakeThrottle:
                def __init__(self, *args):
                    captured_args["throttle"] = args

                async def wait_turn(self, _stop):
                    return None

                def success(self):
                    throttle_events.append("success")

                def failure(self, _factor=2.0):
                    throttle_events.append("failure")

            class FakeScraper:
                def __init__(self, args, out_dir):
                    captured_args["keep_incomplete"] = args.keep_incomplete
                    captured_args["min_present"] = args.min_present
                    self.out_dir = out_dir

                async def start(self, _pw):
                    return None

                async def close(self):
                    return None

                async def scrape_family(self, url):
                    slug = url.rsplit("/", 1)[-1]
                    attempts[slug] = attempts.get(slug, 0) + 1
                    img_dir = self.out_dir / "images" / slug
                    img_dir.mkdir(parents=True, exist_ok=True)
                    img_path = img_dir / "abcd-n4.png"
                    img_path.write_bytes(b"png")
                    if slug == "retry-me" and attempts[slug] == 1:
                        raise af.Transient("temporary timeout")
                    if slug == "empty-one":
                        return {"family_name": "Empty"}, []
                    return {"family_name": "Retry Me"}, [{
                        "slug": slug,
                        "image_path": str(img_path.relative_to(self.out_dir)),
                    }]

            async def instant_sleep(_seconds, _stop):
                return None

            with patch.object(runner, "ROOT", root), \
                 patch.object(runner, "storage", fake_storage), \
                 patch.object(runner, "async_playwright", return_value=FakePlaywrightCM()), \
                 patch.object(af, "Robots", FakeRobots), \
                 patch.object(af, "Throttle", FakeThrottle), \
                 patch.object(af, "Scraper", FakeScraper), \
                 patch.object(af, "sleep_or_stop", instant_sleep):
                asyncio.run(runner.collect("r1", workers=1, max_per_hour=450))

            self.assertTrue(captured_args["keep_incomplete"])
            self.assertEqual(captured_args["min_present"], 26)
            self.assertEqual(captured_args["throttle"], (3, 2, 300, 450))
            self.assertEqual(attempts["retry-me"], 2)
            self.assertEqual(attempts["empty-one"], 1)
            self.assertEqual(saved_zips, ["r1/results/retry-me.zip"])
            self.assertIn("failure", throttle_events)
            self.assertIn("success", throttle_events)
            # Ephemeral image folders are removed after checkpointing/errors.
            self.assertFalse((root / "r1" / "images" / "retry-me").exists())
            self.assertFalse((root / "r1" / "images" / "empty-one").exists())
            final = statuses[-1]
            self.assertEqual(final["state"], "completed_with_errors")
            self.assertEqual(final["completed"], 2)
            self.assertEqual(final["total"], 3)
            self.assertEqual(final["resumed_from"], 1)
            self.assertEqual(final["session_completed"], 1)
            self.assertEqual(final["workers"], 1)
            self.assertEqual(final["max_per_hour"], 450)
            self.assertEqual(len(final["errors"]), 1)
            self.assertEqual(final["errors"][0]["kind"], "empty")

    def run_with_browsers(self, slugs, scrape, fail_start_from=None, close=None, pushed_back=None):
        """Run collect() with one worker; scrape(browser_number, slug) may raise."""
        statuses, saved, calls, opened, closed = [], [], [], [], []

        def fake_storage(key, data=None):
            if key == "r1/seed.json":
                return json.dumps([f"https://fonts.adobe.com/fonts/{s}" for s in slugs]).encode()
            if key == "r1/results":
                return b"[]"
            if key == "r1/status.json":
                statuses.append(json.loads(data.decode()))
            elif key.startswith("r1/results/"):
                saved.append(key.rsplit("/", 1)[-1].removesuffix(".zip"))
            else:
                raise AssertionError(key)
            return b"Saved"

        class FakeScraper:
            def __init__(self, _args, out_dir):
                self.out_dir = out_dir

            async def start(self, _pw):
                opened.append(self)
                self.number = len(opened)
                if fail_start_from and self.number >= fail_start_from:
                    raise RuntimeError("cannot launch")

            async def close(self):
                closed.append(self.number)
                if close:
                    await close()

            def _raise_if_pushed_back(self):
                if pushed_back:
                    raise pushed_back

            async def scrape_family(self, url):
                slug = url.rsplit("/", 1)[-1]
                calls.append((self.number, slug))
                scrape(self.number, slug)
                path = self.out_dir / "images" / slug / "a.png"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"png")
                return {}, [{"slug": slug, "image_path": str(path.relative_to(self.out_dir))}]

        class FakeRobots:
            def __init__(self, _ua):
                pass

            def allowed(self, _url):
                return True

        async def instant(*_args):
            return None

        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(runner, "ROOT", Path(temporary)), \
             patch.object(runner, "storage", fake_storage), \
             patch.object(runner, "async_playwright", return_value=FakePlaywrightCM()), \
             patch.object(runner, "BROWSER_CLOSE_TIMEOUT_S", 0.05), \
             patch.object(af, "Robots", FakeRobots), \
             patch.object(af, "Scraper", FakeScraper), \
             patch.object(af, "sleep_or_stop", instant):
            asyncio.run(asyncio.wait_for(runner.collect("r1", workers=1, max_per_hour=1000), 10))
        return types.SimpleNamespace(final=statuses[-1], saved=saved, calls=calls,
                                     opened=len(opened), closed=closed)

    def test_stuck_browser_is_restarted_and_family_retried(self):
        def scrape(browser, slug):
            if browser == 1 and slug != "first":
                raise af.PWTimeout("Locator.screenshot: Timeout 30000ms exceeded.")

        run = self.run_with_browsers(["first", "second", "third"], scrape)
        self.assertEqual(run.calls, [(1, "first"), (1, "second"), (2, "second"), (2, "third")])
        self.assertEqual(run.saved, ["first", "second", "third"])
        self.assertEqual(run.closed, [1, 2])
        self.assertEqual(run.final["state"], "completed")
        self.assertEqual(run.final["errors"], [])

    def test_family_failing_in_fresh_browser_is_recorded_once_and_run_continues(self):
        def scrape(_browser, slug):
            if slug == "bad":
                raise af.PWTimeout("screenshot timeout")

        run = self.run_with_browsers(["bad", "good"], scrape)
        self.assertEqual(run.calls, [(1, "bad"), (2, "bad"), (3, "good")])
        self.assertEqual(run.saved, ["good"])
        self.assertEqual(run.final["state"], "completed_with_errors")
        self.assertEqual([(e["kind"], e["attempts"]) for e in run.final["errors"]], [("error", 2)])

    def test_browser_that_will_not_close_does_not_block_restart(self):
        def scrape(browser, _slug):
            if browser == 1:
                raise af.PWError("Target crashed")

        async def hang():
            await asyncio.sleep(3600)

        run = self.run_with_browsers(["one"], scrape, close=hang)
        self.assertEqual(run.saved, ["one"])
        self.assertEqual(run.final["state"], "completed")

    def test_failed_restart_retires_worker_and_reports_stopped(self):
        def scrape(_browser, _slug):
            raise af.PWError("Target crashed")

        run = self.run_with_browsers(["one", "two"], scrape, fail_start_from=2)
        self.assertEqual(run.calls, [(1, "one")])
        self.assertEqual(run.final["state"], "stopped")
        self.assertIn("Browser restart failed", run.final["errors"][0]["error"])

    def test_denial_behind_browser_error_stops_without_retry(self):
        def scrape(_browser, _slug):
            raise af.PWTimeout("timeout")

        run = self.run_with_browsers(["one", "two"], scrape, pushed_back=af.RateLimited(10))
        self.assertEqual(run.calls, [(1, "one")])
        self.assertEqual(run.opened, 1)
        self.assertEqual(run.final["state"], "stopped")
        self.assertEqual(run.final["errors"][0]["kind"], "blocked")


if __name__ == "__main__":
    unittest.main()
