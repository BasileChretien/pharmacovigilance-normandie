// Tests for outils/js/qt-corrige.js (corrected QT: Bazett and Fridericia).
// The formulas are held to worked examples printed in two open-access papers.
// Run: npm run test:js
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { fakeDocument, add } from "./fake-dom.mjs";

const require = createRequire(import.meta.url);
const qt = require("../../outils/js/qt-corrige.js");

// Andršová et al., Sci Rep 2021;11:14269, Figure 1 (doi:10.1038/s41598-021-93774-9): three
// ECGs of a 30-year-old man; the QTc printed for the 10-second heart rates.
const ANDRSOVA_2021 = [
  { fc: 52.7, qt: 405, bazett: 379.4, fridericia: 387.7 },
  { fc: 52.6, qt: 405, bazett: 379.2, fridericia: 387.6 },
  { fc: 85.9, qt: 395, bazett: 472.7, fridericia: 445.2 },
];
// Andršová et al., BMC Pediatr 2020;20:558, Figure 4 (doi:10.1186/s12887-020-02460-8):
// printed without decimals.
const ANDRSOVA_2020 = { fc: 121.9, qt: 354, bazett: 505, fridericia: 448 };

function proche(obtenu, attendu, tolerance, quoi) {
  assert.ok(Math.abs(obtenu - attendu) <= tolerance, `${quoi} : ${obtenu} pour ${attendu}`);
}

test("Bazett and Fridericia give the values printed by Andršová 2021", () => {
  for (const cas of ANDRSOVA_2021) {
    // The paper prints heart rates and QT rounded: half a millisecond of tolerance.
    proche(qt.bazett(cas.qt, cas.fc), cas.bazett, 0.5, `Bazett à ${cas.fc}/min`);
    proche(qt.fridericia(cas.qt, cas.fc), cas.fridericia, 0.5, `Fridericia à ${cas.fc}/min`);
  }
});

test("Bazett and Fridericia give the values printed by Andršová 2020", () => {
  proche(qt.bazett(ANDRSOVA_2020.qt, ANDRSOVA_2020.fc), ANDRSOVA_2020.bazett, 1, "Bazett");
  proche(qt.fridericia(ANDRSOVA_2020.qt, ANDRSOVA_2020.fc), ANDRSOVA_2020.fridericia, 1, "Fridericia");
});

test("at 60 beats per minute the RR interval is one second and nothing is corrected", () => {
  assert.equal(qt.rr(60), 1);
  assert.equal(qt.bazett(400, 60), 400);
  assert.equal(qt.fridericia(400, 60), 400);
});

test("a value is placed against the landmarks of the AHA/ACCF statement", () => {
  assert.equal(qt.situer(501), 500);
  assert.equal(qt.situer(500), 480); // « >500 ms »: 500 itself is not above it
  assert.equal(qt.situer(481), 480);
  assert.equal(qt.situer(475), 470);
  assert.equal(qt.situer(470), null);
  assert.equal(qt.situer(420), null);
});

test("the heart rate says when Bazett is known to mislead", () => {
  assert.match(qt.limiteBazett(110), /sur-corrige/);
  assert.match(qt.limiteBazett(50), /sous-corrige/);
  assert.equal(qt.limiteBazett(60), "");
  assert.equal(qt.limiteBazett(85), "");
});

function page() {
  const doc = fakeDocument();
  const form = add(doc, "form", "outil-qt");
  form.hidden = true;
  add(doc, "input", "qt-mesure");
  add(doc, "input", "qt-frequence");
  add(doc, "div", "outil-qt-sortie");
  qt.init(doc);
  return { doc, form, sortie: doc.getElementById("outil-qt-sortie") };
}

test("the form is shown by the script, and writes both corrections with their calculation", () => {
  const { doc, form, sortie } = page();
  assert.equal(form.hidden, false);
  doc.getElementById("qt-mesure").value = "395";
  doc.getElementById("qt-frequence").value = "85,9";
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Bazett : 473 ms/);
  assert.match(texte, /Fridericia : 445 ms/);
  assert.match(texte, /RR = 60 \/ 85,9 ≈ 0,698 s/);
  assert.match(texte, /395 \/ √\(60 \/ 85,9\) ≈ 473 ms/);
  assert.match(texte, /395 \/ ∛\(60 \/ 85,9\) ≈ 445 ms/);
  assert.match(texte, /sur-corrige/); // above 85 beats per minute
  assert.match(texte, /Déclarer un effet indésirable/);
});

test("a value is placed against the landmarks as it is shown, not as it was computed", () => {
  // 500,3 ms is shown « 500 ms »: it is not said to be above 500 ms.
  const juste = qt.resultat(500.3, 60);
  assert.match(juste.resultat, /Bazett : 500 ms/);
  assert.match(juste.repere, /Bazett : au-dessus de 480 ms/);
  assert.doesNotMatch(juste.repere, /au-dessus de 500 ms/);
  // 500,6 ms is shown « 501 ms », and is above 500 ms.
  assert.match(qt.resultat(500.6, 60).repere, /Bazett : au-dessus de 500 ms/);
  assert.doesNotMatch(qt.resultat(470.2, 60).repere, /au-dessus de 470 ms/);
});

test("a missing or absurd value is refused, field by field, and nothing is computed", () => {
  const { doc, form, sortie } = page();
  doc.getElementById("qt-mesure").value = "40";
  doc.getElementById("qt-frequence").value = "";
  form.fire("submit");
  const texte = sortie.textContent;
  assert.match(texte, /Intervalle QT mesuré : saisissez un nombre entre 200 et 800 ms\./);
  assert.match(texte, /Fréquence cardiaque : saisissez un nombre entre 20 et 250 battements par minute\./);
  assert.doesNotMatch(texte, /Bazett/);
  assert.match(texte, /Déclarer un effet indésirable/);
  assert.equal(doc.getElementById("qt-mesure").getAttribute("aria-invalid"), "true");
  assert.equal(doc.getElementById("qt-frequence").getAttribute("aria-invalid"), "true");
  doc.getElementById("qt-mesure").value = "400";
  doc.getElementById("qt-frequence").value = "60";
  form.fire("submit");
  assert.equal(doc.getElementById("qt-mesure").getAttribute("aria-invalid"), null);
});

test("without its form on the page the script does nothing", () => {
  assert.doesNotThrow(() => qt.init(fakeDocument()));
});

// The bounds a field accepts are written beside it, before anything is refused: the page
// and the script must say the same.
test("the page shows the bounds of each field, tied to the field", () => {
  const page = readFileSync(new URL("../../outils/qt-corrige.qmd", import.meta.url), "utf8");
  for (const champ of qt.CHAMPS) {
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
