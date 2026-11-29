// What measure.js shares between its rules: report labels, the page's context and its
// exceptions, what is shown, and which ancestors clip or scroll an element.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./geometry.js"));
  else root.CheckMobilePage = factory(root.CheckMobileGeometry);
})(typeof self !== "undefined" ? self : this, function (G) {
  "use strict";

  const MARK = "data-check-mobile";
  const PSEUDO = "data-check-mobile-pseudo";
  const SVG_NS = "http://www.w3.org/2000/svg";
  const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "LINK", "META"]);

  // ---------- Report labels ----------

  function excerpt(text, max = 40) {
    const t = String(text || "").replace(/\s+/g, " ").trim();
    return t.length > max ? `${t.slice(0, max - 1)}…` : t;
  }

  function label(el) {
    if (!el || !el.tagName) return "?";
    let s = el.tagName.toLowerCase();
    if (el.id) s += `#${el.id}`;
    for (const c of Array.from(el.classList || []).slice(0, 2)) s += `.${c}`;
    return s;
  }

  // "parent > element::pseudo": stable from one page to the next, so findings group.
  function describe(el, pseudo) {
    const parent = el && el.parentElement;
    const context = parent && parent.tagName !== "BODY" && parent.tagName !== "HTML" ? `${label(parent)} > ` : "";
    return context + label(el) + (pseudo ? `::${pseudo}` : "");
  }

  function textOf(el) {
    if (!el || el.tagName === "HTML" || el.tagName === "BODY") return "";
    const get = (name) => (el.getAttribute ? el.getAttribute(name) : null);
    return get("aria-label") || el.textContent || get("alt") || get("title") || el.value || "";
  }

  // ---------- Context: viewport, style cache, allowlist ----------

  function context(win, options) {
    const doc = win.document;
    const styles = new Map();
    const rects = new Map();
    const ctx = {
      win, doc, options, vw: options.width, vh: options.height,
      visible: new Map(), hidden: new Map(), sideways: new Map(), ranges: new Map(), used: new Set(), errors: [], allow: {},
      style: (el) => styles.get(el) || styles.set(el, win.getComputedStyle(el)).get(el),
      rect: (el) => rects.get(el) || rects.set(el, G.fromRect(el.getBoundingClientRect())).get(el),
    };
    for (const entry of options.allow || []) {
      try {
        doc.querySelector(entry.selector);
        (ctx.allow[entry.rule] = ctx.allow[entry.rule] || []).push(entry);
      } catch (e) {
        ctx.errors.push(`exception n° ${entry.index + 1} : sélecteur CSS invalide « ${entry.selector} »`);
      }
    }
    if (!doc.getElementById("check-mobile-style")) {
      const style = doc.createElement("style");
      style.id = "check-mobile-style";
      style.textContent = `[${PSEUDO}="after"]::after, [${PSEUDO}="before"]::before { display: none !important; }`;
      doc.head.appendChild(style);
    }
    return ctx;
  }

  // Whether an exception covers `el`: its selector matches the element or, unless `self`, one
  // around it.
  function allowed(ctx, rule, el, { self = false } = {}) {
    for (const entry of ctx.allow[rule] || []) {
      if (self ? el.matches(entry.selector) : el.closest && el.closest(entry.selector)) {
        ctx.used.add(entry.index);
        return true;
      }
    }
    return false;
  }

  function finding(ctx, rule, el, detail, extra = {}) {
    if (el && el.setAttribute) {
      const marks = (el.getAttribute(MARK) || "").split(" ").filter(Boolean);
      if (!marks.includes(rule)) el.setAttribute(MARK, marks.concat(rule).join(" "));
    }
    const text = extra.text != null ? extra.text : textOf(el);
    return { rule, element: describe(el, extra.pseudo), text: excerpt(text), detail };
  }

  // What `read` returns while `el` has the styles `props`, whatever the page's. The styles come
  // back before the element's own transition does, so that nothing moves on the way back.
  function withStyle(el, props, read) {
    const kept = el.getAttribute("style");
    const restore = () => (kept == null ? el.removeAttribute("style") : el.setAttribute("style", kept));
    const set = (styles) => {
      restore();
      for (const [name, value] of Object.entries({ ...styles, transition: "none" })) el.style.setProperty(name, value, "important");
    };
    set(props);
    const out = read();
    set({});
    el.getBoundingClientRect();
    restore();
    return out;
  }

  // ---------- What is shown ----------

  function inSvg(el) {
    return el.namespaceURI === SVG_NS && el.ownerSVGElement != null;
  }

  // Content of a closed <details> is not shown, except its <summary>.
  function inClosedDetails(el) {
    const details = el && el.closest ? el.closest("details:not([open])") : null;
    if (!details) return false;
    const summary = Array.from(details.children).find((c) => c.tagName === "SUMMARY");
    if (el === details || (summary && summary.contains(el))) return inClosedDetails(details.parentElement);
    return true;
  }

  function clipsAway(s, width, height) {
    return Boolean(s.clip && s.clip !== "auto")
      || /inset\(\s*50%|circle\(\s*0/.test(s.clipPath || "")
      || ((width <= 1 || height <= 1) && s.overflow !== "visible");
  }

  // Screen-reader-only text: clipped to nothing (Bootstrap's .visually-hidden and the like).
  function clippedAway(el, ctx) {
    if (!el || el.tagName === "BODY") return false;
    if (ctx.hidden.has(el)) return ctx.hidden.get(el);
    const r = ctx.rect(el);
    const result = clipsAway(ctx.style(el), r.width, r.height) || clippedAway(el.parentElement, ctx);
    ctx.hidden.set(el, result);
    return result;
  }

  function visible(el, ctx) {
    if (ctx.visible.has(el)) return ctx.visible.get(el);
    let result = !SKIP_TAGS.has(el.tagName) && el.getClientRects().length > 0;
    if (result && el.checkVisibility) result = el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
    else if (result) result = ctx.style(el).visibility === "visible";
    result = result && !inClosedDetails(el) && !clippedAway(el, ctx);
    ctx.visible.set(el, result);
    return result;
  }

  // ---------- Which ancestors clip or scroll an element ----------

  function fixedContainer(s) {
    const backdrop = s.backdropFilter || s.webkitBackdropFilter || "none";
    return s.transform !== "none" || s.filter !== "none" || s.perspective !== "none" || backdrop !== "none"
      || /paint|layout|strict|content/.test(s.contain || "") || /transform|filter|perspective/.test(s.willChange || "");
  }

  function closest(el, test) {
    for (let node = el; node; node = node.parentElement) if (test(node)) return node;
    return null;
  }

  // Whether `el` stays in place when the page scrolls: it, or a box around it, is fixed, and no
  // transformed box that scrolls holds it.
  function inFixed(ctx, el) {
    const fixed = closest(el, (node) => node !== ctx.doc.body && node !== ctx.doc.documentElement && ctx.style(node).position === "fixed");
    if (!fixed) return false;
    const holder = closest(fixed.parentElement, (node) => node !== ctx.doc.documentElement && fixedContainer(ctx.style(node)));
    return !holder || inFixed(ctx, holder);
  }

  // overflow only applies to block, flex and grid boxes: a table at overflow: hidden,
  // for one, still lets its rows spill (WebKit and Chromium).
  const NO_OVERFLOW = /^(inline|contents|table|inline-table|table-row|table-row-group|table-header-group|table-footer-group|table-column|table-column-group)$/;

  function overflows(s) {
    return { x: s.overflowX !== "visible" && !NO_OVERFLOW.test(s.display), y: s.overflowY !== "visible" && !NO_OVERFLOW.test(s.display) };
  }

  // Whether the style of `el` asks to scroll it sideways: overflow-y: auto alone makes
  // overflow-x compute to auto too, but nobody means to scroll such a box sideways. Without
  // its overflow-y, only an overflow-x that was asked for still scrolls.
  function meantSideways(ctx, el) {
    const s = ctx.style(el);
    if (!/auto|scroll/.test(s.overflowX) || !overflows(s).x) return false;
    if (!ctx.sideways.has(el)) {
      const asked = withStyle(el, { "overflow-y": "visible" }, () => ctx.win.getComputedStyle(el).overflowX);
      ctx.sideways.set(el, /auto|scroll/.test(asked));
    }
    return ctx.sideways.get(el);
  }

  // Whether there is more to see below in `el`. Less than a letter is not: tight lines pass
  // the bottom of their box by a few pixels.
  function scrollsDown(ctx, el) {
    const s = ctx.style(el);
    return /auto|scroll/.test(s.overflowY) && overflows(s).y && el.scrollHeight > el.clientHeight + parseFloat(s.fontSize);
  }

  // Ancestors whose overflow cuts or scrolls `el`, following containing blocks: an
  // absolute box escapes its static ancestors, a fixed box all but a transformed one.
  // <html> and <body> are left out: what they cut is lost, not scrollable.
  function clippers(el, ctx) {
    const out = [];
    let position = ctx.style(el).position;
    for (let node = el.parentElement; node && node !== ctx.doc.body && node !== ctx.doc.documentElement; node = node.parentElement) {
      const s = ctx.style(node);
      const contains = position === "fixed" ? fixedContainer(s)
        : position === "absolute" ? s.position !== "static" || fixedContainer(s) : true;
      if (!contains) continue;
      position = s.position;
      const { x, y } = overflows(s);
      if (x || y) out.push({ node, x, y });
    }
    return out;
  }

  // Where a clipper shows its content, without limit on a side it does not clip.
  function view(c, ctx) {
    const r = ctx.rect(c.node);
    const left = r.left + c.node.clientLeft;
    const top = r.top + c.node.clientTop;
    return {
      left: c.x ? left : -1e9, right: c.x ? left + c.node.clientWidth : 1e9,
      top: c.y ? top : -1e9, bottom: c.y ? top + c.node.clientHeight : 1e9,
    };
  }

  // The part of box `b` of `el` left visible by the ancestors that clip it, or null.
  function visibleBox(el, b, ctx) {
    let out = b;
    for (const c of clippers(el, ctx)) {
      out = G.intersect(out, view(c, ctx));
      if (!out) return null;
    }
    return out;
  }

  const STILL = { back: 0, on: 0 };

  // How far a reader can scroll `el` from where it stands, on each axis: `back` to its start,
  // `on` to its end. Tried, not computed: a column-reverse box, for one, starts at its end.
  function scrollRange(ctx, el) {
    if (ctx.ranges.has(el)) return ctx.ranges.get(el);
    const s = ctx.style(el);
    const x = /auto|scroll/.test(s.overflowX);
    const y = /auto|scroll/.test(s.overflowY);
    if (!x && !y) return { x: STILL, y: STILL };
    const [left, top] = [el.scrollLeft, el.scrollTop];
    const tryTo = (px) => {
      el.scrollTo({ left: x ? px : left, top: y ? px : top, behavior: "instant" });
      return { x: el.scrollLeft, y: el.scrollTop };
    };
    const start = tryTo(-1e6);
    const end = tryTo(1e6);
    el.scrollTo({ left, top, behavior: "instant" });
    const range = { x: { back: left - start.x, on: end.x - left }, y: { back: top - start.y, on: end.y - top } };
    ctx.ranges.set(el, range);
    return range;
  }

  // The part of box `b`, as it stands, that a reader can bring into view through `list`
  // (clippers, from the inside out): an axis that scrolls brings it in, a hidden one cuts it.
  // `page`: with a whole `list`, the box of the page where a reader can go.
  function reachableBox(b, list, ctx, page = null) {
    const boxes = list.map((c) => {
      const range = scrollRange(ctx, c.node);
      return { view: view(c, ctx), x: c.x ? range.x : STILL, y: c.y ? range.y : STILL };
    });
    if (page) boxes.push({ view: page, x: STILL, y: STILL });
    const across = G.reachableSpan(b.left, b.right, boxes.map((o) => ({ start: o.view.left, end: o.view.right, ...o.x })));
    const down = G.reachableSpan(b.top, b.bottom, boxes.map((o) => ({ start: o.view.top, end: o.view.bottom, ...o.y })));
    return across && down ? G.box(across[0], down[0], across[1] - across[0], down[1] - down[0]) : null;
  }

  function hasAncestorIn(el, set) {
    for (let node = el.parentElement; node; node = node.parentElement) if (set.has(node)) return true;
    return false;
  }

  function outermost(list) {
    return list.filter((a) => !list.some((b) => b !== a && b.el.contains(a.el)));
  }

  function deepest(list) {
    return list.filter((a) => !list.some((b) => b !== a && a.el.contains(b.el)));
  }

  return {
    MARK, PSEUDO, SKIP_TAGS, excerpt, label, describe, textOf, context, allowed, finding, withStyle, inSvg,
    inClosedDetails, clipsAway, visible, inFixed, overflows, meantSideways, scrollsDown, clippers, view, visibleBox,
    reachableBox, hasAncestorIn, outermost, deepest,
  };
});
