// rapport-r.js — the R ratio that names the pattern of a drug-induced liver injury
// (outils/rapport-r.qmd, which gives the sources):
//   R = (ALT / its upper limit of normal) / (ALP / its upper limit of normal)
//   R ≥ 5: hepatocellular; R ≤ 2: cholestatic; 2 < R < 5: mixed (Danan & Teschke 2016,
//   AASLD 2023). Below ALT 5 N and ALP 2 N, the update of RUCAM names no liver injury.
// Everything runs in the browser: what is typed is sent nowhere. Without JavaScript the
// form stays hidden and the page keeps the formula and the landmarks.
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

  var CHAMPS = [
    { id: "r-alat", nom: "ALAT", min: 1, max: 20000, unite: "UI/L" },
    { id: "r-alat-n", nom: "Limite supérieure de la normale de l'ALAT", min: 5, max: 500, unite: "UI/L" },
    { id: "r-pal", nom: "PAL", min: 1, max: 20000, unite: "UI/L" },
    { id: "r-pal-n", nom: "Limite supérieure de la normale des PAL", min: 5, max: 500, unite: "UI/L" },
  ];
  var DECIMALES = 2; // of the multiples of N and of R, as they are shown and compared
  var DEUX_SOURCES = "Selon la mise à jour de RUCAM (2016) et l'AASLD (2023) : ";
  var PROFILS = {
    hepatocellulaire: { cle: "hepatocellulaire", texte: DEUX_SOURCES + "R ≥ 5 : atteinte hépatocellulaire." },
    cholestatique: { cle: "cholestatique", texte: DEUX_SOURCES + "R ≤ 2 : atteinte cholestatique." },
    mixte: { cle: "mixte", texte: DEUX_SOURCES + "2 < R < 5 : atteinte mixte." },
    // The thresholds that define a liver injury are those of the update of RUCAM alone.
    "sous-seuil": {
      cle: "sous-seuil",
      texte: "Selon la mise à jour de RUCAM (2016) : ni l'ALAT (au moins 5 N) ni les PAL (au moins 2 N) n'atteignent le seuil qui définit une atteinte hépatique. Le rapport ne classe pas ce bilan.",
    },
  };

  function rapport(alat, nAlat, pal, nPal) {
    return (alat / nAlat) / (pal / nPal);
  }

  // The pattern, from ALT and ALP as multiples of their upper limits of normal (N), and
  // from R (their quotient, unless the caller gives the value it shows).
  function profil(alatN, palN, r) {
    if (alatN < 5 && palN < 2) return PROFILS["sous-seuil"];
    var valeur = r === undefined ? alatN / palN : r;
    if (valeur >= 5) return PROFILS.hepatocellulaire;
    if (valeur <= 2) return PROFILS.cholestatique;
    return PROFILS.mixte;
  }

  // The multiples and R are rounded once, to the two decimals they are shown with, and the
  // pattern is named from those shown values. The calculation is written from what was typed.
  function resultat(v) {
    var f = commun.formater;
    var e = commun.ecrit;
    var alatN = commun.arrondir(v.alat / v.nAlat, DECIMALES);
    var palN = commun.arrondir(v.pal / v.nPal, DECIMALES);
    var r = commun.arrondir(rapport(v.alat, v.nAlat, v.pal, v.nPal), DECIMALES);
    var alat = e(v.alat) + " / " + e(v.nAlat);
    var pal = e(v.pal) + " / " + e(v.nPal);
    return {
      resultat: "R = " + f(r, DECIMALES),
      calcul: [
        "ALAT : " + alat + " ≈ " + f(alatN, DECIMALES) + " N",
        "PAL : " + pal + " ≈ " + f(palN, DECIMALES) + " N",
        "R = (" + alat + ") / (" + pal + ") ≈ " + f(r, DECIMALES),
      ],
      repere: profil(alatN, palN, r).texte,
    };
  }

  function init(doc) {
    var form = doc.getElementById("outil-r");
    var sortie = doc.getElementById("outil-r-sortie");
    if (!form || !sortie) return;
    form.hidden = false;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var lu = commun.lireTout(doc, CHAMPS);
      var contenu = lu.erreurs.length
        ? { erreurs: lu.erreurs }
        : resultat({ alat: lu.valeurs["r-alat"], nAlat: lu.valeurs["r-alat-n"], pal: lu.valeurs["r-pal"], nPal: lu.valeurs["r-pal-n"] });
      contenu.declarer = "../declarer.html";
      commun.ecrire(doc, sortie, contenu);
      commun.marquer(doc, CHAMPS.map(function (c) { return c.id; }), lu.refuses);
    });
  }

  return { CHAMPS: CHAMPS, rapport: rapport, profil: profil, resultat: resultat, init: init };
});
