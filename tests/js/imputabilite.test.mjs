// Tests for outils/js/imputabilite.js (French causality assessment method, update of 2011).
// The decision tables are held, cell by cell, to their transcription from the two copies
// that could be read (the tables reproduced by Vidal in 2023 and those of a pharmacy thesis
// of Limoges, 2023, which agree), and the combination into I to the scores printed in the
// annex of that thesis. The page's own tables are held to the script's.
// Run: npm run test:js
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { fakeDocument, add } from "./fake-dom.mjs";

const require = createRequire(import.meta.url);
const imp = require("../../outils/js/imputabilite.js");
const PAGE = readFileSync(new URL("../../outils/imputabilite.qmd", import.meta.url), "utf8").replace(/\r\n/g, "\n");

// Table I of the update: rows are the course after withdrawal, columns the time to onset
// then the rechallenge R(+), R(0), R(−). An incompatible time to onset gives C0 whatever the rest.
const TABLE_C = {
  suggestive: { suggestif: [3, 3, 1], compatible: [3, 2, 1] },
  "non-concluante": { suggestif: [3, 2, 1], compatible: [3, 1, 1] },
  "non-suggestive": { suggestif: [1, 1, 1], compatible: [1, 1, 1] },
};
// Table II: rows are the other, non-drug cause; columns the semiology group (1: suggestive
// AND a validated risk factor; 2: one of the two; 3: neither), then the specific test
// L(+), L(0), L(−).
const TABLE_S = {
  absente: { 1: [3, 3, 2], 2: [3, 3, 1], 3: [3, 2, 1] },
  "non-recherchee": { 1: [3, 3, 1], 2: [3, 2, 1], 3: [3, 1, 1] },
  presente: { 1: [2, 2, 1], 2: [2, 1, 1], 3: [1, 1, 0] },
};
const R = ["positive", "non-faite", "negative"];
const L = ["positif", "non-concluant", "negatif"];

test("the chronological score follows table I of the update, cell by cell", () => {
  for (const [evolution, parDelai] of Object.entries(TABLE_C)) {
    for (const [delai, scores] of Object.entries(parDelai)) {
      scores.forEach((attendu, i) => {
        assert.equal(imp.chronologie(delai, evolution, R[i]), attendu, `${delai}, ${evolution}, ${R[i]}`);
      });
    }
    for (const r of R) assert.equal(imp.chronologie("incompatible", evolution, r), 0, `incompatible, ${evolution}`);
  }
});

test("an incompatible time to onset gives C0 even when the rest is unknown", () => {
  assert.equal(imp.chronologie("incompatible", null, null), 0);
});

test("the semiology group counts a suggestive semiology and a validated risk factor", () => {
  assert.equal(imp.groupe(true, true), 1);
  assert.equal(imp.groupe(true, false), 2);
  assert.equal(imp.groupe(false, true), 2);
  assert.equal(imp.groupe(false, false), 3);
});

test("the semiological score follows table II of the update, cell by cell", () => {
  const groupes = { 1: [true, true], 2: [true, false], 3: [false, false] };
  for (const [autreCause, parGroupe] of Object.entries(TABLE_S)) {
    for (const [groupe, scores] of Object.entries(parGroupe)) {
      scores.forEach((attendu, i) => {
        const [evocatrice, facteur] = groupes[groupe];
        assert.equal(imp.semiologie(evocatrice, facteur, L[i], autreCause), attendu, `${autreCause}, groupe ${groupe}, ${L[i]}`);
      });
    }
  }
  // Group 2 is one of the two, whichever it is.
  assert.equal(imp.semiologie(false, true, "non-concluant", "absente"), 3);
});

// Contamin L., thèse d'exercice de pharmacie, université de Limoges, 2023, annexe 11: the
// ten distinct combinations it prints for drug-event pairs of clinical trials.
const ANNEXE_11 = ["C0S1I0", "C0S2I0", "C1S1I1", "C1S2I2", "C1S3I4", "C2S1I2", "C2S2I3", "C2S3I5", "C3S1I4", "C3S2I5"];

test("C and S combine into I as in the scores printed in the thesis annex", () => {
  for (const code of ANNEXE_11) {
    const [, c, s, i] = /C(\d)S(\d)I(\d)/.exec(code).map(Number);
    assert.equal(imp.intrinseque(c, s), i, code);
  }
});

test("the whole combination table of the update: I0 to I6", () => {
  const attendu = { "1-1": 1, "1-2": 2, "2-1": 2, "2-2": 3, "1-3": 4, "3-1": 4, "2-3": 5, "3-2": 5, "3-3": 6 };
  for (let c = 0; c <= 3; c += 1) {
    for (let s = 0; s <= 3; s += 1) {
      assert.equal(imp.intrinseque(c, s), c === 0 || s === 0 ? 0 : attendu[`${c}-${s}`], `C${c}S${s}`);
    }
  }
});

test("the informativeness level counts what the report gives: onset time, withdrawal", () => {
  assert.equal(imp.informativite(true, true), 2);
  assert.equal(imp.informativite(true, false), 1);
  assert.equal(imp.informativite(false, true), 1);
  assert.equal(imp.informativite(false, false), 0);
});

// ---------- the page says what the script computes ---------------------------------------

function lignes(titre) {
  // The rows of the Markdown table that follows the heading `titre`: arrays of cells.
  const debut = PAGE.indexOf(titre);
  assert.ok(debut > 0, titre);
  const suite = PAGE.slice(debut).split("\n");
  const premiere = suite.findIndex((l) => l.startsWith("|"));
  const tableau = [];
  for (let i = premiere; i < suite.length && suite[i].startsWith("|"); i += 1) {
    tableau.push(suite[i].split("|").slice(1, -1).map((c) => c.trim()));
  }
  return tableau.slice(2); // without the header and the separator
}

function enTete(titre) {
  // The header cells of that same table: the body is read by position, so the order
  // of the columns is held too.
  const suite = PAGE.slice(PAGE.indexOf(titre)).split("\n");
  return suite.find((l) => l.startsWith("|")).split("|").slice(1, -1).map((c) => c.trim());
}

test("the columns of the page's tables are in the order the tests read them", () => {
  assert.deepEqual(enTete("### Le score chronologique").slice(2), ["R(+)", "R(0)", "R(−)"]);
  assert.deepEqual(enTete("### Le score sémiologique").slice(2), ["L(+)", "L(0)", "L(−)"]);
  assert.deepEqual(enTete("### Le score d'imputabilité intrinsèque").slice(1), ["S1", "S2", "S3"]);
  // And the sentences above the tables name the columns in that order.
  assert.match(PAGE, /positive, R\(\+\) ; non faite ou non concluante, R\(0\) ; négative, R\(−\)/);
  assert.match(PAGE, /il confirme la relation, L\(\+\) ; il est non concluant ou non disponible, L\(0\) ; il l'élimine, L\(−\)/);
});

function cle(options, libelle) {
  const trouve = options.find((o) => o.libelle.toLowerCase() === libelle.toLowerCase());
  assert.ok(trouve, `« ${libelle} » n'est pas un libellé du script`);
  return trouve.valeur;
}

test("the chronological table of the page is the one the script applies", () => {
  const tableau = lignes("### Le score chronologique");
  assert.equal(tableau.length, 7, "two onset times by three courses, and the incompatible row");
  for (const [delai, evolution, ...scores] of tableau) {
    const d = cle(imp.OPTIONS["imp-delai"], delai);
    if (d === "incompatible") {
      assert.deepEqual(scores, ["C0", "C0", "C0"]);
      continue;
    }
    const e = cle(imp.OPTIONS["imp-evolution"], evolution);
    assert.deepEqual(scores, R.map((r) => `C${imp.chronologie(d, e, r)}`), `${delai}, ${evolution}`);
  }
});

test("the semiological table of the page is the one the script applies", () => {
  const tableau = lignes("### Le score sémiologique");
  assert.equal(tableau.length, 9, "three semiology groups by three answers on another cause");
  const groupes = { "Les deux": [true, true], "L'un des deux": [true, false], "Aucun des deux": [false, false] };
  for (const [groupe, autreCause, ...scores] of tableau) {
    assert.ok(groupes[groupe], groupe);
    const a = cle(imp.OPTIONS["imp-autre-cause"], autreCause);
    const [evocatrice, facteur] = groupes[groupe];
    assert.deepEqual(scores, L.map((l) => `S${imp.semiologie(evocatrice, facteur, l, a)}`), `${groupe}, ${autreCause}`);
  }
});

test("the combination table of the page is the one the script applies", () => {
  const tableau = lignes("### Le score d'imputabilité intrinsèque");
  assert.equal(tableau.length, 3);
  tableau.forEach(([c, ...scores]) => {
    const numero = Number(/^C(\d)$/.exec(c)[1]);
    assert.deepEqual(scores, [1, 2, 3].map((s) => `I${imp.intrinseque(numero, s)}`), c);
  });
});

test("each list of the form offers the answers the script knows, and nothing else", () => {
  for (const [id, options] of Object.entries(imp.OPTIONS)) {
    const select = new RegExp(`<select id="${id}"[^>]*>([\\s\\S]*?)</select>`).exec(PAGE);
    assert.ok(select, id);
    const valeurs = [...select[1].matchAll(/<option value="([^"]*)"/g)].map((m) => m[1]);
    assert.deepEqual(valeurs, ["", ...options.map((o) => o.valeur)], id);
    assert.match(PAGE, new RegExp(`<label for="${id}">`), id);
  }
});

// ---------- the form ------------------------------------------------------------------------

const IDS = Object.keys(imp.OPTIONS);

function page() {
  const doc = fakeDocument();
  const form = add(doc, "form", "outil-imputabilite");
  form.hidden = true;
  for (const id of IDS) add(doc, "select", id);
  add(doc, "div", "outil-imputabilite-sortie");
  imp.init(doc);
  const remplir = (valeurs) => Object.entries(valeurs).forEach(([id, v]) => { doc.getElementById(id).value = v; });
  return { doc, form, remplir, sortie: doc.getElementById("outil-imputabilite-sortie") };
}

const CAS = {
  "imp-delai": "compatible",
  "imp-evolution": "suggestive",
  "imp-readministration": "non-faite",
  "imp-semiologie": "oui",
  "imp-facteur": "non",
  "imp-examen": "non-concluant",
  "imp-autre-cause": "absente",
};

test("the form writes C, S and I with the path through the three tables", () => {
  const { form, remplir, sortie } = page();
  assert.equal(form.hidden, false);
  remplir(CAS);
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Imputabilité intrinsèque : I5 \(C2, S3\)/);
  assert.match(texte, /Chronologie : délai compatible, évolution suggestive, réadministration non faite ou non concluante\. Score C2\./);
  assert.match(texte, /Sémiologie : sémiologie évocatrice ou facteur favorisant bien validé \(l'un des deux\), examen spécifique non concluant ou non disponible, autre cause absente après un bilan approprié\. Score S3\./);
  assert.match(texte, /C2 et S3 donnent I5\./);
  assert.match(texte, /Déclarer un effet indésirable/);
  assert.doesNotMatch(texte, /Informativité|bibliographique : B/);
});

test("the informativeness level and the bibliographic score are added when they are filled", () => {
  const { form, remplir, sortie } = page();
  remplir({ ...CAS, "imp-ni-delai": "oui", "imp-ni-arret": "non", "imp-biblio": "B3" });
  form.fire("submit");
  assert.match(sortie.textContent, /Informativité : NI1\./);
  assert.match(sortie.textContent, /Score bibliographique : B3\./);
});

test("one of the two informativeness answers alone is asked to be completed", () => {
  const { form, remplir, sortie } = page();
  remplir({ ...CAS, "imp-ni-delai": "oui" });
  form.fire("submit");
  assert.match(sortie.textContent, /Informativité : répondez aux deux questions, ou à aucune\./);
  assert.doesNotMatch(sortie.textContent, /Imputabilité intrinsèque/);
});

test("an incompatible time to onset gives C0 and I0 without asking for the course", () => {
  const { form, remplir, sortie } = page();
  remplir({ ...CAS, "imp-delai": "incompatible", "imp-evolution": "", "imp-readministration": "" });
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Imputabilité intrinsèque : I0 \(C0, S3\)/);
  assert.match(texte, /Chronologie : délai incompatible\. Score C0\./);
  assert.match(texte, /C0 ou S0 donnent I0\./);
});

test("a criterion left unanswered is asked for, in the order of the form, and marked", () => {
  const { doc, form, remplir, sortie } = page();
  const focus = [];
  doc.getElementById("imp-evolution").focus = () => focus.push("imp-evolution");
  doc.getElementById("imp-examen").focus = () => focus.push("imp-examen");
  remplir({ ...CAS, "imp-evolution": "", "imp-examen": "" });
  form.fire("submit");
  const messages = sortie.children.filter((c) => c.getAttribute("class") === "outil-erreur").map((c) => c.textContent);
  assert.deepEqual(messages, [
    "Évolution à l'arrêt : choisissez une réponse.",
    "Examen complémentaire spécifique : choisissez une réponse.",
  ]);
  assert.equal(doc.getElementById("imp-evolution").getAttribute("aria-invalid"), "true");
  assert.equal(doc.getElementById("imp-delai").getAttribute("aria-invalid"), null);
  assert.deepEqual(focus, ["imp-evolution"]);
  assert.doesNotMatch(sortie.textContent, /Imputabilité intrinsèque/);
});

test("an answer the script does not know is refused like a missing one", () => {
  const { form, remplir, sortie } = page();
  remplir({ ...CAS, "imp-delai": "peut-etre" });
  form.fire("submit");
  assert.match(sortie.textContent, /Délai d'apparition : choisissez une réponse\./);
});

test("an optional list holds one of its answers or nothing: anything else is refused", () => {
  const { doc, form, remplir, sortie } = page();
  remplir({ ...CAS, "imp-biblio": "B5" });
  form.fire("submit");
  assert.match(sortie.textContent, /Score bibliographique : choisissez une réponse\./);
  assert.doesNotMatch(sortie.textContent, /Imputabilité intrinsèque/);
  assert.equal(doc.getElementById("imp-biblio").getAttribute("aria-invalid"), "true");
  remplir({ ...CAS, "imp-biblio": "", "imp-ni-delai": "peut-etre", "imp-ni-arret": "oui" });
  form.fire("submit");
  assert.match(sortie.textContent, /Délai de survenue renseigné : choisissez une réponse\./);
  assert.doesNotMatch(sortie.textContent, /répondez aux deux questions/);
});
