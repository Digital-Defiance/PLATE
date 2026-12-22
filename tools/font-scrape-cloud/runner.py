"""Cloud container runner. Each completed family is checkpointed as one R2 ZIP."""
import asyncio
import io
import json
import logging
import os
import re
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

ROOT = Path("/tmp/plate-run")
BASE = "http://data.internal/"
RUN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
LOG = logging.getLogger("cloud-runner")


def storage(key, data=None):
    request = urllib.request.Request(BASE + key, data=data, method="PUT" if data is not None else "GET")
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def checkpoint(run, slug, meta, records, directory):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("family.json", json.dumps({"meta": meta, "records": records}))
        for record in records:
            path = directory / record["image_path"]
            archive.write(path, record["image_path"])
    storage(f"{run}/results/{slug}.zip", buffer.getvalue())


async def collect(run, workers):
    directory = ROOT / run
    (directory / "images").mkdir(parents=True, exist_ok=True)
    args = Namespace(headed=False, contact="info@digitaldefiance.org", scale=2,
                     font_gap=0.25, allow_recommendations=False, text=af.DEFAULT_TEXT,
                     size=48, font_timeout=60, keep_incomplete=False)
    urls = json.loads(storage(f"{run}/seed.json"))
    if not isinstance(urls, list) or not all(isinstance(u, str) and af.FAMILY_URL_RE.fullmatch(u) for u in urls):
        raise ValueError("Seed must contain Adobe family URLs")
    completed = set(json.loads(storage(f"{run}/results")))
    queue = asyncio.Queue()
    for url in dict.fromkeys(urls):
        slug = af.FAMILY_URL_RE.fullmatch(url).group(1)
        if f"{slug}.zip" not in completed:
            queue.put_nowait(url)
    total = queue.qsize()
    done = 0
    errors = []
    stopped = asyncio.Event()
    lock = asyncio.Lock()
    stop = asyncio.Event()
    throttle = af.Throttle(3, 2, 300, 300)
    spacer = af.Spacer(0.25)
    robots = af.Robots("Mozilla/5.0 (compatible; PLATEFontDataset/0.1; +mailto:info@digitaldefiance.org)")

    def status(state):
        storage(f"{run}/status.json", json.dumps({"state": state, "completed": done,
                "total": total, "errors": errors, "updated": time.time()}).encode())

    async def worker(pw):
        nonlocal done
        scraper = af.Scraper(args, directory)
        scraper.spacer = spacer
        await scraper.start(pw)
        try:
            while not stopped.is_set():
                try:
                    url = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                try:
                    if not robots.allowed(url):
                        errors.append({"url": url, "error": "robots.txt disallows"})
                        continue
                    async with lock:
                        if stopped.is_set():
                            return
                        await throttle.wait_turn(stop)
                    if stopped.is_set():
                        return
                    meta, records = await scraper.scrape_family(url)
                    if not records:
                        raise ValueError("No usable specimen styles captured")
                    slug = af.FAMILY_URL_RE.fullmatch(url).group(1)
                    checkpoint(run, slug, meta, records, directory)
                    done += 1
                    status("running")
                except (af.StopScraping, af.RateLimited) as error:
                    errors.append({"url": url, "error": str(error)})
                    stopped.set()
                except Exception as error:
                    LOG.exception("Family failed")
                    errors.append({"url": url, "error": str(error)})
                finally:
                    queue.task_done()
        finally:
            await scraper.close()

    status("running")
    try:
        async with async_playwright() as pw:
            results = await asyncio.gather(*(worker(pw) for _ in range(min(workers, total))), return_exceptions=True)
            for result in results:
                if isinstance(result, BaseException):
                    errors.append({"error": str(result)})
                    stopped.set()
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
                command = [sys.executable, __file__, "collect-browse", run] if mode == "browse" else [
                    sys.executable, __file__, "collect", run, value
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
        asyncio.run(collect(sys.argv[2], int(sys.argv[3])))
    elif sys.argv[1] == "collect-browse":
        asyncio.run(collect_browse(sys.argv[2], storage))
