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
  assert.equal(oc.nombre("12 500,5"), 12500.5);
  assert.equal(oc.nombre("0.125"), 0.125); // a leading zero is never a group of thousands
  assert.equal(oc.nombre("0,875"), 0.875);
  assert.equal(oc.nombre("1,44"), 1.44);
  assert.equal(oc.nombre("1,4445"), 1.4445);
  assert.equal(oc.nombre("1444"), 1444);
  assert.equal(oc.nombre("1 200,5"), 1200.5); // no-break space as thousands separator
});

test("what is not one plain positive number is refused", () => {
  const refuses = ["", "   ", "abc", "12a", "1,2,3", "1.2.3", "-5", "+5", "1e3", "Infinity", "0x10", ",", null, undefined];
  // A space is a thousands separator or nothing: « 1 2 » is not 12.
  refuses.push("1 2", "12 34", "1 2345", "1  200");
  // « 1.444 » and « 1,444 » may be 1,444 or 1 444: the reader is asked to type it another
  // way. A PAL of 1200 typed « 1,200 » would otherwise be read as 1,2.
  refuses.push("1.444", "12.500", "1,444", "1,200", "120,000");
  for (const texte of refuses) {
    assert.equal(oc.nombre(texte), null, String(texte));
  }
});

test("a result is written with a decimal comma and the decimals asked for", () => {
  assert.equal(oc.formater(7.5, 1), "7,5");
  assert.equal(oc.formater(445.94, 0), "446");
  assert.equal(oc.formater(0.846, 2), "0,85");
  assert.equal(oc.formater(100, 1), "100,0");
});

test("a value is rounded once, to the decimals it is shown with", () => {
  assert.equal(oc.arrondir(4.996, 2), 5);
  assert.equal(oc.arrondir(4.994, 2), 4.99);
  assert.equal(oc.arrondir(500.3, 0), 500);
  assert.equal(oc.ecrit(69.8), "69,8");
  assert.equal(oc.ecrit(105), "105");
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

test("an ambiguous number is refused with a message of its own, not with the bounds", () => {
  const doc = fakeDocument();
  const champ = { id: "creat", nom: "Créatinine", min: 0.2, max: 25, unite: "mg/dL" };
  add(doc, "input", "creat").value = "1,125";
  // 1,125 is within the bounds: saying « entre 0,2 et 25 » would explain nothing.
  assert.deepEqual(oc.lire(doc, champ), {
    erreur: "Créatinine : « 1,125 » peut se lire de deux façons. Écrivez « 1125 » pour le nombre entier, ou gardez une ou deux décimales.",
  });
  assert.equal(oc.ambigu("1.200"), true);
  assert.equal(oc.ambigu("0,125"), false);
  assert.equal(oc.ambigu("1,13"), false);
});

test("a list gives one of its answers, or asks for a choice", () => {
  const doc = fakeDocument();
  const champ = { id: "delai", nom: "Délai d'apparition", valeurs: ["suggestif", "compatible"] };
  add(doc, "select", "delai").value = "compatible";
  assert.deepEqual(oc.lireChoix(doc, champ), { valeur: "compatible" });
  for (const valeur of ["", "autre"]) {
    doc.getElementById("delai").value = valeur;
    assert.deepEqual(oc.lireChoix(doc, champ), { erreur: "Délai d'apparition : choisissez une réponse." });
  }
  assert.deepEqual(oc.lireChoix(doc, { ...champ, id: "absent" }), { erreur: "Délai d'apparition : choisissez une réponse." });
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
  assert.deepEqual(lu.refuses, ["b", "c"]);
  assert.deepEqual(lu.erreurs, [
    "B : saisissez un nombre entre 1 et 100 ms.",
    "C : saisissez un nombre entre 0,5 et 2.",
  ]);
});

test("refused fields are marked, the others cleared, and the first refused one takes the focus", () => {
  const doc = fakeDocument();
  const a = add(doc, "input", "a", { "aria-invalid": "true" });
  const b = add(doc, "input", "b");
  const c = add(doc, "input", "c");
  const focus = [];
  b.focus = () => focus.push("b");
  c.focus = () => focus.push("c");
  oc.marquer(doc, ["a", "b", "c", "absent"], ["b", "c"]);
  assert.equal(a.getAttribute("aria-invalid"), null);
  assert.equal(b.getAttribute("aria-invalid"), "true");
  assert.equal(c.getAttribute("aria-invalid"), "true");
  assert.deepEqual(focus, ["b"]);
});

test("a group that cannot take the focus hands it to the element named for it", () => {
  const doc = fakeDocument();
  const groupe = add(doc, "fieldset", "sexe");
  const bouton = add(doc, "input", "femme");
  const poids = add(doc, "input", "poids");
  const focus = [];
  bouton.focus = () => focus.push("femme");
  poids.focus = () => focus.push("poids");
  oc.marquer(doc, ["sexe", "poids"], ["sexe", "poids"], { sexe: "femme" });
  assert.equal(groupe.getAttribute("aria-invalid"), "true");
  assert.deepEqual(focus, ["femme"]);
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
