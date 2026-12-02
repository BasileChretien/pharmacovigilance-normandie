// Tests for outils/js/fonction-renale.js (CKD-EPI 2009 without race factor, Cockcroft-Gault).
// The formulas are held to values printed elsewhere; each test names its source.
// Run: npm run test:js
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { fakeDocument, add } from "./fake-dom.mjs";

const require = createRequire(import.meta.url);
const rein = require("../../outils/js/fonction-renale.js");

function proche(obtenu, attendu, tolerance, quoi) {
  assert.ok(Math.abs(obtenu - attendu) <= tolerance, `${quoi} : ${obtenu} pour ${attendu}`);
}

test("creatinine is converted with the factor of KDIGO 2012: 1 mg/dL = 88.4 µmol/L", () => {
  assert.equal(rein.enMgDl(88.4, "umol"), 1);
  assert.equal(rein.enMgDl(1.4, "mg"), 1.4);
  assert.equal(rein.enUmol(1, "mg"), 88.4);
  assert.equal(rein.enUmol(103, "umol"), 103);
});

// R package kidney.epi, vignette of 2025-05-31 (function egfr.ckdepi.cr.2009, ethnicity
// "White", so without the race factor): the two values it prints.
test("CKD-EPI 2009 gives the values printed by the kidney.epi vignette", () => {
  proche(rein.ckdEpi2009(1.4, 60, "homme"), 54.22, 0.01, "1,4 mg/dL, homme de 60 ans");
  proche(rein.ckdEpi2009(rein.enMgDl(103, "umol"), 60, "homme"), 67.7, 0.05, "103 µmol/L, homme de 60 ans");
});

// KDIGO 2012 also prints the equation by sex and creatinine level, with 144 for women
// (141 × 1.018 = 143.5, rounded): the one-line form must agree with it within half a percent,
// on both sides of the knot (0.7 mg/dL in women, 0.9 in men).
test("the one-line form agrees with the forms KDIGO 2012 prints by sex and creatinine level", () => {
  const tableau = (constante, kappa, exposant) => (scr, age) => constante * Math.pow(scr / kappa, exposant) * Math.pow(0.993, age);
  const cas = [
    ["femme", 0.5, 45, tableau(144, 0.7, -0.329)],
    ["femme", 1.3, 72, tableau(144, 0.7, -1.209)],
    ["homme", 0.7, 30, tableau(141, 0.9, -0.411)],
    ["homme", 2.1, 81, tableau(141, 0.9, -1.209)],
  ];
  for (const [sexe, scr, age, attendu] of cas) {
    const obtenu = rein.ckdEpi2009(scr, age, sexe);
    assert.ok(Math.abs(obtenu - attendu(scr, age)) / attendu(scr, age) < 0.005, `${sexe}, ${scr} mg/dL, ${age} ans`);
  }
});

test("at the knot both branches meet", () => {
  proche(rein.ckdEpi2009(0.9, 50, "homme"), 141 * Math.pow(0.993, 50), 1e-9, "homme, 0,9 mg/dL");
  proche(rein.ckdEpi2009(0.7, 50, "femme"), 141 * 1.018 * Math.pow(0.993, 50), 1e-9, "femme, 0,7 mg/dL");
});

// Kumwenda et al., The Pharmaceutical Journal 2024;313(7990): a 75-year-old woman, ideal
// weight 69.8 kg, creatinine 105 µmol/L, « a CrCl of 44.93mL/min ».
// NHS Specialist Pharmacy Service, « Calculating kidney function » (updated 16 April 2024):
// an 80-year-old man of 60 kg, creatinine 120 µmol/L, 37 mL/min.
test("Cockcroft-Gault gives the values of two published examples", () => {
  proche(rein.cockcroft(75, 69.8, 105, "femme"), 44.93, 0.02, "femme de 75 ans");
  proche(rein.cockcroft(80, 60, 120, "homme"), 37, 0.5, "homme de 80 ans");
});

test("an estimated GFR is placed in the categories of KDIGO 2012", () => {
  const attendu = [[95, "G1"], [90, "G1"], [89, "G2"], [60, "G2"], [59, "G3a"], [45, "G3a"], [44, "G3b"], [30, "G3b"], [29, "G4"], [15, "G4"], [14, "G5"], [3, "G5"]];
  for (const [dfg, categorie] of attendu) assert.equal(rein.categorie(dfg).kdigo, categorie, String(dfg));
  assert.equal(rein.categorie(59.6).kdigo, "G2", "the value is placed as it is written: 60");
  assert.equal(rein.categorie(52).has, "3A");
  assert.equal(rein.categorie(8).has, "5");
});

function page() {
  const doc = fakeDocument();
  const form = add(doc, "form", "outil-rein");
  form.hidden = true;
  for (const id of ["rein-age", "rein-creatinine", "rein-unite", "rein-poids", "rein-femme", "rein-homme"]) add(doc, "input", id);
  add(doc, "fieldset", "rein-sexe");
  add(doc, "div", "outil-rein-sortie");
  rein.init(doc);
  const remplir = (valeurs) => Object.entries(valeurs).forEach(([id, v]) => { doc.getElementById(id).value = v; });
  return { doc, form, remplir, sortie: doc.getElementById("outil-rein-sortie") };
}

test("the form writes the estimated GFR with its calculation and its category", () => {
  const { doc, form, remplir, sortie } = page();
  assert.equal(form.hidden, false);
  remplir({ "rein-age": "60", "rein-creatinine": "103", "rein-unite": "umol" });
  doc.getElementById("rein-homme").checked = true;
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /DFG estimé \(CKD-EPI 2009\) : 68 mL\/min\/1,73 m²/);
  assert.match(texte, /103 µmol\/L \/ 88,4 ≈ 1,17 mg\/dL/);
  assert.match(texte, /SCr\/κ : \(103 \/ 88,4\) \/ 0,9 ≈ 1,29/);
  assert.match(texte, /141 × min\(SCr\/κ ; 1\)\^−0,411 × max\(SCr\/κ ; 1\)\^−1,209 × 0,993\^60 ≈ 67,7/);
  assert.match(texte, /catégorie G2 du KDIGO/);
  assert.match(texte, /stade 2 de la HAS/);
  assert.match(texte, /Poids non saisi/);
  assert.doesNotMatch(texte, /Cockcroft-Gault : \(/);
  assert.match(texte, /Déclarer un effet indésirable/);
});

test("with a weight, the creatinine clearance of Cockcroft-Gault is added", () => {
  const { doc, form, remplir, sortie } = page();
  remplir({ "rein-age": "75", "rein-creatinine": "105", "rein-unite": "umol", "rein-poids": "69,8" });
  doc.getElementById("rein-femme").checked = true;
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Clairance de la créatinine \(Cockcroft-Gault\) : 45 mL\/min/);
  assert.match(texte, /\(140 − 75\) × 69,8 × 1,04 \/ 105 ≈ 44,9 mL\/min/);
  assert.match(texte, /× 1,018/); // the factor for women in CKD-EPI
});

test("creatinine may be typed in mg/dL", () => {
  const { doc, form, remplir, sortie } = page();
  remplir({ "rein-age": "60", "rein-creatinine": "1,4", "rein-unite": "mg" });
  doc.getElementById("rein-homme").checked = true;
  form.fire("submit");
  assert.match(sortie.textContent, /DFG estimé \(CKD-EPI 2009\) : 54 mL\/min\/1,73 m²/);
  assert.doesNotMatch(sortie.textContent, /88,4 ≈/);
});

test("the calculation is written from what was typed: its arithmetic holds", () => {
  // Creatinine in mg/dL: Cockcroft-Gault shows the conversion, not a rounded 124 µmol/L.
  const mg = rein.resultat({ age: 60, creatinine: 1.4, unite: "mg", sexe: "homme", poids: 70 }).calcul.join(" | ");
  assert.match(mg, /\(140 − 60\) × 70 × 1,23 \/ \(1,4 × 88,4\) ≈ 55,7 mL\/min/);
  assert.match(mg, /SCr\/κ : 1,4 \/ 0,9 ≈ 1,56/);
  // A creatinine and an age with decimals are written as typed, not rounded.
  const fin = rein.resultat({ age: 65.5, creatinine: 103.5, unite: "umol", sexe: "femme", poids: null }).calcul.join(" | ");
  assert.match(fin, /103,5 µmol\/L \/ 88,4 ≈ 1,17 mg\/dL/);
  assert.match(fin, /0,993\^65,5 × 1,018/);
});

test("what is missing is asked for, sex included, and nothing is computed", () => {
  const { doc, form, remplir, sortie } = page();
  remplir({ "rein-age": "12", "rein-creatinine": "", "rein-unite": "umol", "rein-poids": "5" });
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Âge : saisissez un nombre entre 18 et 110 ans\./);
  assert.match(texte, /Créatinine : saisissez un nombre entre 20 et 2000 µmol\/L\./);
  assert.match(texte, /Sexe : choisissez femme ou homme\./);
  assert.match(texte, /Poids : saisissez un nombre entre 30 et 250 kg, ou laissez le champ vide\./);
  assert.doesNotMatch(texte, /DFG estimé/);
  for (const id of ["rein-age", "rein-creatinine", "rein-sexe", "rein-poids"]) assert.equal(doc.getElementById(id).getAttribute("aria-invalid"), "true", id);
});

test("a missing sex choice is marked on its group, and its first button takes the focus", () => {
  const { doc, form, remplir } = page();
  const focus = [];
  doc.getElementById("rein-femme").focus = () => focus.push("rein-femme");
  doc.getElementById("rein-poids").focus = () => focus.push("rein-poids");
  remplir({ "rein-age": "60", "rein-creatinine": "103", "rein-unite": "umol", "rein-poids": "5" });
  form.fire("submit");
  assert.equal(doc.getElementById("rein-sexe").getAttribute("aria-invalid"), "true");
  assert.deepEqual(focus, ["rein-femme"], "the first message is the one about sex");
  doc.getElementById("rein-homme").checked = true;
  doc.getElementById("rein-poids").value = "";
  form.fire("submit");
  assert.equal(doc.getElementById("rein-sexe").getAttribute("aria-invalid"), null);
});

test("refusals come in the order of the form: age, sex, creatinine, weight", () => {
  const { doc, form, remplir, sortie } = page();
  const focus = [];
  doc.getElementById("rein-femme").focus = () => focus.push("rein-femme");
  doc.getElementById("rein-creatinine").focus = () => focus.push("rein-creatinine");
  remplir({ "rein-age": "60", "rein-creatinine": "", "rein-unite": "umol", "rein-poids": "5" });
  form.fire("submit");
  const messages = sortie.children.map((c) => c.textContent.split(" :")[0]);
  assert.deepEqual(messages.slice(0, 3), ["Sexe", "Créatinine", "Poids"]);
  assert.deepEqual(focus, ["rein-femme"], "the sex choice comes before creatinine on the page");
});

test("the page lays out its fields in the order the script reads them", () => {
  const page = readFileSync(new URL("../../outils/fonction-renale.qmd", import.meta.url), "utf8");
  const places = ["rein-age", "rein-sexe", "rein-creatinine", "rein-poids"].map((id) => page.indexOf(`id="${id}"`));
  assert.ok(places.every((p) => p > 0));
  assert.deepEqual(places, [...places].sort((a, b) => a - b));
});

test("the bounds of creatinine follow its unit", () => {
  const { doc, form, remplir, sortie } = page();
  remplir({ "rein-age": "60", "rein-creatinine": "103", "rein-unite": "mg" });
  doc.getElementById("rein-homme").checked = true;
  form.fire("submit");
  assert.match(sortie.textContent, /Créatinine : saisissez un nombre entre 0,2 et 25 mg\/dL\./);
});

// The bounds a field accepts are written beside it, before anything is refused: the page
// and the script must say the same.
test("the page shows the bounds of each field, tied to the field", () => {
  const page = readFileSync(new URL("../../outils/fonction-renale.qmd", import.meta.url), "utf8");
  for (const champ of rein.CHAMPS) {
    const borne = (valeur) => String(valeur).replace(".", ",").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const aide = new RegExp(`id="${champ.id}-aide(-\\w+)?"[^>]*>[^<]*entre ${borne(champ.min)} et ${borne(champ.max)}(?![\\d,])`);
    assert.match(page, aide, `${champ.id} : ${champ.min} à ${champ.max}`);
    const decrit = new RegExp(`id="${champ.id}"[^>]*aria-describedby="([^"]+)"`).exec(page);
    assert.ok(decrit, champ.id);
    for (const id of decrit[1].split(" ")) {
      assert.ok(id.startsWith(`${champ.id}-aide`) && page.includes(`id="${id}"`), `${champ.id} : « ${id} » n'existe pas`);
    }
  }
});
