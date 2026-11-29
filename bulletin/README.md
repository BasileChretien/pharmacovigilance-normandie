# Bulletin Vigiking Normand

Prototype (28/11/2026). Le bulletin s'écrit dans Word (ou en texte) ; sa mise en page, ses
références et ses vérifications se font toutes seules, et donnent deux versions du même
numéro :

- **le PDF** à joindre au courriel, en pages 16:9 pour la lecture à l'écran ;
- **une page web**, lisible sur téléphone, avec un lien vers le PDF.

## En bref

1. **Une fois par ordinateur** (la personne qui fabrique le bulletin) : double-cliquez sur
   `Installer.bat`. Il installe Quarto (la mise en page) et uv (qui lance les scripts et
   installe Python), pour l'utilisateur, et pose l'icône **Fabriquer le Vigiking** sur le
   bureau.
2. **Chaque auteur écrit son ou ses articles dans Word**, dans sa propre copie de
   `word/modele-vigiking.docx` (styles ci-dessous), et l'envoie.
3. **Réunissez les fichiers dans le dossier du numéro** (« Vigiking octobre 2025 ») : le
   fichier de couverture `00 Couverture.docx`, fait sur `word/modele-couverture.docx`
   (thème du numéro en titre, mois en sous-titre, photo, éditorial), puis les fichiers des
   auteurs numérotés dans l'ordre du sommaire : `01 Dupont.docx`, `02 Martin.docx`…
4. **Déposez le dossier sur l'icône.** Une à deux minutes plus tard, dans le dossier : le
   PDF (qui s'ouvre), la page web, et `vigiking-AAAA-MM - à vérifier.txt`, la liste de ce
   qui reste à corriger ; chaque ligne commence par le fichier concerné. La dernière ligne
   de la fenêtre dit si le numéro peut partir (« Prêt à envoyer ») ou s'il faut renvoyer
   la liste aux auteurs.

Un numéro écrit en un seul fichier Word (couverture, éditorial et articles) se dépose de
même, seul, sur l'icône.

Le mode d'emploi illustré est dans `guide/index.html` : un double-clic l'ouvre dans le
navigateur. Il sépare ce que fait l'auteur (écrire dans Word) de ce que fait la personne
qui fabrique le bulletin (installer, déposer, vérifier).

Les messages s'adressent à des personnes qui ne sont pas informaticiennes : toute erreur
(fichier PDF ou .doc déposé, document encore ouvert dans Word, PDF ouvert ailleurs, mise en
page qui échoue) finit par une phrase en français qui dit quoi faire ; le détail technique
va dans `Vigiking - journal technique.txt`, à côté des fichiers Word. Quand la fabrication
échoue après que les fichiers Word ont pu être lus et le mois reconnu (pour un dossier
déposé, dès que son mois est reconnu, même si un de ses fichiers ne peut pas être lu), le PDF
d'une fabrication précédente est renommé « (ancienne version) » pour ne pas être envoyé par
erreur ; un échec plus tôt n'y touche pas. Les formes courantes sont acceptées :
« oct. 2025 » ou « 10/2025 » en sous-titre, « Par A. Nom » comme ligne d'auteur,
« Litterature » ou « Cas d'ici » comme rubrique, « (PMID 123) » comme citation.

## Ce qui se fait tout seul

- L'assemblage : les fichiers du dossier, dans l'ordre de leurs noms (`2` avant `10`) ;
  chaque fichier est vérifié sous son nom ; le titre, le mois, la photo et l'éditorial
  viennent du fichier de couverture (le premier dont le titre est rempli) ; les images de
  chaque fichier vont dans leur propre dossier ; les références sont numérotées sur tout
  le numéro.
- Le mois, lu dans le sous-titre du fichier de couverture (« Octobre 2025 »), ou à défaut
  dans le nom du dossier.
- Le sommaire, les numéros et les couleurs des articles, la pagination.
- La taille du texte : chaque article remplit sa page ; un article trop long, même en
  petits caractères, est signalé.
- La taille des figures : la part de la colonne que leur donne Word, davantage quand leur
  colonne a de la place, et jamais plus serrée que 80 pixels par cm (le texte d'une
  capture ou d'un schéma s'y lit, vers 6 pt), dans la limite de la colonne. C'est le texte
  qui rapetisse d'abord ; un article dont les figures ne tiennent pas est signalé trop
  long, et une figure qui reste trop serrée est signalée. Les photos (JPEG) gardent la
  taille voulue.
- La couverture : l'image placée sous le sous-titre, ou à défaut la carte du réseau.
- Le dos avec les coordonnées des deux centres et la carte du réseau.
- Les références : `[PMID 14999113]` ou `[DOI 10.1136/…]` dans le texte devient un appel
  numéroté dans l'ordre de citation, et la référence complète (format Vancouver, trouvée
  sur PubMed ou Crossref) va sur une page « Références » avant le dos. Une source sans
  identifiant s'écrit `[Réf : texte libre]`. Les liens que Word met tout seul sur les
  adresses sont acceptés ; plusieurs PMID se suivent (`[PMID 14999113, 33122410]`), mais un
  nombre seul de moins de cinq chiffres (une année) n'est jamais lu comme un PMID. Les
  références trouvées sont gardées dans `.cache/`, pour refaire un numéro sans connexion.
- Les vérifications, dans la liste à vérifier :
  - couleur mise à la main (perdue) ;
  - image sans texte de remplacement, trop petite, ou dans un format illisible ;
  - nom d'auteur à compléter, ou encore celui du modèle ;
  - ligne « Auteur : » ou « Rubrique : » égarée dans le texte, rubrique hors des trois ;
  - « [à compléter] » oublié, éditorial laissé tel que dans le modèle ;
  - dans un dossier : pas de fichier de couverture, le même article dans deux fichiers (deux
    versions), un fichier .doc ou .odt qui n'entre pas dans le numéro, l'éditorial d'un
    auteur (seul celui de la couverture paraît), du texte avant le premier titre d'un auteur
    (il paraît sous « [à compléter…] », jamais dans l'article de l'auteur précédent) ;
  - article trop long ; figure imprimée trop petite pour que son texte se lise ;
  - lien mort ;
  - référence introuvable, ou tapée sans crochets.

## La mise en page

Même identité que le site (polices Atkinson Hyperlegible Next pour le texte, conçue pour
les lecteurs malvoyants, et Bricolage Grotesque pour les titres ; texte encre sur blanc).
La couverture met le thème du numéro sur le bleu Manche, à côté de la photo ; les logos et
le bandeau Vigiking restent en tête. Chaque article porte un grand numéro et une couleur
tirée de sa place dans le numéro, du bleu au vert du logo des CRPV ; une ligne de points
en haut de page situe l'article dans le numéro (chaque point mène à son article). Le code
des listes de médicaments ne repose pas sur la couleur seule : rouge **et gras** pour une
contre-indication, orange *et italique* pour CredibleMeds. Contrastes vérifiés (WCAG AA)
par `tests/test_bulletin_couleurs.py`.

## Écrire dans Word

Le modèle `word/modele-vigiking.docx` explique chaque style ; `word/modele-couverture.docx`
est le fichier de couverture d'un numéro à plusieurs auteurs (mêmes styles). Les styles
sont les éléments du bulletin :

| Dans Word | Dans le bulletin |
|---|---|
| « Titre » / « Sous-titre » (fichier de couverture) | le thème du numéro / son mois |
| une image sous le sous-titre (fichier de couverture) | la couverture |
| « Éditorial » (fichier de couverture) | un encadré sur la page du sommaire |
| « Titre 1 », puis une ligne « Auteur : Initiale. Nom » | un article, sur sa page |
| une ligne « Rubrique : Littérature » sous le titre | la rubrique au-dessus du titre ; le sommaire regroupe les articles par rubrique |
| une ligne « Relecture : Initiale. Nom » | le relecteur, après l'auteur |
| « Titre 2 » | un intertitre dans l'article (plusieurs brèves sous un même titre) |
| un paragraphe « [saut de colonne] » | deux colonnes, coupées à cet endroit |
| « Encadré » | un encadré |
| « Bloc Cas clinique », « Bloc À retenir », « Bloc En pratique », « Bloc Le saviez-vous ? », « Bloc Mécanisme », « Bloc Attention », « Bloc Pour les patients », « Bloc Pour les pharmaciens », « Bloc Pour les prescripteurs », « Bloc Annonce » | un bloc titré dans sa couleur (voir plus bas) |
| « Chiffre clé » (un paragraphe par chiffre) | une rangée de tuiles : le nombre en grand, puis ce qu'il compte |
| un tableau (Insertion › Tableau), avec une ligne d'en-tête | un tableau à en-tête bleu, une ligne sur deux teintée |
| « Source » | la source officielle de l'article, en petits caractères |
| « Intertitre en ligne » (caractères) | quelques mots en couleur qui ouvrent un paragraphe |
| « Catégorie rouge » (verte, bleue, jaune) | une étiquette de catégorie ; l'article devient une liste |
| « Contre-indication », « CredibleMeds » (caractères) | rouge et gras / orange et italique |
| « Légende », « Références » | petits caractères |
| image, puis paragraphe « Légende de figure » | une figure et sa légende |
| clic droit sur l'image → Modifier le texte de remplacement | le texte lu par les lecteurs d'écran |

Les couleurs se mettent par ces styles : une couleur appliquée à la main se perd (la liste
« à vérifier » le signale).

### Les types de blocs, et en créer un

Les dix types du modèle viennent d'un relevé des 25 numéros parus de 2017 à 2025 (cas
cliniques, messages à retenir, conduites à tenir, encadrés « Le saviez-vous ? », conseils par
public, annonces…). Chacun est un style de paragraphe dont le nom commence par « Bloc » ;
sa couleur de police dans Word devient la couleur du bloc.

Un auteur crée son propre type de la même façon : dans Word, volet Styles, « Nouveau
style », nom « Bloc » suivi du titre (par exemple « Bloc Interaction »), type Paragraphe,
basé sur Normal, avec la couleur de police de son choix. Le bulletin en fait un bloc titré
« Interaction » dans cette couleur, assombrie si besoin pour que le titre reste lisible
(contraste WCAG AA) ; sans couleur, le bloc prend celle de l'article. La liste à vérifier ne
signale jamais un style « Bloc … ». Pour qu'un nouveau type serve à tous, ajoutez-le à
`BLOCS` dans `word/faire_modele.py` et à `word/modele.md`, puis refaites le modèle.

## Écrire en texte

Un numéro est aussi un fichier texte `numeros/AAAA-MM/vigiking-AAAA-MM.qmd` (voir
`exemple/exemple.qmd`), avec ses images dans `numeros/AAAA-MM/images/` :

| Ce qu'on écrit | Ce que ça donne |
|---|---|
| `## Titre {auteur="Initiale. Nom"}` | un article sur sa page ; la taille du texte remplit la page |
| `## Titre {auteur="…" rubrique="Littérature" relecture="…"}` | sa rubrique au-dessus du titre, et le relecteur |
| `## Titre {auteur="…" taille=14}` | la taille du texte fixée à la main |
| `### Intertitre` | un intertitre dans l'article |
| `::: {.editorial}` avant le premier article | l'éditorial, sur la page du sommaire |
| `::: {.bloc titre="Cas clinique" couleur="#0d4a5e"}` | un bloc titré (couleur facultative) |
| `::: {.chiffres}` (un paragraphe par chiffre : `66 % des cas…`) | des tuiles de chiffres clés |
| `::: {.source}` | la source officielle de l'article |
| `[En pratique]{.intertitre}` | un intertitre en ligne |
| `::: {.saut-colonne}` | l'article passe sur deux colonnes, coupées à cet endroit |
| `::: {.encadre}` | un encadré |
| `::: {.pastille couleur=rouge}` | une étiquette de catégorie (rouge, vert, bleu, jaune) |
| `[texte]{.ci}` / `[texte]{.cm}` | contre-indiqué (rouge, gras) / CredibleMeds (orange, italique) |
| `::: {.legende}`, `::: {.references}` | légende, références en petits caractères |
| `## Titre {.dos}` | le dos, ses `###` en intertitres |
| `![Légende](images/x.png){fig-alt="…"}` | une figure, avec son texte pour les lecteurs d'écran |

## Commandes

Depuis la racine du dépôt :

```
uv run python bulletin/fabriquer.py "Vigiking octobre 2025"   # le dossier du numéro : tout, de l'assemblage aux vérifications
uv run python bulletin/fabriquer.py numero.docx         # un numéro en un seul fichier Word
uv run python bulletin/fabriquer.py bulletin/numeros/AAAA-MM/vigiking-AAAA-MM.qmd
uv run python bulletin/word/importer.py numero.docx AAAA-MM   # l'import seul
uv run python bulletin/word/assembler.py DOSSIER AAAA-MM  # l'assemblage seul
uv run python bulletin/word/faire_modele.py               # refaire les modèles Word (sources : word/modele.md, word/modele-couverture.md)
uv run python tools/design/make_bulletin_reseau.py        # refaire la carte du réseau
```

Options de `fabriquer.py` : `--mois AAAA-MM` (si le sous-titre ne le donne pas),
`--sans-liens` (pas de vérification des liens), `--sans-ouvrir`. Depuis `bulletin/`,
`quarto render numeros/AAAA-MM/vigiking-AAAA-MM.qmd` fait le PDF et la page web seuls, dans
`_output/numeros/AAAA-MM/`.

## Fichiers

- `fabriquer.py`, `Fabriquer le Vigiking.bat`, `Installer.bat` + `installer.ps1` : la
  fabrication en une étape et l'installation.
- `word/` : les modèles Word, l'import (`importer.py`, `word-vers-vigiking.lua`),
  l'assemblage d'un dossier (`assembler.py`), les références (`references.py`) et les
  vérifications (`verifier.py`).
- `_extensions/vigiking/` : la mise en page (`typst-template.typ` pour le PDF, `vigiking.css`
  pour le web, `vigiking.lua` commun), les polices (`fonts/`, licence OFL) et la carte
  (`reseau.svg`, `reseau.typ`, générés).
- `guide/` : le mode d'emploi illustré pour les auteurs. Il se modifie dans `source.html`,
  puis `uv run python bulletin/guide/construire.py` écrit `index.html` (qui reprend les polices
  de `_extensions/vigiking/fonts/`) ; `--en-ligne DOSSIER` écrit la version publiée en ligne,
  et `--autonome FICHIER` un seul fichier à joindre à un courriel (polices et images incluses).
  Images : pages de `exemple/exemple.qmd` et d'un numéro d'essai fait depuis Word (pages des
  références et du dos).
- `commun/` (local, hors du dépôt) : logos, bandeau et dos repris dans chaque numéro.

## À décider avant d'aller plus loin

- **Les numéros restent hors du dépôt public** (`numeros/` est ignoré par git) tant que les
  CRPV n'ont pas donné leur accord pour les héberger sur le site.
- **Noms des auteurs** : affichés seulement avec leur accord écrit ; le prototype met
  « [auteur] ».
- **Figures** : celles tirées d'articles ou de banques d'images demandent leur source et un
  droit de reproduction.
- **Installation sur les postes des CHU** : `Installer.bat` passe par winget, pour
  l'utilisateur ; à essayer sur un poste hospitalier, où les installations peuvent être
  bloquées.
