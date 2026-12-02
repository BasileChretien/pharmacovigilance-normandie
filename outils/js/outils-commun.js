// outils-commun.js — shared by the clinical tools on trial (outils/*.qmd): reading a number
// typed the French way, with its bounds, and writing a result with its calculation.
// Everything runs in the browser: what is typed is sent nowhere and kept nowhere.
// Loaded before the script of a tool, which finds it as OutilsCommun.
//
// One rule for every tool: a value is rounded once, to the decimals it is shown with, and
// it is that shown value which is compared with a threshold. What the reader sees and what
// the tool concludes cannot then disagree. A rounded value is written after « ≈ ».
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

  var ESPACES_INSECABLES = /[  ]/g;
  // Digits, or groups of three separated by one space (1 200), then decimals after a comma
  // or a point.
  var NOMBRE = /^(?:\d+|\d{1,3}(?: \d{3})+)(?:[.,]\d+)?$/;
  // « 1.444 » and « 1,444 » may be one and a bit or one thousand and more: both are refused,
  // so that a thousand is never read as a unit. « 0,125 » can only be a decimal.
  var AMBIGU = /^[1-9]\d{0,2}[.,]\d{3}$/;

  function net(texte) {
    return String(texte === null || texte === undefined ? "" : texte).replace(ESPACES_INSECABLES, " ").trim();
  }

  // True for what may be read two ways (« 1,444 »): refused, with a message of its own.
  function ambigu(texte) {
    return AMBIGU.test(net(texte));
  }

  // One plain positive number. Anything else (a sign, an exponent, two separators, letters,
  // a space that is not between thousands, an ambiguous number) is refused: null.
  function nombre(texte) {
    var propre = net(texte);
    if (!NOMBRE.test(propre) || AMBIGU.test(propre)) return null;
    var valeur = Number(propre.replace(/ /g, "").replace(",", "."));
    return isFinite(valeur) ? valeur : null;
  }

  // A value rounded to the decimals it is shown with.
  function arrondir(valeur, decimales) {
    return Number(valeur.toFixed(decimales));
  }

  // A value with a decimal comma and a fixed number of decimals.
  function formater(valeur, decimales) {
    return valeur.toFixed(decimales).replace(".", ",");
  }

  // A value as it was typed, with a decimal comma: an operand of a calculation line.
  function ecrit(valeur) {
    return String(valeur).replace(".", ",");
  }

  // The value of the field `champ` ({id, nom, min, max, unite}), or what it expects.
  function lire(doc, champ) {
    var saisie = doc.getElementById(champ.id);
    var texte = saisie ? saisie.value : "";
    if (ambigu(texte)) {
      // The bounds would mislead here: the value may well be within them.
      var sansSigne = net(texte).replace(/[.,]/, "");
      return { erreur: champ.nom + " : « " + net(texte) + " » peut se lire de deux façons. Écrivez « " + sansSigne + " » pour le nombre entier, ou gardez une ou deux décimales." };
    }
    var valeur = nombre(texte);
    if (valeur === null || valeur < champ.min || valeur > champ.max) {
      var attendu = "saisissez un nombre entre " + ecrit(champ.min) + " et " + ecrit(champ.max);
      return { erreur: champ.nom + " : " + attendu + (champ.unite ? " " + champ.unite : "") + "." };
    }
    return { valeur: valeur };
  }

  // The answer chosen in the list `champ` ({id, nom, valeurs}): one of its values, or a
  // request to choose. An empty list and a value the tool does not know are refused alike.
  function lireChoix(doc, champ) {
    var liste = doc.getElementById(champ.id);
    var valeur = liste ? String(liste.value) : "";
    if (champ.valeurs.indexOf(valeur) === -1) return { erreur: champ.nom + " : choisissez une réponse." };
    return { valeur: valeur };
  }

  // Several fields at once: their values by id, every refusal in the order of the form,
  // and the ids of the fields refused.
  function lireTout(doc, champs) {
    var valeurs = {};
    var erreurs = [];
    var refuses = [];
    champs.forEach(function (champ) {
      var lu = lire(doc, champ);
      if (lu.erreur) {
        erreurs.push(lu.erreur);
        refuses.push(champ.id);
      } else {
        valeurs[champ.id] = lu.valeur;
      }
    });
    return { valeurs: valeurs, erreurs: erreurs, refuses: refuses };
  }

  // Marks the fields refused (aria-invalid) and clears the others; the first refused one,
  // in the order of `ids`, takes the focus, so that the correction starts where the first
  // message is. `cibles` names, for a group that cannot take the focus itself, the
  // element that takes it (a group of radio buttons: its first button).
  function marquer(doc, ids, refuses, cibles) {
    var premier = null;
    ids.forEach(function (id) {
      var saisie = doc.getElementById(id);
      if (!saisie) return;
      if (refuses.indexOf(id) === -1) {
        saisie.removeAttribute("aria-invalid");
      } else {
        saisie.setAttribute("aria-invalid", "true");
        premier = premier || ((cibles || {})[id] ? doc.getElementById(cibles[id]) : saisie);
      }
    });
    if (premier && typeof premier.focus === "function") premier.focus();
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

  return {
    nombre: nombre,
    ambigu: ambigu,
    arrondir: arrondir,
    formater: formater,
    ecrit: ecrit,
    lire: lire,
    lireChoix: lireChoix,
    lireTout: lireTout,
    marquer: marquer,
    element: element,
    ecrire: ecrire,
  };
});
