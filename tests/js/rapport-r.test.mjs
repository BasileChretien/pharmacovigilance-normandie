// Tests for outils/js/rapport-r.js (R ratio of a drug-induced liver injury).
// The ratio is held to the values printed in published case reports of 2026; each names
// its laboratory values, its upper limits of normal and the R it computes.
// Run: npm run test:js
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { fakeDocument, add } from "./fake-dom.mjs";

const require = createRequire(import.meta.url);
const rr = require("../../outils/js/rapport-r.js");

// [source, ALT, its upper limit, ALP, its upper limit, R as printed, tolerance, pattern as printed]
const CAS_PUBLIES = [
  // Freitas & Abreu Rocha, Cureus 2026;18(11):e119923, doi:10.7759/cureus.119923 (semaglutide)
  ["Freitas 2026", 338, 33, 119, 129, 11.1, 0.05, "hepatocellulaire"],
  // Adamidis et al., Cureus 2026, doi:10.7759/cureus.109572: « approximately 21.4 »
  ["Adamidis 2026", 1444, 34, 206, 104, 21.4, 0.05, "hepatocellulaire"],
  // Thuy et al., Respir Med Case Rep 2026, doi:10.1016/j.rmcr.2026.102522: « approximately 25 »
  ["Thuy 2026", 1370, 45, 156, 129, 25, 0.5, "hepatocellulaire"],
  // Al-Ajaj & Melki, Am J Case Rep 2026;27:e949256, doi:10.12659/AJCR.949256 (losartan)
  ["Al-Ajaj 2026", 640, 78, 247, 117, 3.9, 0.05, "mixte"],
  // Casòliva et al., Case Rep Hepatol 2026, doi:10.1155/crhe/1078239: two cases; the second
  // value is printed cut, not rounded (2.948 as « 2.9 »).
  ["Casòliva 2026, cas 1", 431, 40, 434, 120, 3, 0.05, "mixte"],
  ["Casòliva 2026, cas 2", 677, 40, 689, 120, 2.9, 0.05, "mixte"],
  // Taha et al., Case Rep Hepatol 2026;2026:2519455, doi:10.1155/crhe/2519455 (oxymetholone)
  ["Taha 2026", 312, 56, 428, 147, 1.91, 0.005, "cholestatique"],
];

test("the ratio is the one printed in seven published cases, and so is the pattern", () => {
  for (const [source, alat, nAlat, pal, nPal, attendu, tolerance, profil] of CAS_PUBLIES) {
    const r = rr.rapport(alat, nAlat, pal, nPal);
    assert.ok(Math.abs(r - attendu) <= tolerance, `${source} : ${r} pour ${attendu}`);
    assert.equal(rr.profil(alat / nAlat, pal / nPal).cle, profil, source);
  }
});

// Barbaro et al., Pharmacol Res Perspect 2026, doi:10.1002/prp2.70323 (tocilizumab): ALT 211
// (<55), ALP 413 (50–116), « R ratio ≤ 2 », with no value printed.
test("a published cholestatic case without a printed value falls on the right side", () => {
  assert.ok(rr.rapport(211, 55, 413, 116) <= 2);
  assert.equal(rr.profil(211 / 55, 413 / 116).cle, "cholestatique");
});

test("the cut-offs are those of the updated RUCAM: 5 and 2 belong to the outer patterns", () => {
  assert.equal(rr.profil(10, 2).cle, "hepatocellulaire"); // R = 5
  assert.equal(rr.profil(9.9, 2).cle, "mixte"); // R just under 5
  assert.equal(rr.profil(4, 2).cle, "cholestatique"); // R = 2
  assert.equal(rr.profil(4.2, 2).cle, "mixte"); // R just over 2
});

test("below both thresholds of a liver injury, the ratio classifies nothing", () => {
  // ALT under 5 N and ALP under 2 N: the update of RUCAM does not call it a liver injury.
  assert.equal(rr.profil(55 / 40, 63 / 120).cle, "sous-seuil");
  assert.equal(rr.profil(4.9, 1.9).cle, "sous-seuil");
  assert.notEqual(rr.profil(5, 1).cle, "sous-seuil"); // « at least 5 N »
  assert.notEqual(rr.profil(1, 2).cle, "sous-seuil"); // « at least 2 N »
});

function page() {
  const doc = fakeDocument();
  const form = add(doc, "form", "outil-r");
  form.hidden = true;
  for (const id of ["r-alat", "r-alat-n", "r-pal", "r-pal-n"]) add(doc, "input", id);
  add(doc, "div", "outil-r-sortie");
  rr.init(doc);
  const remplir = (valeurs) => Object.entries(valeurs).forEach(([id, v]) => { doc.getElementById(id).value = v; });
  return { form, remplir, sortie: doc.getElementById("outil-r-sortie") };
}

test("the form writes the ratio, its calculation and the pattern with its source", () => {
  const { form, remplir, sortie } = page();
  assert.equal(form.hidden, false);
  remplir({ "r-alat": "640", "r-alat-n": "78", "r-pal": "247", "r-pal-n": "117" });
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /R = 3,89/);
  assert.match(texte, /ALAT : 640 \/ 78 ≈ 8,21 N/);
  assert.match(texte, /PAL : 247 \/ 117 ≈ 2,11 N/);
  assert.match(texte, /R = \(640 \/ 78\) \/ \(247 \/ 117\) ≈ 3,89/);
  assert.match(texte, /atteinte mixte/);
  assert.match(texte, /2 < R < 5/);
  assert.match(texte, /Déclarer un effet indésirable/);
});

test("near a cut-off, the value shown and the pattern named never disagree", () => {
  // R = 4.97: shown 4,97 and mixed (one decimal would have shown « 5,0 » beside « mixte »).
  const sous = rr.resultat({ alat: 497, nAlat: 50, pal: 100, nPal: 50 });
  assert.equal(sous.resultat, "R = 4,97");
  assert.match(sous.repere, /2 < R < 5 : atteinte mixte/);
  // R = 4.996: shown 5,00, and named from that shown value.
  const arrondi = rr.resultat({ alat: 999.2, nAlat: 100, pal: 200, nPal: 100 });
  assert.equal(arrondi.resultat, "R = 5,00");
  assert.match(arrondi.repere, /R ≥ 5 : atteinte hépatocellulaire/);
  // ALT at 4.98 N with ALP under 2 N: shown 4,98 N, and below the threshold of 5 N.
  const seuil = rr.resultat({ alat: 249, nAlat: 50, pal: 60, nPal: 50 });
  assert.match(seuil.calcul.join(" | "), /ALAT : 249 \/ 50 ≈ 4,98 N/);
  assert.match(seuil.repere, /ni l'ALAT \(au moins 5 N\)/);
  // ALT at 4.996 N: shown 5,00 N, so the threshold of 5 N is reached.
  const atteint = rr.resultat({ alat: 499.6, nAlat: 100, pal: 100, nPal: 100 });
  assert.match(atteint.calcul.join(" | "), /≈ 5,00 N/);
  assert.doesNotMatch(atteint.repere, /ne classe pas/);
});

test("the thresholds that define a liver injury are given to RUCAM alone", () => {
  const sousSeuil = rr.resultat({ alat: 55, nAlat: 40, pal: 63, nPal: 120 }).repere;
  assert.match(sousSeuil, /^Selon la mise à jour de RUCAM \(2016\) : ni l'ALAT/);
  assert.doesNotMatch(sousSeuil, /AASLD/);
});

test("a bilan below both thresholds says so instead of naming a pattern", () => {
  const { form, remplir, sortie } = page();
  remplir({ "r-alat": "55", "r-alat-n": "40", "r-pal": "63", "r-pal-n": "120" });
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /R = 2,62/);
  assert.match(texte, /ni l'ALAT \(au moins 5 N\) ni les PAL \(au moins 2 N\)/);
  assert.doesNotMatch(texte, /atteinte (mixte|hépatocellulaire|cholestatique)/);
});

test("the four values are needed, each within its bounds", () => {
  const { form, remplir, sortie } = page();
  remplir({ "r-alat": "640", "r-alat-n": "", "r-pal": "0", "r-pal-n": "117" });
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Limite supérieure de la normale de l'ALAT : saisissez un nombre entre 5 et 500 UI\/L\./);
  assert.match(texte, /PAL : saisissez un nombre entre 1 et 20000 UI\/L\./);
  assert.doesNotMatch(texte, /R = /);
});

// The bounds a field accepts are written beside it, before anything is refused: the page
// and the script must say the same.
test("the page shows the bounds of each field, tied to the field", () => {
  const page = readFileSync(new URL("../../outils/rapport-r.qmd", import.meta.url), "utf8");
  for (const champ of rr.CHAMPS) {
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
