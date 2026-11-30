# Contrôle des sources

`tools/checks/check_sources.py` dit quand les sources du site vieillissent : liens morts ou
déplacés, sources consultées il y a trop longtemps, données à rafraîchir. Il ne modifie
aucune page.

```bash
uv run python tools/checks/check_sources.py                   # tout : environ 40 minutes
uv run python tools/checks/check_sources.py --dates           # les dates seulement, sans réseau
uv run python tools/checks/check_sources.py --pages statines  # les pages dont le chemin contient ce mot
uv run python tools/checks/check_sources.py --sites ema.europa.eu  # les liens de ces sites
```

Il se lance à la main, une fois par mois, avec le rafraîchissement de la base de données
publique des médicaments (décision du 30/11/2026). Aucun workflow ne le lance : personne
n'est prévenu s'il est oublié.

Le rapport est écrit dans `_controle-sources/` (hors de git), en HTML (à ouvrir) et en
Markdown (à coller). Avec une option, il a son propre nom et ne remplace pas le rapport
complet du jour. Code de sortie : 0 rien à faire, 1 quelque chose à corriger ou à
rafraîchir, 2 contrôle impossible (pas de connexion, limites illisibles).

## Ce qu'il lit

- Les liens de l'en-tête des pages, `sources:` et `pour_aller_plus_loin:`. Pas les liens
  écrits dans le texte, ni ceux que le site fabrique (notices de la base de données publique
  des médicaments, numéros de Vigiking).
- La date `consulte_le` de chaque source, et celle de six fichiers de données.

Les limites d'âge sont toutes dans `tools/checks/sources_limites.yml`, que les
pharmacologues peuvent modifier. Deux sont des propositions à confirmer par les CRPV : six
mois pour la liste des CRPV, trois mois pour Vigiking.

## Ce que dit le rapport

| Rubrique | Ce que cela veut dire | Que faire |
|---|---|---|
| mort | La page n'existe plus (404, 410), ou le nom du site n'existe plus | Chercher le document, remplacer l'adresse, relire ce que la page en tire |
| déplacé | Le lien arrive sur un autre site, ou sur l'accueil | Vérifier que c'est le même document, remplacer l'adresse |
| suspect | La page s'ouvre, mais son titre ou son adresse fait douter : « introuvable », « 404 », casino, nom de domaine à vendre. Un simple doute suffit | L'ouvrir ; si c'est le bon document, ne rien changer ; sinon, retirer sans attendre le lien d'un site qui a changé de main |
| à vérifier à la main | Le site refuse l'outil (403…), montre une vérification anti-robot, demande une connexion, ou demande aux robots de ne pas venir (robots.txt) | L'ouvrir dans un navigateur ; s'il est bon, rien à changer |
| sans réponse | Panne, délai dépassé, certificat refusé, à deux essais | Relancer un autre jour avant de changer quoi que ce soit |
| bon | Le document répond | Rien. Si le site renvoie vers une nouvelle adresse chez lui, elle est donnée à la fin du rapport |

Un refus n'est jamais appelé « mort ». Un nom de site introuvable n'est « mort » qu'après deux
essais, et si un autre site, qui avait répondu, répond encore à la fin : sinon c'est la connexion
du poste qui est en cause.

## Comment il demande

Une seule requête à la fois, site après site, une seconde au moins avant chacune (plus si le
`robots.txt` du site le demande, 30 secondes au plus), 20 secondes d'attente. Il se présente
comme `pharmacovigilance-normandie-build`, sans cookie. Chaque adresse est vue une fois,
même citée par dix pages : une requête HEAD, puis GET pour lire le titre d'une page ou
quand HEAD échoue. Après trois refus ou silences de suite, le site n'est plus
demandé et ses autres liens sont « à vérifier à la main » ou « sans réponse ». Les liens sans
réponse sont essayés une seconde fois à la fin. Un site qui répond « trop de demandes » (429)
est laissé aussitôt, et repris une seule fois à la fin, avec cinq secondes entre deux
demandes. Un DOI n'est demandé qu'à doi.org : l'éditeur n'est pas ouvert.

## Limites

- Il voit qu'un lien répond, pas que le document dit toujours la même chose : c'est la
  consultation de la source, et sa date, qui le disent.
- Un site repris par d'autres n'est reconnu qu'à quelques mots de son titre. Cas connu :
  sitegpr.com, devenu un casino en ligne (retiré du site le 27/11/2026).
- Légifrance et EUR-Lex (vérification anti-robot) et le CRAT (robots.txt) laissent leurs
  liens « à vérifier à la main » (30/11/2026). ameli.fr et vaccination-info-service.fr, qui
  ne sont pas liés, feraient de même.
- Les liens écrits dans le texte des pages ne sont pas lus (42 adresses de plus le 30/11/2026).
- Le filtrage d'un réseau hospitalier peut faire passer un lien bon pour « à vérifier à la
  main », « sans réponse » ou « déplacé » (page de blocage).
- Une date `consulte_le` mise à jour sans relire la source efface l'alerte : elle ne vaut
  que ce que vaut la relecture.
