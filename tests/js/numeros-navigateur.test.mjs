// A phone number never breaks over two lines, at any width: on the home page, the poison
// centre's number was cut in the middle of a pair of digits from 1,200 px up.
// Reads the rendered pages; needs _site/, playwright and its browsers, and is skipped without
// them (npm run test:js before the CI installs them). CI runs it in the "Phone layout" step.
import { after, before, describe, test } from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

let playwright = null;
try {
  playwright = await import("playwright");
} catch {
  playwright = null;
}
const SITE = fileURLToPath(new URL("../../_site/", import.meta.url));
const SKIP = !playwright ? "playwright n'est pas installé" : existsSync(`${SITE}index.html`) ? false : "_site/ absent";
const WIDTHS = [320, 390, 768, 992, 1200, 1280, 1920];
const PAGES = [
  "index.html",
  "declarer.html",
  "poser-une-question.html",
  "crpv/acces.html",
  "crpv/trouver-mon-crpv.html",
  "medicaments/situations/enfant.html",
  "normandie/qui-contacter.html",
];

// In the page: the visible phone links whose text takes more than one line.
function brokenNumbers() {
  return [...document.querySelectorAll('a[href^="tel:"]')]
    .filter((a) => a.getClientRects().length)
    .filter((a) => {
      const range = document.createRange();
      range.selectNodeContents(a);
      const tops = [...range.getClientRects()].map((r) => r.top);
      return Math.max(...tops) - Math.min(...tops) > 4;
    })
    .map((a) => a.textContent.replace(/ /g, " "));
}

for (const engine of ["webkit", "chromium"]) {
  describe(`numéros dans ${engine}`, { skip: SKIP }, () => {
    let browser;
    let page;

    before(async () => {
      browser = await playwright[engine].launch();
      page = await (await browser.newContext()).newPage();
    });
    after(async () => browser && browser.close());

    for (const path of PAGES) {
      test(path, { skip: existsSync(SITE + path) || process.env.CI ? false : "page non construite" }, async () => {
        await page.goto(new URL(`../../_site/${path}`, import.meta.url).href);
        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height: 800 });
          assert.deepEqual(await page.evaluate(brokenNumbers), [], `à ${width} px`);
        }
      });
    }
  });
}
