#!/usr/bin/env python3
"""
Polite specimen scraper for fonts.adobe.com (logged out).

For each font family page it sets one custom sample string, waits for the
page's own preview fonts to finish loading, and saves a screenshot of every
style's sample line plus its labels (family, style, foundry, designers).

It never saves font files. It keeps only pixels of text the page renders.

Politeness built in:
  * an honest User-Agent suffix with your contact address
  * robots.txt checked before every page, re-read every few hours
  * one page at a time, an adaptive delay with jitter, and an hourly page cap
  * Typekit preview-font requests spaced out instead of fired in one burst
  * analytics, ad pixels, images and the recommendation carousels blocked,
    so each page costs Adobe only the requests the samples need
  * exponential backoff with jitter on transient errors
  * Retry-After honored on HTTP 429; a second 429 within an hour, any 403 on
    a page, or a challenge page stops the run instead of retrying
  * resumable: progress lives in SQLite, so Ctrl-C and rerun picks up where
    it left off
  * optional active-hours window (for example 0-7 for overnight only)

Usage:
  python scrape_adobe_fonts.py --contact you@example.org --limit 5
  python scrape_adobe_fonts.py --contact you@example.org --hours 0-7
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import email.utils
import gzip
import hashlib
import json
import logging
import random
import re
import signal
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import Error as PWError
from playwright.async_api import TimeoutError as PWTimeout
from playwright.async_api import async_playwright

SITE = "https://fonts.adobe.com"
ROBOTS_URL = SITE + "/robots.txt"
DEFAULT_SITEMAP = "https://assets.fonts.adobe.com/sitemaps/sitemap.xml"
FAMILY_URL_RE = re.compile(r"^https://fonts\.adobe\.com/fonts/([a-z0-9][a-z0-9-]*)/?$")
AGENT_TOKEN = "PLATEFontDataset"
AGENT_VERSION = "0.1"

# Hosts the page needs to draw its samples. Everything else (analytics, ad
# pixels, the Typekit pageview ping, image CDNs) is dropped in the browser.
ALLOWED_HOSTS = {
    "fonts.adobe.com",
    "afwebcdn.fonts.adobe.com",  # app JS and CSS
    "use.typekit.net",           # kit loader and preview-font subsets
    "prod.adobeccstatic.com",    # site header
}
ADOBE_SUFFIXES = (".adobe.com", ".typekit.net", ".adobeccstatic.com")
PREVIEW_FONT_MARK = "use.typekit.net/pf/"

CARD_SEL = "ul.font-variation-list li.font-variation-card"
SAMPLE_SEL = ".font-variation-card__sample-text"
VARIABLE_EDITOR = "af-variable-font-editor"
VARIABLE_PREVIEW = "#variable-font-editor__sample"
VARIABLE_FACE_PICKER = "af-font-property-panel #font-name sp-picker"
VARIABLE_CARD_SEL = "#variable-specimens > div"
VARIABLE_SAMPLE_SEL = ".variable-specimen"

# Layout-only tweak: lets each sample line wrap instead of being clipped and
# faded at the card edge. It changes nothing about the text or the font.
UNCLIP_CSS = f"""
{CARD_SEL} {SAMPLE_SEL} {{ white-space: normal !important; overflow: visible !important;
  height: auto !important; max-height: none !important;
  box-sizing: border-box !important; padding: 24px 32px !important; line-height: 1.8 !important; }}
{CARD_SEL} {SAMPLE_SEL}::after {{ display: none !important; }}
{CARD_SEL} .neue-font-variation-card__sample,
{CARD_SEL} .font-variation-card__container {{ height: auto !important;
  max-height: none !important; overflow: visible !important; }}
{CARD_SEL} button {{ visibility: hidden !important; }}
"""

CHALLENGE_RE = re.compile(
    r"access denied|captcha|verify you are (a )?human|are you a robot|"
    r"unusual traffic|request blocked|too many requests",
    re.I,
)

DEFAULT_TEXT = "ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz 0123456789"

# Reads every style card: its name, the page's internal font id (for example
# "nwzw-n9"), whether its preview font loaded, and which characters of the
# sample the loaded font subsets do not cover (those would draw as boxes).
CARD_INFO_JS = r"""
([cardSel, sampleSel]) => {
  const clean = s => (s || '').replace(/["']/g, '').trim();
  const parseRanges = faces => {
    const out = [];
    for (const f of faces) {
      if (f.status !== 'loaded') continue;
      for (const part of f.unicodeRange.split(',')) {
        const m = part.trim().match(/^U\+([0-9A-F?]+)(?:-([0-9A-F]+))?$/i);
        if (!m) continue;
        if (m[1].includes('?')) {
          out.push([parseInt(m[1].replace(/\?/g, '0'), 16), parseInt(m[1].replace(/\?/g, 'F'), 16)]);
        } else {
          const a = parseInt(m[1], 16);
          out.push([a, m[2] ? parseInt(m[2], 16) : a]);
        }
      }
    }
    return out;
  };
  const allFaces = [...document.fonts];
  return [...document.querySelectorAll(cardSel)].map((li, index) => {
    const d = li.querySelector(sampleSel);
    if (!d) return { index, style: null, css_family: null, text: '', loaded: false, pending: 0, missing: '' };
    const fam = clean(getComputedStyle(d).fontFamily.split(',')[0]);
    const text = d.textContent.trim();
    const faces = allFaces.filter(f => clean(f.family) === fam);
    const ranges = parseRanges(faces);
    const missing = [...new Set(text)].filter(ch => {
      if (/\s/.test(ch)) return false;
      const c = ch.codePointAt(0);
      return !ranges.some(([a, b]) => c >= a && c <= b);
    }).join('');
    return {
      index,
      style: (li.innerText.split('\n')[0] || '').trim(),
      css_family: fam,
      text,
      loaded: faces.some(f => f.status === 'loaded'),
      pending: faces.filter(f => f.status === 'loading').length,
      missing,
    };
  });
}
"""

FAMILY_META_JS = r"""
() => {
  const h2 = document.querySelector('main h2');
  const scope = (h2 && h2.parentElement) || document;
  const h3 = scope.querySelector('h3');
  const designers = h3 ? [...h3.querySelectorAll('a[href*="/designers/"]')].map(a => a.textContent.trim()) : [];
  const foundryA = h3 ? h3.querySelector('a[href*="/foundries/"]') : null;
  return {
    family_name: h2 ? h2.textContent.trim() : null,
    foundry: foundryA ? foundryA.textContent.trim() : null,
    foundry_slug: foundryA ? (foundryA.getAttribute('href') || '').split('/').pop() : null,
    designers,
  };
}
"""

# Shrinks any sample whose longest word runs past the card edge (very wide
# display faces), so nothing gets cut off in the screenshot. Returns the CSS
# font size each card ended up at. Size changes need no new font requests.
FIT_JS = r"""
([cardSel, sampleSel, minSize]) => {
  return [...document.querySelectorAll(cardSel)].map(li => {
    const d = li.querySelector(sampleSel);
    if (!d) return null;
    let size = parseFloat(getComputedStyle(d).fontSize);
    while (d.scrollWidth > d.clientWidth + 1 && size > minSize) {
      size = Math.max(minSize, Math.floor(size * 0.9));
      d.style.setProperty('font-size', size + 'px', 'important');
    }
    return { size, fits: d.scrollWidth <= d.clientWidth + 1 };
  });
}
"""

# Hides floating page chrome (help bubble, sticky header) so it can't land on
# top of a sample in an element screenshot.
HIDE_OVERLAYS_JS = r"""
() => {
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    const pos = getComputedStyle(el).position;
    if (pos === 'fixed' || pos === 'sticky') { el.style.setProperty('visibility', 'hidden', 'important'); n++; }
  }
  return n;
}
"""

SAMPLES_SHOW_TEXT_JS = r"""
([cardSel, sampleSel, text]) => {
  const cards = [...document.querySelectorAll(cardSel)];
  return cards.length > 0 && cards.every(li => {
    const d = li.querySelector(sampleSel);
    return d && d.textContent.trim() === text;
  });
}
"""

# Put the full text in the page's preview before rendering our specimens:
# Adobe may initially serve just the characters in its default preview text.
VARIABLE_SET_TEXT_JS = r"""
(editor, text) => {
  const sample = editor.querySelector("#variable-font-editor__sample");
  if (sample.textContent.trim() === text) return;
  sample.textContent = text;
  editor.dispatchEvent(new InputEvent('input', {
    bubbles: true, composed: true, data: text, inputType: 'insertText',
  }));
}
"""

VARIABLE_FACE_READY_JS = r"""
([editorSel, previewSel, name]) => {
  const editor = document.querySelector(editorSel);
  const panel = editor.shadowRoot?.querySelector("af-font-property-panel");
  const preview = editor.querySelector(previewSel);
  return panel?.currentFontName === name && preview
    && getComputedStyle(preview).fontVariationSettings !== "normal";
}
"""

# The public editor already loaded the preview face. Render its named presets
# in isolated specimen elements so they have the same text and sizing as cards.
VARIABLE_SPECIMENS_JS = r"""
([editorSel, text, size]) => {
  const editor = document.querySelector(editorSel);
  const preview = editor.querySelector("#variable-font-editor__sample");
  const panel = editor.shadowRoot?.querySelector("af-font-property-panel");
  if (!preview || !panel) return [];
  const style = getComputedStyle(preview);
  const family = style.fontFamily;
  const featureSettings = style.fontFeatureSettings;
  const axisEntries = [...style.fontVariationSettings.matchAll(
    /["']([A-Za-z0-9]{4})["']\s+(-?\d+(?:\.\d+)?)/g
  )];
  if (!axisEntries.length) return [];

  const axes = panel.axes || [];
  const defaults = Object.fromEntries(axisEntries.map(([, tag, value]) => [tag, Number(value)]));
  for (const axis of axes) defaults[axis.tag] = axis.value;
  const presets = [];
  const seen = new Set();
  const add = (name, coordinates) => {
    const values = Object.fromEntries(Object.keys(defaults).sort().map(tag => [
      tag, Number(coordinates[tag] ?? defaults[tag]),
    ]));
    if (!Object.values(values).every(Number.isFinite)) return;
    const key = JSON.stringify(values);
    if (seen.has(key)) return;
    seen.add(key);
    presets.push({name, values});
  };
  for (const preset of panel.instances || []) {
    if (preset.instanceName && preset.coordinates) add(preset.instanceName, preset.coordinates);
  }
  const hasNamedPresets = presets.length > 0;
  add("Default", defaults);
  if (!hasNamedPresets) {
    for (const axis of axes) {
      if (Number.isFinite(axis.min)) add(`${axis.name} ${axis.min}`, {[axis.tag]: axis.min});
      if (Number.isFinite(axis.max)) add(`${axis.name} ${axis.max}`, {[axis.tag]: axis.max});
    }
  }

  const list = document.createElement("section");
  list.id = "variable-specimens";
  list.style.cssText = "width: min(1120px, 100%); margin-inline: auto; background: white; color: black";
  for (const {name, values} of presets) {
    const card = document.createElement("div");
    const title = document.createElement("div");
    title.textContent = name;
    const sample = document.createElement("div");
    sample.className = "variable-specimen";
    sample.style.cssText = "box-sizing: border-box; padding: 24px 32px; line-height: 1.8; white-space: normal; text-align: start";
    sample.style.fontFamily = family;
    sample.style.fontFeatureSettings = featureSettings;
    sample.style.fontSize = `${size}px`;
    sample.style.fontVariationSettings = Object.entries(values)
      .map(([tag, value]) => `"${tag}" ${value}`).join(", ");
    sample.dir = style.direction;
    sample.textContent = text;
    card.append(title, sample);
    list.append(card);
  }
  document.body.prepend(list);
  return presets.map(preset => preset.values);
}
"""


log = logging.getLogger("adobe-fonts")


# ---------------------------------------------------------------- errors

class StopScraping(Exception):
    """The site is pushing back. End the run; do not retry around it."""


class RateLimited(Exception):
    def __init__(self, retry_after: float | None):
        super().__init__(f"HTTP 429 (Retry-After: {retry_after})")
        self.retry_after = retry_after


class Transient(Exception):
    """Worth retrying later with backoff."""


class NoStyleCards(Exception):
    """A variable-font page with an unsupported preview layout."""


class Gone(Exception):
    """The page no longer exists."""


# ---------------------------------------------------------------- helpers

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def present_char_count(text: str, missing: str) -> int:
    """Count distinct non-whitespace sample characters covered by the font."""
    required = {ch for ch in text if not ch.isspace()}
    absent = set(missing or "")
    return len(required - absent)


def parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def http_get(url: str, user_agent: str, timeout: float = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    for _ in range(2):  # a .gz sitemap may also be sent with gzip encoding
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
    return data


def load_family_urls(sitemap_url: str, user_agent: str, cache: Path, refresh: bool) -> list[str]:
    """Family page URLs from the sitemap, cached so reruns don't refetch it."""
    if cache.exists() and not refresh:
        urls = [u for u in cache.read_text().split() if u]
        log.info("Using %d cached family URLs from %s", len(urls), cache)
        return urls
    urls: set[str] = set()
    seen: set[str] = set()
    queue = [sitemap_url]
    while queue:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        log.info("Reading sitemap %s", sm)
        root = ET.fromstring(http_get(sm, user_agent))
        locs = [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]
        if root.tag.endswith("sitemapindex"):
            queue.extend(locs)
            time.sleep(2.0)  # be gentle between sitemap files too
        else:
            for u in locs:
                if FAMILY_URL_RE.match(u):
                    urls.add(u.rstrip("/"))
    ordered = sorted(urls)
    cache.write_text("\n".join(ordered) + "\n")
    log.info("Found %d family URLs", len(ordered))
    return ordered


class Robots:
    """robots.txt for fonts.adobe.com, re-read every few hours."""

    def __init__(self, user_agent: str, refresh_hours: float = 6.0):
        self.user_agent = user_agent
        self.refresh_s = refresh_hours * 3600
        self.parser: urllib.robotparser.RobotFileParser | None = None
        self.fetched_at = 0.0

    def _refresh(self) -> None:
        try:
            text = http_get(ROBOTS_URL, self.user_agent).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise StopScraping(f"robots.txt answered HTTP {e.code}; the site is refusing this agent")
            if e.code >= 500:
                if self.parser:
                    log.warning("robots.txt HTTP %s; keeping the previous copy", e.code)
                    self.fetched_at = time.time()
                    return
                raise Transient(f"robots.txt HTTP {e.code}")
            text = ""  # a 404 means no restrictions, by convention
        except (urllib.error.URLError, TimeoutError) as e:
            if self.parser:
                log.warning("robots.txt unreachable (%s); keeping the previous copy", e)
                self.fetched_at = time.time()
                return
            raise Transient(f"robots.txt unreachable: {e}")
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(text.splitlines())
        parser.modified()  # older Pythons refuse every URL until this is set
        self.parser = parser
        self.fetched_at = time.time()

    def allowed(self, url: str) -> bool:
        if self.parser is None or time.time() - self.fetched_at > self.refresh_s:
            self._refresh()
        return self.parser.can_fetch(AGENT_TOKEN, url)


class Throttle:
    """Adaptive delay between page loads, plus an hourly cap.

    Successes ease the delay back toward the floor; failures double it.
    """

    def __init__(self, min_delay: float, jitter: float, max_delay: float, per_hour: int):
        self.min_delay = min_delay
        self.jitter = jitter
        self.max_delay = max_delay
        self.per_hour = per_hour
        self.delay = min_delay
        self.recent: deque[float] = deque()

    def success(self) -> None:
        self.delay = max(self.min_delay, self.delay * 0.9)

    def failure(self, factor: float = 2.0) -> None:
        self.delay = min(self.max_delay, self.delay * factor)

    async def wait_turn(self, stop: asyncio.Event) -> None:
        now = time.time()
        while self.recent and now - self.recent[0] > 3600:
            self.recent.popleft()
        if len(self.recent) >= self.per_hour:
            pause = self.recent[0] + 3600 - now + 1
            log.info("Hourly cap of %d pages reached; pausing %.0f s", self.per_hour, pause)
            await sleep_or_stop(pause, stop)
        await sleep_or_stop(self.delay + random.uniform(0, self.jitter), stop)
        self.recent.append(time.time())


class Spacer:
    """Keeps a minimum gap between preview-font requests."""

    def __init__(self, gap: float):
        self.gap = gap
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def wait(self) -> None:
        async with self._lock:
            pause = self._last + self.gap - time.monotonic()
            if pause > 0:
                await asyncio.sleep(pause)
            self._last = time.monotonic()


class ActiveHours:
    """Optional local-time window such as "0-7" (midnight to 7 am) or "22-6"."""

    def __init__(self, spec: str | None):
        self.window = None
        if spec:
            m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", spec)
            if not m or not all(0 <= int(x) <= 24 for x in m.groups()):
                raise SystemExit(f"--hours must look like 0-7 or 22-6, got {spec!r}")
            self.window = (int(m.group(1)) % 24, int(m.group(2)) % 24)

    def inside(self, when: datetime) -> bool:
        if not self.window:
            return True
        start, end = self.window
        h = when.hour
        return start <= h < end if start < end else (h >= start or h < end)

    async def wait(self, stop: asyncio.Event) -> None:
        announced = False
        while not stop.is_set() and not self.inside(datetime.now()):
            if not announced:
                log.info("Outside active hours %s; waiting", self.window)
                announced = True
            now = datetime.now()
            next_hour = (now + timedelta(hours=1)).replace(minute=0, second=5, microsecond=0)
            await sleep_or_stop(min(600, (next_hour - now).total_seconds()), stop)


async def robots_allows(robots: Robots, url: str, stop: asyncio.Event) -> bool:
    """robots.txt check that waits out a short outage instead of guessing."""
    for attempt in range(3):
        try:
            return robots.allowed(url)
        except Transient as e:
            log.warning("Can't read robots.txt (%s); waiting 5 minutes", e)
            await sleep_or_stop(300, stop)
            if stop.is_set():
                return False
    raise StopScraping("robots.txt unavailable for 15 minutes")


async def sleep_or_stop(seconds: float, stop: asyncio.Event) -> None:
    try:
        await asyncio.wait_for(stop.wait(), timeout=max(0.0, seconds))
    except asyncio.TimeoutError:
        pass


# ---------------------------------------------------------------- storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS families(
  url TEXT PRIMARY KEY,
  slug TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  family_name TEXT,
  foundry TEXT,
  foundry_slug TEXT,
  designers TEXT,
  style_count INTEGER,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS styles(
  slug TEXT NOT NULL,
  css_family TEXT NOT NULL,
  family_name TEXT,
  style_name TEXT,
  foundry TEXT,
  designers TEXT,
  image_path TEXT,
  sample_text TEXT,
  missing_chars TEXT,
  size_px INTEGER,
  scale REAL,
  scraped_at TEXT,
  PRIMARY KEY (slug, css_family)
);
CREATE TABLE IF NOT EXISTS specimens(
  slug TEXT NOT NULL,
  css_family TEXT NOT NULL,
  specimen_set TEXT NOT NULL,
  image_path TEXT NOT NULL,
  sample_text TEXT,
  missing_chars TEXT,
  size_px INTEGER,
  scale REAL,
  scraped_at TEXT,
  PRIMARY KEY (slug, css_family, specimen_set)
);
"""


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(styles)")}
        if "axes" not in columns:
            self.db.execute("ALTER TABLE styles ADD COLUMN axes TEXT")
        # One-time recovery for the first variable-font capture, which could
        # miss disjoint faces or mark families done from a partial preview.
        if self.db.execute("PRAGMA user_version").fetchone()[0] == 0:
            with self.db:
                recovered = self.db.execute("""
                    UPDATE families SET status='pending'
                    WHERE status='done' AND (
                        (slug LIKE '%variable%' AND style_count=0)
                        OR EXISTS (SELECT 1 FROM styles
                                   WHERE styles.slug=families.slug AND axes IS NOT NULL)
                    )
                """).rowcount
                self.db.execute("PRAGMA user_version=1")
            if recovered:
                log.info("Scheduled %d previously visited variable families for coverage recovery", recovered)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 2:
            with self.db:
                self.db.execute("""
                    INSERT OR IGNORE INTO specimens
                    SELECT slug, css_family, 'latin', image_path, sample_text,
                           missing_chars, size_px, scale, scraped_at
                    FROM styles WHERE image_path IS NOT NULL
                """)
                self.db.execute("PRAGMA user_version=2")
        self.db.commit()

    def add_urls(self, urls: list[str]) -> None:
        rows = [(u, FAMILY_URL_RE.match(u).group(1)) for u in urls]
        self.db.executemany("INSERT OR IGNORE INTO families(url, slug) VALUES (?, ?)", rows)
        self.db.commit()

    def todo(self, retry_failed: bool, limit: int | None, only: list[str] | None = None) -> list[str]:
        if only:
            marks = ",".join("?" * len(only))
            return [r[0] for r in self.db.execute(
                f"SELECT url FROM families WHERE slug IN ({marks}) ORDER BY url", only)]
        statuses = ("pending", "failed") if retry_failed else ("pending",)
        marks = ",".join("?" * len(statuses))
        sql = f"""
            SELECT url FROM families
            WHERE status IN ({marks})
               OR status = 'skipped_variable'
               OR (
                   status = 'failed'
                   AND slug LIKE '%variable%'
                   AND last_error IN (
                       'Transient: no style cards appeared',
                       'NoStyleCards: no style cards appeared (variable-font page layout)'
                   )
               )
            ORDER BY url
        """
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [r[0] for r in self.db.execute(sql, statuses)]

    def counts(self) -> dict[str, int]:
        return dict(self.db.execute("SELECT status, COUNT(*) FROM families GROUP BY status"))

    def mark(self, url: str, status: str, error: str | None = None, bump: bool = False) -> None:
        self.db.execute(
            "UPDATE families SET status=?, last_error=?, attempts=attempts+?, updated_at=? WHERE url=?",
            (status, error, 1 if bump else 0, now_iso(), url),
        )
        self.db.commit()

    def save_family(self, url: str, meta: dict, records: list[dict]) -> None:
        designers = json.dumps(meta.get("designers") or [])
        with self.db:
            for r in records:
                self.db.execute(
                    "INSERT OR REPLACE INTO styles (slug, css_family, family_name, style_name, "
                    "foundry, designers, image_path, sample_text, missing_chars, size_px, scale, "
                    "scraped_at, axes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r["slug"], r["css_family"], meta.get("family_name"), r["style"],
                     meta.get("foundry"), designers, r["image_path"], r["text"],
                     r["missing"], r["size_px"], r["scale"], now_iso(), r.get("axes")),
                )
                self.save_specimen(r, "latin")
            self.db.execute(
                "UPDATE families SET status='done', last_error=NULL, attempts=attempts+1, family_name=?, "
                "foundry=?, foundry_slug=?, designers=?, style_count=?, updated_at=? WHERE url=?",
                (meta.get("family_name"), meta.get("foundry"), meta.get("foundry_slug"),
                 designers, len(records), now_iso(), url),
            )

    def save_specimen(self, record: dict, specimen_set: str) -> None:
        """Save a specimen for an existing style without replacing its Latin image."""
        self.db.execute(
            "INSERT OR REPLACE INTO specimens VALUES (?,?,?,?,?,?,?,?,?)",
            (record["slug"], record["css_family"], specimen_set, record["image_path"],
             record["text"], record["missing"], record["size_px"], record["scale"], now_iso()),
        )

    def export_specimens(self, out_dir: Path) -> None:
        cur = self.db.execute("""
            SELECT s.slug, s.css_family, s.family_name, s.style_name, s.foundry,
                   s.designers, p.image_path, p.sample_text, p.missing_chars,
                   p.size_px, p.scale, p.scraped_at, s.axes, p.specimen_set
            FROM specimens p JOIN styles s
            ON s.slug=p.slug AND s.css_family=p.css_family
            ORDER BY s.slug, s.css_family, p.specimen_set
        """)
        cols = [c[0] for c in cur.description]
        with open(out_dir / "specimens.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(cols)
            writer.writerows(cur)

    def export(self, out_dir: Path) -> None:
        cur = self.db.execute(
            "SELECT slug, css_family, family_name, style_name, foundry, designers, image_path, "
            "sample_text, missing_chars, size_px, scale, scraped_at, axes FROM styles ORDER BY slug, style_name"
        )
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        with open(out_dir / "labels.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        with open(out_dir / "labels.jsonl", "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(dict(zip(cols, row)), ensure_ascii=False) + "\n")
        log.info("Exported %d labeled samples to labels.csv and labels.jsonl", len(rows))
        self.export_specimens(out_dir)


# ---------------------------------------------------------------- scraper

class Scraper:
    def __init__(self, args: argparse.Namespace, out_dir: Path):
        self.args = args
        self.out_dir = out_dir
        self.images = out_dir / "images"
        self.spacer = Spacer(args.font_gap)
        self.page = None
        self.context = None
        self._reset_flags()
        self.pending_fonts = 0
        self.last_font_event = time.monotonic()

    # -- page event bookkeeping

    def _reset_flags(self) -> None:
        self.rate_limited = False
        self.retry_after: float | None = None
        self.page_forbidden = False
        self.sub_errors = 0

    def _on_response(self, resp) -> None:
        try:
            host = urlsplit(resp.url).hostname or ""
            if not (host in ALLOWED_HOSTS or host.endswith(ADOBE_SUFFIXES)):
                return
            status = resp.status
            if status == 429:
                self.rate_limited = True
                ra = parse_retry_after(resp.headers.get("retry-after"))
                if ra is not None:
                    self.retry_after = max(self.retry_after or 0.0, ra)
            elif status == 403 and resp.request.resource_type == "document":
                self.page_forbidden = True
            elif status >= 400:
                self.sub_errors += 1
        except Exception:  # never let bookkeeping break the page
            pass

    def _on_request(self, req) -> None:
        if PREVIEW_FONT_MARK in req.url:
            self.pending_fonts += 1
            self.last_font_event = time.monotonic()

    def _on_request_done(self, req) -> None:
        if PREVIEW_FONT_MARK in req.url:
            self.pending_fonts = max(0, self.pending_fonts - 1)
            self.last_font_event = time.monotonic()

    async def _route(self, route) -> None:
        req = route.request
        url = req.url
        host = urlsplit(url).hostname or ""
        try:
            if host not in ALLOWED_HOSTS or req.resource_type in ("image", "media"):
                await route.abort()
                return
            if not self.args.allow_recommendations and "/font_recommendations/" in url:
                await route.abort()
                return
            if PREVIEW_FONT_MARK in url:
                await self.spacer.wait()
            await route.continue_()
        except PWError:
            pass  # the page moved on; the request no longer matters

    # -- lifecycle

    async def start(self, pw) -> None:
        browser = await pw.chromium.launch(headless=not self.args.headed)
        probe = await browser.new_context()
        base_ua = await (await probe.new_page()).evaluate("navigator.userAgent")
        await probe.close()
        self.user_agent = f"{base_ua} {AGENT_TOKEN}/{AGENT_VERSION} (+mailto:{self.args.contact})"
        self.context = await browser.new_context(
            user_agent=self.user_agent,
            viewport={"width": 1280, "height": 1600},
            device_scale_factor=self.args.scale,
            locale="en-US",
        )
        await self.context.route("**/*", self._route)
        self.page = await self.context.new_page()
        self.page.on("response", self._on_response)
        self.page.on("request", self._on_request)
        self.page.on("requestfinished", self._on_request_done)
        self.page.on("requestfailed", self._on_request_done)
        self.browser = browser
        log.info("User-Agent: %s", self.user_agent)

    async def close(self) -> None:
        try:
            await self.browser.close()
        except Exception:
            pass

    # -- checks

    def _raise_if_pushed_back(self) -> None:
        if self.page_forbidden:
            raise StopScraping("HTTP 403 on a page")
        if self.rate_limited:
            raise RateLimited(self.retry_after)

    async def _check_challenge(self) -> None:
        try:
            title = await self.page.title()
            body = await self.page.evaluate(
                "() => (document.body && document.body.innerText || '').slice(0, 3000)")
            has_preview = await self.page.locator(f"{CARD_SEL}, {VARIABLE_EDITOR}").count() > 0
            captcha_frames = await self.page.locator(
                'iframe[src*="captcha" i], iframe[title*="challenge" i]').count()
        except PWError:
            return
        if captcha_frames:
            raise StopScraping("a CAPTCHA appeared")
        if CHALLENGE_RE.search(title) or (not has_preview and CHALLENGE_RE.search(body)):
            raise StopScraping(f"challenge or denial page (title {title!r})")

    async def _decline_consent(self) -> None:
        btn = self.page.get_by_role(
            "button", name=re.compile(r"reject all|decline|only necessary|necessary only|refuse", re.I))
        try:
            if await btn.count() and await btn.first.is_visible():
                await btn.first.click(timeout=3000)
                log.info("Declined optional cookies")
        except PWError:
            pass

    async def _ensure_sample_settings(self) -> None:
        text, size = self.args.text, self.args.size
        box = self.page.get_by_role("textbox", name="Sample Text")
        if (await box.input_value()).strip() != text:
            await box.fill(text)
            await box.press("Enter")
            log.info("Set sample text")
        slider = self.page.get_by_role("slider", name="Text Size")
        current = int(float(await slider.input_value()))
        if current != size:
            await slider.focus()
            key = "ArrowRight" if size > current else "ArrowLeft"
            for _ in range(abs(size - current)):
                await slider.press(key)
            log.info("Set text size %d -> %d", current, size)

    async def _wait_for_fonts_quiet(self, quiet: float = 2.0, timeout: float = 60.0) -> bool:
        start = time.monotonic()
        while True:
            idle = time.monotonic() - self.last_font_event
            if self.pending_fonts == 0 and idle >= quiet:
                return True
            if time.monotonic() - start > timeout:
                return False
            await asyncio.sleep(0.25)

    # -- one family

    async def scrape_family(self, url: str) -> tuple[dict, list[dict]]:
        self._reset_flags()
        self.pending_fonts = 0
        slug = FAMILY_URL_RE.match(url).group(1)
        page = self.page
        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except PWTimeout:
            raise Transient("page load timed out")
        status = resp.status if resp else None
        self._raise_if_pushed_back()
        if status == 403:
            raise StopScraping("HTTP 403 on a page")
        if status in (404, 410):
            raise Gone(f"HTTP {status}")
        if status and status >= 500:
            raise Transient(f"HTTP {status}")
        await self._check_challenge()
        await self._decline_consent()

        if await page.locator(VARIABLE_EDITOR).count():
            records = await self._scrape_variable_family(slug)
            meta = await page.evaluate(FAMILY_META_JS)
        else:
            try:
                await page.locator(CARD_SEL).first.wait_for(state="visible", timeout=25000)
            except PWTimeout:
                self._raise_if_pushed_back()
                await self._check_challenge()
                if "variable" in page.url:
                    raise NoStyleCards("variable-font editor did not appear")
                raise Transient("no style cards appeared")

            await self._ensure_sample_settings()
            await page.add_style_tag(content=UNCLIP_CSS)
            try:
                await page.wait_for_function(
                    SAMPLES_SHOW_TEXT_JS, arg=[CARD_SEL, SAMPLE_SEL, self.args.text], timeout=15000)
            except PWTimeout:
                raise Transient("sample text did not update")

            meta = await page.evaluate(FAMILY_META_JS)
            records = await self._capture_specimens(slug, CARD_SEL, SAMPLE_SEL)

        self._raise_if_pushed_back()
        if self.sub_errors > 5:
            log.warning("%s: %d sub-requests failed", slug, self.sub_errors)
        return meta, records

    async def _scrape_variable_family(self, slug: str) -> list[dict]:
        page = self.page
        editor = page.locator(f"{VARIABLE_EDITOR}[loaded]")
        try:
            await editor.wait_for(state="visible", timeout=25000)
        except PWTimeout:
            self._raise_if_pushed_back()
            await self._check_challenge()
            raise Transient("variable-font preview did not load")

        picker = editor.locator(VARIABLE_FACE_PICKER)
        choices = await picker.locator("sp-menu-item").evaluate_all(
            "items => items.map(item => [item.value, item.textContent.trim()])")
        original = await picker.evaluate("el => el.value") if choices else None
        # The currently selected face is already loaded, so capture it first.
        choices.sort(key=lambda choice: choice[0] != original)
        records = []
        for value, name in choices or [(None, None)]:
            if value is not None and value != original:
                await picker.evaluate(
                    """(el, value) => {
                        el.value = value;
                        el.dispatchEvent(new Event("change", {bubbles: true, composed: true}));
                    }""", value)
                await page.wait_for_function(
                    VARIABLE_FACE_READY_JS, arg=[VARIABLE_EDITOR, VARIABLE_PREVIEW, name], timeout=12000)
            await editor.evaluate(VARIABLE_SET_TEXT_JS, self.args.text)
            axis_values = await page.evaluate(
                VARIABLE_SPECIMENS_JS, [VARIABLE_EDITOR, self.args.text, self.args.size])
            if not axis_values:
                raise NoStyleCards("variable-font editor provided no axis settings")
            records.extend(
                await self._capture_specimens(slug, VARIABLE_CARD_SEL, VARIABLE_SAMPLE_SEL, axis_values))
            await page.locator("#variable-specimens").evaluate("el => el.remove()")
        return records

    async def _capture_specimens(
        self, slug: str, card_sel: str, sample_sel: str, axis_values: list[dict] | None = None,
    ) -> list[dict]:
        page = self.page
        self.last_font_event = time.monotonic()  # wait at least one quiet period from here
        quiet = await self._wait_for_fonts_quiet(timeout=self.args.font_timeout)
        if not quiet:
            log.warning("%s: preview fonts still loading after %ss", slug, self.args.font_timeout)
        self._raise_if_pushed_back()

        # Let fonts that just arrived become usable before reading coverage.
        try:
            await page.wait_for_function(
                f"(a) => ({CARD_INFO_JS})(a).every(c => c.pending === 0)",
                arg=[card_sel, sample_sel], timeout=5000)
        except PWTimeout:
            pass

        if getattr(self.args, "single_line", False):
            await page.evaluate("""([cards, sample]) => {
              for (const card of document.querySelectorAll(cards)) {
                const el = card.querySelector(sample);
                if (el) el.style.setProperty('white-space', 'nowrap', 'important');
              }
            }""", [card_sel, sample_sel])
        fits = await page.evaluate(FIT_JS, [card_sel, sample_sel, 20])
        await page.evaluate(HIDE_OVERLAYS_JS)
        infos = await page.evaluate(CARD_INFO_JS, [card_sel, sample_sel])
        if axis_values and not any(info["loaded"] for info in infos):
            raise Transient("variable-font specimen face did not load")
        cards = page.locator(card_sel)
        family_dir = self.images / slug
        family_dir.mkdir(parents=True, exist_ok=True)
        records = []
        for info in infos:
            fit = fits[info["index"]] if info["index"] < len(fits) else None
            if fit and not fit["fits"]:
                log.info("%s: skipped %r (too wide even at 20px)", slug, info.get("style"))
                continue
            if not info["css_family"] or not info["loaded"]:
                log.warning("%s: skipped %r (preview font did not load)", slug, info.get("style"))
                continue
            if info["missing"]:
                if not self.args.keep_incomplete:
                    log.info("%s: skipped %r (font lacks %r)", slug, info["style"], info["missing"])
                    continue
                min_present = getattr(self.args, "min_present", 0)
                present = present_char_count(info["text"], info["missing"])
                if min_present and present < min_present:
                    log.info("%s: skipped %r (only %d sample chars present; min %d)",
                             slug, info["style"], present, min_present)
                    continue
            style_key = info["css_family"]
            axes = None
            if axis_values:
                axes = json.dumps(axis_values[info["index"]], sort_keys=True, separators=(",", ":"))
                # All coordinates share a face, so give each a stable dataset key.
                digest = hashlib.sha256(axes.encode()).hexdigest()[:12]
                style_key = f"{style_key}-{digest}"
            path = family_dir / f"{style_key}.png"
            sample = cards.nth(info["index"]).locator(sample_sel)
            await sample.screenshot(path=str(path), animations="disabled", caret="hide", timeout=15000)
            records.append({
                "slug": slug,
                "css_family": style_key,
                "axes": axes,
                "style": info["style"],
                "text": info["text"],
                "missing": info["missing"],
                "image_path": str(path.relative_to(self.out_dir)),
                "size_px": fit["size"] if fit else self.args.size,
                "scale": self.args.scale,
            })
        return records


# ---------------------------------------------------------------- main loop

async def run(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "images").mkdir(exist_ok=True)
    file_log = logging.FileHandler(out_dir / "scrape.log", encoding="utf-8")
    file_log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(file_log)

    plain_ua = f"Mozilla/5.0 (compatible; {AGENT_TOKEN}/{AGENT_VERSION}; +mailto:{args.contact})"
    store = Store(out_dir / "progress.sqlite")
    urls = load_family_urls(args.sitemap, plain_ua, out_dir / "family_urls.txt", args.refresh_sitemap)
    store.add_urls(urls)
    only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
    todo = store.todo(args.retry_failed, args.limit, only)
    log.info("Progress so far: %s; %d families to do this run", store.counts(), len(todo))

    robots = Robots(plain_ua)
    if args.dry_run:
        blocked = [u for u in todo if not robots.allowed(u)]
        log.info("Dry run: %d allowed, %d disallowed by robots.txt", len(todo) - len(blocked), len(blocked))
        return 0
    if not todo:
        store.export(out_dir)
        return 0

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    def request_stop() -> None:
        if stop.is_set():
            log.warning("Second interrupt: exiting now")
            raise SystemExit(130)
        log.info("Stopping after the current family (Ctrl-C again to quit now)")
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except (NotImplementedError, RuntimeError):
            pass

    throttle = Throttle(args.min_delay, args.jitter, args.max_delay, args.max_per_hour)
    hours = ActiveHours(args.hours)
    strikes: deque[float] = deque()
    exit_code = 0

    async with async_playwright() as pw:
        scraper = Scraper(args, out_dir)
        await scraper.start(pw)
        try:
            for n, url in enumerate(todo, 1):
                if stop.is_set():
                    break
                await hours.wait(stop)
                if stop.is_set():
                    break
                if not await robots_allows(robots, url, stop):
                    if stop.is_set():
                        break
                    store.mark(url, "robots_disallowed")
                    log.info("[%d/%d] robots.txt disallows %s; skipped", n, len(todo), url)
                    continue
                await throttle.wait_turn(stop)
                if stop.is_set():
                    break

                attempt = 0
                while True:
                    attempt += 1
                    try:
                        meta, records = await scraper.scrape_family(url)
                        store.save_family(url, meta, records)
                        throttle.success()
                        log.info("[%d/%d] %s: %d styles saved (next delay ~%.1fs)",
                                 n, len(todo), meta.get("family_name") or url, len(records), throttle.delay)
                        break
                    except NoStyleCards as e:
                        # Not rate limiting: record it for a later look, keep the pace.
                        store.mark(url, "failed", f"NoStyleCards: {e}"[:500], bump=True)
                        log.warning("[%d/%d] %s: %s; recorded as failed, not retried now",
                                    n, len(todo), url, e)
                        break
                    except Gone as e:
                        store.mark(url, "gone", str(e), bump=True)
                        log.info("[%d/%d] %s is gone (%s)", n, len(todo), url, e)
                        break
                    except RateLimited as e:
                        now = time.time()
                        strikes.append(now)
                        while strikes and now - strikes[0] > 3600:
                            strikes.popleft()
                        if len(strikes) >= 2:
                            raise StopScraping("rate limited twice within an hour")
                        pause = max(60.0, e.retry_after if e.retry_after is not None else 900.0)
                        throttle.failure(4.0)
                        log.warning("Rate limited on %s; waiting %.0f s, then slowing to ~%.0f s per page",
                                    url, pause, throttle.delay)
                        store.mark(url, "pending", str(e), bump=True)
                        await sleep_or_stop(pause, stop)
                        if stop.is_set():
                            break
                    except (Transient, PWTimeout, PWError) as e:
                        throttle.failure()
                        if attempt >= args.max_attempts:
                            store.mark(url, "failed", f"{type(e).__name__}: {e}"[:500], bump=True)
                            log.warning("[%d/%d] %s failed after %d attempts: %s",
                                        n, len(todo), url, attempt, e)
                            break
                        cap = args.backoff_base * (2 ** (attempt - 1))
                        pause = random.uniform(cap / 2, cap)  # exponential backoff, jittered
                        log.info("%s: %s; retry %d in %.0f s", url, e, attempt + 1, pause)
                        await sleep_or_stop(pause, stop)
                        if stop.is_set():
                            break
        except StopScraping as e:
            log.error("STOPPED: %s", e)
            log.error("Adobe is pushing back. Don't retry from another network or disguise the "
                      "scraper. Wait a day and rerun slower (raise --min-delay), or ask them.")
            exit_code = 2
        finally:
            await scraper.close()

    store.export(out_dir)
    log.info("Done for now: %s", store.counts())
    return exit_code


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--contact", required=True,
                    help="email address added to the User-Agent so Adobe can reach you")
    ap.add_argument("--out", default="adobe_fonts_dataset", help="output folder (default: %(default)s)")
    ap.add_argument("--text", default=DEFAULT_TEXT, help="sample string rendered for every style")
    ap.add_argument("--size", type=int, default=48, help="sample size in CSS px, 14-120 (default: %(default)s)")
    ap.add_argument("--scale", type=float, default=2.0,
                    help="device pixel ratio for screenshots; 2 doubles resolution (default: %(default)s)")
    ap.add_argument("--min-delay", type=float, default=6.0,
                    help="minimum seconds between page loads (default: %(default)s)")
    ap.add_argument("--jitter", type=float, default=4.0,
                    help="extra random seconds added to each delay (default: %(default)s)")
    ap.add_argument("--max-delay", type=float, default=300.0,
                    help="ceiling for the adaptive delay (default: %(default)s)")
    ap.add_argument("--max-per-hour", type=int, default=300,
                    help="hard cap on family pages per hour (default: %(default)s)")
    ap.add_argument("--font-gap", type=float, default=0.25,
                    help="minimum seconds between preview-font requests (default: %(default)s)")
    ap.add_argument("--font-timeout", type=float, default=60.0,
                    help="seconds to wait for a page's preview fonts (default: %(default)s)")
    ap.add_argument("--max-attempts", type=int, default=3,
                    help="tries per family before marking it failed (default: %(default)s)")
    ap.add_argument("--backoff-base", type=float, default=30.0,
                    help="first retry backoff in seconds; doubles each attempt (default: %(default)s)")
    ap.add_argument("--hours", help="only run inside this local-time window, e.g. 0-7 or 22-6")
    ap.add_argument("--limit", type=int, help="stop after this many families (good for a test run)")
    ap.add_argument("--retry-failed", action="store_true", help="also retry families marked failed")
    ap.add_argument("--only", help="comma-separated family slugs to (re)do, e.g. posh,acumin")
    ap.add_argument("--keep-incomplete", action="store_true",
                    help="keep styles whose font lacks some sample characters (they draw as boxes)")
    ap.add_argument("--allow-recommendations", action="store_true",
                    help="let the 'fonts like this' carousels load (more requests; only if pages break)")
    ap.add_argument("--sitemap", default=DEFAULT_SITEMAP, help="sitemap URL (default: %(default)s)")
    ap.add_argument("--refresh-sitemap", action="store_true", help="re-read the sitemap instead of the cache")
    ap.add_argument("--dry-run", action="store_true", help="list work and check robots.txt; no browser")
    ap.add_argument("--headed", action="store_true", help="show the browser window")
    args = ap.parse_args()
    if not 14 <= args.size <= 120:
        ap.error("--size must be between 14 and 120 (the site's slider range)")
    if "@" not in args.contact:
        ap.error("--contact should be an email address")
    if args.min_delay < 3:
        ap.error("--min-delay below 3 seconds isn't polite; keep it at 3 or more")
    return args


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    args = parse_args()
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
