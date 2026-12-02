// qt-corrige.js — the QT interval corrected for heart rate, by the formulas of Bazett and
// of Fridericia (outils/qt-corrige.qmd, which gives the sources).
//   RR (s) = 60 / heart rate (beats per minute)
//   Bazett: QTc = QT / RR^(1/2)      Fridericia: QTc = QT / RR^(1/3)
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

  var CHAMPS = [
    { id: "qt-mesure", nom: "Intervalle QT mesuré", min: 200, max: 800, unite: "ms" },
    { id: "qt-frequence", nom: "Fréquence cardiaque", min: 20, max: 250, unite: "battements par minute" },
  ];
  // Landmarks of the AHA/ACCF statement of 2010 (Drew et al.): above 500 ms for both sexes,
  // and the 99th percentiles of women (480 ms) and of men (470 ms).
  var REPERES = {
    500: "au-dessus de 500 ms, valeur « très anormale » chez l'homme comme chez la femme",
    480: "au-dessus de 480 ms, le 99e percentile chez la femme (470 ms chez l'homme)",
    470: "au-dessus de 470 ms, le 99e percentile chez l'homme (480 ms chez la femme)",
  };
  var SOUS_LES_REPERES = "pas au-dessus des 99es percentiles (470 ms chez l'homme, 480 ms chez la femme)";

  function rr(frequence) {
    return 60 / frequence;
  }

  function bazett(qt, frequence) {
    return qt / Math.sqrt(rr(frequence));
  }

  function fridericia(qt, frequence) {
    return qt / Math.cbrt(rr(frequence));
  }

  // The highest landmark a corrected value is above: 500, 480, 470, or null.
  function situer(qtc) {
    if (qtc > 500) return 500;
    if (qtc > 480) return 480;
    if (qtc > 470) return 470;
    return null;
  }

  // What ICH E14 and the AHA/ACCF statement say of Bazett away from 60 beats per minute.
  function limiteBazett(frequence) {
    if (frequence > 85) return "À cette fréquence, la formule de Bazett sur-corrige : sa valeur est trop longue.";
    if (frequence < 60) return "Sous 60 battements par minute, la formule de Bazett sous-corrige : sa valeur est trop courte.";
    return "";
  }

  function repere(nom, qtc) {
    var seuil = situer(qtc);
    return nom + " : " + (seuil ? REPERES[seuil] : SOUS_LES_REPERES) + ".";
  }

  // Both corrections in whole milliseconds, as they are shown: it is the shown value that
  // is placed against the landmarks. The calculation is written from what was typed.
  function resultat(qt, frequence) {
    var f = commun.formater;
    var e = commun.ecrit;
    var b = commun.arrondir(bazett(qt, frequence), 0);
    var fri = commun.arrondir(fridericia(qt, frequence), 0);
    var rapport = "(60 / " + e(frequence) + ")";
    return {
      resultat: "Bazett : " + f(b, 0) + " ms. Fridericia : " + f(fri, 0) + " ms.",
      calcul: [
        "RR = 60 / " + e(frequence) + " ≈ " + f(rr(frequence), 3) + " s",
        "Bazett : " + e(qt) + " / √" + rapport + " ≈ " + f(b, 0) + " ms",
        "Fridericia : " + e(qt) + " / ∛" + rapport + " ≈ " + f(fri, 0) + " ms",
      ],
      repere: ["Repères de l'AHA/ACCF (2010). " + repere("Bazett", b), repere("Fridericia", fri), limiteBazett(frequence)]
        .filter(Boolean)
        .join(" "),
    };
  }

  function init(doc) {
    var form = doc.getElementById("outil-qt");
    var sortie = doc.getElementById("outil-qt-sortie");
    if (!form || !sortie) return;
    form.hidden = false;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var lu = commun.lireTout(doc, CHAMPS);
      var contenu = lu.erreurs.length ? { erreurs: lu.erreurs } : resultat(lu.valeurs["qt-mesure"], lu.valeurs["qt-frequence"]);
      contenu.declarer = "../declarer.html";
      commun.ecrire(doc, sortie, contenu);
      commun.marquer(doc, CHAMPS.map(function (c) { return c.id; }), lu.refuses);
    });
  }

  return {
    CHAMPS: CHAMPS,
    rr: rr,
    bazett: bazett,
    fridericia: fridericia,
    situer: situer,
    limiteBazett: limiteBazett,
    resultat: resultat,
    init: init,
  };
});
