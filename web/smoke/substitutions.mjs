// Run after building the shell. Serve the static build through Playwright routes.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const dist = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../dist");
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".webp": "image/webp" };
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await context.route("http://plate.test/**", async route => {
    const pathname = new URL(route.request().url()).pathname;
    const file = path.join(dist, pathname === "/" ? "index.html" : pathname);
    try {
      await route.fulfill({ body: await fs.readFile(file), contentType: types[path.extname(file)] ?? "application/octet-stream" });
    } catch {
      await route.fulfill({ status: 404 });
    }
  });
  await page.goto("http://plate.test/substitutions.html?font=Aladin");
  await page.locator(".card").first().waitFor();
  assert.match(await page.locator("#status").innerText(), /Aladin/);
  const first = await page.locator(".card h2").first().innerText();
  await page.getByRole("button", { name: "Changed text" }).click();
  assert.equal(await page.getByRole("button", { name: "Changed text" }).getAttribute("aria-pressed"), "true");
  await page.getByRole("button", { name: "Next font" }).click();
  assert.doesNotMatch(await page.locator("#status").innerText(), /Aladin/);
  await page.getByRole("button", { name: "Previous font" }).click();
  assert.equal(await page.locator(".card h2").first().innerText(), first);
  await page.getByRole("button", { name: "Use in PLATE" }).first().click();
  await page.waitForURL("**/?substitute=**");
  assert.equal(errors.length, 0, errors.join("\n"));
  await page.goto("http://plate.test/");
  await page.waitForFunction(() => document.querySelector("#google-font-families option") !== null);
  await page.locator('[data-text="family"]').evaluate(node => { node.value = "Aladin"; });
  const popupPromise = page.waitForEvent("popup");
  await page.locator('[data-text="substitutions"]').evaluate(node => node.click());
  const popup = await popupPromise;
  await popup.locator(".card").first().waitFor();
  const chosen = (await popup.locator(".card h2").first().innerText()).split(" · ")[0];
  await popup.getByRole("button", { name: "Use in PLATE" }).first().click();
  await page.waitForFunction(expected => document.querySelector('[data-text="family"]').value === expected, chosen);
  await context.close();
  console.log("Substitution finder browser smoke passed.");
} finally {
  await browser.close();
}
