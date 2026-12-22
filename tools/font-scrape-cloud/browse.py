"""Collect representative previews from public Adobe Fonts browse pages."""
import asyncio
import io
import json
import logging
import re
import time
import zipfile
from argparse import Namespace
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright
import scrape_adobe_fonts as af

LOG = logging.getLogger(__name__)
CARD = 'a[href^="/fonts/"]:has(af-display-in-font)'
READY = """el => {
  const slot = el.shadowRoot?.querySelector('slot');
  const family = slot?.style.fontFamily.replace(/['"]/g, '').split(',')[0].trim();
  return family && family !== 'adobe-notdef' && [...document.fonts].some(f =>
    f.family.replace(/['"]/g, '') === family && f.status === 'loaded');
}"""


def page_url(number):
    if type(number) is not int or not 1 <= number <= 1000:
        raise ValueError("Page number must be an integer from 1 to 1000")
    return f"https://fonts.adobe.com/fonts?query=_default&page={number}"


def page_key(number):
    page_url(number)
    return f"page-{number:05d}.zip"


async def capture(scraper, number):
    page = scraper.page
    scraper._reset_flags()
    response = await page.goto(page_url(number), wait_until="domcontentloaded", timeout=45000)
    scraper._raise_if_pushed_back()
    if response and response.status != 200:
        raise af.StopScraping(f"Browse page returned HTTP {response.status}")
    await scraper._check_challenge()
    await scraper._decline_consent()
    cards = page.locator(CARD)
    await cards.first.wait_for(state="attached", timeout=20000)
    specimens, skipped, seen = [], [], set()
    for card in await cards.all():
        scraper._raise_if_pushed_back()
        href = await card.get_attribute("href")
        slug = (href or "").split("/")[-1]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) or slug in seen:
            continue
        seen.add(slug)
        specimen = card.locator("af-display-in-font").first
        try:
            await specimen.scroll_into_view_if_needed(timeout=5000)
            handle = await specimen.element_handle()
            await page.wait_for_function(READY, arg=handle, timeout=5000)
            details = await specimen.evaluate("""el => ({
              webid: el.getAttribute('webid'), weight: el.getAttribute('fontweight'),
              style: el.getAttribute('fontstyle'), text: el.textContent.trim()
            })""")
            title = await card.evaluate("""el => {
              const copy = el.cloneNode(true);
              copy.querySelectorAll('af-display-in-font, button, sp-button').forEach(n => n.remove());
              return copy.textContent.trim().replace(/\\s+/g, ' ');
            }""")
            png = await specimen.screenshot(animations="disabled", caret="hide", timeout=5000)
            scraper._raise_if_pushed_back()
            specimens.append(({"slug": slug, "family_label": title, **details}, png))
        except (af.StopScraping, af.RateLimited):
            raise
        except Exception as error:
            scraper._raise_if_pushed_back()
            skipped.append({"slug": slug, "error": str(error)[:250]})
    if not specimens:
        raise ValueError("No verified previews on browse page")
    return specimens, skipped


def archive_page(number, specimens, skipped):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        records = []
        for metadata, png in specimens:
            name = metadata["slug"] + ".png"
            archive.writestr(name, png)
            records.append({**metadata, "image_path": name})
        archive.writestr("page.json", json.dumps({
            "page": number, "url": page_url(number), "records": records, "skipped": skipped
        }))
    return buffer.getvalue()


async def collect_browse(run, storage):
    pages = json.loads(storage(f"{run}/seed.json"))
    if not isinstance(pages, list):
        raise ValueError("Browse seed must be a list of page numbers")
    for number in pages:
        page_url(number)
    completed = set(json.loads(storage(f"{run}/results")))
    pending = [n for n in dict.fromkeys(pages) if page_key(n) not in completed]
    count, errors = 0, []

    def status(state):
        storage(f"{run}/status.json", json.dumps({
            "state": state, "completed": count, "total": len(pending),
            "previously_completed": len(completed), "errors": errors, "updated": time.time()
        }).encode())

    args = Namespace(headed=False, contact="info@digitaldefiance.org", scale=1,
                     font_gap=0.25, allow_recommendations=False)
    scraper = af.Scraper(args, Path("/tmp"))
    throttle = af.Throttle(3, 2, 300, 300)
    stop = asyncio.Event()
    robots = af.Robots("Mozilla/5.0 (compatible; PLATEFontDataset/0.1; +mailto:info@digitaldefiance.org)")
    status("running")
    try:
        async with async_playwright() as pw:
            await scraper.start(pw)
            try:
                for number in pending:
                    if not robots.allowed(page_url(number)):
                        raise af.StopScraping("Browse page disallowed by robots.txt")
                    await throttle.wait_turn(stop)
                    try:
                        specimens, skipped = await capture(scraper, number)
                        storage(f"{run}/results/{page_key(number)}", archive_page(number, specimens, skipped))
                        count += 1
                        status("running")
                    except (af.StopScraping, af.RateLimited):
                        raise
                    except Exception as error:
                        errors.append({"page": number, "error": str(error)[:500]})
                        status("running")
            finally:
                await scraper.close()
    except Exception as error:
        errors.append({"error": str(error)[:500]})
        status("stopped")
        raise
    status("completed_with_errors" if errors else "completed")
