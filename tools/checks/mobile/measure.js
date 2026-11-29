// In-page measurements of the phone-layout check (tools/checks/check_mobile.mjs,
// docs/mobile.md). The check loads geometry.js, page.js then this file in each page and calls
// CheckMobile.measure(window, options), then (menu.mjs) menuButton before the tap on the
// menu button, menuError if the menu did not open, or late, and menu once it is open. Each returns
// plain findings {rule, element, text, detail} and marks the elements it reports with
// data-check-mobile="<rule>" for the screenshots.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./geometry.js"), require("./page.js"));
  else root.CheckMobile = factory(root.CheckMobileGeometry, root.CheckMobilePage);
})(typeof self !== "undefined" ? self : this, function (G, P) {
  "use strict";

  const {
    MARK, PSEUDO, SKIP_TAGS, excerpt, label, describe, textOf, context, allowed, finding, withStyle, inSvg,
    inClosedDetails, clipsAway, visible, inFixed, overflows, meantSideways, scrollsDown, clippers, view, visibleBox,
    reachableBox, hasAncestorIn, outermost, deepest,
  } = P;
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
  // What may need scrolling both ways (WCAG 1.4.10); a text may not. Table cells count anyway
  // (coversNext).
  const TWO_WAYS = "pre, math, img, svg, video, canvas, [role=table], [role=grid], [role=img]";
  const CONTENT = "img, svg, video, canvas, iframe, object, button, input, select, textarea";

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

  // What a ::before or ::after writes, without the alternative text ("…" / "alt"): its strings,
  // and the rest of its content (a counter, a picture).
  function pseudoContent(style) {
    if (!style.content || style.content === "none" || style.content === "normal" || style.display === "none") return { text: "", rest: "" };
    const strings = [];
    const plain = (s) => s.replace(/\\([0-9a-f]{1,6})\s?|\\(.)/gi, (_, hex, c) => (hex ? String.fromCodePoint(parseInt(hex, 16)) : c));
    const shown = style.content.replace(/url\("(?:[^"\\]|\\.)*"\)/g, "url()")
      .replace(/"((?:[^"\\]|\\.)*)"/g, (_, s) => `${strings.push(plain(s)) - 1}#`).split(" / ")[0];
    const text = (shown.match(/\d+(?=#)/g) || []).map((n) => strings[n]).join("");
    return { text, rest: shown.replace(/\d+#/g, "").trim() };
  }

  // The text of a ::before or ::after: its strings, or its counter. Empty for an icon (a
  // private-use character), a picture or a decoration.
  function pseudoText(style) {
    const { text, rest } = pseudoContent(style);
    if (/[\p{L}\p{N}]/u.test(text)) return text;
    return /counters?\(/.test(rest) ? rest : "";
  }

  // Whether a ::before or ::after shows a text, an icon or a picture. Zero-width characters
  // (\p{Cf}) show nothing.
  function pseudoShows(style) {
    const { text, rest } = pseudoContent(style);
    const drawn = /[^\s\p{Cf}]/u.test(text) || rest.replace(/no-(open|close)-quote/g, "").trim() !== "";
    return drawn && style.visibility === "visible" && style.opacity !== "0"
      && !clipsAway(style, parseFloat(style.width), parseFloat(style.height));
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

  function past(b, v) {
    return b.left >= v.right - G.TOLERANCE || b.right <= v.left + G.TOLERANCE;
  }

  // Where `el` would stand without what moves it sideways: `translate`, the sideways part of
  // `transform`, an offset at position: relative, a negative left margin.
  function unmoved(ctx, el) {
    const s = ctx.style(el);
    const props = { translate: "none" };
    if (s.transform !== "none") {
      const m = new ctx.win.DOMMatrix(s.transform);
      m.m41 = 0;
      props.transform = m.toString();
    }
    if (s.position === "relative") Object.assign(props, { left: "auto", right: "auto" });
    if (parseFloat(s.marginLeft) < 0) props["margin-left"] = "0px";
    return withStyle(el, props, () => G.fromRect(el.getBoundingClientRect()));
  }

  // A part of `el` moved past its edge on purpose, with the text in it: a closed drawer. A
  // move counts only if the part would show, in whole or not, without it.
  function movedAside(ctx, el, from, v) {
    for (let node = from; node && node !== el; node = node.parentElement) {
      if (!past(ctx.rect(node), v)) continue;
      if (/absolute|fixed/.test(ctx.style(node).position) || !past(unmoved(ctx, node), v)) return true;
    }
    return false;
  }

  // Whether `el` cuts a line of text on a side, wholly or not. What a box inside `el` hides or
  // scrolls is that box's business; text folded away below `el` or a box around it is not cut
  // on a side, nor is what was moved aside.
  function cutsText(ctx, el, item) {
    const own = overflows(ctx.style(item.el));
    const list = (own.x || own.y ? [{ node: item.el, ...own }] : []).concat(clippers(item.el, ctx));
    const at = list.findIndex((c) => c.node === el);
    const reach = at < 0 ? null : reachableBox(item.raw, list.slice(0, at), ctx);
    if (!reach || !reachableBox(item.raw, list.map((c, i) => (i < at ? c : { ...c, x: false })), ctx)) return false;
    const shown = reachableBox(item.raw, list.slice(0, at).concat({ ...list[at], y: false }), ctx);
    if (shown && shown.right >= reach.right - G.TOLERANCE && shown.left <= reach.left + G.TOLERANCE) return false;
    const whole = !shown || shown.width <= G.TOLERANCE;
    return !(whole && movedAside(ctx, el, item.el, view(list[at], ctx)));
  }

  // A box with overflow-x hidden or clip whose text runs past its sides: the reader cannot
  // scroll to it (a table at overflow: hidden). An ellipsis is a choice, not a cut.
  function cutFindings(ctx, items) {
    const out = [];
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      const s = ctx.style(el);
      if ((s.overflowX !== "hidden" && s.overflowX !== "clip") || !overflows(s).x || s.textOverflow === "ellipsis") continue;
      if (el.scrollWidth <= el.clientWidth + G.TOLERANCE || !visible(el, ctx)) continue;
      if (!reachableBox(ctx.rect(el), clippers(el, ctx), ctx)) continue;
      const cut = items.find((i) => el.contains(i.el) && cutsText(ctx, el, i));
      if (!cut || allowed(ctx, "coupe", el)) continue;
      const detail = `contenu de ${G.px(el.scrollWidth)} coupé à ${G.px(el.clientWidth)}, sans défilement (overflow-x: ${s.overflowX})`;
      out.push(finding(ctx, "coupe", el, detail, { text: cut.node.data }));
    }
    return out;
  }

  // Figure text is left out: an SVG scales as a whole, so its layout does not depend on the
  // phone. No check compares the texts of a figure (docs/mobile.md).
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

  // Whether a reader can bring `el` into view; an empty one may still hold a pseudo-element. A
  // fixed one shows on the screen alone, the rest from the start of the page on.
  function canShow(ctx, el) {
    const r = ctx.rect(el);
    const b = G.box(r.left, r.top, Math.max(r.width, 1), Math.max(r.height, 1));
    const page = inFixed(ctx, el) ? { left: 0, top: 0, right: ctx.vw, bottom: ctx.vh }
      : { left: -ctx.win.scrollX, top: -ctx.win.scrollY, right: Infinity, bottom: Infinity };
    return reachableBox(b, clippers(el, ctx), ctx, page) != null;
  }

  function smallPseudoFindings(ctx) {
    const out = [];
    for (const el of ctx.doc.body.querySelectorAll("*")) {
      if (inSvg(el) || !visible(el, ctx)) continue;
      for (const pseudo of ["before", "after"]) {
        const s = ctx.win.getComputedStyle(el, `::${pseudo}`);
        const size = parseFloat(s.fontSize);
        if (!(size > 0) || size >= G.TEXT_MIN - 0.01 || s.visibility !== "visible" || s.opacity === "0") continue;
        if (clipsAway(s, parseFloat(s.width), parseFloat(s.height))) continue;
        const text = pseudoText(s);
        if (!text || !canShow(ctx, el) || allowed(ctx, "texte-petit", el)) continue;
        out.push(finding(ctx, "texte-petit", el, `texte de ${size.toFixed(1)} px (12 px au moins)`, { text, pseudo }));
      }
    }
    return out;
  }

  // ---------- Words cut in two, in titles and menus ----------

  // In a box made to scroll sideways (the cytochrome grid), a word is cut on purpose. The
  // opened menu, which scrolls up and down, is not one.
  function inScrollBox(ctx, el) {
    for (let node = el.parentElement; node && node !== ctx.doc.body; node = node.parentElement) {
      if (meantSideways(ctx, node)) return true;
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

  // Whether what `el` holds is shown. display: contents has no box: its parent's counts.
  function holdsShown(ctx, el) {
    const s = ctx.style(el);
    return s.display === "contents" ? s.visibility === "visible" && holdsShown(ctx, el.parentElement) : visible(el, ctx);
  }

  // Whether `el` itself shows a text, a picture, a control, or a ::before or ::after that does.
  function shows(ctx, el) {
    return holdsShown(ctx, el) && (el.matches(CONTENT)
      || Array.from(el.childNodes).some((node) => node.nodeType === 3 && /\S/.test(node.data))
      || ["before", "after"].some((pseudo) => pseudoShows(ctx.win.getComputedStyle(el, `::${pseudo}`))));
  }

  // Whether `el` takes its place in the flow or, at position: absolute, shows something, itself
  // or inside. An empty one is a decoration; a fixed one follows the screen.
  function occupies(ctx, el) {
    const position = ctx.style(el).position;
    if (position === "fixed" || !visible(el, ctx)) return false;
    return position !== "absolute" || [el, ...el.querySelectorAll("*")].some((o) => shows(ctx, o));
  }

  // Whether `lines` (boxes) that pass `el` cover a box at its right. A table cell always counts,
  // the last of its row too: an icon in its padding is past its column, and no scrolling helps.
  function coversNext(ctx, el, lines) {
    if (/^T[DH]$/.test(el.tagName)) return true;
    const edge = ctx.rect(el).right - G.TOLERANCE;
    return Array.from(el.parentElement ? el.parentElement.children : []).some((other) => {
      const o = ctx.rect(other);
      return other !== el && o.left >= edge && occupies(ctx, other) && lines.some((line) => o.left < line.right - G.TOLERANCE
        && o.top < line.bottom - G.TOLERANCE && o.bottom > line.top + G.TOLERANCE);
    });
  }

  // Whether each of the `lines` of `el` past `edge` ends in a picture (in a link, say), code or
  // a grid, and no text of `el` passes it.
  function endInPictures(ctx, el, lines, edge) {
    const pictures = Array.from(el.querySelectorAll(TWO_WAYS), (o) => ctx.rect(o));
    if (!lines.every((line) => pictures.some((r) => r.right > line.right - G.TOLERANCE && r.top < line.bottom && r.bottom > line.top))) return false;
    const walker = ctx.doc.createTreeWalker(el, ctx.win.NodeFilter.SHOW_TEXT);
    const range = ctx.doc.createRange();
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const content = node.parentElement.closest(TWO_WAYS);
      if (!/\S/.test(node.data) || (content && el.contains(content))) continue;
      range.selectNodeContents(node);
      if (Array.from(range.getClientRects()).some((r) => r.right - edge > OVERHANG)) return false;
    }
    return true;
  }

  // Whether `box` is there to be scrolled sideways to see `el`: its style asks for it and, if it
  // scrolls down too, `el` is `picture` (endInPictures), or a picture, or in code or a grid.
  function scrolledFor(ctx, box, el, picture) {
    if (!meantSideways(ctx, box)) return false;
    const content = el.closest(TWO_WAYS);
    return !scrollsDown(ctx, box) || picture || Boolean(content && (content.tagName === "PRE" || box.contains(content)));
  }

  // Whether the `lines` of `el` that pass its block are reached by scrolling the block or a box
  // around it sideways: not if a box in between cuts them, nor if they cover the next column.
  function reachable(ctx, el, block, lines, picture) {
    const right = Math.max(...lines.map((line) => line.right));
    const boxes = lines.map((line) => lineBox(ctx, el, line));
    for (let node = block; node && node !== ctx.doc.body; node = node.parentElement) {
      if (scrolledFor(ctx, node, el, picture)) return true;
      const cuts = overflows(ctx.style(node)).x
        && right > ctx.rect(node).left + node.clientLeft + node.clientWidth + G.TOLERANCE;
      if (cuts || coversNext(ctx, node, boxes)) return false;
    }
    return false;
  }

  // `r`, a line of `el`, as tall as a ::before or ::after in it may make it, up or down: the
  // boxes of an inline have the height of its font.
  function lineBox(ctx, el, r) {
    const heights = ["before", "after"].map((pseudo) => {
      const s = ctx.win.getComputedStyle(el, `::${pseudo}`);
      return /absolute|fixed/.test(s.position) ? 0 : parseFloat(s.height) || 0;
    });
    const more = ctx.style(el).display === "inline" ? Math.max(0, ...heights.map((h) => h - r.height)) : 0;
    return { left: r.left, right: r.right, top: r.top - more, bottom: r.bottom + more };
  }

  // Right edge of the content box of `block`.
  function contentRight(ctx, block) {
    return ctx.rect(block).left + block.clientLeft + block.clientWidth - parseFloat(ctx.style(block).paddingRight);
  }

  // A line box hanging past the right edge of its column, even when the page does not
  // scroll: an icon after a link (a.external::after), a word that cannot wrap. The left
  // side is left out: hanging indents (text-indent < 0) are drawn there on purpose.
  function overhangFindings(ctx) {
    const out = [];
    const flagged = new Set();
    const range = ctx.doc.createRange();
    const report = (el, block, rects, text) => {
      const edge = contentRight(ctx, block);
      const lines = rects.filter((r) => r.right - edge > OVERHANG);
      // An ellipsis is a choice.
      if (!lines.length || ctx.style(block).textOverflow === "ellipsis") return false;
      if (reachable(ctx, el, block, lines, endInPictures(ctx, el, lines, edge))) return false;
      const over = Math.max(...lines.map((r) => r.right)) - edge;
      if (allowed(ctx, "debord", el)) return false;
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

  // An exception for the button names it: one for an element around it is for its links.
  function buttonFindings(ctx, button, detail) {
    return allowed(ctx, "menu", button, { self: true }) ? [] : [finding(ctx, "menu", button, detail)];
  }

  // The menu button must be free within `menuMax` ms: the header's own transition may cover
  // it for a moment, a cover that waits for a timer may not. Timed in the page: what
  // Playwright takes on a busy runner does not count, a stall of the page itself does.
  // `blocked`: there is no point in tapping.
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
    const findings = problem ? buttonFindings(ctx, button, `bouton du menu ${problem}`) : [];
    return { findings, used: Array.from(ctx.used), blocked: Boolean(problem) };
  }

  // The finding for a menu that the tap did not open, or late (options.detail), unless allowed.
  function menuError(win, options) {
    const ctx = context(win, options);
    const findings = buttonFindings(ctx, ctx.doc.querySelector(options.button), options.detail);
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

  return { RULES, TARGETS, MARK, excerpt, label, describe, inClosedDetails, measure, menu, menuButton, menuError };
});
