"""Cloud container runner. Each completed family is checkpointed as one R2 ZIP."""
import asyncio
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from argparse import Namespace
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import scrape_adobe_fonts as af
from browse import collect_browse
from playwright.async_api import async_playwright
from specimen_sets import SPECIMEN_TEXT, specimen_text

ROOT = Path("/tmp/plate-run")
BASE = "http://data.internal/"
RUN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_ATTEMPTS = 2
RETRY_DELAY_S = 5.0
MIN_PRESENT_CHARS = 26
BROWSER_CLOSE_TIMEOUT_S = 30.0
BROWSER_START_TIMEOUT_S = 90.0
LOG = logging.getLogger("cloud-runner")


def storage(key, data=None):
    request = urllib.request.Request(BASE + key, data=data, method="PUT" if data is not None else "GET")
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def checkpoint(run, slug, meta, records, directory, specimen_set="latin"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("family.json", json.dumps(
            {"meta": meta, "records": records, "specimen_set": specimen_set}))
        for record in records:
            path = directory / record["image_path"]
            archive.write(path, record["image_path"])
    storage(f"{run}/results/{slug}.zip", buffer.getvalue())


def cleanup_family_dir(directory, slug):
    shutil.rmtree(directory / "images" / slug, ignore_errors=True)


def classify_error(error):
    if isinstance(error, (af.StopScraping, af.RateLimited)):
        return "blocked"
    if isinstance(error, af.Gone):
        return "gone"
    if isinstance(error, af.NoStyleCards):
        return "empty"
    if isinstance(error, af.Transient):
        return "transient"
    return "error"


async def close_browser(scraper):
    """Close a browser, without waiting forever on one that no longer responds."""
    try:
        await asyncio.wait_for(scraper.close(), BROWSER_CLOSE_TIMEOUT_S)
    except asyncio.TimeoutError:
        LOG.warning("Browser did not close within %.0f s", BROWSER_CLOSE_TIMEOUT_S)


async def scrape_checked(scraper, url):
    """Scrape a family; report a denial or 429 ahead of any browser error it caused."""
    try:
        return await scraper.scrape_family(url)
    except af.PWError:
        scraper._raise_if_pushed_back()
        raise


def build_status(state, already_completed, done, total, errors):
    return {
        "state": state,
        "completed": already_completed + done,
        "total": total,
        "resumed_from": already_completed,
        "session_completed": done,
        "errors": errors,
        "updated": time.time(),
    }


def bind_specimen_set(run, specimen_set):
    """Prevent resuming a run with a different specimen definition."""
    key = f"{run}/specimen-set.json"
    definition = {"name": specimen_set, "text": specimen_text(specimen_set, af.DEFAULT_TEXT)}
    try:
        previous = json.loads(storage(key))
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        existing = json.loads(storage(f"{run}/results"))
        if existing and specimen_set != "latin":
            raise ValueError("Existing legacy run contains Latin specimens; use a new run name")
        storage(key, json.dumps(definition, ensure_ascii=False).encode())
        return
    if previous != definition:
        raise ValueError("Run specimen definition changed; use a new run name")


async def collect(run, workers, specimen_set="latin", max_per_hour=300):
    if max_per_hour < 1:
        raise ValueError("Page cap must be positive")
    directory = ROOT / run
    (directory / "images").mkdir(parents=True, exist_ok=True)
    args = Namespace(headed=False, contact="info@digitaldefiance.org", scale=2,
                     font_gap=0.25, allow_recommendations=False,
                     text=specimen_text(specimen_set, af.DEFAULT_TEXT),
                     single_line=specimen_set != "latin",
                     size=48, font_timeout=60, keep_incomplete=True,
                     min_present=MIN_PRESENT_CHARS if specimen_set == "latin" else 1)
    urls = json.loads(storage(f"{run}/seed.json"))
    if not isinstance(urls, list) or not all(isinstance(u, str) and af.FAMILY_URL_RE.fullmatch(u) for u in urls):
        raise ValueError("Seed must contain Adobe family URLs")
    completed = set(json.loads(storage(f"{run}/results")))
    unique_urls = list(dict.fromkeys(urls))
    completed_slugs = {name.removesuffix(".zip") for name in completed if name.endswith(".zip")}
    seed_slugs = {af.FAMILY_URL_RE.fullmatch(url).group(1) for url in unique_urls}
    already_completed = len(seed_slugs & completed_slugs)
    queue = asyncio.Queue()
    for url in unique_urls:
        slug = af.FAMILY_URL_RE.fullmatch(url).group(1)
        if f"{slug}.zip" not in completed:
            queue.put_nowait(url)
    pending = queue.qsize()
    total = len(unique_urls)
    done = 0
    errors = []
    stopped = asyncio.Event()
    lock = asyncio.Lock()
    stop = asyncio.Event()
    throttle = af.Throttle(3, 2, 300, max_per_hour)
    spacer = af.Spacer(0.25)
    robots = af.Robots("Mozilla/5.0 (compatible; PLATEFontDataset/0.1; +mailto:info@digitaldefiance.org)")

    def status(state):
        payload = build_status(state, already_completed, done, total, errors)
        payload.update(workers=workers, max_per_hour=max_per_hour)
        storage(f"{run}/status.json", json.dumps(payload).encode())

    def record_error(url, kind, error, attempts=1):
        errors.append({"url": url, "kind": kind, "attempts": attempts, "error": str(error)})
        if not stopped.is_set():
            status("running")

    async def worker(pw):
        nonlocal done
        scraper = None

        async def open_browser():
            nonlocal scraper
            scraper = af.Scraper(args, directory)
            scraper.spacer = spacer
            await asyncio.wait_for(scraper.start(pw), BROWSER_START_TIMEOUT_S)

        await open_browser()
        try:
            while not stopped.is_set():
                try:
                    url = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                slug = af.FAMILY_URL_RE.fullmatch(url).group(1)
                try:
                    async with lock:
                        if stopped.is_set():
                            return
                        allowed = robots.allowed(url)
                    if not allowed:
                        record_error(url, "robots", "robots.txt disallows")
                        continue
                    for attempt in range(1, MAX_ATTEMPTS + 1):
                        async with lock:
                            if stopped.is_set():
                                return
                            await throttle.wait_turn(stop)
                        if stopped.is_set():
                            return
                        try:
                            meta, records = await scrape_checked(scraper, url)
                            if specimen_set != "latin":
                                records = [r for r in records if any(
                                    c != "H" and not c.isspace() and c not in r["missing"]
                                    for c in r["text"])]
                            if not records:
                                throttle.success()
                                record_error(url, "empty", "No usable specimen styles captured", attempt)
                                break
                            checkpoint(run, slug, meta, records, directory, specimen_set)
                            throttle.success()
                            done += 1
                            status("running")
                            break
                        except (af.StopScraping, af.RateLimited) as error:
                            throttle.failure()
                            stopped.set()
                            stop.set()
                            record_error(url, classify_error(error), error, attempt)
                            break
                        except af.Transient as error:
                            throttle.failure()
                            if attempt < MAX_ATTEMPTS and not stopped.is_set():
                                LOG.warning("Transient failure for %s (attempt %d/%d): %s",
                                            slug, attempt, MAX_ATTEMPTS, error)
                                await af.sleep_or_stop(RETRY_DELAY_S, stop)
                                continue
                            record_error(url, "transient", error, attempt)
                            break
                        except (af.Gone, af.NoStyleCards) as error:
                            throttle.success()
                            record_error(url, classify_error(error), error, attempt)
                            break
                        except af.PWError as error:
                            # A stuck browser fails every later family too, so
                            # replace it even when this family has no retry left.
                            throttle.failure()
                            LOG.warning("Browser error for %s (attempt %d/%d), restarting browser: %s",
                                        slug, attempt, MAX_ATTEMPTS, error)
                            await close_browser(scraper)
                            try:
                                await open_browser()
                            except Exception as restart_error:
                                LOG.exception("Browser restart failed; retiring worker")
                                record_error(url, "error",
                                             f"{error}\nBrowser restart failed: {restart_error!r}", attempt)
                                return
                            if attempt < MAX_ATTEMPTS and not stopped.is_set():
                                continue
                            record_error(url, classify_error(error), error, attempt)
                            break
                        except Exception as error:
                            throttle.failure()
                            LOG.exception("Family failed")
                            record_error(url, classify_error(error), error, attempt)
                            break
                        finally:
                            cleanup_family_dir(directory, slug)
                except Exception as error:
                    LOG.exception("Worker error for %s", slug)
                    record_error(url, classify_error(error), error)
                finally:
                    cleanup_family_dir(directory, slug)
                    queue.task_done()
        finally:
            await close_browser(scraper)

    status("running")
    try:
        async with async_playwright() as pw:
            results = await asyncio.gather(*(worker(pw) for _ in range(min(workers, pending))), return_exceptions=True)
            for result in results:
                if isinstance(result, BaseException):
                    errors.append({"kind": "error", "error": str(result)})
                    stopped.set()
                    stop.set()
            if not queue.empty():
                stopped.set()  # Every worker retired with families left to do.
    finally:
        status("stopped" if stopped.is_set() else "completed_with_errors" if errors else "completed")


class Handler(BaseHTTPRequestHandler):
    process = None
    guard = threading.Lock()

    def do_POST(self):
        parts = self.path.split("?")[0].strip("/").split("/")
        if len(parts) != 2 or not RUN.fullmatch(parts[1]):
            self.send_error(400)
            return
        action, run = parts
        with self.guard:
            if action == "run":
                if self.process and self.process.poll() is None:
                    self.send_error(409, "A run is active")
                    return
                from urllib.parse import parse_qs, urlsplit
                value = parse_qs(urlsplit(self.path).query).get("workers", ["5"])[0]
                if value not in [str(n) for n in range(1, 11)]:
                    self.send_error(400, "workers must be 1 to 10")
                    return
                mode = parse_qs(urlsplit(self.path).query).get("mode", ["families"])[0]
                if mode not in ("families", "browse"):
                    self.send_error(400, "Invalid collection mode")
                    return
                specimen_set = parse_qs(urlsplit(self.path).query).get("specimen", ["latin"])[0]
                if specimen_set not in SPECIMEN_TEXT or (mode == "browse" and specimen_set != "latin"):
                    self.send_error(400, "Invalid specimen set")
                    return
                cap = parse_qs(urlsplit(self.path).query).get("max_per_hour", ["300"])[0]
                if not cap.isascii() or not cap.isdecimal() or len(cap) > 9 or int(cap) < 1:
                    self.send_error(400, "max_per_hour must be a positive integer")
                    return
                if mode == "browse" and cap != "300":
                    self.send_error(400, "Browse mode does not support a custom page cap")
                    return
                command = [sys.executable, __file__, "collect-browse", run] if mode == "browse" else [
                    sys.executable, __file__, "collect", run, value, specimen_set, cap
                ]
                process = subprocess.Popen(command)
                self.__class__.process = process

                def finish_container():
                    process.wait()
                    # Let the response and final checkpoint finish before exiting.
                    time.sleep(2)
                    os._exit(process.returncode or 0)

                threading.Thread(target=finish_container, daemon=True).start()
            elif action == "stop":
                if self.process and self.process.poll() is None:
                    self.process.terminate()
            else:
                self.send_error(404)
                return
        self.send_response(202)
        self.end_headers()
        self.wfile.write(b"Accepted")

    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if sys.argv[1] == "serve":
        ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
    elif sys.argv[1] == "collect":
        name = sys.argv[4] if len(sys.argv) > 4 else "latin"
        cap = int(sys.argv[5]) if len(sys.argv) > 5 else 300
        bind_specimen_set(sys.argv[2], name)
        asyncio.run(collect(sys.argv[2], int(sys.argv[3]), name, cap))
    elif sys.argv[1] == "collect-browse":
        asyncio.run(collect_browse(sys.argv[2], storage))
