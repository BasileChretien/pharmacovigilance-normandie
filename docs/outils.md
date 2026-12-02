# Outils cliniques, en essai

Étape 4 du plan du 02/12/2026 (`docs/STATUS.md`). Des outils de calcul pour les
professionnels, là où la question suivante est « un médicament est-il en cause ? ».

## Pas publiés

Les outils sont construits et testés, mais **ils ne sont pas en ligne**. Deux conditions
avant de les publier, décidées avec le plan :

1. un avis écrit sur la question du dispositif médical (règlement (UE) 2017/745) ;
2. une mesure d'audience en place.

Ce qui les tient hors du site publié est un profil Quarto :

- `_quarto.yml` dit `profile: default: public` ;
- `_quarto-public.yml` retire `outils/` du rendu : c'est le site publié, celui que
  construisent `quarto render` et GitHub Pages ;
- `_quarto-essai.yml` les montre, avec une entrée de menu et leurs scripts.

```
quarto preview --profile essai     # voir les outils
quarto render --profile essai      # ce que vérifient les pull requests (ci.yml)
quarto render                      # le site publié, sans les outils
```

`tests/test_outils.py` tient cela : le profil par défaut, l'absence de `--profile` dans la
construction de Pages, aucun lien d'une page publiée vers `outils/`, aucun script d'outil
dans `assets/js/` (ce dossier est publié en entier).

**Publier les outils**, le jour où les deux conditions sont remplies : retirer `!outils/`
de `_quarto-public.yml`, déplacer dans `_quarto.yml` l'entrée de menu et la ressource
`outils/js/` de `_quarto-essai.yml`, et adapter `tests/test_outils.py`. C'est une décision
des deux centres, pas une correction technique.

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
