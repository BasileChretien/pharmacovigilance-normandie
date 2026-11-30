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

    // WCAG 1.4.4: with the text at 200 %, nothing of the box is squeezed out or cut.
    test("encadré d'urgence, texte à 200 %", async () => {
      await page.goto(new URL("../../_site/index.html", import.meta.url).href);
      await page.addStyleTag({ content: "html { font-size: 36px !important; }" });
      for (const width of [320, 390, 1000, 1200, 1280, 1920]) {
        await page.setViewportSize({ width, height: 800 });
        const sizes = await page.evaluate(() => {
          const box = document.querySelector(".urgence");
          const range = document.createRange();
          range.selectNodeContents(box.querySelector('a[href="tel:+33241482121"]'));
          return { links: box.lastElementChild.getBoundingClientRect().width, past: range.getBoundingClientRect().right - box.getBoundingClientRect().right };
        });
        assert.ok(sizes.links > 100, `liens : ${sizes.links} px à ${width} px`);
        assert.ok(sizes.past < 0, `numéro : ${sizes.past} px hors de l'encadré à ${width} px`);
      }
    });

    test("tableau des centres, texte à 200 % sur un téléphone", { skip: existsSync(`${SITE}crpv/trouver-mon-crpv.html`) || process.env.CI ? false : "page non construite" }, async () => {
      await page.goto(new URL("../../_site/crpv/trouver-mon-crpv.html", import.meta.url).href);
      await page.addStyleTag({ content: "html { font-size: 36px !important; }" });
      await page.setViewportSize({ width: 320, height: 568 });
      const past = await page.evaluate(() => Math.max(...[...document.querySelectorAll('main td a[href^="tel:"]')].map((a) => {
        const range = document.createRange();
        range.selectNodeContents(a);
        return range.getBoundingClientRect().right - a.closest("td").getBoundingClientRect().right;
      })));
      assert.ok(past <= 0, `numéro : ${past} px hors de sa case`);
    });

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
