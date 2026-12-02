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
  var PROFILS = {
    hepatocellulaire: { cle: "hepatocellulaire", texte: "R ≥ 5 : atteinte hépatocellulaire" },
    cholestatique: { cle: "cholestatique", texte: "R ≤ 2 : atteinte cholestatique" },
    mixte: { cle: "mixte", texte: "2 < R < 5 : atteinte mixte" },
    "sous-seuil": {
      cle: "sous-seuil",
      texte: "ni l'ALAT (au moins 5 N) ni les PAL (au moins 2 N) n'atteignent le seuil qui définit une atteinte hépatique : le rapport ne classe pas ce bilan",
    },
  };

  function rapport(alat, nAlat, pal, nPal) {
    return (alat / nAlat) / (pal / nPal);
  }

  // The pattern, from ALT and ALP as multiples of their upper limits of normal (N).
  function profil(alatN, palN) {
    if (alatN < 5 && palN < 2) return PROFILS["sous-seuil"];
    var r = alatN / palN;
    if (r >= 5) return PROFILS.hepatocellulaire;
    if (r <= 2) return PROFILS.cholestatique;
    return PROFILS.mixte;
  }

  function resultat(v) {
    var f = commun.formater;
    var alatN = v.alat / v.nAlat;
    var palN = v.pal / v.nPal;
    var r = alatN / palN;
    var ecrit = function (valeur) { return String(valeur).replace(".", ","); };
    return {
      resultat: "R = " + f(r, 1),
      calcul: [
        "ALAT : " + ecrit(v.alat) + " / " + ecrit(v.nAlat) + " = " + f(alatN, 1) + " N",
        "PAL : " + ecrit(v.pal) + " / " + ecrit(v.nPal) + " = " + f(palN, 1) + " N",
        "R = " + f(alatN, 1) + " / " + f(palN, 1) + " = " + f(r, 1),
      ],
      repere: "Selon la mise à jour de RUCAM (2016) et l'AASLD (2023) : " + profil(alatN, palN).texte + ".",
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
    });
  }

  return { rapport: rapport, profil: profil, resultat: resultat, init: init };
});
