// Tests for the helpers of the phone-layout check (tools/checks/check_mobile.mjs):
// geometry, exceptions file, report and static server. Run: npm run test:js
// The measurements in a real browser: tests/js/check-mobile-browser.test.mjs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { networkInterfaces, tmpdir } from "node:os";
import { join } from "node:path";
import { actionError, entriesFor, formatReport, globToRegExp, groupFindings, parseAllowlist, wrap } from "../../tools/checks/mobile/report.mjs";
import { PROFILES, matchesProfile } from "../../tools/checks/mobile/profiles.mjs";
import { listenOnLoopback, route, serve } from "../../tools/checks/mobile/server.mjs";

const require = createRequire(import.meta.url);
const G = require("../../tools/checks/mobile/geometry.js");
const M = require("../../tools/checks/mobile/measure.js");

// ---------- geometry ----------

test("what scrolling brings into sight through nested boxes", () => {
  const still = (start, end) => ({ start, end, back: 0, on: 0 });
  assert.deepEqual(G.reachableSpan(10, 50, []), [10, 50]);
  // A box that does not scroll cuts; one that scrolls brings the rest in, as far as it goes.
  assert.deepEqual(G.reachableSpan(10, 500, [still(0, 300)]), [10, 300]);
  assert.deepEqual(G.reachableSpan(10, 500, [{ start: 0, end: 300, back: 0, on: 200 }]), [10, 500]);
  assert.deepEqual(G.reachableSpan(10, 600, [{ start: 0, end: 300, back: 0, on: 200 }]), [10, 500]);
  // What was scrolled past comes back; what is before the start does not.
  assert.deepEqual(G.reachableSpan(-80, 50, [{ start: 0, end: 300, back: 100, on: 0 }]), [-80, 50]);
  assert.deepEqual(G.reachableSpan(-80, 50, [{ start: 0, end: 300, back: 30, on: 0 }]), [-30, 50]);
  assert.equal(G.reachableSpan(-9999, -9900, [{ start: 0, end: 300, back: 0, on: 200 }]), null);
  // The end of a scroll box is hidden by the next: only its last 50 px are lost.
  assert.deepEqual(G.reachableSpan(10, 500, [{ start: 0, end: 350, back: 0, on: 150 }, still(0, 300)]), [10, 450]);
  // Its start is hidden: what stands there is lost, what stands further is not.
  assert.deepEqual(G.reachableSpan(-40, 60, [{ start: -50, end: 250, back: 0, on: 150 }, still(0, 300)]), [0, 60]);
  // A box out of sight shows nothing, even a text whose own place is in sight.
  assert.equal(G.reachableSpan(250, 280, [{ start: 400, end: 700, back: 200, on: 200 }, still(0, 300)]), null);
  assert.deepEqual(G.reachableSpan(410, 430, [still(400, 700), { start: 0, end: 300, back: 0, on: 400 }]), [410, 430]);
});

test("a box past the edges says by how much on each side", () => {
  assert.deepEqual(G.pastEdges(G.box(290, 0, 40, 30), 320), { left: 0, right: 10, any: true });
  assert.deepEqual(G.pastEdges(G.box(-12, 0, 100, 30), 320), { left: 12, right: 0, any: true });
  // Sub-pixel rounding is not a failure.
  assert.equal(G.pastEdges(G.box(0, 0, 320.6, 30), 320).any, false);
  assert.equal(G.pastEdges(G.box(-0.5, 0, 100, 30), 320).any, false);
});

test("inside the viewport allows a pixel of rounding on each side", () => {
  assert.ok(G.insideViewport(G.box(0, 0, 320, 568), 320, 568));
  assert.ok(G.insideViewport(G.box(-0.8, 10, 100, 40), 320, 568));
  assert.ok(!G.insideViewport(G.box(331, 16, 199, 41), 320, 568)); // the menu link of the audit
  assert.ok(!G.insideViewport(G.box(10, 540, 100, 41), 320, 568));
});

test("intersection and area", () => {
  const common = G.intersect(G.box(0, 0, 100, 20), G.box(50, 10, 100, 20));
  assert.deepEqual([common.left, common.top, common.width, common.height], [50, 10, 50, 10]);
  assert.equal(G.intersect(G.box(0, 0, 10, 10), G.box(10, 0, 10, 10)), null); // touching edges
  assert.equal(G.area(null), 0);
});

test("text boxes that only touch or cross by a sliver do not overlap", () => {
  // Two lines of 20 px whose glyph boxes cross by 2 px (tight line height).
  assert.equal(G.textOverlap(G.box(0, 0, 200, 20), G.box(0, 18, 200, 20)), null);
  // A label drawn over another text.
  assert.ok(G.textOverlap(G.box(0, 0, 200, 20), G.box(20, 5, 100, 20)));
  // A small box that crosses a large one by a corner: under 20 % of the smaller box.
  assert.equal(G.textOverlap(G.box(0, 0, 300, 100), G.box(295, 95, 40, 40)), null);
});

test("overlapping pairs skip related boxes and find the rest", () => {
  const a = { id: "a", box: G.box(0, 0, 100, 20) };
  const b = { id: "b", box: G.box(10, 5, 100, 20) };
  const c = { id: "c", box: G.box(0, 100, 100, 20) };
  const pairs = G.overlappingPairs([c, b, a], () => false);
  assert.deepEqual(pairs.map(([x, y]) => [x.id, y.id]), [["a", "b"]]);
  assert.deepEqual(G.overlappingPairs([a, b], () => true), []);
});

test("a tap target needs 24×24 px", () => {
  assert.ok(G.tooSmall(G.box(0, 0, 18, 45))); // the squeezed logo link of the audit
  assert.ok(G.tooSmall(G.box(0, 0, 117, 20)));
  assert.ok(!G.tooSmall(G.box(0, 0, 24, 24)));
  assert.ok(!G.tooSmall(G.box(0, 0, 23.98, 40))); // rounding of rem sizes
});

test("coverage is the union of the bands, clipped to the screen", () => {
  assert.equal(G.coverage([[0, 100]], 1000), 0.1);
  assert.equal(G.coverage([[0, 100], [50, 200]], 1000), 0.2); // navbar and banner overlap
  assert.equal(G.coverage([[0, 100], [300, 400]], 1000), 0.2);
  assert.equal(G.coverage([[-50, 100]], 1000), 0.1);
  assert.equal(G.coverage([], 1000), 0);
});

test("sizes print in whole pixels", () => {
  assert.equal(G.size(G.box(0, 0, 39.6, 34.2)), "40×34 px");
  assert.equal(G.px(10.4), "10 px");
});

test("a drawn hyphen widens the word by a fifth of an em at each break, at least", () => {
  // 40 px font: 8 px for one break, 16 px for two.
  assert.equal(G.hyphensDrawn(8, 2, 40), true);
  assert.equal(G.hyphensDrawn(7.9, 2, 40), false);
  assert.equal(G.hyphensDrawn(16, 3, 40), true);
  assert.equal(G.hyphensDrawn(13, 3, 40), false); // one hyphen for two breaks
  assert.equal(G.hyphensDrawn(0, 2, 40), false); // a word cut bare
});

// ---------- report labels ----------

function fakeElement(tagName, { id = "", classes = [], parent = null, attrs = {}, text = "" } = {}) {
  return {
    tagName, id, parentElement: parent, textContent: text,
    classList: classes, getAttribute: (name) => (name in attrs ? attrs[name] : null),
  };
}

test("an element is described by its parent and itself, pseudo-element included", () => {
  const body = fakeElement("BODY");
  const section = fakeElement("SECTION", { id: "pour-les-soignants", classes: ["level2", "partie", "partie-pros"], parent: body });
  const h2 = fakeElement("H2", { classes: ["anchored"], parent: section });
  assert.equal(M.describe(h2, "after"), "section#pour-les-soignants.level2.partie > h2.anchored::after");
  assert.equal(M.describe(section), "section#pour-les-soignants.level2.partie");
  assert.equal(M.label(null), "?");
});

test("excerpts are one line and cut with an ellipsis", () => {
  assert.equal(M.excerpt("  Pour les\n  professionnels  "), "Pour les professionnels");
  assert.equal(M.excerpt("x".repeat(50), 10), `${"x".repeat(9)}…`);
  assert.equal(M.excerpt(null), "");
});

test("content of a closed <details> is hidden, its summary is not", () => {
  const closed = { tagName: "DETAILS", parentElement: null, children: [] };
  const summary = { tagName: "SUMMARY", parentElement: closed, contains: (n) => n === summary || n === inSummary };
  const inSummary = { tagName: "SPAN", parentElement: summary };
  closed.children = [summary];
  const inside = { tagName: "P", parentElement: closed };
  const closest = (node) => (sel) => (sel === "details:not([open])" ? findClosed(node) : null);
  const findClosed = (node) => {
    for (let n = node; n; n = n.parentElement) if (n === closed) return closed;
    return null;
  };
  for (const n of [closed, summary, inSummary, inside]) n.closest = closest(n);
  assert.equal(M.inClosedDetails(inside), true);
  assert.equal(M.inClosedDetails(inSummary), false);
  assert.equal(M.inClosedDetails(closed), false);
  assert.equal(M.inClosedDetails(null), false);
});

// ---------- exceptions file ----------

test("globs: * stays in a folder, ** crosses folders", () => {
  assert.ok(globToRegExp("bon-usage/*.html").test("bon-usage/ecraser-couper.html"));
  assert.ok(!globToRegExp("bon-usage/*.html").test("bon-usage/sous/page.html"));
  assert.ok(globToRegExp("**").test("normandie/en/index.html"));
  assert.ok(globToRegExp("index.html").test("index.html"));
  assert.ok(!globToRegExp("index.html").test("indexXhtml")); // the dot is literal
});

test("an exception needs a known rule, a selector and a reason", () => {
  const ok = parseAllowlist({ exceptions: [{ regle: "cible-tactile", selecteur: ".carte a", raison: "Lien de carte agrandi par la carte entière." }] });
  assert.deepEqual(ok.errors, []);
  assert.equal(ok.entries[0].selector, ".carte a");
  const bad = parseAllowlist({ exceptions: [
    { regle: "tactile", selecteur: "a", raison: "Une raison assez longue." },
    { regle: "menu", selecteur: " ", raison: "court" },
    { regle: "menu", selecteur: "a", raison: "Une raison assez longue.", raisons: "faute de frappe" },
    { regle: "menu", selecteur: "a", raison: "Une raison assez longue.", pages: "index.html" },
  ] });
  assert.equal(bad.entries.length, 0);
  assert.ok(bad.errors.some((e) => e.startsWith("exception n° 1 : regle « tactile » inconnue")));
  assert.ok(bad.errors.includes("exception n° 2 : selecteur CSS manquant"));
  assert.ok(bad.errors.includes("exception n° 2 : raison manquante (une phrase)"));
  assert.ok(bad.errors.includes("exception n° 3 : clé inconnue « raisons »"));
  assert.ok(bad.errors.includes("exception n° 4 : pages doit être une liste de textes"));
  assert.deepEqual(parseAllowlist({}).errors, ["le fichier d'exceptions doit contenir une liste « exceptions »"]);
});

test("an exception applies to its pages and profiles only", () => {
  const { entries } = parseAllowlist({ exceptions: [
    { regle: "cible-tactile", selecteur: "a.x", raison: "Raison de la première.", pages: ["bon-usage/*.html"] },
    { regle: "texte-petit", selecteur: "sup", raison: "Raison de la seconde.", profils: ["iphone-se", "pixel-7-sombre"] },
  ] });
  assert.deepEqual(entriesFor(entries, "bon-usage/a.html", "pixel-7-clair").map((e) => e.index), [0]);
  assert.deepEqual(entriesFor(entries, "index.html", "iphone-se-clair").map((e) => e.index), [1]);
  assert.deepEqual(entriesFor(entries, "index.html", "pixel-7-sombre").map((e) => e.index), [1]);
  assert.deepEqual(entriesFor(entries, "index.html", "pixel-7-clair"), []);
  // "iphone-se" is a device, not the start of another one's name.
  assert.deepEqual(entriesFor(entries, "index.html", "iphone-sexy-clair"), []);
});

test("an exception names known profiles only", () => {
  const entry = (profils) => ({ regle: "texte-petit", selecteur: "sup", raison: "Une raison assez longue.", profils });
  const bad = parseAllowlist({ exceptions: [entry(["iphone-se", "iphone-es", "pixel-7-foncé"])] });
  assert.equal(bad.entries.length, 0);
  assert.deepEqual(bad.errors.map((e) => e.replace(/ \(.*$/, "")), [
    "exception n° 1 : profil « iphone-es » inconnu", "exception n° 1 : profil « pixel-7-foncé » inconnu",
  ]);
  assert.match(bad.errors[0], /\(iphone-se, iphone-13, pixel-7, seuls ou suivis de -clair ou -sombre\)$/);
  for (const id of PROFILES.map((p) => p.id)) assert.deepEqual(parseAllowlist({ exceptions: [entry([id])] }).errors, []);
  assert.deepEqual(parseAllowlist({ exceptions: [entry(["iphone-13"])] }).errors, []);
});

test("a profile is named by its id or its device", () => {
  assert.ok(matchesProfile("iphone-se-clair", "iphone-se-clair"));
  assert.ok(matchesProfile("iphone-se-clair", "iphone-se"));
  assert.ok(!matchesProfile("iphone-sexy-clair", "iphone-se"));
});

// ---------- report ----------

test("findings group by rule and element across pages and profiles", () => {
  const f = (rule, element, detail) => ({ rule, element, text: "professionnels de santé", detail });
  const groups = groupFindings([
    { page: "b.html", profile: "iphone-se-clair", findings: [f("defilement", "h2::after", "contenu de 316 px")] },
    { page: "a.html", profile: "iphone-se-sombre", findings: [f("defilement", "h2::after", "contenu de 310 px"), f("menu", "a.nav-link", "hors de l'écran")] },
  ]);
  assert.equal(groups.length, 2);
  assert.equal(groups[0].rule, "defilement");
  assert.equal(groups[0].count, 2);
  assert.deepEqual([...groups[0].pages].sort(), ["a.html", "b.html"]);
  const text = formatReport(groups);
  assert.match(text, /La page défile de côté — 2 constat\(s\) sur 2 page\(s\)/);
  assert.match(text, /• h2::after « professionnels de santé »/);
  assert.match(text, /profils : iphone-se-clair, iphone-se-sombre/);
  assert.match(text, /pages \(2\) : a\.html, b\.html/);
  assert.equal(formatReport([]), "");
});

test("long lists of pages wrap under their first item", () => {
  const lines = wrap("pages : ", ["aaaa.html", "bbbb.html", "cccc.html"], 26).split("\n");
  assert.deepEqual(lines, ["pages : aaaa.html,", "        bbbb.html,", "        cccc.html"]);
});

// ---------- server ----------

function site() {
  const root = mkdtempSync(join(tmpdir(), "check-mobile-"));
  mkdirSync(join(root, "bon-usage"));
  writeFileSync(join(root, "index.html"), "<p>accueil</p>");
  writeFileSync(join(root, "404.html"), "<p>introuvable</p>");
  writeFileSync(join(root, "bon-usage", "index.html"), "<p>bon usage</p>");
  writeFileSync(join(root, "bon-usage", "ecraser-couper.html"), "<p>écraser</p>");
  writeFileSync(join(root, "style.css"), "p {}");
  return root;
}

test("requests are routed as on GitHub Pages, under the subpath only", () => {
  const root = site();
  const P = "/pharmacovigilance-normandie/";
  try {
    assert.equal(route(root, P, `${P}`).file, join(root, "index.html"));
    assert.equal(route(root, P, `${P}bon-usage/`).file, join(root, "bon-usage", "index.html"));
    assert.deepEqual(route(root, P, `${P}bon-usage`), { status: 301, location: `${P}bon-usage/` });
    assert.deepEqual(route(root, P, "/pharmacovigilance-normandie"), { status: 301, location: P });
    assert.equal(route(root, P, `${P}bon-usage/ecraser-couper?x=1`).file, join(root, "bon-usage", "ecraser-couper.html"));
    assert.equal(route(root, P, `${P}style.css`).status, 200);
    assert.deepEqual(route(root, P, `${P}absent.html`), { status: 404, file: join(root, "404.html") });
    assert.equal(route(root, P, "/style.css").status, 404); // outside the subpath
    assert.equal(route(root, P, `${P}..%2F..%2Fsecret`).status, 404); // no way out of the folder
    assert.equal(route(root, P, `${P}%E0%A4%A`).status, 400);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("the server answers with the file and its type", async () => {
  const root = site();
  const server = await serve(root, "/pharmacovigilance-normandie/");
  try {
    // Quarto's page script treats only localhost (or the site-url) as internal.
    assert.match(server.url, /^http:\/\/localhost:\d+\/pharmacovigilance-normandie\/$/);
    const page = await fetch(`${server.url}bon-usage/ecraser-couper.html`);
    assert.equal(page.status, 200);
    assert.equal(page.headers.get("content-type"), "text/html; charset=utf-8");
    assert.equal(await page.text(), "<p>écraser</p>");
    const missing = await fetch(`${server.url}absent.html`);
    assert.equal(missing.status, 404);
    assert.equal(await missing.text(), "<p>introuvable</p>");
    const folder = await fetch(`${server.url}bon-usage`, { redirect: "manual" });
    assert.equal(folder.status, 301);
  } finally {
    await server.close();
    rmSync(root, { recursive: true, force: true });
  }
});

const IPV6 = Object.values(networkInterfaces()).flat().some((i) => i.address === "::1");

test("the server answers on both loopback addresses", { skip: IPV6 ? false : "pas d'IPv6 local" }, async () => {
  const root = site();
  const server = await serve(root, "/pharmacovigilance-normandie/");
  const at = (host) => fetch(server.url.replace("localhost", host));
  try {
    for (const host of ["127.0.0.1", "[::1]"]) assert.equal((await at(host)).status, 200, host);
  } finally {
    await server.close();
    rmSync(root, { recursive: true, force: true });
  }
  for (const host of ["127.0.0.1", "[::1]"]) await assert.rejects(at(host), host);
});

// A fake listen(port, host): ports from 5000 up, errors for ::1 in the order given.
function fakeListen(errors) {
  const closed = [];
  let port = 5000;
  const listen = async (wanted, host) => {
    if (host === "::1") {
      const code = errors.shift();
      if (code) throw Object.assign(new Error(code), { code });
    }
    const mine = wanted || (port += 1);
    return { host, port: mine, close: async () => closed.push(`${host}:${mine}`) };
  };
  return { listen, closed };
}

test("the server does without IPv6, changes port when ::1 has it taken, and closes on other errors", async () => {
  const none = fakeListen(["EADDRNOTAVAIL"]);
  assert.deepEqual((await listenOnLoopback(none.listen)).map((s) => s.host), ["127.0.0.1"]);
  assert.deepEqual(none.closed, []);
  const taken = fakeListen(["EADDRINUSE", null]);
  assert.deepEqual((await listenOnLoopback(taken.listen)).map((s) => `${s.host}:${s.port}`), ["127.0.0.1:5002", "::1:5002"]);
  assert.deepEqual(taken.closed, ["127.0.0.1:5001"]);
  const broken = fakeListen(["EMFILE"]);
  await assert.rejects(listenOnLoopback(broken.listen), /EMFILE/);
  assert.deepEqual(broken.closed, ["127.0.0.1:5001"]);
  const always = fakeListen(Array(20).fill("EADDRINUSE"));
  await assert.rejects(listenOnLoopback(always.listen), /EADDRINUSE/);
});

test("a Playwright error gives its first line and the last reason of its call log", () => {
  const log = (...why) => ["locator.tap: Timeout 15000ms exceeded.", "Call log:",
    "  - waiting for locator('.navbar-toggler').first()", "  - attempting tap action", ...why].join("\n");
  assert.equal(actionError(log("    - element is not stable", "    - element is not visible")),
    "locator.tap: Timeout 15000ms exceeded. ; element is not visible");
  const cover = `    - <div class="bandeau">${"x".repeat(200)}</div> intercepts pointer events`;
  const message = actionError(log("    - element is not stable", cover));
  assert.match(message, /^locator\.tap: Timeout 15000ms exceeded\. ; <div class="bandeau">x+… intercepts pointer events$/);
  assert.ok(message.length < 200);
  assert.equal(actionError(log()), "locator.tap: Timeout 15000ms exceeded.");
  assert.equal(actionError(new Error("page crashed").message), "page crashed");
});

test("a Playwright error never gives the success line as its reason", () => {
  const log = (...lines) => ["locator.tap: Timeout 15000ms exceeded.", "Call log:", ...lines].join("\n");
  assert.equal(actionError(log("    - <div> intercepts pointer events", "  - retrying tap action",
    "    - element is visible, enabled and stable")),
  "locator.tap: Timeout 15000ms exceeded. ; <div> intercepts pointer events");
  assert.equal(actionError(log("  - attempting tap action", "    - element is visible and stable")),
    "locator.tap: Timeout 15000ms exceeded.");
  assert.equal(actionError(log("    - element is outside of the viewport")),
    "locator.tap: Timeout 15000ms exceeded. ; element is outside of the viewport");
  assert.equal(actionError(log("    - element was detached from the DOM, retrying")),
    "locator.tap: Timeout 15000ms exceeded. ; element was detached from the DOM, retrying");
});

test("a Playwright error drops the count of a collapsed call-log line", () => {
  // compressCallLog writes a repeated block's first line as "N × line", its others as "- line".
  const log = (...lines) => ["locator.tap: Timeout 15000ms exceeded.", "Call log:", ...lines].join("\n");
  assert.equal(actionError(log("    57 × <div class=\"bandeau\"> intercepts pointer events")),
    "locator.tap: Timeout 15000ms exceeded. ; <div class=\"bandeau\"> intercepts pointer events");
  assert.equal(actionError(log("    12 × element is not stable")),
    "locator.tap: Timeout 15000ms exceeded. ; element is not stable");
  assert.equal(actionError(log("  3 × waiting for element to be visible, enabled and stable",
    "       - element is not visible")),
  "locator.tap: Timeout 15000ms exceeded. ; element is not visible");
});

test("a Playwright error reads its call log through the colour codes", () => {
  // With colour on (always on Windows), Playwright dims every call-log line (ESC[2m … ESC[22m).
  const dim = (line) => `\x1b[2m${line}\x1b[22m`;
  const message = ["locator.tap: Timeout 2500ms exceeded.", "Call log:", dim("  - attempting tap action"),
    dim("    2 × waiting for element to be visible, enabled and stable"), dim("      - element is visible, enabled and stable"),
    dim("      - <div class=\"voile\"></div> intercepts pointer events"), dim("    - retrying tap action"),
    dim("      - waiting 500ms")].join("\n");
  assert.equal(actionError(message), "locator.tap: Timeout 2500ms exceeded. ; <div class=\"voile\"></div> intercepts pointer events");
});

test("a Playwright error drops a reason that a later attempt cleared", () => {
  // Each attempt logs its failure last, then "retrying"; a timeout cuts the attempt under way.
  const log = (...lines) => ["locator.tap: Timeout 15000ms exceeded.", "Call log:", ...lines].join("\n");
  const timeout = "locator.tap: Timeout 15000ms exceeded.";
  // The tap was sent: every check before it passed.
  assert.equal(actionError(log("  - attempting tap action", "    - element is not visible",
    "  - retrying tap action", "    - element is visible, enabled and stable", "    - scrolling into view if needed",
    "    - done scrolling", "    - performing tap action")), timeout);
  // Stable and enabled now; the attempt under way has not reached the tap.
  assert.equal(actionError(log("    - element is not stable", "  - retrying tap action",
    "    - element is visible, enabled and stable", "    - scrolling into view if needed")), timeout);
  assert.equal(actionError(log("  - element was detached from the DOM, retrying", "  - attempting tap action",
    "    - element is visible, enabled and stable")), timeout);
  // "Not visible" can also come from the tap point, checked after the states: it holds until the tap.
  assert.equal(actionError(log("    - element is not visible", "  - retrying tap action",
    "    - element is visible, enabled and stable")), `${timeout} ; element is not visible`);
  // A cover found after the tap is the cause, even though the tap was performed.
  assert.equal(actionError(log("    - element is not stable", "  - retrying tap action", "    - performing tap action",
    "    - <div> intercepts pointer events", "  - retrying tap action", "    - waiting 20ms")),
  `${timeout} ; <div> intercepts pointer events`);
});
