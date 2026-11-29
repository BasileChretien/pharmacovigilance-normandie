// In-page measurements of the phone-layout check (tools/checks/check_mobile.mjs,
// docs/mobile.md). The check loads geometry.js then this file in each page and calls
// CheckMobile.measure(window, options), then CheckMobile.menu(window, options) once the
// menu is open. Each returns plain findings {rule, element, text, detail} and marks the
// elements it reports with data-check-mobile="<rule>" for the screenshots.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./geometry.js"));
  else root.CheckMobile = factory(root.CheckMobileGeometry);
})(typeof self !== "undefined" ? self : this, function (G) {
  "use strict";

  const MARK = "data-check-mobile";
  const PSEUDO = "data-check-mobile-pseudo";
  const SVG_NS = "http://www.w3.org/2000/svg";
  const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "LINK", "META"]);
  // What a finger can tap (WCAG 2.5.8 targets).
  const TARGETS = [
    "a[href]", "button", "input:not([type=hidden])", "select", "textarea", "summary",
    "[role=button]", "[role=link]", "[role=tab]", "[role=checkbox]", "[role=switch]", "[role=menuitem]",
  ].join(", ");
  const RULES = ["defilement", "hors-ecran", "coupe", "entete", "menu", "chevauchement", "cible-tactile", "texte-petit", "mot-coupe", "debord"];
  // Titles and menu items, where a word cut in two is read as two words. Body text is left
  // alone: DOIs and codes such as CPMP/EWP/QWP/1401/98 are meant to break.
  const WORD_SCOPE = ".quarto-title-banner .title, h1, h2, h3, .navbar-title, .navbar .nav-link";
  const WORD_MIN = 8; // letters
  // Where a word may break: space, hyphen, soft hyphen, dashes (U+2012 to U+2014), slash,
  // zero-width space. A non-breaking hyphen (U+2011) joins.
  const WORD = /[^\s\-\u2010\u00ad\u2012-\u2014/\u200b]+/g;
  const OVERHANG = 2; // px past the block's content box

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
      visible: new Map(), hidden: new Map(), used: new Set(), errors: [], allow: {},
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

  function allowed(ctx, rule, el) {
    for (const entry of ctx.allow[rule] || []) {
      if (el.closest && el.closest(entry.selector)) {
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

  // Screen-reader-only text: clipped to nothing (Bootstrap's .visually-hidden and the like).
  function clippedAway(el, ctx) {
    if (!el || el.tagName === "BODY") return false;
    if (ctx.hidden.has(el)) return ctx.hidden.get(el);
    const s = ctx.style(el);
    const r = ctx.rect(el);
    const own = (s.clip && s.clip !== "auto")
      || /inset\(\s*50%|circle\(\s*0/.test(s.clipPath || "")
      || ((r.width <= 1 || r.height <= 1) && s.overflow !== "visible");
    const result = Boolean(own) || clippedAway(el.parentElement, ctx);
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

  // overflow only applies to block, flex and grid boxes: a table at overflow: hidden,
  // for one, still lets its rows spill (WebKit and Chromium).
  const NO_OVERFLOW = /^(inline|contents|table|inline-table|table-row|table-row-group|table-header-group|table-footer-group|table-column|table-column-group)$/;

  function overflows(s) {
    return { x: s.overflowX !== "visible" && !NO_OVERFLOW.test(s.display), y: s.overflowY !== "visible" && !NO_OVERFLOW.test(s.display) };
  }

  function scrollsSideways(ctx, el) {
    const s = ctx.style(el);
    return (s.overflowX === "auto" || s.overflowX === "scroll") && overflows(s).x;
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

  // The part of box `b` of `el` left visible by the ancestors that clip it, or null.
  function visibleBox(el, b, ctx, list = clippers(el, ctx)) {
    let out = b;
    for (const c of list) {
      const r = ctx.rect(c.node);
      const left = c.x ? r.left + c.node.clientLeft : -1e9;
      const top = c.y ? r.top + c.node.clientTop : -1e9;
      const right = c.x ? left + c.node.clientWidth : 1e9;
      const bottom = c.y ? top + c.node.clientHeight : 1e9;
      out = G.intersect(out, { left, top, right, bottom });
      if (!out) return null;
    }
    return out;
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

  // ---------- Elements past the edges of the screen ----------

  function edgeOffenders(ctx) {
    const offenders = [];
    const set = new Set();
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      if (inSvg(el) || !visible(el, ctx)) continue;
      const b = ctx.rect(el);
      if (b.width < 1 || b.height < 1) continue;
      const edges = G.pastEdges(b, ctx.vw);
      if (!edges.any || clippers(el, ctx).some((c) => c.x) || hasAncestorIn(el, set)) continue;
      set.add(el);
      offenders.push({ el, box: b, edges, fixed: inFixed(ctx, el) });
    }
    return offenders;
  }

  function edgeFinding(ctx, o) {
    const sides = [];
    if (o.edges.left) sides.push(`${G.px(o.edges.left)} à gauche`);
    if (o.edges.right) sides.push(`${G.px(o.edges.right)} à droite`);
    const fixed = o.fixed ? " (fixe, hors du défilement)" : "";
    return finding(ctx, "hors-ecran", o.el, `${G.size(o.box)}${fixed}, dépasse de ${sides.join(" et ")}`);
  }

  // ---------- Sideways scrolling and its cause ----------

  // Boxes whose content (pseudo-elements included) is wider than the box and reaches past
  // the right edge of the screen without an ancestor to clip it.
  function contentSpills(ctx) {
    const out = [];
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      if (el.clientWidth === 0 || inSvg(el) || !visible(el, ctx) || inFixed(ctx, el)) continue;
      if (overflows(ctx.style(el)).x || el.scrollWidth <= el.clientWidth + G.TOLERANCE) continue;
      const r = ctx.rect(el);
      if (r.left + el.clientLeft + el.scrollWidth <= ctx.vw + G.TOLERANCE) continue;
      if (clippers(el, ctx).some((c) => c.x)) continue;
      out.push({ el, content: el.scrollWidth, inner: el.clientWidth });
    }
    return out;
  }

  // Text a ::before or ::after writes: its strings without the alternative text ("…" / "alt"),
  // or its counter. Empty for an icon (a private-use character) or a decoration.
  function pseudoText(style) {
    if (!style.content || style.content === "none" || style.content === "normal" || style.display === "none") return "";
    const strings = [];
    const rest = style.content.replace(/"((?:[^"\\]|\\.)*)"/g, (_, s) => `${strings.push(s) - 1}#`);
    const shown = rest.split(" / ")[0];
    const text = (shown.match(/\d+(?=#)/g) || []).map((n) => strings[n]).join("");
    if (/[\p{L}\p{N}]/u.test(text)) return text;
    return /counters?\(/.test(shown) ? shown.replace(/\d+#/g, "").trim() : "";
  }

  // The ::before or ::after whose removal makes the content fit, if any.
  function spillingPseudo(ctx, el) {
    for (const which of ["after", "before"]) {
      const content = ctx.win.getComputedStyle(el, `::${which}`).content;
      if (!content || content === "none" || content === "normal") continue;
      el.setAttribute(PSEUDO, which);
      const fits = el.scrollWidth <= el.clientWidth + G.TOLERANCE;
      el.removeAttribute(PSEUDO);
      if (fits) return { which, content: content.replace(/^"|"$/g, "") };
    }
    return null;
  }

  // A text of `el` that runs past the edge (a long word or address that cannot wrap).
  function spillingText(ctx, el) {
    const range = ctx.doc.createRange();
    for (const node of el.childNodes) {
      if (node.nodeType !== 3 || !/\S/.test(node.data)) continue;
      range.selectNodeContents(node);
      if (range.getBoundingClientRect().right > ctx.vw + G.TOLERANCE) return node.data;
    }
    return null;
  }

  // A child that runs past the edge while not counted as shown (an anchor link at
  // opacity 0 still takes its place).
  function spillingChild(ctx, el) {
    return Array.from(el.children).find((child) => ctx.rect(child).right > ctx.vw + G.TOLERANCE) || null;
  }

  function explainSpill(ctx, s) {
    const detail = `contenu de ${G.px(s.content)} dans une boîte de ${G.px(s.inner)}`;
    const pseudo = spillingPseudo(ctx, s.el);
    if (pseudo) return { el: s.el, pseudo: pseudo.which, text: pseudo.content, detail };
    const text = spillingText(ctx, s.el);
    if (text) return { el: s.el, text, detail: `${detail}, texte sans coupure` };
    const child = spillingChild(ctx, s.el);
    const shown = child && visible(child, ctx) ? "" : " invisible";
    return child ? { el: s.el, detail: `${detail}, par l'enfant${shown} ${label(child)}` } : { el: s.el, detail };
  }

  // Last resort: hide children one at a time and follow the one whose removal stops the
  // sideways scroll, down to the element that alone causes it.
  function bisect(ctx) {
    const root = ctx.doc.documentElement;
    const scrolls = () => root.scrollWidth > root.clientWidth;
    let node = ctx.doc.body;
    for (let found = true; found;) {
      found = false;
      for (const child of node.children) {
        if (!visible(child, ctx)) continue;
        const before = child.style.getPropertyValue("display");
        const priority = child.style.getPropertyPriority("display");
        child.style.setProperty("display", "none", "important");
        const fixes = !scrolls();
        if (before) child.style.setProperty("display", before, priority);
        else child.style.removeProperty("display");
        if (fixes) { node = child; found = true; break; }
      }
    }
    return node === ctx.doc.body ? null : node;
  }

  // A fixed box (and what it holds) is outside the page: it cannot make the page scroll.
  function inFixed(ctx, el) {
    for (let node = el; node && node !== ctx.doc.body; node = node.parentElement) {
      if (ctx.style(node).position === "fixed") return true;
    }
    return false;
  }

  function overflowCauses(ctx, offenders) {
    const boxes = offenders.filter((o) => o.edges.right > 0 && !inFixed(ctx, o.el))
      .map((o) => ({ el: o.el, detail: `boîte de ${G.size(o.box)} qui dépasse de ${G.px(o.edges.right)} à droite` }));
    const spills = deepest(contentSpills(ctx)).filter((s) => !boxes.some((b) => s.el.contains(b.el)));
    const causes = boxes.concat(spills.map((s) => explainSpill(ctx, s)));
    if (causes.length) return causes;
    const el = bisect(ctx);
    if (!el) return [];
    // WebKit: a <table> at display: block and overflow: hidden is cut on screen, yet its
    // full width still counts in the page's.
    const clipper = clippers(el, ctx).find((c) => c.x);
    const cut = clipper ? `, coupé par ${label(clipper.node)} mais compté dans la largeur de la page` : "";
    return [{ el, detail: `trouvé en masquant les éléments un à un${cut}` }];
  }

  function sideScroll(ctx, offenders) {
    const root = ctx.doc.documentElement;
    if (root.scrollWidth <= root.clientWidth) return [];
    const page = `page de ${G.px(root.scrollWidth)} pour ${G.px(root.clientWidth)} d'écran`;
    const causes = overflowCauses(ctx, offenders);
    const kept = causes.filter((c) => !allowed(ctx, "defilement", c.el));
    if (causes.length && !kept.length) return [];
    if (!kept.length) return [finding(ctx, "defilement", root, `${page}, cause non trouvée`)];
    return kept.map((c) => finding(ctx, "defilement", c.el, `${c.detail} (${page})`, c));
  }

  // ---------- Fixed header ----------

  function headerFindings(ctx) {
    const bands = [];
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      const position = ctx.style(el).position;
      if ((position !== "fixed" && position !== "sticky") || !visible(el, ctx)) continue;
      const b = ctx.rect(el);
      if (b.top > G.TOLERANCE || b.bottom <= 0 || b.width < ctx.vw / 2) continue;
      bands.push({ el, box: b });
    }
    const top = outermost(bands);
    const share = G.coverage(top.map((b) => [b.box.top, b.box.bottom]), ctx.vh);
    if (share <= G.HEADER_MAX || !top.length || top.every((b) => allowed(ctx, "entete", b.el))) return [];
    const detail = `couvre ${G.px(share * ctx.vh)} sur ${G.px(ctx.vh)} (${Math.round(share * 100)} %, 20 % au plus)`;
    return [finding(ctx, "entete", top[0].el, detail, { text: "" })];
  }

  // ---------- Text: overlaps and size ----------

  // Every line of shown text; `box` is null when its clippers hide it whole.
  function textItems(ctx) {
    const items = [];
    const walker = ctx.doc.createTreeWalker(ctx.doc.body, ctx.win.NodeFilter.SHOW_TEXT);
    const range = ctx.doc.createRange();
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const el = node.parentElement;
      if (!el || !/\S/.test(node.data) || !visible(el, ctx)) continue;
      range.selectNodeContents(node);
      for (const r of range.getClientRects()) {
        if (r.width < 1 || r.height < 1) continue;
        const raw = G.fromRect(r);
        items.push({ el, node, box: visibleBox(el, raw, ctx), raw });
      }
    }
    return items;
  }

  // ---------- Content cut by a box that does not scroll ----------

  // Whether `el` cuts a line of text on a side, wholly or not. What a box inside `el` hides or
  // scrolls is that box's business, and text folded away below `el` is not cut on a side.
  function cutsText(ctx, el, item) {
    const list = clippers(item.el, ctx);
    const at = item.el === el ? 0 : list.findIndex((c) => c.node === el);
    const reach = at < 0 ? null : visibleBox(item.el, item.raw, ctx, list.slice(0, at));
    if (!reach) return false;
    const r = ctx.rect(el);
    const top = r.top + el.clientTop;
    const folds = /hidden|clip/.test(ctx.style(el).overflowY);
    if (folds && (reach.top >= top + el.clientHeight || reach.bottom <= top)) return false;
    const left = r.left + el.clientLeft;
    return reach.right > left + el.clientWidth + G.TOLERANCE || reach.left < left - G.TOLERANCE;
  }

  // A box with overflow-x hidden or clip whose text runs past its sides: the reader cannot
  // scroll to it (a table at overflow: hidden). An ellipsis is a choice, not a cut.
  function cutFindings(ctx, items) {
    const out = [];
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      const s = ctx.style(el);
      if ((s.overflowX !== "hidden" && s.overflowX !== "clip") || !overflows(s).x || s.textOverflow === "ellipsis") continue;
      if (el.scrollWidth <= el.clientWidth + G.TOLERANCE || !visible(el, ctx)) continue;
      if (!visibleBox(el, ctx.rect(el), ctx)) continue;
      const cut = items.find((i) => el.contains(i.el) && cutsText(ctx, el, i));
      if (!cut || allowed(ctx, "coupe", el)) continue;
      const detail = `contenu de ${G.px(el.scrollWidth)} coupé à ${G.px(el.clientWidth)}, sans défilement (overflow-x: ${s.overflowX})`;
      out.push(finding(ctx, "coupe", el, detail, { text: cut.node.data }));
    }
    return out;
  }

  // Figure text is left out: an SVG scales as a whole, and check_figures.py checks its layout.
  function overlapFindings(ctx, items) {
    const related = (a, b) => a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el);
    const pairs = G.overlappingPairs(items.filter((i) => !inSvg(i.el)), related);
    const seen = new Set();
    const out = [];
    for (const [a, b, common] of pairs) {
      if (seen.has(a.el) || allowed(ctx, "chevauchement", a.el) || allowed(ctx, "chevauchement", b.el)) continue;
      seen.add(a.el);
      const detail = `chevauche ${describe(b.el)} « ${excerpt(b.node.data, 30)} » sur ${G.size(common)}`;
      out.push(finding(ctx, "chevauchement", a.el, detail, { text: a.node.data }));
      finding(ctx, "chevauchement", b.el, detail);
    }
    return out;
  }

  // Rendered size of the text of `el`; SVG text scales with its figure. Figure text is
  // measured only where docs/regles-redaction.md §5 promises 12 px (375 px and wider).
  function fontSize(ctx, el) {
    const size = parseFloat(ctx.style(el).fontSize);
    if (!inSvg(el)) return size;
    if (!ctx.options.svgText) return null;
    const text = el.closest("text") || el;
    const m = text.getScreenCTM ? text.getScreenCTM() : null;
    return m ? size * Math.hypot(m.a, m.b) : size;
  }

  function smallTextFindings(ctx, items) {
    const seen = new Set();
    const out = [];
    for (const item of items) {
      if (seen.has(item.el)) continue;
      seen.add(item.el);
      const size = fontSize(ctx, item.el);
      if (size == null || size >= G.TEXT_MIN - 0.01 || allowed(ctx, "texte-petit", item.el)) continue;
      out.push(finding(ctx, "texte-petit", item.el, `texte de ${size.toFixed(1)} px (12 px au moins)`, { text: item.node.data }));
    }
    return out;
  }

  function smallPseudoFindings(ctx) {
    const out = [];
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      if (inSvg(el) || !visible(el, ctx)) continue;
      for (const pseudo of ["before", "after"]) {
        const s = ctx.win.getComputedStyle(el, `::${pseudo}`);
        const size = parseFloat(s.fontSize);
        if (!(size > 0) || size >= G.TEXT_MIN - 0.01 || s.visibility !== "visible" || s.opacity === "0") continue;
        const text = pseudoText(s);
        if (!text || allowed(ctx, "texte-petit", el)) continue;
        out.push(finding(ctx, "texte-petit", el, `texte de ${size.toFixed(1)} px (12 px au moins)`, { text, pseudo }));
      }
    }
    return out;
  }

  // ---------- Words cut in two, in titles and menus ----------

  // In a box that scrolls sideways (the cytochrome grid), a word is cut on purpose.
  function inScrollBox(ctx, el) {
    for (let node = el.parentElement; node && node !== ctx.doc.body; node = node.parentElement) {
      if (scrollsSideways(ctx, node)) return true;
    }
    return false;
  }

  function lineCount(rects, size) {
    const tops = [];
    for (const r of rects) if (!tops.some((t) => Math.abs(t - r.top) < size / 2)) tops.push(r.top);
    return tops.length;
  }

  // Width of `word` on one line, in the font of `parent`.
  function unbrokenWidth(ctx, parent, word) {
    const probe = ctx.doc.createElement("span");
    probe.textContent = word;
    probe.style.cssText = "position: absolute; left: 0; top: 0; visibility: hidden; white-space: nowrap;";
    parent.appendChild(probe);
    const width = probe.getBoundingClientRect().width;
    probe.remove();
    return width;
  }

  // Words of WORD_MIN letters or more spread over several lines with no hyphen drawn at a
  // break (G.hyphensDrawn). WORD cuts the text where a word may break, so each part between
  // is a word of its own.
  function splitWords(ctx, el) {
    const out = [];
    const walker = ctx.doc.createTreeWalker(el, ctx.win.NodeFilter.SHOW_TEXT);
    const range = ctx.doc.createRange();
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!parent || parent.closest("code, pre, kbd, samp") || inSvg(parent) || !visible(parent, ctx)) continue;
      const size = parseFloat(ctx.style(parent).fontSize);
      for (const m of node.data.matchAll(WORD)) {
        const word = m[0];
        if ((word.match(/\p{L}/gu) || []).length < WORD_MIN) continue;
        range.setStart(node, m.index);
        range.setEnd(node, m.index + word.length);
        const rects = Array.from(range.getClientRects()).filter((r) => r.width >= 1);
        const lines = lineCount(rects, size);
        if (lines < 2) continue;
        const added = rects.reduce((sum, r) => sum + r.width, 0) - unbrokenWidth(ctx, parent, word);
        if (G.hyphensDrawn(added, lines, size)) continue;
        out.push({ parent, word, lines });
      }
    }
    return out;
  }

  function wordFindings(ctx, root) {
    const done = [];
    const out = [];
    for (const el of root.querySelectorAll(WORD_SCOPE)) {
      if (done.some((d) => d.contains(el)) || !visible(el, ctx) || inScrollBox(ctx, el)) continue;
      done.push(el);
      for (const { parent, word, lines } of splitWords(ctx, el)) {
        if (allowed(ctx, "mot-coupe", parent)) continue;
        out.push(finding(ctx, "mot-coupe", parent, `« ${word} » coupé sur ${lines} lignes sans trait d'union`, { text: word }));
      }
    }
    return out;
  }

  // ---------- Inline content past its block ----------

  function blockOf(ctx, el) {
    for (let node = el; node; node = node.parentElement) {
      const display = ctx.style(node).display;
      if (display !== "inline" && display !== "contents") return node;
    }
    return null;
  }

  // What passes `block` is reached by scrolling it or a box around it. A table cell is the
  // exception: what passes it covers the next cell, even in a box that scrolls.
  function reachable(ctx, block) {
    for (let node = block; node && node !== ctx.doc.body; node = node.parentElement) {
      if (scrollsSideways(ctx, node)) return true;
      if (/^T[DH]$/.test(node.tagName)) return false;
    }
    return false;
  }

  // Right edge of the content box of `block`; null when what passes it can be reached or
  // is cut on purpose (ellipsis).
  function contentRight(ctx, block) {
    const s = ctx.style(block);
    if (s.textOverflow === "ellipsis" || reachable(ctx, block)) return null;
    return ctx.rect(block).left + block.clientLeft + block.clientWidth - parseFloat(s.paddingRight);
  }

  // A line box hanging past the right edge of its column, even when the page does not
  // scroll: an icon after a link (a.external::after), a word that cannot wrap. The left
  // side is left out: hanging indents (text-indent < 0) are drawn there on purpose.
  function overhangFindings(ctx) {
    const out = [];
    const flagged = new Set();
    const range = ctx.doc.createRange();
    const report = (el, block, rects, text) => {
      const right = contentRight(ctx, block);
      if (right == null) return false;
      const over = Math.max(...rects.map((r) => r.right)) - right;
      if (over <= OVERHANG || allowed(ctx, "debord", el)) return false;
      out.push(finding(ctx, "debord", el, `dépasse de ${G.px(over)} à droite de ${describe(block)}`, { text: text || textOf(el) }));
      return true;
    };
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      if (SKIP_TAGS.has(el.tagName) || inSvg(el) || hasAncestorIn(el, flagged) || !visible(el, ctx)) continue;
      if (ctx.style(el).display === "inline") {
        const block = blockOf(ctx, el.parentElement);
        const rects = Array.from(el.getClientRects()).filter((r) => r.width >= 1);
        if (block && rects.length && report(el, block, rects)) flagged.add(el);
        continue;
      }
      // An inline-block (or inline-flex, …) sits in a line of its parent's block.
      if (ctx.style(el).display.startsWith("inline-")) {
        const block = blockOf(ctx, el.parentElement);
        if (block && ctx.rect(el).width >= 1 && report(el, block, [ctx.rect(el)])) {
          flagged.add(el);
          continue;
        }
      }
      // Text written straight into a block (inside an inline, the inline's boxes count).
      for (const node of el.childNodes) {
        if (node.nodeType !== 3 || !/\S/.test(node.data)) continue;
        range.selectNodeContents(node);
        const rects = Array.from(range.getClientRects()).filter((r) => r.width >= 1);
        if (rects.length && report(el, el, rects, node.data)) {
          flagged.add(el);
          break;
        }
      }
    }
    return out;
  }

  // ---------- Tap targets (WCAG 2.5.8) ----------

  // Inline exception: a link inside a sentence, its height set by the line of text.
  function inSentence(ctx, el) {
    if (ctx.style(el).display !== "inline") return false;
    const block = blockOf(ctx, el.parentElement);
    if (!block) return false;
    const walker = ctx.doc.createTreeWalker(block, ctx.win.NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!/[\p{L}\p{N}]/u.test(node.data) || parent.closest(TARGETS)) continue;
      if (blockOf(ctx, parent) === block && visible(parent, ctx)) return true;
    }
    return false;
  }

  // A box or radio button inside its <label> is tapped through the whole label.
  function tapBox(ctx, el) {
    const wrapper = el.tagName === "INPUT" && /^(checkbox|radio)$/.test(el.type) ? el.closest("label") : null;
    return ctx.rect(wrapper && visible(wrapper, ctx) ? wrapper : el);
  }

  // Stricter than WCAG 2.5.8 on purpose: its spacing exception is not applied, only the
  // inline one (docs/mobile.md).
  function targetFindings(ctx) {
    const out = [];
    for (const el of ctx.doc.body.querySelectorAll(TARGETS)) {
      if (el.disabled || el.closest("[inert]") || !visible(el, ctx)) continue;
      const b = tapBox(ctx, el);
      if (b.width < 1 || b.height < 1 || !G.tooSmall(b)) continue;
      if (inSentence(ctx, el) || allowed(ctx, "cible-tactile", el)) continue;
      out.push(finding(ctx, "cible-tactile", el, `${G.size(b)} (24×24 px au moins)`));
    }
    return out;
  }

  // ---------- Entry points ----------

  function measure(win, options) {
    const ctx = context(win, options);
    if (ctx.errors.length) return { errors: ctx.errors };
    const offenders = edgeOffenders(ctx);
    const items = textItems(ctx);
    const shown = items.filter((i) => i.box);
    const findings = [
      ...sideScroll(ctx, offenders),
      ...offenders.filter((o) => !allowed(ctx, "hors-ecran", o.el)).map((o) => edgeFinding(ctx, o)),
      ...cutFindings(ctx, items),
      ...(options.header ? headerFindings(ctx) : []),
      ...overlapFindings(ctx, shown),
      ...targetFindings(ctx),
      ...smallTextFindings(ctx, shown),
      ...smallPseudoFindings(ctx),
      ...wordFindings(ctx, ctx.doc.body),
      ...overhangFindings(ctx),
    ];
    return { findings, used: Array.from(ctx.used), dark: win.document.body.classList.contains("quarto-dark") };
  }

  function reachProblem(ctx, link, b) {
    if (!G.insideViewport(b, ctx.vw, ctx.vh)) {
      return `${G.size(b)} hors de l'écran (de x ${Math.round(b.left)} à ${Math.round(b.right)}, de y ${Math.round(b.top)} à ${Math.round(b.bottom)})`;
    }
    const c = G.center(b);
    const hit = ctx.doc.elementFromPoint(c.x, c.y);
    if (!hit || !(hit === link || link.contains(hit))) return `caché par ${hit ? describe(hit) : "rien"} à l'endroit du doigt`;
    return null;
  }

  function menuProblem(ctx, link, b) {
    return reachProblem(ctx, link, b) || (G.tooSmall(b) ? `${G.size(b)} (24×24 px au moins)` : null);
  }

  // Times, in the page, from the tap on the menu button to the opened panel.
  function timeOpening(win, button, panel) {
    const times = { tapped: null, opened: null };
    const tap = () => { if (times.opened == null) times.tapped = win.performance.now(); };
    for (const type of ["touchstart", "click"]) button.addEventListener(type, tap, { capture: true });
    if (panel) {
      new win.MutationObserver(() => {
        const open = panel.classList.contains("show") && !panel.classList.contains("collapsing");
        if (open && times.opened == null) times.opened = win.performance.now();
      }).observe(panel, { attributes: true, attributeFilter: ["class"] });
    }
    win.__checkMobileMenu = times;
  }

  // The menu button must be free within `menuMax` ms: the header's own transition may cover
  // it for a moment, a cover that waits for a timer may not. Timed in the page, so a busy
  // runner does not count.
  async function menuButton(win, options) {
    const ctx = context(win, options);
    const button = ctx.doc.querySelector(options.button);
    const start = win.performance.now();
    let problem = reachProblem(ctx, button, G.fromRect(button.getBoundingClientRect()));
    while (problem && win.performance.now() - start < options.menuMax) {
      await new Promise((done) => win.setTimeout(done, 50));
      problem = reachProblem(ctx, button, G.fromRect(button.getBoundingClientRect()));
    }
    timeOpening(win, button, ctx.doc.querySelector(options.panel));
    const findings = problem && !allowed(ctx, "menu", button) ? [finding(ctx, "menu", button, `bouton du menu ${problem}`)] : [];
    return { findings, used: Array.from(ctx.used) };
  }

  // Each link of the opened menu, brought into view, must be on screen and on top.
  function menu(win, options) {
    const ctx = context(win, options);
    const panel = ctx.doc.querySelector(options.panel);
    const links = panel ? Array.from(panel.querySelectorAll(TARGETS)).filter((el) => visible(el, ctx)) : [];
    if (!links.length) return { findings: [finding(ctx, "menu", panel || ctx.doc.documentElement, "le menu ouvert ne montre aucun lien")], used: [] };
    const findings = [];
    for (const link of links) {
      link.scrollIntoView({ block: "nearest", inline: "nearest" });
      const problem = menuProblem(ctx, link, G.fromRect(link.getBoundingClientRect()));
      if (problem && !allowed(ctx, "menu", link)) findings.push(finding(ctx, "menu", link, problem));
    }
    findings.push(...wordFindings(ctx, panel));
    return { findings, used: Array.from(ctx.used) };
  }

  return { RULES, TARGETS, MARK, excerpt, label, describe, inClosedDetails, measure, menu, menuButton };
});
