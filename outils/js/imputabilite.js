// imputabilite.js — the French causality assessment method for an adverse drug reaction, in
// its update of 2011 (outils/imputabilite.qmd, which gives the sources and what was read):
//   three chronological criteria give C0 to C3 (table I);
//   semiological criteria give S0 to S3 (table II);
//   C and S combine into the intrinsic score, I0 to I6;
//   the informativeness level (NI0 to NI2) and the bibliographic score (B1 to B4) may be added.
// The tool walks the decision tables with the answers chosen: it judges nothing, and it is
// done again for each medicine taken.
// Everything runs in the browser: what is chosen is sent nowhere. Without JavaScript the
// form stays hidden and the page keeps the three tables.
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

  var OUI_NON = [{ valeur: "oui", libelle: "Oui" }, { valeur: "non", libelle: "Non" }];
  // The answers of each list: its value in the form, its label on the page, and the words
  // that describe it in the result.
  var OPTIONS = {
    "imp-delai": [
      { valeur: "suggestif", libelle: "Suggestif", phrase: "délai suggestif" },
      { valeur: "compatible", libelle: "Compatible", phrase: "délai compatible" },
      { valeur: "incompatible", libelle: "Incompatible", phrase: "délai incompatible" },
    ],
    "imp-evolution": [
      { valeur: "suggestive", libelle: "Suggestive", phrase: "évolution suggestive" },
      { valeur: "non-concluante", libelle: "Non concluante", phrase: "évolution non concluante" },
      { valeur: "non-suggestive", libelle: "Non suggestive", phrase: "évolution non suggestive" },
    ],
    "imp-readministration": [
      { valeur: "positive", libelle: "R(+) : positive", phrase: "réadministration positive" },
      { valeur: "non-faite", libelle: "R(0) : non faite ou non concluante", phrase: "réadministration non faite ou non concluante" },
      { valeur: "negative", libelle: "R(−) : négative", phrase: "réadministration négative" },
    ],
    "imp-semiologie": OUI_NON,
    "imp-facteur": OUI_NON,
    "imp-examen": [
      { valeur: "positif", libelle: "L(+) : confirme la relation", phrase: "examen spécifique positif" },
      { valeur: "non-concluant", libelle: "L(0) : non concluant ou non disponible", phrase: "examen spécifique non concluant ou non disponible" },
      { valeur: "negatif", libelle: "L(−) : élimine la relation", phrase: "examen spécifique négatif" },
    ],
    "imp-autre-cause": [
      { valeur: "absente", libelle: "Absente après un bilan approprié", phrase: "autre cause absente après un bilan approprié" },
      { valeur: "non-recherchee", libelle: "Non recherchée, ou bilan incomplet", phrase: "autre cause non recherchée, ou bilan incomplet" },
      { valeur: "presente", libelle: "Présente", phrase: "autre cause présente" },
    ],
    "imp-ni-delai": OUI_NON,
    "imp-ni-arret": OUI_NON,
    "imp-biblio": [
      { valeur: "B1", libelle: "B1 : effet non publié" },
      { valeur: "B2", libelle: "B2 : publié une ou deux fois" },
      { valeur: "B3", libelle: "B3 : dans les ouvrages de référence ou largement publié" },
      { valeur: "B4", libelle: "B4 : effet attendu, décrit dans le RCP" },
    ],
  };
  var NOMS = {
    "imp-delai": "Délai d'apparition",
    "imp-evolution": "Évolution à l'arrêt",
    "imp-readministration": "Réadministration",
    "imp-semiologie": "Sémiologie évocatrice",
    "imp-facteur": "Facteur favorisant bien validé",
    "imp-examen": "Examen complémentaire spécifique",
    "imp-autre-cause": "Autre cause non médicamenteuse",
    "imp-ni-delai": "Délai de survenue renseigné",
    "imp-ni-arret": "Arrêt, poursuite ou changement de dose renseigné",
    "imp-biblio": "Score bibliographique",
  };
  var CHRONOLOGIE = ["imp-delai", "imp-evolution", "imp-readministration"];
  var SEMIOLOGIE = ["imp-semiologie", "imp-facteur", "imp-examen", "imp-autre-cause"];
  var FACULTATIFS = ["imp-ni-delai", "imp-ni-arret", "imp-biblio"];

  // Table I: [course after withdrawal][time to onset][rechallenge]. An incompatible time to
  // onset gives C0 whatever the rest.
  var TABLE_C = {
    suggestive: { suggestif: { positive: 3, "non-faite": 3, negative: 1 }, compatible: { positive: 3, "non-faite": 2, negative: 1 } },
    "non-concluante": { suggestif: { positive: 3, "non-faite": 2, negative: 1 }, compatible: { positive: 3, "non-faite": 1, negative: 1 } },
    "non-suggestive": { suggestif: { positive: 1, "non-faite": 1, negative: 1 }, compatible: { positive: 1, "non-faite": 1, negative: 1 } },
  };
  // Table II: [other, non-drug cause][semiology group][specific test].
  var TABLE_S = {
    absente: {
      1: { positif: 3, "non-concluant": 3, negatif: 2 },
      2: { positif: 3, "non-concluant": 3, negatif: 1 },
      3: { positif: 3, "non-concluant": 2, negatif: 1 },
    },
    "non-recherchee": {
      1: { positif: 3, "non-concluant": 3, negatif: 1 },
      2: { positif: 3, "non-concluant": 2, negatif: 1 },
      3: { positif: 3, "non-concluant": 1, negatif: 1 },
    },
    presente: {
      1: { positif: 2, "non-concluant": 2, negatif: 1 },
      2: { positif: 2, "non-concluant": 1, negatif: 1 },
      3: { positif: 1, "non-concluant": 1, negatif: 0 },
    },
  };
  // C and S into I, when neither is 0: "C-S".
  var TABLE_I = { "1-1": 1, "1-2": 2, "2-1": 2, "2-2": 3, "1-3": 4, "3-1": 4, "2-3": 5, "3-2": 5, "3-3": 6 };
  var GROUPES = {
    1: "sémiologie évocatrice et facteur favorisant bien validé (les deux)",
    2: "sémiologie évocatrice ou facteur favorisant bien validé (l'un des deux)",
    3: "ni sémiologie évocatrice ni facteur favorisant bien validé",
  };

  function chronologie(delai, evolution, readministration) {
    if (delai === "incompatible") return 0;
    return TABLE_C[evolution][delai][readministration];
  }

  // 1: a suggestive semiology and a validated risk factor; 2: one of the two; 3: neither.
  function groupe(evocatrice, facteur) {
    if (evocatrice && facteur) return 1;
    return evocatrice || facteur ? 2 : 3;
  }

  function semiologie(evocatrice, facteur, examen, autreCause) {
    return TABLE_S[autreCause][groupe(evocatrice, facteur)][examen];
  }

  function intrinseque(c, s) {
    return c === 0 || s === 0 ? 0 : TABLE_I[c + "-" + s];
  }

  // What the report gives of the two facts the method asks for: 0, 1 or 2.
  function informativite(delaiRenseigne, arretRenseigne) {
    return (delaiRenseigne ? 1 : 0) + (arretRenseigne ? 1 : 0);
  }

  function phrase(id, valeur) {
    return OPTIONS[id].filter(function (o) { return o.valeur === valeur; })[0].phrase;
  }

  function resultat(v) {
    var c = chronologie(v["imp-delai"], v["imp-evolution"], v["imp-readministration"]);
    var evocatrice = v["imp-semiologie"] === "oui";
    var facteur = v["imp-facteur"] === "oui";
    var s = semiologie(evocatrice, facteur, v["imp-examen"], v["imp-autre-cause"]);
    var i = intrinseque(c, s);
    var chemin = v["imp-delai"] === "incompatible"
      ? [phrase("imp-delai", "incompatible")]
      : CHRONOLOGIE.map(function (id) { return phrase(id, v[id]); });
    var texte = "Imputabilité intrinsèque : I" + i + " (C" + c + ", S" + s + ").";
    if (v.ni !== null) texte += " Informativité : NI" + v.ni + ".";
    if (v["imp-biblio"]) texte += " Score bibliographique : " + v["imp-biblio"] + ".";
    return {
      resultat: texte,
      calcul: [
        "Chronologie : " + chemin.join(", ") + ". Score C" + c + ".",
        "Sémiologie : " + [GROUPES[groupe(evocatrice, facteur)], phrase("imp-examen", v["imp-examen"]), phrase("imp-autre-cause", v["imp-autre-cause"])].join(", ") + ". Score S" + s + ".",
        i === 0 ? "C0 ou S0 donnent I0." : "C" + c + " et S" + s + " donnent I" + i + ".",
      ],
      repere: "Méthode française d'imputabilité, réactualisation de 2011 : le score I va de I0 à I6 et reste un nombre, sans qualificatif. Il vaut pour ce médicament et cet effet : refaites-le pour chaque médicament pris.",
    };
  }

  function valeurs(id) {
    return OPTIONS[id].map(function (o) { return o.valeur; });
  }

  // What the form holds: the answers, or every refusal in the order of the form with the
  // ids of the lists refused. An incompatible time to onset needs neither the course nor
  // the rechallenge. The two informativeness answers go together; the bibliographic score
  // is optional.
  function lire(doc) {
    var v = {};
    var erreurs = [];
    var refuses = [];
    var choisir = function (id) {
      var lu = commun.lireChoix(doc, { id: id, nom: NOMS[id], valeurs: valeurs(id) });
      if (lu.erreur) {
        erreurs.push(lu.erreur);
        refuses.push(id);
      } else {
        v[id] = lu.valeur;
      }
    };
    choisir("imp-delai");
    if (v["imp-delai"] !== "incompatible") {
      choisir("imp-evolution");
      choisir("imp-readministration");
    }
    SEMIOLOGIE.forEach(choisir);
    // An optional list holds nothing, or one of its answers: anything else is refused, as
    // in a required list.
    var facultatif = function (id) {
      var liste = doc.getElementById(id);
      if (!liste || String(liste.value) === "") return "";
      choisir(id);
      return v[id] || "";
    };
    var niDelai = facultatif("imp-ni-delai");
    var niArret = facultatif("imp-ni-arret");
    var niRefuse = refuses.indexOf("imp-ni-delai") !== -1 || refuses.indexOf("imp-ni-arret") !== -1;
    if (!niRefuse && Boolean(niDelai) !== Boolean(niArret)) {
      erreurs.push("Informativité : répondez aux deux questions, ou à aucune.");
      refuses.push(niDelai ? "imp-ni-arret" : "imp-ni-delai");
    }
    v.ni = niDelai && niArret ? informativite(niDelai === "oui", niArret === "oui") : null;
    v["imp-biblio"] = facultatif("imp-biblio");
    delete v["imp-ni-delai"];
    delete v["imp-ni-arret"];
    return erreurs.length ? { erreurs: erreurs, refuses: refuses } : { valeurs: v, refuses: [] };
  }

  function init(doc) {
    var form = doc.getElementById("outil-imputabilite");
    var sortie = doc.getElementById("outil-imputabilite-sortie");
    if (!form || !sortie) return;
    form.hidden = false;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var lu = lire(doc);
      var contenu = lu.erreurs ? { erreurs: lu.erreurs } : resultat(lu.valeurs);
      contenu.declarer = "../declarer.html";
      commun.ecrire(doc, sortie, contenu);
      commun.marquer(doc, CHRONOLOGIE.concat(SEMIOLOGIE, FACULTATIFS), lu.refuses);
    });
  }

  return {
    OPTIONS: OPTIONS,
    chronologie: chronologie,
    groupe: groupe,
    semiologie: semiologie,
    intrinseque: intrinseque,
    informativite: informativite,
    resultat: resultat,
    init: init,
  };
});
