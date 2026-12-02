# Outils cliniques, en essai

Étape 4 du plan du 02/12/2026 (`docs/STATUS.md`). Des outils de calcul pour les
professionnels, là où la question suivante est « un médicament est-il en cause ? ».

## Sur le prototype, en essai

Les outils sont **en ligne sur le prototype** depuis le 02/12/2026 : entrée « Outils » du
menu, lien de la page d'accueil pour les professionnels, recherche du site. Décision du
02/12/2026 : tout ce qui est construit se voit sur le prototype, rien ne reste réservé à un
aperçu local. Chaque page d'outil porte la mention « Un outil en essai » et le bandeau
« brouillon » (`tests/test_outils.py`) ; la page de liste dit « en essai » dans son titre.

Trois conditions restent à remplir **avant le lancement du site**, quand il quittera son
adresse de prototype et son `noindex` :

1. un avis écrit sur la question du dispositif médical (règlement (UE) 2017/745) ;
2. une mesure d'audience en place ;
3. la comparaison des tables de la méthode d'imputabilité à l'article d'origine, qui n'a
   pas pu être lu (`docs/relecture.md`).

Les scripts des outils restent dans `outils/js/`, publiés par l'entrée `resources` de
`_quarto.yml`, à côté de leurs pages.

## Ce que fait un outil

- Il **calcule** avec la formule de sa source, la montre, et écrit le calcul avec les
  nombres saisis.
- Il **cite les repères de sa source** (seuils, catégories), avec la source.
- Il **ne donne aucune dose** et ne propose aucun traitement (`tests/test_outils.py` refuse
  une dose dans la page).
- Il montre **toujours le lien pour déclarer**, dans le texte de la page et sous le résultat.
- Ce qui est saisi reste dans le navigateur : rien n'est envoyé ni gardé.

Sans JavaScript, le formulaire reste caché : la page garde la formule, les repères et les
sources.

## Écrire un outil

- Page `outils/<nom>.qmd` : `public: [professionnels]`, `statut: brouillon`, des `sources:`
  ouvertes et lues. Le formulaire est du HTML (`<form id="…" class="outil" hidden>`), sa
  sortie un `<div class="outil-sortie" role="status" aria-live="polite">`.
- Script `outils/js/<nom>.js`, chargé après `outils/js/outils-commun.js` (lecture d'un
  nombre saisi à la française, bornes, écriture du résultat). Les fonctions de calcul sont
  pures et exportées pour les tests.
- Tests `tests/js/<nom>.test.mjs` : la formule sur **des exemples publiés**, cités avec
  leur source dans le test, puis les refus (champ vide, valeur hors bornes).
- Styles : classes `.outil*` de `assets/theme.scss`.
- Ajouter la page à `outils/index.qmd`.
