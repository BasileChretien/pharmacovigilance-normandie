// Tests for outils/js/outils-commun.js (shared by the clinical tools on trial).
// Run: npm run test:js
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fakeDocument, add } from "./fake-dom.mjs";

const require = createRequire(import.meta.url);
const oc = require("../../outils/js/outils-commun.js");

test("a number typed the French way is read", () => {
  assert.equal(oc.nombre("85"), 85);
  assert.equal(oc.nombre("0,85"), 0.85);
  assert.equal(oc.nombre("0.85"), 0.85);
  assert.equal(oc.nombre(" 1 200 "), 1200);
  assert.equal(oc.nombre("1 200,5"), 1200.5); // no-break space as thousands separator
});

test("what is not one plain positive number is refused", () => {
  for (const texte of ["", "   ", "abc", "12a", "1,2,3", "1.2.3", "-5", "+5", "1e3", "Infinity", "0x10", ",", null, undefined]) {
    assert.equal(oc.nombre(texte), null, String(texte));
  }
});

test("a result is written with a decimal comma and the decimals asked for", () => {
  assert.equal(oc.formater(7.5, 1), "7,5");
  assert.equal(oc.formater(445.94, 0), "446");
  assert.equal(oc.formater(0.846, 2), "0,85");
  assert.equal(oc.formater(100, 1), "100,0");
});

test("a field is read with its bounds, and says what it expects when it is refused", () => {
  const doc = fakeDocument();
  const champ = { id: "poids", nom: "Poids", min: 20, max: 300, unite: "kg" };
  add(doc, "input", "poids").value = "72,5";
  assert.deepEqual(oc.lire(doc, champ), { valeur: 72.5 });
  doc.getElementById("poids").value = "";
  assert.deepEqual(oc.lire(doc, champ), { erreur: "Poids : saisissez un nombre entre 20 et 300 kg." });
  doc.getElementById("poids").value = "7";
  assert.deepEqual(oc.lire(doc, champ), { erreur: "Poids : saisissez un nombre entre 20 et 300 kg." });
  doc.getElementById("poids").value = "301";
  assert.equal(oc.lire(doc, champ).valeur, undefined);
});

test("several fields are read together: every refusal is listed", () => {
  const doc = fakeDocument();
  add(doc, "input", "a").value = "10";
  add(doc, "input", "b").value = "x";
  add(doc, "input", "c").value = "";
  const champs = [
    { id: "a", nom: "A", min: 1, max: 100, unite: "ms" },
    { id: "b", nom: "B", min: 1, max: 100, unite: "ms" },
    { id: "c", nom: "C", min: 0.5, max: 2, unite: "" },
  ];
  const lu = oc.lireTout(doc, champs);
  assert.deepEqual(lu.valeurs, { a: 10 });
  assert.deepEqual(lu.erreurs, [
    "B : saisissez un nombre entre 1 et 100 ms.",
    "C : saisissez un nombre entre 0,5 et 2.",
  ]);
});

test("a result is written with its calculation, its landmark and the link to report", () => {
  const doc = fakeDocument();
  const sortie = add(doc, "div", "sortie");
  oc.ecrire(doc, sortie, {
    resultat: "R = 7,5",
    calcul: ["(500 / 40) / (200 / 120) = 12,5 / 1,67 = 7,5"],
    repere: "Selon la source : R ≥ 5.",
    declarer: "../declarer.html",
  });
  const classes = sortie.children.map((c) => c.getAttribute("class"));
  assert.deepEqual(classes, ["outil-resultat", "outil-calcul", "outil-repere", "outil-declarer"]);
  assert.equal(sortie.children[0].textContent, "R = 7,5");
  const lien = sortie.children[3].children[0];
  assert.equal(lien.tagName, "A");
  assert.equal(lien.getAttribute("href"), "../declarer.html");
  assert.match(sortie.children[3].textContent, /Déclarer un effet indésirable/);
});

test("refusals replace the result, and the link to report stays", () => {
  const doc = fakeDocument();
  const sortie = add(doc, "div", "sortie");
  oc.ecrire(doc, sortie, { resultat: "ancien", calcul: [], repere: "", declarer: "../declarer.html" });
  oc.ecrire(doc, sortie, { erreurs: ["A : saisissez un nombre entre 1 et 2."], declarer: "../declarer.html" });
  const classes = sortie.children.map((c) => c.getAttribute("class"));
  assert.deepEqual(classes, ["outil-erreur", "outil-declarer"]);
  assert.doesNotMatch(sortie.textContent, /ancien/);
});
