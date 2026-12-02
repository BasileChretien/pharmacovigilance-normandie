// fonction-renale.js — kidney function of an adult from serum creatinine
// (outils/fonction-renale.qmd, which gives the sources):
//   CKD-EPI 2009 creatinine equation, as KDIGO 2012 prints it, without the race factor
//   (never recommended in Europe); result in mL/min/1.73 m².
//   Cockcroft-Gault creatinine clearance, when a weight is typed; result in mL/min.
// Everything runs in the browser: what is typed is sent nowhere. Without JavaScript the
// form stays hidden and the page keeps the formulas and the landmarks.
(function (root, factory) {
  "use strict";
  var commun = typeof module === "object" && module.exports ? require("./outils-commun.js") : root.OutilsCommun;
  var api = factory(commun);
  if (typeof module === "object" && module.exports) {
    module.exports = api; // unit tests (tests/js/)
  } else if (typeof document !== "undefined") {
    api.init(document);
  }
})(typeof self !== "undefined" ? self : this, function (commun) {
  "use strict";

  var UMOL_PAR_MG_DL = 88.4; // KDIGO 2012, conversion factors: creatinine, mg/dl × 88.4 = µmol/l
  var AGE = { id: "rein-age", nom: "Âge", min: 18, max: 110, unite: "ans" };
  var CREATININE = {
    umol: { id: "rein-creatinine", nom: "Créatinine", min: 20, max: 2000, unite: "µmol/L" },
    mg: { id: "rein-creatinine", nom: "Créatinine", min: 0.2, max: 25, unite: "mg/dL" },
  };
  var POIDS = { id: "rein-poids", nom: "Poids", min: 30, max: 250, unite: "kg" };
  var CHAMPS = [AGE, CREATININE.umol, CREATININE.mg, POIDS];
  // CKD-EPI 2009: κ and α by sex, and the factor for women.
  var CKD_EPI = { femme: { kappa: 0.7, alpha: -0.329, facteur: 1.018 }, homme: { kappa: 0.9, alpha: -0.411, facteur: 1 } };
  // Cockcroft-Gault with creatinine in µmol/L: the constant by sex.
  var COCKCROFT = { femme: 1.04, homme: 1.23 };
  // GFR categories of KDIGO 2012 (mL/min/1.73 m²) and the stages of the HAS guide.
  var CATEGORIES = [
    { min: 90, kdigo: "G1", has: "1", bornes: "90 ou plus" },
    { min: 60, kdigo: "G2", has: "2", bornes: "entre 60 et 89" },
    { min: 45, kdigo: "G3a", has: "3A", bornes: "entre 45 et 59" },
    { min: 30, kdigo: "G3b", has: "3B", bornes: "entre 30 et 44" },
    { min: 15, kdigo: "G4", has: "4", bornes: "entre 15 et 29" },
    { min: 0, kdigo: "G5", has: "5", bornes: "moins de 15" },
  ];

  function enMgDl(valeur, unite) {
    return unite === "mg" ? valeur : valeur / UMOL_PAR_MG_DL;
  }

  function enUmol(valeur, unite) {
    return unite === "mg" ? valeur * UMOL_PAR_MG_DL : valeur;
  }

  // 141 × min(SCr/κ, 1)^α × max(SCr/κ, 1)^−1.209 × 0.993^age [× 1.018 if female], SCr in mg/dL.
  function ckdEpi2009(scr, age, sexe) {
    var p = CKD_EPI[sexe];
    var rapport = scr / p.kappa;
    return 141 * Math.pow(Math.min(rapport, 1), p.alpha) * Math.pow(Math.max(rapport, 1), -1.209) * Math.pow(0.993, age) * p.facteur;
  }

  // (140 − age) × weight × constant / creatinine, creatinine in µmol/L.
  function cockcroft(age, poids, creatinineUmol, sexe) {
    return ((140 - age) * poids * COCKCROFT[sexe]) / creatinineUmol;
  }

  // The category of an estimated GFR, placed as it is shown: rounded to the unit.
  function categorie(dfg) {
    var arrondi = commun.arrondir(dfg, 0);
    return CATEGORIES.filter(function (c) { return arrondi >= c.min; })[0];
  }

  function moins(valeur, decimales) {
    return commun.formater(valeur, decimales).replace("-", "−");
  }

  // The operands of a calculation line are what was typed; what the tool computed on the
  // way (creatinine in mg/dL, SCr/κ) is rounded and written after « ≈ ».
  function resultat(saisie) {
    var f = commun.formater;
    var e = commun.ecrit;
    var scr = enMgDl(saisie.creatinine, saisie.unite);
    var p = CKD_EPI[saisie.sexe];
    var dfg = ckdEpi2009(scr, saisie.age, saisie.sexe);
    var calcul = [];
    if (saisie.unite !== "mg") {
      calcul.push("Créatinine : " + e(saisie.creatinine) + " µmol/L / 88,4 ≈ " + f(scr, 2) + " mg/dL");
    }
    var typee = saisie.unite === "mg" ? e(saisie.creatinine) : "(" + e(saisie.creatinine) + " / 88,4)";
    calcul.push("SCr/κ : " + typee + " / " + e(p.kappa) + " ≈ " + f(scr / p.kappa, 2));
    calcul.push(
      "CKD-EPI 2009 : 141 × min(SCr/κ ; 1)^" + moins(p.alpha, 3) + " × max(SCr/κ ; 1)^−1,209 × 0,993^" + e(saisie.age) +
      (saisie.sexe === "femme" ? " × 1,018" : "") + " ≈ " + f(dfg, 1)
    );
    var texte = "DFG estimé (CKD-EPI 2009) : " + f(dfg, 0) + " mL/min/1,73 m².";
    if (saisie.poids === null) {
      calcul.push("Poids non saisi : la clairance de Cockcroft-Gault n'est pas calculée.");
    } else {
      var clairance = cockcroft(saisie.age, saisie.poids, enUmol(saisie.creatinine, saisie.unite), saisie.sexe);
      var creatinine = saisie.unite === "mg" ? "(" + e(saisie.creatinine) + " × 88,4)" : e(saisie.creatinine);
      texte += " Clairance de la créatinine (Cockcroft-Gault) : " + f(clairance, 0) + " mL/min.";
      calcul.push(
        "Cockcroft-Gault : (140 − " + e(saisie.age) + ") × " + e(saisie.poids) + " × " + f(COCKCROFT[saisie.sexe], 2) +
        " / " + creatinine + " ≈ " + f(clairance, 1) + " mL/min"
      );
    }
    var c = categorie(dfg);
    return {
      resultat: texte,
      calcul: calcul,
      repere: "DFG estimé " + c.bornes + " mL/min/1,73 m² : catégorie " + c.kdigo + " du KDIGO (2012), stade " + c.has +
        " de la HAS. Une maladie rénale chronique se définit sur plus de 3 mois : une seule valeur ne suffit pas.",
    };
  }

  function coche(doc, id) {
    var bouton = doc.getElementById(id);
    return Boolean(bouton && bouton.checked);
  }

  // What the form holds: the values, or every refusal in the order of the form (age, sex,
  // creatinine, weight), with the ids of the fields refused.
  function lire(doc) {
    var unite = (doc.getElementById("rein-unite") || {}).value === "mg" ? "mg" : "umol";
    var age = commun.lireTout(doc, [AGE]);
    var creatinine = commun.lireTout(doc, [CREATININE[unite]]);
    var erreurs = age.erreurs.slice();
    var refuses = age.refuses.slice();
    var sexe = coche(doc, "rein-femme") ? "femme" : coche(doc, "rein-homme") ? "homme" : null;
    if (!sexe) {
      erreurs.push("Sexe : choisissez femme ou homme.");
      refuses.push("rein-sexe");
    }
    erreurs = erreurs.concat(creatinine.erreurs);
    refuses = refuses.concat(creatinine.refuses);
    var poids = null;
    var champPoids = doc.getElementById("rein-poids");
    if (champPoids && String(champPoids.value).trim() !== "") {
      var luPoids = commun.lire(doc, POIDS);
      if (luPoids.erreur) {
        erreurs.push(luPoids.erreur.replace(/\.$/, ", ou laissez le champ vide."));
        refuses.push(POIDS.id);
      } else {
        poids = luPoids.valeur;
      }
    }
    if (erreurs.length) return { erreurs: erreurs, refuses: refuses };
    return { age: age.valeurs["rein-age"], creatinine: creatinine.valeurs["rein-creatinine"], unite: unite, sexe: sexe, poids: poids, refuses: [] };
  }

  function init(doc) {
    var form = doc.getElementById("outil-rein");
    var sortie = doc.getElementById("outil-rein-sortie");
    if (!form || !sortie) return;
    form.hidden = false;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var saisie = lire(doc);
      var contenu = saisie.erreurs ? { erreurs: saisie.erreurs } : resultat(saisie);
      contenu.declarer = "../declarer.html";
      commun.ecrire(doc, sortie, contenu);
      // In the order of the form, which is the order of the messages. The group of the sex
      // choice cannot take the focus: its first button does.
      commun.marquer(doc, [AGE.id, "rein-sexe", CREATININE.umol.id, POIDS.id], saisie.refuses, { "rein-sexe": "rein-femme" });
    });
  }

  return {
    CHAMPS: CHAMPS,
    enMgDl: enMgDl,
    enUmol: enUmol,
    ckdEpi2009: ckdEpi2009,
    cockcroft: cockcroft,
    categorie: categorie,
    resultat: resultat,
    init: init,
  };
});
