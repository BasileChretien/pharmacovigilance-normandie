# Mise en page sur téléphone

Le site se lit surtout sur téléphone. Un audit de toutes les pages (novembre 2026) a trouvé
un menu ouvert hors de l'écran, le bouton de recherche coupé à 320 px, 40 pages qui
défilaient de côté, des tableaux coupés, un en-tête trop haut et de petites cibles
tactiles. `npm run check:mobile` (`tools/checks/check_mobile.mjs`) mesure ces défauts sur
chaque page à chaque pull request, pour qu'ils ne reviennent pas.

## Règles

Toute modification de la mise en page (CSS, gabarit, composant, tableau, figure) est
vérifiée à 320 et à 390 px avec `npm run check:mobile`, après `quarto render`.

- **Rien ne dépasse de l'écran.** Pas de largeur fixe au-delà de 288 px (un écran de 320 px
  moins les marges) : `max-width: 100%`. Dans une boîte `flex`, un élément qui contient du
  texte reçoit `min-width: 0`, et les mots longs (adresses, noms de molécules) se coupent
  (`overflow-wrap: anywhere`).
- **Les pseudo-éléments comptent.** Une étiquette en `::after` dans un titre `flex` pousse
  la page de côté quand le titre est long : permettre le retour à la ligne
  (`flex-wrap: wrap`) ou passer l'étiquette sous le titre en dessous de 576 px.
- **Un tableau large défile dans sa propre boîte** (`main table` sous 768 px dans
  `assets/theme.scss`), jamais dans la page ; ne pas le couper par un `overflow: hidden`.
- **Les éléments fixes ne défilent pas** : un bouton de l'en-tête qui sort de l'écran est
  perdu, même si la page, elle, ne défile pas.
- **L'en-tête fixe, bandeau compris, couvre 20 % au plus** d'un premier écran de
  390×844 px.
- **Le menu ouvert tient dans l'écran** : chaque lien visible, ou atteint en faisant défiler
  le menu, et touchable.
- **Cibles tactiles de 24×24 px au moins** (WCAG 2.5.8), 44 px de préférence, sauf un lien
  dans une phrase. Un bouton radio dans son `<label>` se touche par le libellé entier.
  L'exception d'espacement du WCAG n'est pas retenue : une cible trop petite s'agrandit.
- **Un mot ne se coupe pas en deux dans un titre ou le menu.** Les titres du bandeau,
  les titres h1 à h3 et les liens du menu gardent leurs mots entiers à 320 px (taille du
  titre en `clamp()` sous 576 px) ; un mot trop long se coupe avec un trait d'union
  (`hyphens: auto`), jamais sans. Le texte courant n'est pas concerné : un DOI ou un code
  comme CPMP/EWP/QWP/1401/98 peut se couper.
- **Rien ne dépasse de sa colonne.** Une icône après un lien (`a.external::after`) ou un
  mot qui ne se coupe pas reste dans le bloc qui le contient, même quand la page ne
  défile pas.
- **Texte de 12 px au moins.** Le texte des figures : 12 px au moins à partir de 375 px
  (`docs/regles-redaction.md` §5) ; à 320 px il rétrécit avec la figure.

## Ce que mesure le contrôle

Chaque page de `_site/` est servie en HTTP sous `/pharmacovigilance-normandie/`, comme sur
GitHub Pages, puis ouverte dans six profils : WebKit iPhone SE (320×568) et iPhone 13
(390×844), Chromium Pixel 7 (412×839), chacun en thème clair et en thème sombre, sans
animation (`prefers-reduced-motion`). Le contrôle échoue (code de sortie 1) quand :

| Règle (`regle`) | Échoue quand |
|---|---|
| `defilement` | la page défile de côté (`scrollWidth` > `clientWidth`) ; la cause est nommée : boîte trop large, contenu plus large que sa boîte (pseudo-élément ou mot sans coupure), sinon l'élément dont le retrait supprime le défilement |
| `hors-ecran` | un élément visible sort de l'écran à gauche ou à droite sans ancêtre qui le coupe ou le fait défiler (éléments fixes compris) |
| `coupe` | une boîte en `overflow-x: hidden` ou `clip` coupe du texte sur un côté, en partie ou tout entier (une colonne qui commence après le bord) : le lecteur ne peut pas défiler jusqu'à lui (un `text-overflow: ellipsis` est un choix, pas une coupure ; un tiroir fermé, déplacé hors de la boîte (`transform`, `translate`, position, marge gauche négative), ou un texte replié plus bas n'en sont pas non plus) |
| `entete` | à 390×844, les bandes fixes du haut couvrent plus de 20 % de l'écran |
| `menu` | le bouton `.navbar-toggler` reste couvert plus de 3 s, le menu met plus de 3 s à s'ouvrir après le toucher (temps mesurés dans la page) ou ne s'ouvre pas ; un lien du menu reste hors de l'écran, est caché par un autre élément ou fait moins de 24×24 px |
| `chevauchement` | deux textes se recouvrent (le contenu d'un `<details>` fermé et le texte des figures SVG sont ignorés) |
| `cible-tactile` | une cible fait moins de 24×24 px, hors lien dans une phrase |
| `texte-petit` | un texte fait moins de 12 px, celui d'un `::before` ou d'un `::after` compris, sauf une icône ou un texte de pseudo-élément hors d'atteinte (avant le début de sa boîte ou de la page, au-delà d'une boîte qui cache ce qui dépasse, dans un tiroir fixe fermé) |
| `mot-coupe` | dans un titre du bandeau, un titre h1 à h3 ou un lien du menu ouvert, un mot de 8 lettres ou plus s'étale sur deux lignes sans trait d'union à la coupure ; un mot peut se couper à un trait d'union, un trait d'union conditionnel, un tiret, une barre oblique ou une espace de largeur nulle, et chaque partie entre deux est vérifiée comme un mot ; le trait d'union insécable (U+2011) n'est pas une coupure (exclu : un titre dans une boîte faite pour défiler de côté ; le menu, qui défile de haut en bas, n'en est pas une) |
| `debord` | une ligne de texte ou une boîte en ligne (`inline-block` compris) dépasse de plus de 2 px le bord droit du contenu de son bloc, même quand la page ne défile pas (exclus : `text-overflow: ellipsis`, et un bloc qui défile de côté ou qui se trouve dans une boîte qui défile de côté, sauf si une boîte entre les deux coupe ce qui dépasse, ou si ce qui dépasse couvre la colonne suivante ou une boîte en position absolue qui montre un texte, une image ou un bouton ; ce qui sort du contenu d'une cellule de tableau est signalé même dans une boîte qui défile et même dans la dernière colonne ; une boîte dont le style ne demande que le défilement de haut en bas, `overflow-y` sans `overflow-x`, ne compte pas ; une boîte qui défile dans les deux sens n'excuse que du code (`<pre>`), une formule (`<math>`), une image (`img`, `svg`, `canvas`, `video`, `role="img"`) ou une grille (`role="grid"` ou `"table"`), pas un texte : WCAG 1.4.10) |

Le rapport regroupe les constats par règle et par élément, avec les profils, les pages et
les tailles. Une capture de l'écran (pas de la page entière : WebKit refuse les images de
plus de 32 767 px) est enregistrée pour chaque page en échec dans `_captures-mobile/`,
élément entouré en rose ; la CI la joint au run (artefact `captures-mobile`).

En local : `npm install --no-save playwright`, `npx playwright install webkit chromium`,
puis par exemple `npm run check:mobile -- bon-usage/ecraser-couper.html --profils iphone-se`.
Les tests : `tests/js/check-mobile.test.mjs` (calculs, rapport, serveur) et
`tests/js/check-mobile-browser.test.mjs` (mesures sur de petites pages, dans les deux
moteurs).

## Exceptions

Une exception ne s'écrit que pour un écart voulu, jamais pour faire passer la CI.
Elle va dans `tools/checks/mobile_allowlist.json` avec sa raison :

```json
{ "regle": "cible-tactile", "selecteur": ".carte h3 a", "pages": ["normandie/*.html"],
  "profils": ["iphone-se"], "raison": "Le lien couvre la carte entière par son ::after." }
```

`selecteur` est un sélecteur CSS (l'élément ou un de ses ancêtres) ; `pages` (motifs,
`*` dans un dossier, `**` partout) et `profils` (`iphone-se`, `iphone-13`, `pixel-7`, avec
`-clair` ou `-sombre` au besoin) sont facultatifs. Une exception `menu` dont
le sélecteur désigne le bouton lui-même (`.navbar-toggler`, pas un élément qui l'entoure)
laisse passer un bouton couvert, un toucher qui échoue, un menu lent ou qui ne s'ouvre
pas ; s'il ne s'ouvre pas, ses liens ne sont pas vérifiés. Un profil inconnu, comme une autre
erreur dans ce fichier, arrête le contrôle (code de sortie 2). Une exception qui ne sert
plus est signalée à la fin du rapport : la retirer.

## Ce que le contrôle ne voit pas

- Les défauts purement visuels : espacements serrés, alignements, coupures de ligne
  malheureuses, hiérarchie confuse, image floue ou trop petite.
- Un texte recouvert par une image, une icône ou un fond (seuls les textes entre eux sont
  comparés) ; un contenu coupé par un `overflow: hidden` voulu.
- Deux textes l'un sur l'autre dans une figure SVG : aucun contrôle ne les compare
  (`check_figures.py` ne regarde que les textes posés sur de petites formes).
- Le côté gauche pour `debord` : les retraits suspendus (`text-indent` négatif) y sont
  voulus.
- Une coupure avec un trait d'union posé par le navigateur (`hyphens: auto`) n'est
  reconnue que si le navigateur du contrôle sait couper le français ; sans dictionnaire
  de césure (WebKit sous Windows), un tel mot coupé est signalé.
- Les états qu'il n'ouvre pas : recherche, `<details>` ouverts, onglets, info-bulles,
  orientation paysage, texte agrandi par le lecteur (zoom 200 %).
- Les vrais navigateurs : barre d'outils de Safari (le premier écran de l'iPhone 13 y fait
  plutôt 664 px de haut), encoche, clavier ouvert.

Un passage à la main sur un vrai téléphone reste nécessaire avant une mise en ligne.
