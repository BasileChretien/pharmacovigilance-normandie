// outils-commun.js — shared by the clinical tools on trial (outils/*.qmd): reading a number
// typed the French way, with its bounds, and writing a result with its calculation.
// Everything runs in the browser: what is typed is sent nowhere and kept nowhere.
// Loaded before the script of a tool, which finds it as OutilsCommun.
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api; // unit tests (tests/js/) and the tools' own scripts under node
  } else {
    root.OutilsCommun = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var ESPACES = /[\s  ]/g;
  var NOMBRE = /^\d+([.,]\d+)?$/;

  // One plain positive number, with a comma or a point, spaces allowed between thousands.
  // Anything else (a sign, an exponent, two separators, letters) is refused: null.
  function nombre(texte) {
    var net = String(texte === null || texte === undefined ? "" : texte).replace(ESPACES, "");
    if (!NOMBRE.test(net)) return null;
    var valeur = Number(net.replace(",", "."));
    return isFinite(valeur) ? valeur : null;
  }

  // A value with a decimal comma and a fixed number of decimals.
  function formater(valeur, decimales) {
    return valeur.toFixed(decimales).replace(".", ",");
  }

  function borne(valeur) {
    return String(valeur).replace(".", ",");
  }

  // The value of the field `champ` ({id, nom, min, max, unite}), or what it expects.
  function lire(doc, champ) {
    var saisie = doc.getElementById(champ.id);
    var valeur = nombre(saisie ? saisie.value : "");
    if (valeur === null || valeur < champ.min || valeur > champ.max) {
      var attendu = "saisissez un nombre entre " + borne(champ.min) + " et " + borne(champ.max);
      return { erreur: champ.nom + " : " + attendu + (champ.unite ? " " + champ.unite : "") + "." };
    }
    return { valeur: valeur };
  }

  // Several fields at once: their values by id, and every refusal, in the order of the form.
  function lireTout(doc, champs) {
    var valeurs = {};
    var erreurs = [];
    champs.forEach(function (champ) {
      var lu = lire(doc, champ);
      if (lu.erreur) erreurs.push(lu.erreur);
      else valeurs[champ.id] = lu.valeur;
    });
    return { valeurs: valeurs, erreurs: erreurs };
  }

  function element(doc, tag, texte, attributs) {
    var noeud = doc.createElement(tag);
    if (texte) noeud.textContent = texte;
    Object.keys(attributs || {}).forEach(function (cle) { noeud.setAttribute(cle, attributs[cle]); });
    return noeud;
  }

  // Writes into `sortie` either the refusals, or the result, the lines of its calculation
  // and the landmark its source gives. The link to report an adverse effect always follows.
  function ecrire(doc, sortie, contenu) {
    sortie.textContent = "";
    if (contenu.erreurs && contenu.erreurs.length) {
      contenu.erreurs.forEach(function (erreur) {
        sortie.appendChild(element(doc, "p", erreur, { class: "outil-erreur" }));
      });
    } else {
      sortie.appendChild(element(doc, "p", contenu.resultat, { class: "outil-resultat" }));
      (contenu.calcul || []).forEach(function (ligne) {
        sortie.appendChild(element(doc, "p", ligne, { class: "outil-calcul" }));
      });
      if (contenu.repere) sortie.appendChild(element(doc, "p", contenu.repere, { class: "outil-repere" }));
    }
    var declarer = element(doc, "p", "Un médicament peut être en cause ? ", { class: "outil-declarer" });
    declarer.appendChild(element(doc, "a", "Déclarer un effet indésirable", { href: contenu.declarer }));
    sortie.appendChild(declarer);
  }

  return { nombre: nombre, formater: formater, lire: lire, lireTout: lireTout, element: element, ecrire: ecrire };
});
