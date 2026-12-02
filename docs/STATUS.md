# État du projet

Mis à jour le 28/11/2026. Prototype non officiel, publié depuis la branche `main`.

## Où on en est

- 78 pages construites, toutes au statut « brouillon ».
- En ligne sur <https://basilechretien.github.io/pharmacovigilance-normandie/> (dépôt public
  `BasileChretien/pharmacovigilance-normandie`, reconstruit à chaque push sur `main`).
- Design refait, puis corrigé d'après deux tours d'un panel de 10 utilisateurs simulés
  (`docs/panel/synthese.md`, `docs/panel/synthese-tour2.md`) : 11 puis 22 tâches réussies
  sur 30.
- Recherche tolérante aux accents, avec synonymes (`tools/build/search_postprocess.py`).
- Les passages entre crochets s'affichent comme des étiquettes « à compléter », et les pages
  faites d'exemples portent un avis de démonstration (`maquette: true`,
  `docs/regles-redaction.md` section 6).
- Champ de filtre au-dessus des longs tableaux (interactions en ville, grille des cytochromes) :
  `assets/js/table-filter.js`.
- Cytochromes : vérificateur de deux médicaments et grille à la manière des HUG, produits
  depuis `data/cytochromes.yml` (`tools/build/make_cytochromes.py`, `assets/js/cyp-verificateur.js`).
- Liens « Pour aller plus loin » vers rfcrpv.fr et pharmacomedicale.org sur 46 pages
  (`pour_aller_plus_loin` dans l'en-tête des pages).
- Design rafraîchi (26/11/2026) : en-tête sur deux lignes dès 1 200 px, cartes, pied de page
  « Manche », colombages, bandeau des deux centres, page 404.
- Thème sombre (réglage du système ou bouton de la barre de navigation), et figures lisibles
  avec Dark Reader (`docs/mode-sombre.md`).
- Contrôles automatiques en place : règles de rédaction, contrastes (thèmes clair et
  sombre), HTML, accessibilité (axe-core), tests.

## Prochaine étape

Présenter le prototype aux CRPV de Caen et de Rouen, puis lancer la relecture médicale page
par page (`docs/relecture.md`).

## À faire par les CRPV ou les CHU

- [ ] Accord des deux CRPV et des CHU (directions de la communication, DSI, DPO).
- [ ] Relecture médicale de chaque page : passer `statut` à `relu`, remplir `relu_par` et
      `relu_le`, puis `check_content.py --strict` doit passer.
- [ ] Horaires de Caen et accueil sur place de Rouen (`crpv/acces.qmd`) ; le téléphone de Rouen est
      sourcé (29/11/2026). Bâtiment de Caen à confirmer.
- [ ] Stages : publics, durées, périodes, missions, modalités de candidature
      (`crpv/enseignement.qmd` ; rien de publié, 29/11/2026).
- [ ] Recevoir Vigiking : choisir l'outil d'envoi (l'inscription par courriel est celle que donne
      le bulletin, 29/11/2026).
- [ ] Logos : validation, et fichiers officiels (logo propre au CRPV de Rouen s'il existe).
- [ ] Mascotte (le Normand au bouclier-comprimé qui sonne du cor, `assets/img/mascotte.svg`) :
      à faire approuver par les équipes des deux CRPV et les services communication des CHU
      avant la mise en ligne, comme les logos (`docs/mascotte/README.md`). Elle est sur
      toutes les pages, animée : la montrer aussi sur une fiche médicament et sur les cas
      marquants (variantes douces).
- [ ] Fil des revues (actualites/revues, pour les professionnels) : approuver sa publication sans
      relecture (textes proposés dans a-propos/politique-editoriale et actualites/index, marqués
      « à valider »), approuver la liste des revues (`data/revues.json`, remplir `approuvee_par`
      et `approuvee_le`) et nommer la personne qui le regarde chaque semaine.
- [ ] Membres des équipes : accord écrit, photo, biographie, lien SigmaCV.
- [ ] Rubriques à remplir : chiffres de la région (les données publiées sont en ligne depuis le
      29/11/2026 ; manquent les rapports d'activité des centres), cas marquants (récits), choix
      des priorités régionales (données présentées), dates et modalités d'intervention des CRPV
      (formations).
- [ ] Réponse des centres en anglais (page *Medicines safety in Normandy*).
- [ ] Usage du DSFR ou de la charte des CHU.
- [ ] Figures qui attendent des documents des centres : pictogrammes officiels de conduite
      (fichiers et droits de reproduction de l'ANSM, medicaments/situations/conduite) ;
      déclarations par département et par année (rapports d'activité, normandie/chiffres) ;
      plan d'accès de chaque centre (image libre de droits ou plan du CHU autorisé, crpv/acces).
- [ ] Outils cliniques (plan du 02/12/2026) : avis écrit sur la question du dispositif médical
      (règlement (UE) 2017/745) et mesure d'audience en place (proposition Matomo,
      a-propos/mentions-legales), avant le lancement du site. Les outils sont visibles sur le
      prototype, non indexé, depuis le 02/12/2026.

## Plan du 02/12/2026

Décidé le 02/12/2026, dans cet ordre. Une pull request par ligne.

1. Corrections rapides
   - [x] Déclarer : tri en deux questions indépendantes (défaut du produit ou erreur d'utilisation ;
         effet ou non), avec les circuits que donne l'ANSM.
   - [x] Accueil : lien « grossesse et allaitement » dans les listes patients et professionnels.
   - [x] Impression : bouton sur les fiches pratiques, lignes de tableau jamais coupées, ligne
         imprimée avec l'adresse de la page et la date de relecture (dans `assets/theme.scss`).
   - [x] Coordonnées des deux centres dans un seul fichier de données : `data/contacts.yml`. Les
         pages les affichent par `{{< contact caen telephone >}}` (02/12/2026), le kit les
         imprime ; le pied de page et le bandeau de `_quarto.yml` y sont tenus par un test.
2. Codes QR et kit de communication
   - [x] Codes QR produits à la construction depuis `site-url` (`_quarto.yml`) : changer
         d'adresse, c'est changer cette ligne (`tools/build/kit_qr.py`). Tests : chaque code mène
         à une page qui existe ; aucune source du kit ne recopie l'adresse, un numéro ni une
         couleur ; le code de l'affiche compilée est relu par un décodeur après un changement
         d'adresse (`tests/test_make_kit.py`).
   - [x] PDF en Typst (02/12/2026, crpv/kit-communication.qmd, `tools/build/make_kit.py`, gabarits
         `kit/`) : affiche A4, mémo EHPAD (depuis la fiche sujet âgé), fiches comptoir, quatre par
         A4, tirées des encadrés « à retenir » et « quand consulter » de la fiche de classe :
         anticoagulants oraux, méthotrexate, AINS, opioïdes. Une page qui grandit au point de ne
         plus tenir sur sa fiche, ou qui reçoit une marque « à compléter », arrête la construction.
   - [x] Mention « épreuve, ne pas diffuser » sur chaque PDF tant que l'adresse est celle de
         github.io ou que la page source est un brouillon ; elle part d'elle-même ensuite.
   - [x] Valproate et isotrétinoïne : pas de fiche comptoir. La page du kit et les deux fiches
         de classe renvoient aux documents officiels de l'ANSM (pages des mesures de réduction
         du risque, 02/12/2026) ; `data/kit.yml` ne peut pas en faire une fiche
         (`tests/test_make_kit.py`).
   - [ ] Fiches comptoir lithium et anticancéreux oraux : après leur fiche sur le site.
   - [x] Code QR sur les pages imprimées depuis le site (même générateur), à côté de la ligne
         d'impression : chaque page qui a un `statut` porte le code de sa propre adresse
         (`tools/build/make_qr_fiches.py`, 02/12/2026). Il est construit avant chaque rendu ;
         `tools/checks/check_qr_fiches.py` le tient à l'adresse imprimée à côté.
   - [ ] À faire approuver avec les logos et la mascotte : l'affiche montre la mascotte et la
         marque du site, sans logo des CHU.
3. Vaccination
   - [x] Une page : réactions attendues ou effets à déclarer, vaccins vivants, comment déclarer
         (medicaments/situations/vaccins, 02/12/2026 ; points à relire : `docs/relecture.md`).
4. Outils cliniques, en essai (`docs/outils.md`)
   - [x] En ligne sur le prototype, avec la mention « en essai » (décision du 02/12/2026 : tout
         ce qui est construit se voit sur le prototype). Entrée « Outils » du menu, lien de la
         page d'accueil pour les professionnels.
   - [ ] Avant le lancement du site, et non du prototype : avis écrit sur la question du
         dispositif médical (règlement (UE) 2017/745), mesure d'audience, et comparaison des
         tables d'imputabilité à l'article d'origine. Le prototype reste non indexé (`noindex`).
   - [x] Quatre outils où la question suivante est « un médicament est-il en cause ? ». Faits le
         02/12/2026 : QT corrigé, fonction rénale (CKD-EPI 2009 sans facteur ethnique,
         Cockcroft-Gault), rapport R des atteintes hépatiques médicamenteuses, méthode française
         d'imputabilité dans sa réactualisation de 2011 (version choisie le 02/12/2026). Ses
         tables sont reprises de deux publications qui les reproduisent : à comparer à l'article
         d'origine, payant, avant le lancement du site (`docs/relecture.md`). L'outil est sur
         le prototype sans cette comparaison, et sa page le dit.
   - [x] Chaque page montre la formule et le calcul, cite les seuils de sa source, ne donne
         aucune dose et montre toujours le lien pour déclarer. Formules testées sur des exemples
         publiés (`tests/js/`). Points à relire : `docs/relecture.md`.
   - [ ] Plus tard, après l'avis écrit : Rumack-Matthew, Parkland, équivalents morphine (ils
         donnent un traitement ou une dose) ; échelles sous licence après lecture de leurs
         conditions.

Écartés : les « défauts du DOM » de la page d'accueil (texte déjà masqué, vérifié sur la page
construite le 02/12/2026), la mention « ANSM » en pied de page, le hub national de 30 outils.

## À faire côté technique

Prochaines pull requests, dans l'ordre (décidé le 27/11/2026) :

- [x] Liens simples : EudraVigilance (fréquences), OMS–UMC (pourquoi déclarer), Thériaque
      (interactions, cytochromes), ARS et CPias Normandie (En Normandie).
- [ ] ameli.fr et vaccination-info-service.fr : répondent par une vérification anti-robot, y
      compris dans Chrome (27/11/2026) ; à vérifier à la main avant de les lier. Pages
      candidates : ameli, « Quel est le rôle du pharmacien dans la délivrance d'un médicament
      générique ? » (comprendre/generiques-biosimilaires) ; vaccination-info-service
      (professionnels), « Patient traité par immunosuppresseurs » (corticoïdes oraux,
      méthotrexate).
- [ ] Contrôle des sources (30/11/2026) : `tools/checks/check_sources.py` signale les liens
      morts ou déplacés, les sources consultées il y a plus de 12 mois et les données à
      rafraîchir (docs/controle-sources.md). Lancé à la main chaque mois, avec la base des
      médicaments (décision du 30/11/2026) ; aucun workflow ne le lance. À confirmer par les
      CRPV : les deux limites proposées (6 mois pour la liste des CRPV, 3 mois pour Vigiking).
- [x] GPR (adaptation des doses au rein) : sitegpr.com héberge un casino en ligne ; le GPR est
      désormais sur vidal.fr/gpr.html (outils sur connexion), lié depuis les fiches sujet âgé
      et méthotrexate (27/11/2026).
- [x] Trouver son CRPV par code postal (crpv/trouver-mon-crpv.qmd) : liste ANSM mise à jour le
      14/09/2026, 30 centres ; à rafraîchir avec `tools/build/fetch_crpv.py` quand l'ANSM la change.
- [x] Fil des alertes officielles : informations de sécurité de l'ANSM (« risques
      médicamenteux ») et résumés du PRAC de l'EMA, relevés à la construction et chaque lundi
      (titre, date, lien, sans réécriture), date de relevé visible. Les flux RSS de l'ANSM ne
      contiennent que les actualités du jour : la liste est lue sur la page elle-même.
- [x] Fil des revues de pharmacovigilance (actualites/revues.qmd, 29/11/2026) : titres, dates et
      liens DOI des 30 derniers jours pour six revues, relevés sur Crossref à la construction et
      chaque lundi ; secours par le flux RSS de l'éditeur pour trois d'entre elles (le flux de
      Springer demande une vérification anti-robot, celui d'Elsevier ne donne pas de DOI). Page
      pour les professionnels, hors de la recherche du site (mesure : `docs/relecture.md`).
- [x] Veille bibliographique par page (29/11/2026) : `tools/veille/veille.py` écrit une liste de
      lecture privée depuis PubMed (docs/veille.md), hors du dépôt. Précision lue sur titres :
      environ 6 articles utiles sur 10.
- [ ] Liste de veille lancée à la main jusque vers le 28/12/2026 (décision du 30/11/2026) : marquer
      les titres utiles, puis choisir la suite (poste, dépôt privé ou courriel : docs/veille.md) et
      faire relire la mesure et les requêtes par un pharmacologue.
- [ ] Nommer le responsable du fil des alertes (CRPV et personne qui le vérifie chaque semaine).
- [x] Liens « notice officielle » et « RCP » sur les 15 fiches de classe (`substances:`),
      générés depuis les fichiers ouverts de la base de données publique des médicaments
      (fichiers du 20/11/2026), avec contrôle des médicaments cités encore commercialisés
      (`FM-BDPM`). Premier contrôle : IMODIUM 2 mg n'est plus commercialisé, remplacé par
      IMODIUMCAPS 2 mg sur la fiche diarrhée (à relire).
- [x] `substances:` sur 10 fiches « maux courants » (27/11/2026) : 76 substances avec une
      notice officielle. Pas sur la rhinite allergique ni sur les fiches « situations », qui
      parlent de familles de médicaments.
- [x] Recherche par nom de médicament (marque ou substance) : medicaments/chercher.qmd,
      12 175 médicaments commercialisés (BDPM du 20/11/2026, hors homéopathie : enregistrements homéopathiques et substances « pour préparations homéopathiques » ou « dynamisées »), chacun
      vers sa page officielle, et vers la fiche du site quand elle existe ; la recherche reste
      dans le navigateur. Index : `tools/build/make_bdpm_recherche.py`, à relancer chaque mois.
- [x] Lien « Signaler une correction » : adresse retenue pharmacovigilance@chu-caen.fr.
- [x] Médicaments remboursés en Normandie (normandie/medicaments-rembourses.qmd) : Open Medic 2025
      et estimations INSEE, 12 familles liées aux fiches, standardisation directe sur l'âge
      (3 tranches) et le sexe ; à faire valider par les CRPV (méthode et commentaire).
- [x] Archive des numéros de Vigiking (vigiking/archives.qmd) : 27 numéros depuis 2017, sommaires
      du site du réseau ou lus dans les PDF, filtrables ; liens seulement vers les PDF de
      rfcrpv.fr et du CHU de Caen.
- [ ] Bulletin Vigiking produit depuis le site (prototype du 28/11/2026, `bulletin/`) : un fichier
      Word par auteur et un fichier de couverture, réunis dans le dossier du numéro ; ce dossier,
      déposé sur l'icône « Fabriquer le Vigiking », donne le PDF 16:9, la page web et la liste des
      points à vérifier. Mise en page éditoriale aux couleurs du site, références depuis PMID/DOI,
      figures gardées assez grandes pour être lues. Numéro d'octobre 2025 refait en local pour
      comparaison. À faire : essayer `Installer.bat` sur un poste des CHU, et une fabrication avec
      le PDF resté ouvert dans Acrobat.
      À décider avec les CRPV : adoption, hébergement des numéros, accord des auteurs pour leur nom.
- [ ] Index de Vigiking par thème et hébergement des PDF sur le site : inventaire des numéros et
      accord des CRPV à obtenir (sommaires de juillet 2017 à février 2019 lus dans les PDF le
      29/11/2026 : `data/vigiking-complements.json`).
- [x] Liste des publications générée depuis ORCID et OpenAlex (28/11/2026) : crpv/recherche.qmd,
      relevée chaque semaine pour les membres dont la carte (pages des équipes) donne
      l'identifiant ORCID ; trois dernières années, articles, revues, lettres, éditoriaux
      et chapitres, sans nom d'auteur. Vide tant qu'aucune carte n'est publiée. À décider
      avec les CRPV : afficher les auteurs, et la période.
- [x] Les 52 figures marquées `FIGURE À FAIRE` (28/11/2026) : 48 dessinées (comprendre 5, bon
      usage 5, fiches de classe 23, maux courants 11, situations 3, carte des départements
      générée depuis les contours officiels), style et contrôle dans `docs/regles-redaction.md`
      section 5 et `tools/checks/check_figures.py`. Trois repères restent, inscrits plus haut
      (À faire par les CRPV).
- [x] RCP annoté interactif (comprendre/lire-un-rcp, 28/11/2026) : le RCP d'ADVIL 200 mg,
      section par section ; chacune s'ouvre sur ce qu'on y cherche et ce qu'en dit ce RCP
      (`assets/filters/rcp-annote.lua`). Choix du médicament à confirmer avec les relecteurs.
- [x] Marques `[à compléter]` de bon-usage, comprendre, medicaments et Déclarer reprises avec
      leur source (29/11/2026) ; phrases à relire : `docs/relecture.md`, sections du 29/11/2026
      sur ces marques et « Deux phrases patients corrigées ». Restent : dose de
      clozapine à l'arrêt du tabac (cytochromes), lieu et matériel pour écraser un médicament CMR
      (ecraser-couper), durée du pivmécillinam (cystite), « qui s'aggrave » (constipation), recommandation pour
      l'adulte (diarrhee-aigue), « Pièges fréquents » des 15 fiches de
      classe (cas anonymisés des CRPV).
- [ ] Contrôles automatiques : mode « site » dans manuscript-guard ou script séparé (décision).
- [ ] Refaire le test avec de vrais utilisateurs normands après la relecture.
