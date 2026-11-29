// The measurements of the phone-layout check (tools/checks/mobile/measure.js) on small
// pages, in WebKit and Chromium: each rule finds its problem and leaves the right page
// alone. Needs playwright and its browsers; skipped without them (npm run test:js before
// the CI installs them). CI runs it in the "Phone layout" step.
import { after, before, describe, test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { checkMenu } from "../../tools/checks/mobile/menu.mjs";
import { actionError } from "../../tools/checks/mobile/report.mjs";

let playwright = null;
try {
  playwright = await import("playwright");
} catch {
  playwright = null;
}
const SKIP = playwright ? false : "playwright n'est pas installé";
const SCRIPTS = ["geometry.js", "page.js", "measure.js"].map((f) => fileURLToPath(new URL(`../../tools/checks/mobile/${f}`, import.meta.url)));
const CSS = "<style>* { box-sizing: border-box; } body { margin: 0; font: 16px/1.5 sans-serif; }</style>";

function options(viewport, extra = {}) {
  return { width: viewport.width, height: viewport.height, header: false, svgText: true, allow: [], ...extra };
}

for (const engine of ["webkit", "chromium"]) {
  describe(`mesures dans ${engine}`, { skip: SKIP }, () => {
    let browser;
    let page;
    const phone = { width: 320, height: 568 };

    before(async () => {
      browser = await playwright[engine].launch();
      const context = await browser.newContext({ viewport: phone, isMobile: engine !== "firefox", hasTouch: true });
      for (const path of SCRIPTS) await context.addInitScript({ path });
      page = await context.newPage();
    });
    after(async () => browser && browser.close());

    const load = (body) => page.setContent(`<!doctype html><html lang="fr"><head><meta name="viewport" content="width=device-width, initial-scale=1">${CSS}</head><body>${body}</body></html>`);

    async function measure(body, opts = options(phone)) {
      await load(body);
      return page.evaluate((o) => window.CheckMobile.measure(window, o), opts);
    }

    const rules = (result) => result.findings.map((f) => f.rule).sort();

    // Lines of text in the first element that matches, whatever the rule counts.
    const lines = (selector) => page.evaluate((sel) => {
      const range = document.createRange();
      range.selectNodeContents(document.querySelector(sel));
      return new Set(Array.from(range.getClientRects()).map((r) => Math.round(r.top))).size;
    }, selector);

    test("a heading label in ::after that pushes the page sideways is named as the cause", async () => {
      const result = await measure(`<style>
        h2 { display: flex; gap: 10px; margin: 0 12px; padding: 8px; font-size: 22px; }
        h2::after { content: "professionnels de santé"; margin-left: auto; white-space: nowrap; font: 700 12px monospace; }
      </style><main><h2>Pour les professionnels</h2><p>Texte.</p></main>`);
      const scroll = result.findings.filter((f) => f.rule === "defilement");
      assert.equal(scroll.length, 1);
      assert.match(scroll[0].element, /h2::after$/);
      assert.equal(scroll[0].text, "professionnels de santé");
      assert.match(scroll[0].detail, /^contenu de \d+ px dans une boîte de \d+ px \(page de \d+ px pour 320 px d'écran\)$/);
    });

    test("a fixed button cut off at the right edge is found, without blaming the page scroll", async () => {
      const result = await measure(`<header style="position: fixed; top: 0; left: 0; right: 0; height: 50px;">
        <button style="position: absolute; left: 300px; top: 8px; width: 40px; height: 34px;">R</button>
      </header><p style="margin-top: 60px;">Texte.</p>`);
      assert.deepEqual(rules(result), ["hors-ecran"]);
      assert.match(result.findings[0].element, /button$/);
      assert.equal(result.findings[0].detail, "40×34 px (fixe, hors du défilement), dépasse de 20 px à droite");
    });

    test("a fixed box held by a transformed one is part of the page, as an absolute one is", async () => {
      const wide = `<div class="large" style="position: fixed; left: 0; width: 500px; height: 20px;"></div>`;
      const held = await measure(`<div style="transform: translateY(0);">${wide}</div><p>Texte.</p>`);
      // WebKit does not count such a box in the width of the page.
      const scrolls = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
      assert.deepEqual(rules(held), scrolls ? ["defilement", "hors-ecran"] : ["hors-ecran"]);
      for (const f of held.findings) assert.equal(f.element, "div > div.large");
      assert.doesNotMatch(held.findings.find((f) => f.rule === "hors-ecran").detail, /fixe/);
      // Held by a box that is itself fixed to the screen, it does not.
      const screen = `<div style="position: fixed; top: 0; left: 0; transform: translateY(0);">${wide}</div><p>Texte.</p>`;
      assert.match((await measure(screen)).findings.find((f) => f.rule === "hors-ecran").detail, /fixe, hors du défilement/);
    });

    test("a wide table in its own scroll box and a page that fits pass", async () => {
      const result = await measure(`<main style="padding: 0 12px;">
        <div style="overflow-x: auto;"><table style="width: 800px;"><tr><td>Molécule</td><td>Effet</td></tr></table></div>
        <p>Un texte avec <a href="#a">un lien</a> dans la phrase.</p></main>`);
      assert.deepEqual(result.findings, []);
    });

    test("a wide table without a scroll box scrolls the page and leaves the screen", async () => {
      const result = await measure(`<table style="width: 500px;"><tr><td>Molécule</td><td>Effet</td></tr></table>`);
      assert.deepEqual(rules(result), ["defilement", "hors-ecran"]);
      assert.match(result.findings.find((f) => f.rule === "defilement").detail, /^boîte de 500×\d+ px qui dépasse de 180 px à droite/);
    });

    test("a table cut by overflow: hidden, with no way to scroll to its end, fails", async () => {
      const table = (overflow) => `<main style="padding: 0 12px;"><table style="display: block; max-width: 100%; overflow: ${overflow};">
        <tr><td style="white-space: nowrap;">Simvastatine + clarithromycine : association contre-indiquée</td></tr></table></main>`;
      const cut = await measure(table("hidden"));
      assert.deepEqual(rules(cut), ["coupe"]);
      assert.match(cut.findings[0].detail, /^contenu de \d+ px coupé à 296 px, sans défilement \(overflow-x: hidden\)$/);
      assert.deepEqual((await measure(table("auto"))).findings, []);
      const straight = `<p style="overflow: hidden; white-space: nowrap;">${"Texte long ".repeat(20)}</p>`;
      assert.deepEqual(rules(await measure(straight)), ["coupe", "debord"]);
      const ellipsis = `<p style="overflow: hidden; white-space: nowrap; text-overflow: ellipsis;">${"Texte long ".repeat(20)}</p>`;
      assert.deepEqual((await measure(ellipsis)).findings, []);
    });

    test("text wholly past a clipped edge fails; what an inner box scrolls to does not", async () => {
      // No text crosses the edge: the second column starts past it.
      const hidden = await measure(`<main style="padding: 0 12px;"><div style="overflow: hidden;">
        <table style="width: 600px; table-layout: fixed;"><tr><td style="width: 350px;">Molécule</td><td>Effet</td></tr></table></div></main>`);
      assert.deepEqual(rules(hidden), ["coupe"]);
      assert.equal(hidden.findings[0].text, "Effet");
      // The outer box is wider inside (a decoration), but its text is reached by scrolling the inner one.
      const scrolled = await measure(`<main style="padding: 0 12px;"><div style="overflow: hidden; position: relative;">
        <div style="position: absolute; left: 0; top: 0; width: 500px; height: 4px;"></div>
        <div style="overflow-x: auto;"><table style="width: 800px; table-layout: fixed;"><tr><td>Molécule</td><td>Effet</td></tr></table></div>
      </div></main>`);
      assert.deepEqual(scrolled.findings, []);
    });

    test("text in its own scroll box, moved aside or folded away is not cut; text to scroll to is", async () => {
      const wide = `<div style="position: absolute; left: 0; top: 0; width: 500px; height: 4px;"></div>`;
      const box = (content, style = "") => `<main style="padding: 0 12px;"><div class="outer" style="overflow: hidden; position: relative; ${style}">${wide}${content}</div></main>`;
      const long = "Texte long ".repeat(20);
      // Text written straight into an inner box that scrolls.
      assert.deepEqual((await measure(box(`<p style="overflow-x: auto; white-space: nowrap;">${long}</p>`))).findings, []);
      // A closed drawer, moved aside on purpose.
      for (const move of ["transform: translateX(100%)", "translate: 100%", "position: absolute; top: 0; left: 100%; width: 100%",
        "position: relative; left: 100%", "position: relative; right: 100%", "margin-left: -100%; width: 100%",
        "translate: calc(100% + 10px)", "translate: calc(100% - 0.5px)", "translate: min(100%, 400px) 2px", "transform: translateX(110%) scale(.9)"]) {
        assert.deepEqual((await measure(box(`<div style="${move};"><p>Le tiroir fermé</p></div>`, "min-height: 60px;"))).findings, [], move);
      }
      // A transform that moves nothing sideways excuses nothing.
      for (const still of ["transform: translateZ(0)", "transform: translateY(-2px)", "transform: scaleX(-1)", "translate: 0px 2px",
        "translate: calc(0px + 0%)", "translate: 0px calc(1rem + 1%)", "transform: scale(.9)"]) {
        const column = await measure(`<main style="padding: 0 12px;"><div style="overflow: hidden;"><table style="width: 600px; table-layout: fixed;">
          <tr><td style="width: 350px;">Molécule</td><td><div style="${still};">Effet</div></td></tr></table></div></main>`);
        assert.deepEqual(column.findings.map((f) => [f.rule, f.text]), [["coupe", "Effet"]], still);
      }
      // Nor does a smaller scale, though at full size the text would reach into sight.
      const scaled = await measure(`<main style="padding: 0 12px;"><div style="overflow: hidden;"><table style="width: 600px; table-layout: fixed; border-spacing: 0;">
        <tr><td style="width: 290px;">Molécule</td><td><div style="transform: scale(.9);">Effet</div></td></tr></table></div></main>`);
      assert.deepEqual(scaled.findings.map((f) => [f.rule, f.text]), [["coupe", "Effet"]]);
      // A text in sight, in part, is cut even if the box that holds it is past the edge.
      const spills = ["position: absolute; left: 0; width: 0;", "margin-left: -40px; width: 40px;"];
      for (const style of spills) {
        const label = await measure(box(`<div style="${style} white-space: nowrap;">${long}</div>`, "min-height: 60px;"));
        assert.ok(rules(label).includes("coupe"), style);
      }
      // A line below the fold of an outer box.
      const fold = `<div style="max-height: 60px; overflow: hidden;"><div style="overflow-x: hidden;"><p style="margin: 0; height: 100px;">Début</p>
        <span style="white-space: nowrap;">${long}</span></div></div>`;
      assert.ok(!rules(await measure(`<main style="padding: 0 12px;">${fold}</main>`)).includes("coupe"));
      // A text that its scroll box brings into sight, although the end of that box is hidden.
      const inner = (text, padding) => `<main style="padding: 0 12px;"><div style="overflow: hidden;"><div style="width: 310px; overflow-x: auto; padding-right: ${padding}px;">
        <div style="width: 500px; height: 10px;"></div>${text}</div></div></main>`;
      const last = `<div style="width: 500px; text-align: right;">Fin</div>`;
      assert.deepEqual((await measure(inner("Ok", 20))).findings, []);
      assert.deepEqual((await measure(inner(last, 20))).findings, []); // the padding brings it in
      assert.deepEqual((await measure(inner(last, 0))).findings.map((f) => [f.rule, f.text]), [["coupe", "Fin"]]);
      // A text longer than its scroll box, whose end the room after it brings in.
      const longer = `<div style="width: 1200px; white-space: nowrap;"><span style="display: inline-block; width: 400px;">Texte</span>${"Texte ".repeat(12)}</div>`;
      assert.deepEqual((await measure(inner(longer, 0))).findings, []);
      // The start of the scroll box hidden, not its end: what stands in sight is not cut, what is before it is.
      const start = (left, text) => `<main style="padding: 0 12px;"><div style="overflow: hidden;"><div style="width: 400px; margin-left: -40px; overflow-x: auto;">
        <div style="width: 560px; height: 10px;"></div><div style="margin-left: ${left}px; width: 38px;">${text}</div></div></div></main>`;
      assert.deepEqual((await measure(start(60, "Vu"))).findings, []);
      assert.deepEqual((await measure(start(0, "Non"))).findings.map((f) => [f.rule, f.text]), [["coupe", "Non"]]);
      // The same from top to bottom: a cell that stands in sight cuts its text.
      const down = await measure(`<div style="overflow: hidden; height: 100px;"><div style="overflow-y: auto; height: 150px; margin-top: -60px;">
        <div style="height: 80px;"></div><div class="cellule" style="overflow: hidden; white-space: nowrap; width: 200px;">${long}</div><div style="height: 400px;"></div></div></div>`);
      assert.ok(down.findings.some((f) => f.rule === "coupe" && /cellule$/.test(f.element)), JSON.stringify(down.findings));
      // A cell to scroll to cuts its text once there.
      const cell = await measure(`<main style="padding: 0 12px;"><div style="overflow-x: auto;"><table style="width: 900px; table-layout: fixed;">
        <tr><td>Un</td><td>Deux</td><td class="trois" style="overflow: hidden; white-space: nowrap;">${"Trop long pour la cellule ".repeat(4)}</td></tr></table></div></main>`);
      assert.ok(cell.findings.some((f) => f.rule === "coupe" && /td\.trois$/.test(f.element)), JSON.stringify(cell.findings));
    });

    test("measuring leaves the page as it was: styles, positions and scroll", async () => {
      const line = `<p style="width: 400px; white-space: nowrap;">${"Texte long ".repeat(20)}</p><p>Deux</p><p>Trois</p>`;
      await load(`<style>.boite p::before { content: "Dose"; font-size: 8px; }</style><div style="overflow: hidden; position: relative; min-height: 60px;"><div style="position: absolute; left: 0; top: 0; width: 500px; height: 4px;"></div>
        <div class="tiroir" style="translate: calc(100% + 10px); transition: translate 5s;"><p>Le tiroir fermé</p></div></div>
        <div class="boite" style="overflow: auto; max-height: 60px; width: 200px; scroll-behavior: smooth;">${line}</div>
        <div class="menu" style="overflow-y: auto; max-height: 60px; width: 200px;">${line}</div>`);
      const state = () => page.evaluate(() => [".tiroir", ".boite", ".menu"].map((selector) => {
        const el = document.querySelector(selector);
        const r = el.getBoundingClientRect();
        return [el.getAttribute("style"), r.left, r.top, r.width, el.scrollLeft, el.scrollTop];
      }));
      await page.evaluate(() => {
        document.querySelector(".boite").scrollTo({ left: 30, top: 20, behavior: "instant" });
        document.querySelector(".menu").scrollTop = 25;
      });
      const before = await state();
      assert.deepEqual(before.map((s) => s.slice(4)), [[0, 0], [30, 20], [0, 25]]);
      const result = await page.evaluate((o) => window.CheckMobile.measure(window, o), options(phone));
      // The drawer was excused, the boxes tried: each measure that changes the page took place.
      assert.deepEqual([...new Set(rules(result))], ["debord", "texte-petit"], JSON.stringify(result.findings));
      assert.deepEqual(await state(), before);
    });

    test("a table at overflow: hidden does not clip its rows: they push the page sideways", async () => {
      const result = await measure(`<table style="overflow: hidden; max-width: 100%;"><tbody>
        <tr><td style="white-space: nowrap;">Simvastatine + clarithromycine : association contre-indiquée</td></tr></tbody></table>`);
      assert.deepEqual(rules(result), ["defilement", "hors-ecran"]);
      assert.equal(result.findings[0].element, "table");
      assert.match(result.findings[0].detail, /^boîte de \d+×\d+ px qui dépasse de \d+ px à droite/);
    });

    test("an invisible child that pushes the page sideways is named", async () => {
      // Wider than the screen on its own, so the result does not depend on the fonts.
      const result = await measure(`<h2 style="margin: 0 12px; font-size: 22px;">Titre<a href="#t"
        style="opacity: 0; display: inline-block; width: 400px;">#</a></h2>`);
      assert.deepEqual(rules(result), ["defilement"]);
      assert.match(result.findings[0].detail, /par l'enfant invisible a /);
    });

    test("texts drawn over each other overlap", async () => {
      const result = await measure(`<p style="position: absolute; top: 100px; left: 10px; margin: 0;">Premier texte posé ici</p>
        <p style="position: absolute; top: 106px; left: 30px; margin: 0;">Second texte</p>`);
      assert.deepEqual(rules(result), ["chevauchement"]);
      assert.match(result.findings[0].detail, /^chevauche p « Second texte » sur \d+×\d+ px$/);
    });

    test("the content of a closed <details> counts for nothing", async () => {
      const result = await measure(`<details><summary style="padding: 12px;">Ouvrir la section</summary>
        <p style="position: absolute; top: 0; left: 0; margin: 0; font-size: 8px;">Caché sous le résumé</p></details>`);
      assert.deepEqual(result.findings, []);
    });

    test("small tap targets fail, except inline links in a sentence and radios in their label", async () => {
      const result = await measure(`<p>Un texte avec <a href="#a">un lien</a> dans la phrase.</p>
        <button style="width: 20px; height: 20px; padding: 0;">x</button>
        <label style="display: inline-block; padding: 10px;"><input type="radio" name="r"> Choix</label>
        <ul><li><a href="#b">Seul sur sa ligne</a></li></ul>`);
      assert.deepEqual(rules(result), ["cible-tactile", "cible-tactile"]);
      assert.equal(result.findings[0].detail, "20×20 px (24×24 px au moins)");
      assert.equal(result.findings[1].text, "Seul sur sa ligne");
    });

    test("text under 12 px fails, and figure text only where it is measured", async () => {
      const svg = `<svg viewBox="0 0 440 40" style="width: 220px;"><text x="0" y="20" font-size="16">Libellé de figure</text></svg>`;
      const result = await measure(`<p style="font-size: 10px;">Petit texte</p><p style="font-size: 12px;">Assez grand</p>${svg}`);
      assert.deepEqual(result.findings.map((f) => [f.rule, f.text, f.detail]), [
        ["texte-petit", "Petit texte", "texte de 10.0 px (12 px au moins)"],
        ["texte-petit", "Libellé de figure", "texte de 8.0 px (12 px au moins)"],
      ]);
      const without = await measure(`${svg}`, options(phone, { svgText: false }));
      assert.deepEqual(without.findings, []);
    });

    test("the text of ::before and ::after is measured, an icon is not", async () => {
      const result = await measure(`<style>
        .label::after { content: "étiquette"; font-size: 10px; }
        .count::before { counter-increment: n; content: counter(n) ". "; font-size: 9px; }
        .cell::before { content: attr(data-label) " :"; font-size: 11px; }
        .icon::before { content: "\\f4b1"; font-size: 10px; }
        .icon::after { content: url("data:image/gif;base64,R0lGODlhAQABAAAAACw="); font-size: 10px; }
        .large::after { content: "note"; font-size: 12px; }
        .gone::after { content: "absent"; font-size: 8px; display: none; }
        .break::after { content: "\\a"; white-space: pre; font-size: 8px; }
        .sr::after { content: "externe"; font-size: 8px; position: absolute; clip: rect(0 0 0 0); }
        .path::after { content: "externe"; font-size: 8px; position: absolute; clip-path: inset(50%); }
      </style><p class="label">Titre</p><p class="count">Rang</p><p class="cell" data-label="Dose">5 mg</p><p class="icon">Icône</p>
        <p class="large">Assez grand</p><p class="gone">Sans</p><p class="break">Ligne</p><p class="sr">Lien</p><p class="path">Lien</p>
        <div style="overflow: hidden; height: 10px;"><div style="height: 40px;"></div><p class="label">Plié</p></div>`);
      assert.deepEqual(result.findings.map((f) => [f.rule, f.element, f.detail]), [
        ["texte-petit", "p.label::after", "texte de 10.0 px (12 px au moins)"],
        ["texte-petit", "p.count::before", "texte de 9.0 px (12 px au moins)"],
        ["texte-petit", "p.cell::before", "texte de 11.0 px (12 px au moins)"],
      ]);
      assert.deepEqual([result.findings[0].text, result.findings[2].text], ["étiquette", "Dose :"]);
    });

    test("the text of a pseudo-element to scroll to is measured, folded away it is not", async () => {
      const css = `<style>.l::before { content: "Dose"; font-size: 8px; } .abs::before { position: absolute; }</style>`;
      const cases = {
        "a column to scroll to": `<div style="overflow-x: auto;"><table style="width: 900px; table-layout: fixed;"><tr><td>A</td><td>B</td><td class="l">C</td></tr></table></div>`,
        "a line to scroll to": `<div style="overflow-y: auto; max-height: 40px; scroll-behavior: smooth;"><p style="height: 100px;">A</p><p class="l">B</p></div>`,
        "an empty element": `<div style="overflow: hidden; height: 40px;"><div class="l abs"></div></div>`,
        "a line in sight of a box whose top is hidden": `<div style="overflow: hidden; height: 100px;"><div style="overflow-y: auto; height: 150px; margin-top: -60px;">
          <div style="height: 80px;"></div><p class="l" style="margin: 0;">A</p><div style="height: 400px;"></div></div></div>`,
        "further down the page": `<div style="height: 2000px;"></div><p class="l">A</p>`,
        "a fixed box held by a transformed one": `<div style="height: 2000px;"></div><div style="transform: translateY(0);"><div style="position: fixed;"><p class="l">A</p></div></div>`,
        "a box that starts at its end": `<div style="display: flex; flex-direction: column-reverse; overflow-y: auto; height: 40px;">
          <p style="flex: none; height: 100px;">A</p><p class="l" style="flex: none;">B</p></div>`,
      };
      for (const [name, body] of Object.entries(cases)) {
        assert.ok(rules(await measure(css + body)).includes("texte-petit"), name);
      }
      const folded = `<div style="overflow: hidden; height: 10px;"><div style="height: 40px;"></div><p class="l">Plié</p></div>`;
      assert.deepEqual((await measure(css + folded)).findings, []);
      // Before the start of its box or of the page: no scrolling shows it.
      const away = {
        "before its box": `<div style="overflow-x: auto; position: relative; height: 40px;"><p class="l" style="position: absolute; left: -500px;">A</p></div>`,
        "above its box": `<div style="overflow-y: auto; position: relative; height: 40px;"><p class="l" style="position: absolute; top: -500px;">A</p><p style="height: 90px;">B</p></div>`,
        "before the page": `<p class="l" style="position: absolute; left: -9999px;">A</p>`,
        "above the page": `<p class="l" style="position: absolute; top: -9999px;">A</p>`,
      };
      // In a fixed drawer, the screen is all there is.
      for (const side of ["left: -300px; top: 0", "left: 320px; top: 0", "left: 0; top: 568px"]) {
        away[`a drawer at ${side}`] = `<div style="position: fixed; ${side}; width: 200px; height: 100px;"><p class="l">A</p></div>`;
      }
      for (const [name, body] of Object.entries(away)) {
        assert.ok(!rules(await measure(css + body)).includes("texte-petit"), name);
      }
      const opened = `<div style="position: fixed; left: 0; top: 0; width: 200px; height: 100px;"><p class="l">A</p></div>`;
      assert.deepEqual(rules(await measure(css + opened)), ["texte-petit"]);
    });

    test("a fixed header taller than 20 % of the first screen fails", async () => {
      const big = { width: 320, height: 568 };
      const body = (h) => `<header style="position: fixed; top: 0; left: 0; right: 0; height: ${h}px;">En-tête</header>`;
      const tall = await measure(body(150), options(big, { header: true }));
      assert.deepEqual(rules(tall), ["entete"]);
      assert.equal(tall.findings[0].detail, "couvre 150 px sur 568 px (26 %, 20 % au plus)");
      assert.deepEqual((await measure(body(100), options(big, { header: true }))).findings, []);
    });

    test("an exception removes its finding and is counted as used", async () => {
      const allow = [{ index: 4, rule: "cible-tactile", selector: "button.petit" }];
      const result = await measure(`<button class="petit" style="width: 20px; height: 20px; padding: 0;">x</button>`, options(phone, { allow }));
      assert.deepEqual(result.findings, []);
      assert.deepEqual(result.used, [4]);
      const invalid = await measure("<p>Texte.</p>", options(phone, { allow: [{ index: 0, rule: "menu", selector: "a[" }] }));
      assert.deepEqual(invalid.errors, ["exception n° 1 : sélecteur CSS invalide « a[ »"]);
    });

    test("a link of the opened menu off screen or under another element fails", async () => {
      await page.setContent(`<!doctype html><html><head>${CSS}</head><body>
        <div id="menu" style="position: fixed; top: 50px; left: 0; width: 320px;">
          <a href="#1" style="display: block; padding: 10px; margin-left: 330px;">Médicaments</a>
          <a href="#2" style="display: block; padding: 10px;">Bon usage</a>
          <a href="#3" style="display: block; padding: 10px;">Comprendre</a>
        </div>
        <div style="position: fixed; top: 140px; left: 0; width: 320px; height: 60px;"></div></body></html>`);
      const result = await page.evaluate((o) => window.CheckMobile.menu(window, o), options(phone, { panel: "#menu" }));
      assert.equal(result.findings.length, 2);
      assert.match(result.findings[0].detail, /hors de l'écran \(de x 330 à \d+/);
      assert.equal(result.findings[0].text, "Médicaments");
      assert.match(result.findings[1].detail, /^caché par div à l'endroit du doigt$/);
      assert.equal(result.findings[1].text, "Comprendre");
    });

    test("a word of the opened menu cut in two fails, though the menu scrolls up and down", async () => {
      const open = async (width) => {
        await page.setContent(`<!doctype html><html lang="fr"><head>${CSS}</head><body><nav class="navbar"><div id="menu" style="max-height: 300px; overflow-y: auto;">
          <a class="nav-link" href="#1" style="display: block; padding: 10px; width: ${width}px; overflow-wrap: anywhere;">Pharmacovigilance</a></div></nav></body></html>`);
        return page.evaluate((o) => window.CheckMobile.menu(window, o), options(phone, { panel: "#menu" }));
      };
      assert.deepEqual((await open(100)).findings.map((f) => [f.rule, f.text]), [["mot-coupe", "Pharmacovigilance"]]);
      assert.deepEqual((await open(300)).findings, []);
      // In a box made to scroll sideways, a word is cut on purpose.
      const title = `<h2 style="width: 150px; margin: 0; font-size: 40px; overflow-wrap: break-word;">Médicaments</h2>`;
      assert.deepEqual((await measure(`<div style="overflow-x: auto;">${title}</div>`)).findings, []);
      assert.deepEqual(rules(await measure(`<div style="overflow-y: auto;">${title}</div>`)), ["mot-coupe"]);
    });

    test("a banner title word cut in two without a hyphen fails, and passes once it fits", async () => {
      // Before #69: the banner title at 2.9rem split « Médica|ments » at 320 px.
      const banner = (size) => `<div class="quarto-title-banner"><h1 class="title" style="margin: 0 12px;
        font-size: ${size}; overflow-wrap: break-word;">Médicaments</h1></div>`;
      const split = await measure(banner("64px"));
      assert.deepEqual(rules(split), ["mot-coupe"]);
      assert.match(split.findings[0].detail, /^« Médicaments » coupé sur 2 lignes sans trait d'union$/);
      assert.deepEqual((await measure(banner("32px"))).findings, []);
    });

    test("a word may break at its own hyphen, and body text is not checked", async () => {
      // Each half fits in 220 px and the whole never does, in Arial as in wider fonts.
      const result = await measure(`<h2 style="width: 220px; margin: 0; font-size: 24px; overflow-wrap: break-word;">bénéfices-inconvénients</h2>
        <p style="margin: 0 12px; font-size: 40px; overflow-wrap: break-word;">CPMP/EWP/QWP/1401/98 pharmacovigilance</p>`);
      assert.deepEqual(result.findings, []);
      assert.equal(await lines("h2"), 2);
    });

    test("a word may break at a dash or a zero-width space, but a part is not cut bare", async () => {
      const title = (text, width = 220) => `<h2 style="width: ${width}px; margin: 0; font-size: 24px; overflow-wrap: break-word;">${text}</h2>`;
      for (const mark of ["\u2013", "\u2014", "\u200b"]) {
        assert.deepEqual((await measure(title(`bénéfices${mark}inconvénients`))).findings, [], `U+${mark.codePointAt(0).toString(16)}`);
        assert.equal(await lines("h2"), 2);
      }
      const cut = await measure(title("bénéfices\u2013inconvénients", 110));
      assert.ok(cut.findings.some((f) => f.rule === "mot-coupe" && f.text === "inconvénients"));
    });

    test("a part of a hyphenated word cut without a hyphen fails, and a non-breaking hyphen is no break", async () => {
      const cut = await measure(`<h2 style="width: 150px; margin: 0; font-size: 40px; overflow-wrap: break-word;">anti-inflammatoires</h2>`);
      assert.deepEqual(rules(cut), ["mot-coupe"]);
      assert.match(cut.findings[0].detail, /^« inflammatoires » coupé sur \d+ lignes sans trait d'union$/);
      const joined = await measure(`<h2 style="width: 150px; margin: 0; font-size: 40px; overflow-wrap: break-word;">non\u2011stéroïdiens</h2>`);
      assert.deepEqual(rules(joined), ["mot-coupe"]);
    });

    test("a hyphen drawn by the browser at the break passes", async () => {
      const title = `<h1 lang="fr" style="margin: 0 12px; font-size: 48px; hyphens: auto; -webkit-hyphens: auto;
        overflow-wrap: break-word;">pharmacovigilance</h1>`;
      const result = await measure(title);
      assert.ok((await lines("h1")) >= 2, "le titre tient sur une ligne");
      // Hyphenation needs a dictionary the browser may lack: without overflow-wrap, the word
      // takes several lines only if the browser hyphenates it. G.hyphensDrawn is tested
      // in check-mobile.test.mjs, for the engines that cannot.
      await page.evaluate(() => { document.querySelector("h1").style.overflowWrap = "normal"; });
      const hyphenates = (await lines("h1")) >= 2;
      assert.deepEqual(rules(result), hyphenates ? [] : ["mot-coupe"]);
    });

    test("an inline box past the right edge of its column fails, even when the page does not scroll", async () => {
      // Before #69: Quarto's a.external::after icon hung 14 to 16 px past its list item.
      const item = (wrap) => `<ul style="width: 220px; margin: 0; padding-left: 20px;"><li>Voir
        <a href="#n" style="white-space: ${wrap};">la notice officielle du médicament</a></li></ul>`;
      const hang = await measure(item("nowrap"));
      assert.deepEqual(rules(hang), ["debord"]);
      assert.match(hang.findings[0].element, /a$/);
      assert.match(hang.findings[0].detail, /^dépasse de \d+ px à droite de ul > li$/);
      assert.deepEqual((await measure(item("normal"))).findings, []);
    });

    test("a word that cannot wrap past its column fails; a hanging indent, an ellipsis and a scroll box pass", async () => {
      const word = await measure(`<p style="width: 150px; margin: 0;">Pharmacovigilancenormande</p>`);
      assert.deepEqual(rules(word), ["debord"]);
      assert.equal(word.findings[0].text, "Pharmacovigilancenormande");
      const fine = await measure(`<p style="width: 200px; margin: 0 0 0 30px; text-indent: -20px;">Une référence avec un retrait suspendu.</p>
        <p style="width: 150px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;">Pharmacovigilance normande</p>
        <div style="width: 150px; overflow-x: auto;"><span style="white-space: nowrap;">Un tableau qui défile dans sa boîte</span></div>`);
      assert.deepEqual(fine.findings, []);
    });

    test("past a block inside a scroll box passes, past a table cell of one does not", async () => {
      const block = await measure(`<div style="width: 200px; overflow-x: auto;"><div style="padding: 4px;">
        <p style="margin: 0; white-space: nowrap;">Un texte que l'on fait défiler dans sa boîte</p></div></div>`);
      assert.deepEqual(block.findings, []);
      const cell = await measure(`<div style="width: 300px; overflow-x: auto;"><table style="width: 500px; table-layout: fixed;">
        <tr><td><b style="white-space: nowrap;">Association contre-indiquée et déconseillée</b></td><td></td></tr></table></div>`);
      assert.deepEqual(rules(cell), ["debord"]);
      assert.match(cell.findings[0].detail, /à droite de tr > td$/);
    });

    test("what a scroll box does not bring back is an overhang: a vertical box, a hidden one, a column", async () => {
      const nowrap = `<b style="white-space: nowrap;">Une longue notice officielle du médicament</b>`;
      // Scrolls up and down: overflow-x computes to auto, but nobody scrolls it sideways.
      const vertical = await measure(`<div style="overflow-y: auto; max-height: 60px; width: 200px;"><ul style="margin: 0; padding: 0;">
        <li>${nowrap}</li><li>Deux</li><li>Trois</li><li>Quatre</li></ul></div>`);
      assert.ok(rules(vertical).includes("debord"), JSON.stringify(vertical.findings));
      // Hidden before the scroll box: scrolling does not show it.
      const hidden = await measure(`<div style="overflow-x: auto; width: 200px;"><div style="overflow: hidden;"><p style="margin: 0;">${nowrap}</p></div></div>`);
      assert.ok(rules(hidden).includes("debord"), JSON.stringify(hidden.findings));
      // A column over its neighbour.
      const column = await measure(`<div style="overflow-x: auto; width: 300px;"><div style="display: flex; width: 400px;">
        <div class="un" style="flex: 0 0 100px; min-width: 0;"><p style="margin: 0;">${nowrap}</p></div><div style="flex: 0 0 300px; height: 24px;"></div></div></div>`);
      assert.ok(rules(column).includes("debord"), JSON.stringify(column.findings));
      // The vertical box itself: its own text, too.
      const own = await measure(`<div style="overflow-y: auto; max-height: 60px; width: 200px;">${nowrap}<br>2<br>3<br>4</div>`);
      assert.ok(rules(own).includes("debord"), JSON.stringify(own.findings));
      // A vertical box inside a sideways one: it hides what passes it.
      const nested = await measure(`<div style="overflow-x: auto; width: 300px;"><div style="width: 500px;"><div style="overflow-y: auto; max-height: 60px; width: 200px;">
        <p style="margin: 0;">${nowrap}</p><p>2</p><p>3</p></div></div></div>`);
      assert.ok(rules(nested).includes("debord"), JSON.stringify(nested.findings));
      // What passes the block but stays inside the hidden box, or short of the neighbour, covers nothing.
      const short = `<p style="margin: 0; width: 100px;">${nowrap}</p>`;
      const card = await measure(`<div style="overflow-x: auto; width: 300px;"><div style="overflow: hidden; width: 600px;">${short}</div></div>`);
      assert.deepEqual(card.findings, []);
      const far = await measure(`<div style="overflow-x: auto; width: 300px;"><div style="display: flex; width: 900px;">
        <div style="flex: 0 0 100px; min-width: 0;"><p style="margin: 0;">${nowrap}</p></div><div style="flex: 0 0 100px; margin-left: 500px; height: 24px;"></div></div></div>`);
      assert.deepEqual(far.findings, []);
      // The last column has no neighbour: what passes it is reached by scrolling.
      const last = await measure(`<div style="overflow-x: auto; width: 300px;"><div style="display: flex; width: 300px;">
        <div style="flex: 0 0 200px; height: 24px;"></div><div style="flex: 0 0 100px; min-width: 0;"><p style="margin: 0;">${nowrap}</p></div></div></div>`);
      assert.deepEqual(last.findings, []);
    });

    const NOTICE = `<b style="white-space: nowrap;">Une longue notice officielle du médicament</b>`;

    test("a box scrolls sideways when its own style asks for it, wherever that style is", async () => {
      const box = (css, before = "") => `${before}<style>.b { width: 200px; } ${css}</style><div class="w"><div class="b"><p style="margin: 0;">${NOTICE}</p></div></div>`;
      const vertical = (css, before = "") => box(`.b { overflow-y: auto; } ${css}`, before);
      for (const style of ["overflow: auto", "overflow: scroll", "overflow-x: auto", "overflow-y: auto; overflow-x: auto"]) {
        assert.deepEqual((await measure(`<div style="${style}; width: 200px;"><p style="margin: 0;">${NOTICE}</p></div>`)).findings, [], style);
      }
      const asked = [".b { overflow: auto; }", "@media (max-width: 500px) { .b { overflow: auto; } }", "@supports (display: grid) { .b { overflow-x: scroll; } }",
        ".w { container-type: inline-size; } @container (min-width: 100px) { .b { overflow-x: auto; } }", ".w { .b { overflow-x: auto; } }",
        ".b { --o: auto; overflow: var(--o); }", "@layer base { .b { overflow-x: visible; } } .b { overflow-x: auto; }"];
      for (const css of asked) assert.deepEqual((await measure(vertical(css))).findings, [], css);
      const imported = `<style>@import url("data:text/css,.b%7Boverflow-x:auto%7D");</style>`;
      assert.deepEqual((await measure(vertical("", imported))).findings, []);
      const adopted = `<script>{ const s = new CSSStyleSheet(); s.replaceSync(".b { overflow-x: auto; }"); document.adoptedStyleSheets = [s]; }</script>`;
      assert.deepEqual((await measure(box("", adopted))).findings, []);
      await page.evaluate(() => { document.adoptedStyleSheets = []; });
      const notAsked = ["@media (min-width: 900px) { .b { overflow-x: auto; } }", "div.b { overflow-x: visible; } .b { overflow-x: auto; }",
        ".w { container-type: inline-size; } @container (min-width: 900px) { .b { overflow-x: auto; } }"];
      for (const css of notAsked) assert.deepEqual(rules(await measure(vertical(css))), ["debord"], css);
      assert.deepEqual(rules(await measure(vertical("", `<style media="print">.b { overflow-x: auto; }</style>`))), ["debord"]);
    });

    test("a box to scroll both ways excuses code, a picture or a grid, not a text (WCAG 1.4.10)", async () => {
      const both = (content, tag = "div") => `<${tag} style="overflow: auto; max-height: 60px; width: 200px; margin: 0; padding: 0;">${content}</${tag}>`;
      assert.deepEqual(rules(await measure(both(`<li>${NOTICE}</li><li>2</li><li>3</li><li>4</li>`, "ul"))), ["debord"]);
      assert.deepEqual(rules(await measure(both(`<p>${NOTICE}</p><p>2</p><p>3</p>`))), ["debord"]);
      const grid = `<div role="grid" style="width: 300px;"><p style="margin-left: 150px;">${NOTICE}</p><p>2</p><p>3</p></div>`;
      assert.deepEqual((await measure(both(grid))).findings, []);
      assert.deepEqual((await measure(both("Un code très long et sans coupure\n".repeat(5), "pre"))).findings, []);
      const picture = (width) => `<img alt="" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" style="width: ${width}px; height: 100px;">`;
      const wrapped = [picture(400), `<a href="#i">${picture(400)}</a>`, `<picture>${picture(400)}</picture>`, `<span><a href="#i">${picture(400)}</a></span>`,
        `<a href="#i"><svg width="400" height="100"><text x="300" y="50">Libellé</text></svg></a>`, `<a href="#i">Vu ${picture(400)}</a>`];
      for (const content of wrapped) assert.ok(!rules(await measure(both(`<p>${content}</p>`))).includes("debord"), content);
      // With a picture before it, after it, on another line or in another element, a text is still a text.
      const long = "Une longue notice officielle du médicament";
      const texts = [`<a href="#i" style="white-space: nowrap;">${picture(30)}${long}</a>`, `<a href="#i" style="white-space: nowrap;">${long} ${picture(30)}</a>`,
        `<a href="#i" style="white-space: nowrap;"><span>${long}</span> ${picture(30)}</a>`, `<a href="#i" style="white-space: nowrap;">${long}<br>${picture(600)}</a>`,
        `<a href="#i" style="white-space: nowrap;">${long} <svg width="30" height="30"></svg></a>`, `<span style="white-space: nowrap;">${long}<br>${picture(600)}</span>`];
      for (const content of texts) assert.ok(rules(await measure(both(`<p>${content}</p><p>2</p><p>3</p>`))).includes("debord"), content);
      assert.ok(rules(await measure(both(`<p style="white-space: nowrap;">${long}<br>${picture(600)}</p>`))).includes("debord"));
      // Nor does a picture excuse what passes on another line, or further.
      const css = `<style>.suite::after { content: "Une longue notice officielle du médicament"; }</style>`;
      const label = `<a class="suite" href="#i" style="white-space: nowrap;">${picture(600)}<br></a>`;
      assert.ok(rules(await measure(css + both(`<p>${label}</p>`))).includes("debord"));
      assert.ok(rules(await measure(css + both(`<p>${label.replace("<br>", "")}</p>`))).includes("debord"));
      assert.deepEqual((await measure(both(grid.replace("grid", "table")))).findings, []);
      // A box of code that scrolls inside its <pre>; a <code> out of one is a text.
      const code = `<code style="display: block; overflow: auto; max-height: 60px; width: 200px; white-space: pre;">${"Un code très long et sans coupure\n".repeat(5)}</code>`;
      assert.deepEqual((await measure(`<pre style="margin: 0;">${code}</pre>`)).findings, []);
      assert.deepEqual(rules(await measure(code)), ["debord"]);
      // A line to scroll to is enough to scroll both ways.
      const two = `<div style="overflow: auto; max-height: 24px; width: 200px; line-height: 24px;">${NOTICE}<br>Deux</div>`;
      assert.deepEqual(rules(await measure(two)), ["debord"]);
      // A grid around the box is not in it.
      const around = `<div role="grid">${both(`<p>${NOTICE}</p><p>2</p><p>3</p>`)}</div>`;
      assert.deepEqual(rules(await measure(around)), ["debord"]);
      // Tight lines pass the bottom of their box by a few pixels: nobody scrolls that.
      assert.deepEqual((await measure(`<div style="overflow: auto; width: 200px; line-height: 0.6; font-size: 20px;">${NOTICE}</div>`)).findings, []);
    });

    test("text past a table cell fails in a scroll box too, in the last cell as in the first", async () => {
      const table = (rows) => `<div style="overflow-x: auto; width: 300px;"><table style="width: 400px; table-layout: fixed;">${rows}</table></div>`;
      // Before #69: an icon in the padding of the last column (vigiking/archives at 412 px).
      const cells = { first: `<tr><td>${NOTICE}</td><td></td></tr>`, last: `<tr><td></td><td>${NOTICE}</td></tr>`,
        "in the padding": `<tr><td></td><td style="padding-right: 20px;"><span style="display: inline-block; width: 190px; height: 20px;"></span></td></tr>` };
      for (const [name, rows] of Object.entries(cells)) assert.deepEqual(rules(await measure(table(rows))), ["debord"], name);
      const ellipsis = `<tr><td></td><td style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${NOTICE}</td></tr>`;
      assert.deepEqual((await measure(table(ellipsis))).findings, []);
    });

    test("text past its block fails over an absolute box that shows something, not over a decoration", async () => {
      const css = `<style>.mot::before { content: "Nouveau"; } .icone::before { content: "\\f4b1"; } .image::after { content: url("data:image/gif;base64,R0lGODlhAQABAAAAACw="); }
        .trait::before { content: ""; } .saut::before { content: "\\a"; } .sans::before { content: "Nouveau"; visibility: hidden; }
        .vide::before { content: "\\200b"; } .ferme::before { content: no-open-quote; } .guillemet::before { content: open-quote; }
        .haut { white-space: nowrap; } .haut::after { content: ""; display: inline-block; width: 200px; height: 100px; }
        .bas::after { vertical-align: top; } .bloc::after { content: ""; display: block; height: 100px; }
        .loin::after { content: ""; position: absolute; left: 0; top: 0; width: 200px; height: 100px; }</style>`;
      const beside = (other, lines = "") => `${css}<div style="overflow-x: auto; width: 300px; position: relative;">
        <p style="margin: 0; width: 100px;">${lines}${NOTICE}</p>${other}</div>`;
      const place = "position: absolute; left: 120px; top: 0; width: 60px; height: 24px;";
      const shown = { text: `<div style="${place}">Note</div>`, icon: `<div style="${place}"><svg width="20" height="20"></svg></div>`, label: `<div class="mot" style="${place}"></div>`,
        "label in it": `<div style="${place}"><i class="mot"></i></div>`, glyph: `<div style="${place}"><i class="icone"></i></div>`, image: `<div class="image" style="${place}"></div>`,
        contents: `<div style="${place}"><span style="display: contents;">Note</span></div>`, "contents in contents": `<div style="${place}"><span style="display: contents;"><i style="display: contents;">Note</i></span></div>`,
        quote: `<div class="guillemet" style="${place}"></div>` };
      for (const [name, other] of Object.entries(shown)) assert.ok(rules(await measure(beside(other))).includes("debord"), name);
      const bare = { empty: `<div style="${place}"></div>`, hidden: `<div style="${place}"><span style="display: none;">Note</span></div>`, fixed: `<svg style="${place} position: fixed;"></svg>`,
        "screen reader": `<div style="${place}"><span style="position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%);">Note</span></div>`,
        transparent: `<div style="${place}"><span style="opacity: 0;">Note</span></div>`, rule: `<div class="trait" style="${place}"></div>`,
        break: `<div class="saut" style="${place}"></div>`, "hidden label": `<div class="sans" style="${place}"></div>`,
        "zero width": `<div class="vide" style="${place}"></div>`, "no quote": `<div class="ferme" style="${place}"></div>`,
        "hidden contents": `<div style="${place}"><span style="display: contents; visibility: hidden;">Note</span></div>`,
        "contents of a transparent box": `<div style="${place}"><div style="opacity: 0;"><span style="display: contents;">Note</span></div></div>` };
      for (const [name, other] of Object.entries(bare)) assert.deepEqual((await measure(beside(other))).findings, [], name);
      // Beside another line of the block than the one that passes it, nothing is covered.
      const lines = "Un<br>Deux<br>Trois<br>Quatre<br>";
      const icon = (top) => `<svg width="20" height="20" style="position: absolute; left: 120px; top: ${top}px;"></svg>`;
      assert.deepEqual((await measure(beside(icon(0), lines))).findings, []);
      const tall = (name, top = 0) => `${css}<div style="overflow-x: auto; width: 300px; position: relative;"><p style="margin: 0; width: 100px;"><a class="${name}" href="#a">Un</a></p>${icon(top)}</div>`;
      assert.ok(rules(await measure(tall("haut"))).includes("debord"));
      assert.ok(rules(await measure(tall("haut bas", 60))).includes("debord"));
      const under = `<p class="bloc" style="margin: 0; width: 100px; white-space: nowrap;">Une longue notice officielle</p>`;
      assert.deepEqual((await measure(`${css}<div style="overflow-x: auto; width: 300px; position: relative;">${under}${icon(60)}</div>`)).findings, []);
      const wide = tall("loin").replace(">Un<", ` style="white-space: nowrap;">${lines}Une longue notice officielle<`);
      assert.ok(!rules(await measure(wide)).includes("debord"));
      const inOne = beside(icon(0)).replace(NOTICE, NOTICE.replace("Une", `${lines}Une`));
      assert.deepEqual((await measure(inOne)).findings, []);
      assert.deepEqual(rules(await measure(beside(icon(98), lines))), ["debord"]);
    });

    test("an inline-block past the right edge of its column fails, and passes once it fits", async () => {
      const badge = (width) => `<ul style="width: 200px; margin: 0; padding: 0;"><li>Avis
        <span class="badge" style="display: inline-block; width: ${width}px; height: 20px;"></span></li></ul>`;
      const hang = await measure(badge(230));
      assert.deepEqual(rules(hang), ["debord"]);
      assert.match(hang.findings[0].element, /span\.badge$/);
      assert.equal(hang.findings[0].detail, "dépasse de 30 px à droite de ul > li");
      assert.deepEqual((await measure(badge(120))).findings, []);
    });

    // ---------- Opening the menu (65, round 3, point 2) ----------

    async function menuPage(script, cover = "", allow = []) {
      await page.setContent(`<!doctype html><html lang="fr"><head>${CSS}</head><body>
        <button class="navbar-toggler" data-bs-target="#menu" style="width: 120px; height: 40px;">Menu</button>
        <div id="menu" style="display: none;"><a href="#1" style="display: block; padding: 10px;">Bon usage</a></div>
        ${cover}<script>{ // a block: every page of these tests shares one window
          const open = () => { const m = document.getElementById("menu"); m.style.display = "block"; m.classList.add("show"); };
          ${script}
        }</script></body></html>`);
      return checkMenu(page, options(phone, { allow }), { timeout: 8000, menuMax: 600 });
    }
    const CLICK = `document.querySelector("button").addEventListener("click", open);`;
    const COVER = `<div class="voile" style="position: fixed; inset: 0;"></div>`;

    test("a menu that opens at once passes", async () => {
      assert.deepEqual((await menuPage(CLICK)).findings, []);
    });

    test("a cover on the menu button that only a timer removes fails", async () => {
      // The timer keeps its own cover: it may fire while a later page of these tests is shown.
      const timer = (ms) => `${CLICK} const cover = document.querySelector(".voile"); setTimeout(() => cover.remove(), ${ms});`;
      const late = await menuPage(timer(20000), COVER);
      assert.deepEqual(late.findings.map((f) => [f.rule, f.element, f.detail]), [
        ["menu", "button.navbar-toggler", "bouton du menu caché par div.voile à l'endroit du doigt"],
      ]);
      // A transition as short as the header's own is not a cover.
      assert.deepEqual((await menuPage(timer(100), COVER)).findings, []);
    });

    test("an exception for the menu button covers its cover and its opening", async () => {
      const allow = [{ index: 2, rule: "menu", selector: ".navbar-toggler" }];
      assert.deepEqual(await menuPage(CLICK, COVER, allow), { findings: [], used: [2] });
      assert.deepEqual(await menuPage("", "", allow), { findings: [], used: [2] });
      // One for an element around the button, written for a link of the menu, does not.
      for (const selector of [".autre", "body"]) {
        const other = [{ index: 3, rule: "menu", selector }];
        assert.equal((await menuPage(CLICK, COVER, other)).findings.length, 1, selector);
        assert.equal((await menuPage("", "", other)).findings.length, 1, selector);
      }
    });

    test("the links of a menu that opens late are still checked", async () => {
      const script = `document.querySelector("#menu a").style.cssText = "display: block; width: 10px; height: 10px; overflow: hidden;";
        document.querySelector("button").addEventListener("click", () => setTimeout(open, 1500));`;
      const late = await menuPage(script);
      assert.equal(late.findings.length, 2);
      assert.match(late.findings[0].detail, /^le menu met /);
      assert.equal(late.findings[1].detail, "10×10 px (24×24 px au moins)");
      const allowed = await menuPage(script, "", [{ index: 2, rule: "menu", selector: ".navbar-toggler" }]);
      assert.deepEqual(allowed.findings.map((f) => f.text), ["Bon usage"]);
      assert.deepEqual(allowed.used, [2]);
    });

    test("a menu that opens late, or never, fails", async () => {
      const late = await menuPage(`document.querySelector("button").addEventListener("click", () => setTimeout(open, 1500));`);
      assert.deepEqual(rules(late), ["menu"]);
      const took = late.findings[0].detail.match(/^le menu met (\d+,\d) s à s'ouvrir \(0,6 s au plus\)$/);
      assert.ok(took && parseFloat(took[1].replace(",", ".")) >= 1.5, late.findings[0].detail); // later on a slow runner
      const never = await menuPage("");
      assert.equal(never.findings[0].detail, "le menu ne s'ouvre pas");
    });

    test("a real tap on a covered button gives the cover as its reason", async () => {
      // Playwright's own error, not a written copy: collapsed lines, and colour codes where colour
      // is on (Windows, not the Linux CI runner; check-mobile.test.mjs covers the codes everywhere).
      await page.setContent(`<!doctype html><html lang="fr"><head>${CSS}</head><body>
        <button id="menu" style="width: 120px; height: 40px;">Menu</button>
        <div class="voile" style="position: fixed; inset: 0;"></div></body></html>`);
      const error = await page.locator("#menu").tap({ timeout: 2000 }).then(() => null, (e) => e);
      assert.ok(error, "le bouton couvert a été touché");
      assert.equal(actionError(error.message),
        'locator.tap: Timeout 2000ms exceeded. ; <div class="voile"></div> intercepts pointer events');
    });
  });
}
