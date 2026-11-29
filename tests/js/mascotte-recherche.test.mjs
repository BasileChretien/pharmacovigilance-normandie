// Tests for _includes/mascotte-recherche.html (the mascot in the empty state of the site
// search, docs/mascotte/README.md). Run: npm run test:js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("../../_includes/mascotte-recherche.html", import.meta.url), "utf8");
const SCRIPT = html.match(/<script>([\s\S]*)<\/script>/)[1];
const VIDE = ".quarto-search-no-results:not(.no-query)";

const OFFSET = 'meta[name="quarto:offset"]';

// JavaScript's own names (Array, Object…), which the script may use freely. Not globalThis,
// which is the page.
const JS = new Set(vm.runInNewContext("Object.getOwnPropertyNames(globalThis)"));
JS.delete("globalThis");

// A page with Quarto's offset <meta>, and the "no results" boxes the search draws. The script
// gets only what it needs to place the mascot; whatever else it reads is listed in reads().
function page({ path = "/pharmacovigilance-normandie/comprendre/frequences.html", offset = "../", script = SCRIPT } = {}) {
  const boxes = [];
  let observer = null;
  const reads = [];
  const raw = new WeakMap(); // watched object -> the object itself
  const bare = (object) => raw.get(object) || object;
  function watch(object, name, allowed, has = Reflect.has) {
    const watched = new Proxy(object, {
      has,
      get(target, key) {
        if (typeof key === "symbol") { return undefined; }
        if (!allowed.includes(key)) { reads.push(`${name}.${key}`); }
        const value = Reflect.get(target, key);
        return typeof value === "function" ? value.bind(target) : value;
      },
    });
    raw.set(watched, object);
    return watched;
  }
  function expected(sel, wanted) {
    if (sel !== wanted) { reads.push(`selector ${sel}`); }
    return sel === wanted;
  }
  const element = (object, allowed) => object && watch(object, "element", allowed);

  const address = { pathname: path, href: `https://example.org${path}` };
  const body = { tag: "body", baseURI: address.href };
  const document = watch({
    body: element(body, []),
    querySelector: (sel) => (expected(sel, OFFSET) ? { getAttribute: () => offset } : null),
    querySelectorAll: (sel) => (expected(sel, VIDE) ? boxes : []),
    createElement: (tag) => element(
      { tag, className: "", attrs: {}, href: address.href, setAttribute(k, v) { this.attrs[k] = v; } },
      ["className", "setAttribute"],
    ),
    location: address,
    URL: address.href,
    documentURI: address.href,
    baseURI: address.href,
  }, "document", ["body", "querySelector", "querySelectorAll", "createElement"]);
  const window = watch({
    document,
    location: address,
    MutationObserver: class {
      constructor(fn) { this.fn = fn; observer = this; }
      observe(target, options) { this.target = bare(target); this.options = options; }
    },
  }, "window", ["document", "MutationObserver"]);
  // `with` sends every bare name of the script through the proxy, `typeof location` included.
  const globals = watch(
    { window, document, location: address, self: window, top: window, globalThis: window },
    "global", ["window", "document"], (target, key) => !JS.has(key),
  );
  vm.runInNewContext(`with (globals) {${script}
}`, { globals });
  return {
    observer: () => observer,
    reads: () => reads,
    addBox() {
      const box = {
        children: [],
        get firstChild() { return element(this.children[0], []) || null; },
        insertBefore(el, ref) {
          const at = ref ? this.children.indexOf(bare(ref)) : this.children.length;
          this.children.splice(at, 0, bare(el));
        },
        querySelector(sel) {
          return (expected(sel, ".mascotte") && this.children.find((c) => c.className === "mascotte")) || null;
        },
      };
      boxes.push(element(box, ["firstChild", "insertBefore", "querySelector"]));
      return box;
    },
  };
}

test("an empty search shows one decorative mascot, found from the page's offset", () => {
  const p = page();
  const obs = p.observer();
  assert.equal(obs.target.tag, "body");
  assert.deepEqual({ ...obs.options }, { childList: true, subtree: true });
  const box = p.addBox();
  box.children.push({ className: "texte" });
  obs.fn();
  obs.fn(); // the search redraws often: still one mascot
  assert.equal(box.children.length, 2);
  const img = box.children[0];
  assert.equal(img.tag, "img");
  assert.equal(img.className, "mascotte");
  assert.equal(img.attrs.src, "../assets/img/mascotte/mascotte-recherche.svg");
  assert.equal(img.attrs.alt, "");
  assert.equal(img.attrs["aria-hidden"], "true");
});

test("the 404 page, served at any address, gives an absolute offset", () => {
  const p = page({ path: "/pharmacovigilance-normandie/nimporte/ou.html", offset: "/pharmacovigilance-normandie/" });
  const box = p.addBox();
  p.observer().fn();
  assert.equal(box.children[0].attrs.src, "/pharmacovigilance-normandie/assets/img/mascotte/mascotte-recherche.svg");
});

test("every page shows it: the script never reads the page's address", () => {
  // A list of addresses once kept the mascot off medicine and alert pages; its variant is
  // a gentle one, fit for every page (tests/test_mascotte.py). Each page has the offset
  // Quarto writes for it (as in the rendered _site/).
  for (const [path, offset] of [
    ["/pharmacovigilance-normandie/medicaments/classes/ains.html", "../../"],
    ["/pharmacovigilance-normandie/actualites/posts/alertes-officielles.html", "../../"],
    ["/pharmacovigilance-normandie/que-faire-effet-indesirable", "./"],
  ]) {
    const p = page({ path, offset });
    const box = p.addBox();
    p.observer().fn();
    assert.equal(box.children[0].attrs.src, `${offset}assets/img/mascotte/mascotte-recherche.svg`, path);
    assert.deepEqual(p.reads(), [], path);
  }
});

test("the fake page lists every other read, so the test above sees the address", () => {
  for (const read of [
    "location.href",
    "typeof location",
    "self.location",
    "top.location",
    "globalThis.location",
    "window.location",
    "document.location",
    "document.URL",
    "document.documentURI",
    "document.baseURI",
    "document.body.baseURI",
    "document.createElement('a').href",
    "document.querySelector('link[rel=canonical]')",
    "document.querySelector('meta[property=\"og:url\"]')",
    "history.state",
  ]) {
    const p = page({ script: `try { ${read}; } catch (e) { /* a read on something absent */ }` });
    assert.notEqual(p.reads().length, 0, read);
  }
});
