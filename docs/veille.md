# Veille bibliographique par page

`tools/veille/veille.py` cherche dans PubMed les articles récents utiles à chaque page du
site et écrit une liste de lecture datée, pour qu'un pharmacologue décide s'il faut revoir
une page. Il ne modifie jamais une page et ne publie rien.

```bash
uv run python tools/veille/veille.py                      # les 9 derniers jours, toutes les pages
uv run python tools/veille/veille.py --jours 30 --pages ipp statines
uv run python tools/veille/veille.py --jours 30 --fin 2026-10-29
```

La liste est écrite dans `_veille/`, en HTML (à ouvrir) et en Markdown (à coller) ; avec
`--pages`, elle a son propre nom et ne remplace pas la liste complète du jour. Une semaine
prend environ une minute (une cinquantaine de requêtes).

Lancée une fois par semaine, elle couvre neuf jours : PubMed ajoute encore des articles le
jour même, et la veille n'y est pas finie (heure américaine). Ces deux jours reviennent donc
dans la liste suivante, avec quelques articles déjà vus.

## La liste est privée

Le dépôt est public : `_veille/` est dans `.gitignore`, et l'outil refuse
d'écrire un fichier que git n'ignore pas, dans ce dépôt ou un autre, ou quand git ne peut pas
le dire. Aucun résultat dans un commit, une issue, une pull request,
une page ou un artefact de CI. Les tests n'utilisent que des notices inventées. L'outil n'est
lancé par aucun workflow.

## Ce qu'il cherche

- **Fiches** : les substances de l'en-tête (`substances:`), traduites par
  `tools/veille/requetes.yml`, et les mots de leur classe, dans le titre de l'article, avec un
  mot de sécurité dans le titre (ou, pour quelques mots précis, dans le résumé).
- **Autres pages** (interactions, grossesse, personne âgée, conduite, écraser…) : une requête
  PubMed écrite dans le même fichier.
- Toutes les requêtes écartent les études animales et in vitro d'après leur indexation ou des
  mots de leur titre (`exclure`), ce qui écarte aussi quelques articles cliniques, et couvrent
  les articles entrés dans PubMed pendant la période, premier et dernier jour compris.

Les pharmacologues modifient `requetes.yml` : il ne contient que des mots. Une page de
contenu sans requête ni raison (`sans_veille`) fait échouer un test, comme une substance
sans traduction. Un mot que PubMed ne connaît pas est signalé à la fin de l'exécution.

## Comment la liste est classée

Pas d'apprentissage ni d'IA : des points, dont chaque raison est écrite sous l'article.

| Règle | Points |
|---|---|
| Un mot de la page est dans le titre | +2 |
| Fiche, une seule de ces trois lignes : l'effet est attribué au médicament dans le titre (« NSAID-induced ») | +2 |
| — sinon, titre « efficacité et tolérance », ou médicament donné contre l'effet d'un autre | −1 |
| — sinon, un mot de sécurité est dans le titre | +2 |
| Recommandation | +4 |
| Revue systématique, méta-analyse, essai randomisé | +3 |
| Étude observationnelle, étude de pharmacovigilance | +2 |
| Revue | +1 |
| Lettre, éditorial, commentaire, prépublication, erratum | −1 |
| Protocole | −2 |
| Revue suivie par le site (`data/revues.json`, d'après l'ISSN) | +1 |
| France dans le titre, ou article en français | +1 |

Le type vient de PubMed, ou du titre quand PubMed n'en donne pas encore ou n'en donne qu'un
général (« Review », « Case Reports ») : le plus favorable des deux est alors retenu. Un article
trouvé par plusieurs pages (même PMID ou même DOI) est classé sous la page où il a le plus
de points, et nommé sous les autres dans la liste HTML.

Les **rétractations** et les **mises en garde** (expressions of concern), avis comme
articles, sont en tête de liste, sans classement : types et liens de PubMed d'abord, titre
ensuite. Un titre « WITHDRAWN: » est dit retiré, pas rétracté (Cochrane retire ainsi ses
revues dépassées) ; écrit autrement (« [WITHDRAWN: …] », « WITHDRAWN - … »), il est marqué
« retrait à vérifier ». L'absence de mention ne prouve rien. L'outil ne vérifie pas les
articles déjà cités par le site.

## Limites connues du classement

Le type d'un article que PubMed n'a pas encore indexé est lu dans son titre, par quelques
mots : il peut être faux, ce qui place l'article trop haut ou trop bas. Mal classé, il reste
dans la liste HTML, replié au-delà des huit premiers de sa page ; la version Markdown ne
montre que ces huit. Trois cas relevés à la relecture du code et laissés tels quels :

- **des protocoles pris pour des études** : « Rationale and protocol of the … randomised
  trial », « Design and protocol for a cohort study », « a rapid review protocol » ;
- **des lettres non reconnues** : « Correspondence on '…' », « Reply from the authors: … » ;
- **des études prises pour des protocoles** : « Protocol for deprescribing PPIs – a cohort
  study ».

## Ce qu'elle vaut (mesure du 29/11/2026)

Méthode : les requêtes ont été réglées sur les articles du 30/10 au 29/11/2026, puis
mesurées sur d'autres périodes, jamais vues. Un article est compté utile quand son sujet est
un risque, un bon usage, une interaction, une exposition (grossesse, âge…) ou un arrêt, chez
des patients, d'un médicament de la page. Lecture des **titres seuls**, par l'assistant qui a
écrit l'outil, les cas limites comptés non utiles : à refaire par un pharmacologue.

| Période | Pages lues | Utiles parmi les 8 premiers | Utiles parmi les 3 premiers |
|---|---|---|---|
| 29/09 au 29/10/2026 | 26 | 87 sur 155 (56 %) | 43 sur 72 (60 %) |
| 30/08 au 29/09/2026, après un second réglage | 17 | 71 sur 112 (63 %) | 32 sur 49 (65 %) |

Sur la seconde période : 37 sur 54 (69 %) pour sept fiches, 34 sur 58 (59 %) pour dix autres
pages. Environ un article sur trois n'a donc rien à faire dans la liste. Les pages les plus
faibles : conduite, écraser ou couper, génériques, fréquences, quand prendre (peu
d'articles, souvent hors sujet), corticoïdes et paracétamol (études précliniques). Trois
requêtes ont encore été élargies après cette mesure (grossesse, déclaration, réduction du
risque), et quelques règles de classement corrigées (type d'article, revue suivie, langue,
exclusions) : rien de cela n'a été mesuré de nouveau.

Rappel : il n'est pas mesuré. Un sondage seulement : sur les 94 articles du fil des revues
(30 jours), 15 ont été jugés du sujet d'une page et présents dans PubMed ; l'outil en
trouvait 12 (les trois autres ont servi à élargir les requêtes). Les articles français sur
l'addictovigilance de Therapies n'étaient pas encore dans PubMed : le fil des revues
(`actualites/revues.qmd`) complète cette veille, il ne fait pas double emploi.

Volume : 137 articles pour 41 pages en une semaine (23 au 29/11/2026).

## Comment la liste arrive aux relecteurs

Décision du 30/11/2026 : lancée à la main sur un poste pendant environ quatre semaines (n° 1
ci-dessous), un pharmacologue marquant les titres utiles ; puis nouveau choix. Rien d'autre
n'est mis en place (ni dépôt, ni compte, ni tâche planifiée). Les trois possibilités :

1. **Lancée à la main** ou par une tâche planifiée sur un poste de travail : la liste reste
   sur ce poste. Le plus simple et le plus privé, mais dépend d'une personne et d'un poste.
2. **Dépôt privé** avec une exécution hebdomadaire et une issue par semaine : historique,
   discussion et cases à cocher, plusieurs relecteurs. Demande un compte GitHub à chaque
   relecteur.
3. **Courriel** hebdomadaire : rien à ouvrir, mais demande une adresse d'envoi et un
   responsable, et la discussion se perd.
