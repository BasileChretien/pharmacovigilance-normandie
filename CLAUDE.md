# pharmacovigilance-normandie

Quarto website prototype for the regional pharmacovigilance centres (CRPV) of Caen and
Rouen. Content is in French; every medical page is a draft until a named pharmacologist
reviews it.

## Commands

- `quarto preview` / `quarto render` — build the site into `_site/`.
- `uv run pytest` — tests of the checks.
- `uv run python tools/checks/check_content.py [--strict] [files]` — writing and front-matter rules.
- `uv run python tools/checks/check_contrast.py` — WCAG contrast of the colour tokens.
- `uv run python tools/checks/check_figures.py` — figures: SVG size, colours, font, ids, and their shortcodes.
- `npm run check:html` — validate rendered HTML (after `quarto render`).
- `uv run python tools/checks/check_toc.py` — every section heading is in its page's table of contents (after `quarto render`).
- `uv run python tools/checks/check_liens.py` — phones and emails clickable, other sites in a new tab (after `quarto render`).
- `uv run python tools/build/make_qr_fiches.py` (before `quarto render`) — the QR code each page prints beside its address (`data/qr/`, gitignored; the filter inlines it, on paper only); `uv run python tools/checks/check_qr_fiches.py` (after the render) holds each code to the address printed beside it.
- `npm run check:mobile` — phone layout of every page, WebKit 320/390 px and Chromium 412 px, light and dark (after `quarto render`; needs playwright; docs/mobile.md).
- `uv run python tools/checks/check_sources.py` — by hand, about 40 minutes (`--dates`: no network; `--pages`, `--sites`): dead or moved source links, sources and data files past their age (limits: `tools/checks/sources_limites.yml`); report in `_controle-sources/` (gitignored); never edits a page, never gets round a refusal (docs/controle-sources.md).

- `uv run python tools/design/make_carte_departements.py` — regenerate the department map of normandie/carte.qmd (`assets/img/figures/carte-1.svg`, data `data/normandie-carte.json`).
- `uv run python tools/design/make_mascotte.py` — regenerate the mascot's context variants (`assets/img/mascotte/`) after editing the drawing `assets/img/mascotte.svg`; never edit the variants (docs/mascotte/README.md).
- `uv run python tools/build/make_cytochromes.py` — regenerate the grid and the two-drug checker's data of bon-usage/cytochromes.qmd from `data/cytochromes.yml` (edit the data, never the `_includes/cyp-*.md` outputs).
- `uv run python tools/build/make_kit.py` — communication kit (crpv/kit-communication.qmd): PDFs to print in `assets/kit/` (gitignored), built before `quarto render` by CI and the Pages build; documents in `data/kit.yml`, contacts in `data/contacts.yml`, Typst templates in `kit/`; sentences come from the pages' boxes and QR codes from `site-url`, never typed; `tools/checks/check_kit.py` after the render.
- `uv run python tools/build/fetch_crpv.py` then `make_crpv_page.py` — refresh the list of the French CRPV (ANSM) for crpv/trouver-mon-crpv.qmd.
- `uv run python tools/build/fetch_bdpm.py` then `make_bdpm_liens.py` and `make_bdpm_recherche.py` (index of medicaments/chercher.qmd, `assets/data/medicaments.json`) — monthly: official notice/SmPC links of the class sheets (front matter `substances:`) and marketing status of cited BDPM products (cache `data/bdpm/`, gitignored).
- `uv run python tools/build/fetch_openmedic.py` then `make_openmedic.py` — yearly: reimbursed medicines in Normandy vs France (Open Medic + INSEE, cache `data/openmedic/`, gitignored) for normandie/medicaments-rembourses.qmd.
- `uv run python tools/build/fetch_vigiking.py` then `make_vigiking_page.py` — at each new issue: archive of Vigiking issues (links to rfcrpv.fr) for vigiking/archives.qmd.
- `uv run python tools/build/fetch_alertes.py` then `make_alertes_page.py` — refresh the official alerts feed (ANSM, EMA); the Pages build also runs both every Monday, stdlib only (runner's python3).
- `uv run python tools/build/fetch_revues.py` then `make_revues_page.py` — journal feed (actualites/revues.qmd, professionals only, never in search or patient sections): Crossref by ISSN, journals in `data/revues.json`; also run by the Pages build, stdlib only.
- `uv run python tools/veille/veille.py` — private weekly reading list per page from PubMed (docs/veille.md; queries in `tools/veille/requetes.yml`): written to `_veille/` (gitignored), never committed or published.
- `uv run python tools/build/fetch_publications.py` then `make_publications_page.py` — teams' recent publications (crpv/recherche.qmd): ORCID iDs of the member cards on crpv/equipe-*.qmd, then ORCID and OpenAlex; also run by the Pages build. No author names on the page.
- `uv run python bulletin/fabriquer.py DOSSIER` (or one `numero.docx`; the builder drops it on `bulletin/Fabriquer le Vigiking.bat`) — Vigiking bulletin in one step: the issue's folder holds `00 Couverture.docx` (template `bulletin/word/modele-couverture.docx`) and one file per author (template `bulletin/word/modele-vigiking.docx`), assembled in name order by `bulletin/word/assembler.py`; `[PMID …]`/`[DOI …]` references, PDF (16:9) and web page, checks report next to the Word file; its own Quarto project, out of the site build; issues stay local (gitignored) until the CRPV agree to host them (`bulletin/README.md`). Its colours: `bulletin/_extensions/vigiking/typst-template.typ`, mirrored in `vigiking.css`/`vigiking.lua` (`tests/test_bulletin_couleurs.py`); its map: `tools/design/make_bulletin_reseau.py`.

Status and open tasks: `docs/STATUS.md`. Points for medical reviewers: `docs/relecture.md`.

## Conventions

- Writing rules and front-matter schema: `docs/regles-redaction.md`. Templates: `_templates/`.
- Patient text goes in `::: {.texte-patient}`, professional text in `::: {.texte-pro}` (source-only markers: the filter drops them so their headings reach the table of contents);
  boxes are `::: {.a-retenir}` (3 points max) and `::: {.quand-consulter}`.
- Never write sources, review dates or the draft banner by hand: `assets/filters/page-meta.lua`
  builds them from the front matter.
- Print: `imprimer: true` (front matter, or a section's `_metadata.yml`) adds the print button; the same filter writes the line that only prints (page address from `site-url`, review state). Print rules live in `assets/theme.scss` (`@media print`).
- Further reading goes in `pour_aller_plus_loin:` (titre, url, site: rfcrpv | cnpm), 3 links at most, each checked to answer before adding.
- Every layout change is checked at 320 and 390 px with `npm run check:mobile`; an exception goes in `tools/checks/mobile_allowlist.json` with its reason (rules: docs/mobile.md).
- Colours live only in `assets/theme.scss`; add every new text/background pair to
  `tools/checks/contrast_pairs.yml`. Dark theme: `assets/theme-sombre.scss` gives the same tokens dark values (pairs checked in both themes); never hard-code a colour in a rule, use `rgba($token, a)` (docs/mode-sombre.md). `pv-cyan`, `pv-green` and `pv-or` (Normandy gold) are decorative, never text; Normandy motifs (colombages, Channel wave) are inline SVG in `theme.scss`.
- Figures are hand-authored SVG in `assets/img/figures/`, placed with `{{< figure-svg name alt="…" legende="…" >}}` (inlined for the site fonts); style rules in `docs/regles-redaction.md` §5.
- Fonts are self-hosted in `assets/fonts/` (OFL, from @fontsource-variable); never load fonts from a third-party server.
- The home-page map is generated: edit `tools/design/make_signal.py` (data: `data/normandie-carte.json`, refreshed by `tools/design/fetch_normandie.py`), not `_includes/signal.md`. Its motion needs the pause button (WCAG 2.2.2): keep animations gated by `.signal-anime` (added by `assets/js/accueil.js`).
- Search synonyms and the accent-free index copy: `tools/build/search_postprocess.py` (post-render).
- Tables on phones (docs/tableaux.md): `assets/filters/tableaux.lua` boxes every table; 3+ columns become cards, so give every column a header; a grid read by columns takes class `tableau-large`. Never make `main table` itself scroll (`display: block`, `overflow-x`): its box does.
- The prototype notice and the skip link leave Quarto's fixed header at post-render (`tools/build/entete_postprocess.py`): style `#quarto-announcement` on its own, never under `#quarto-header`.
- Long tables get a filter field: wrap them in `::: {.tableau-filtrable}` and load `assets/js/table-filter.js` (see `bon-usage/cytochromes.qmd`); JS tests: `npm run test:js`.
- Write phone numbers and emails as plain text: `tools/build/liens_postprocess.py` (post-render) links them and gives links to other sites a new tab; a link made by a script needs the attributes of docs/regles-redaction.md §7.
- The phone number and the email of the two centres come from `data/contacts.yml` (the footer and the notice of `_quarto.yml` copy them, held by tests/test_contacts.py): a page shows them with `{{< contact caen telephone >}}` or `{{< contact rouen courriel >}}` (`assets/filters/contact.lua`), never by hand (tests/test_contact_shortcode.py). In a shortcode, stop the render with `assert(false, …)`: Quarto turns `error` into a message and goes on.
- A bracket in prose renders as a placeholder badge unless it reads as real text (keep one with `[[…]]{.crochets}`); a page that is mostly an example takes `maquette: true`: `docs/regles-redaction.md` §6. In Lua use `pandoc.text.lower`, not `string.lower` (breaks UTF-8 on Windows).
- Pushing to `main` deploys GitHub Pages (`.github/workflows/pages.yml`); keep links relative (site lives under a subpath).
- No invented figures: an unsourced number becomes `[à compléter : source]`.
- No real person's name or photo without written consent; keep `noindex` until launch.
- Logos in `assets/img/logos/` come from the CHU websites; communication departments must approve them before release.
- Medical terms to explain for patients: `data/jargon.yml`.
- The clinical tools (`outils/`, scripts in `outils/js/`) are on the prototype, « en essai » (decision of 02/12/2026; docs/outils.md). A tool shows its formula and calculation, quotes its source's thresholds, gives no dose, always shows the link to report, and is tested on published examples (tests/test_outils.py, tests/js/).
- Every page shows the mascot in its title banner: `mascotte:` in the section's `_metadata.yml` (a new section needs one) or in a page's front matter; pages about risks take a gentle variant (docs/mascotte/README.md).
