"""Which articles come first, and why: a sum of points, each with its reason in plain words.

No learning, no AI: the rules are the table REGLES_TYPES, REGLES_TITRE and the few lines of
classer(), explained in docs/veille.md. A retracted article, a retraction notice or an
expression of concern is never ranked: it goes to the head of the list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pubmed import Article
from requetes import Page, motif, plier, trouves
from revues_commun import etat, nature

# Publication types, as PubMed names them: the best one counts, once.
REGLES_TYPES: tuple[tuple[int, str, tuple[str, ...]], ...] = (
    (4, "recommandation", ("Practice Guideline", "Guideline", "Consensus Statement")),
    (
        3,
        "revue systématique ou méta-analyse",
        ("Systematic Review", "Meta-Analysis", "Network Meta-Analysis"),
    ),
    (
        3,
        "essai randomisé",
        ("Randomized Controlled Trial", "Pragmatic Clinical Trial"),
    ),
    (2, "étude observationnelle", ("Observational Study",)),
    (1, "revue", ("Review", "Scoping Review")),
    (0, "cas rapporté", ("Case Reports",)),
    (-1, "lettre, éditorial ou commentaire", ("Letter", "Editorial", "Comment")),
    (-1, "prépublication, non relue par des pairs", ("Preprint",)),
    (-2, "protocole, sans résultat", ("Clinical Trial Protocol",)),
    (-1, "correction d'un article", ("Published Erratum",)),
)
# PubMed adds the types later, and its general ones ("Review") say less than a precise
# title: the title decides when no precise type does. The first rule that matches counts.
REGLES_TITRE: tuple[tuple[int, str, str], ...] = (
    (
        -2,
        "protocole, sans résultat",
        r"\b(?:study|trial) protocol\b"
        r"|\b(?:(?:systematic|scoping|umbrella) review|meta-analysis) protocol\b"
        # "…: protocol for a trial", not "a tapering protocol for adults: a cohort study".
        r"|(?:^|[:.?-]\s*)(?:an? |the )?protocol (?:for|of) [^:.?]*"
        r"\b(?:trials?|stud(?:y|ies)|reviews?|meta-analys[ei]s|cohort)\b",
    ),
    (
        -1,
        "correction d'un article",
        r"^\W*(?:correction|corrigendum|erratum)(?:\s*[:.]|\s+to\b|\W*$)",
    ),
    (
        -1,
        "lettre, éditorial ou commentaire",
        r"^\W*(?:letter to the editor|comments? (?:on|to))\b|^\W*correspondence(?:\s*[:.]|\W*$)"
        r"|^\W*(?:in )?reply(?:\s+to\b|\s*[:.]|\W*$)|[-.:?!]\s*reply\W*$"
        r"|\b(?:response|reply) to (?:[\w-]+ ){1,3}(?:and (?:colleagues|coworkers)|et al)\b"
        r"|\b(?:response|reply) to (?:the )?(?:letter|comments?|editor)\b"
        r"|\bauthors?['’]?s?['’]? (?:reply|response)\b",
    ),
    (
        4,
        "recommandation",
        r"\bpractice guidelines?\b|\bconsensus statement\b|\bposition (?:statement|paper)\b",
    ),
    (
        3,
        "revue systématique ou méta-analyse",
        r"\bsystematic review\b|\bmeta-analys[ei]s\b|\bumbrella review\b",
    ),
    (3, "essai randomisé", r"(?<!non-)(?<!non )(?<!\bnon)\brandomi[sz]ed\b.*\btrial\b"),
    (
        2,
        "étude de pharmacovigilance",
        r"\bfaers\b|\bvigibase\b|\beudravigilance\b|\bdisproportionality\b"
        r"|\bpharmacovigilance\b|\badverse event reporting system\b",
    ),
    (
        2,
        "étude observationnelle",
        r"\bcohort\b|\bcase-control\b|\bnationwide\b|\bpopulation-based\b|\bregist(?:ry|er)\b"
        r"|\bself-controlled\b|\btarget trial\b|\bclaims\b|\bcase-crossover\b|\breal-world\b",
    ),
    (0, "cas rapporté", r"\bcase (?:report|series)\b"),
)
TYPES_PRECIS = {t for _, _, types in REGLES_TYPES for t in types}
# A trial of whether the medicine works, where "safety" is only half of the title.
EFFICACITE = re.compile(
    r"\b(?:efficacy|effectiveness)(?:,| and| &)(?: [a-z-]+,?(?: and)?){0,3} "
    r"(?:safety|tolerability|adverse events)\b"
    r"|\bsafety(?:,| and| &) (?:the )?(?:efficacy|effectiveness)\b"
)
# The medicine as a treatment of harm, not as its cause.
PREVENTION = re.compile(
    r"\b(?:prevent(?:ion of|ing|s)|prophylaxis|treatment of) \S*-?induced\b"
)
RETIRE = re.compile(
    r"withdrawn(?: article)?\s*:|[\[(]\s*withdrawn\s*[\])]", re.IGNORECASE
)
# Any other title that begins with "withdrawn" and a mark of punctuation: a person checks.
RETRAIT_A_VERIFIER = re.compile(
    r"\W*withdrawn(?: article| paper)?(?:\s*[:.\])–—]|\s+-|-\s)", re.IGNORECASE
)
FRANCE = re.compile(r"\b(?:france|french|francais|francaise)\b")


@dataclass(frozen=True)
class Retenu:
    article: Article
    points: int
    raisons: tuple[str, ...]


def alerte(article: Article) -> str | None:
    """The warning of an article retracted or under an expression of concern, or of the
    notice itself; None for the others. PubMed's types and links first, then the title."""
    types = set(article.types)
    avis = set(article.avis)
    # PubMed types some notices as the retracted article itself: their title tells.
    if types & {"Retracted Publication"} and nature([], article.titre):
        return "Avis de rétractation d'un article"
    if "Retracted Publication" in types or "retraction in" in avis:
        return "Article rétracté"
    if types & {"Retraction Notice", "Retraction of Publication"} or (
        "retraction of" in avis
    ):
        return "Avis de rétractation d'un article"
    if "expression of concern in" in avis:
        return "Article sous mise en garde (« expression of concern »)"
    if "Expression of Concern" in types or "expression of concern for" in avis:
        return "Mise en garde (« expression of concern ») sur un article"
    titre = re.sub(r"^\[([^\]]+)\]\s*", r"\1: ", article.titre)
    if RETIRE.match(article.titre):
        # Cochrane withdraws reviews that are out of date: not a retraction.
        return "Article retiré (« withdrawn »), d'après son titre"
    if RETRAIT_A_VERIFIER.match(article.titre):
        return "Retrait à vérifier (titre « withdrawn »)"
    if etat([], titre) == "retracte" or etat([], article.titre) == "retracte":
        return "Article rétracté (d'après son titre)"
    if nature([], titre) == "retractation":
        return "Avis de rétractation d'un article (d'après son titre)"
    if nature([], titre) == "mise-en-garde":
        return "Mise en garde sur un article (d'après son titre)"
    return None


def _type(article: Article) -> tuple[int, str] | None:
    """The points and the name of the article's kind: PubMed's types (a letter, a
    preprint, a protocol or an erratum loses points whatever else it is), else the title."""
    connus = [
        (p, nom) for p, nom, types in REGLES_TYPES if set(types) & set(article.types)
    ]
    baisse = [c for c in connus if c[0] < 0]
    if baisse:
        return min(baisse)
    # PubMed's general types say less than a precise title ("Review" for a meta-analysis).
    if connus and max(connus)[0] > 1:
        return max(connus)
    plie = plier(article.titre)
    titre = [(p, nom) for p, nom, m in REGLES_TITRE if re.search(m, plie)]
    return max([*connus, *titre[:1]], default=None, key=lambda c: c[0])


def _signe(points: int) -> str:
    return f"+{points}" if points >= 0 else f"−{-points}"


def classer(
    article: Article, page: Page, securite: tuple[str, ...], revues: set[str]
) -> Retenu:
    """The article's points for this page, with the reason of each."""
    points, raisons = 0, []

    def ajouter(valeur: int, raison: str) -> None:
        nonlocal points
        points += valeur
        raisons.append(f"{raison} ({_signe(valeur)})")

    mots = trouves(page.mots, article.titre)
    if mots:
        ajouter(2, "dans le titre : " + ", ".join(mots[:3]))
    plie = plier(article.titre)
    if page.fiche:
        surete = [m for m in trouves(securite, article.titre) if m not in mots]
        cause = [
            m
            for m in mots
            if m.endswith("-induced")
            or re.search(motif(m).pattern + "[ -]induced", plie)
        ]
        if cause:
            ajouter(2, f"effet attribué : {cause[0].removesuffix('-induced')}-induced")
        elif EFFICACITE.search(plie):
            ajouter(-1, "titre « efficacité et tolérance »")
        elif PREVENTION.search(plie):
            ajouter(-1, "médicament donné contre un effet d'un autre")
        elif surete:
            ajouter(
                2,
                "mot de sécurité dans le titre : "
                + ", ".join(m.rstrip("*") for m in surete[:3]),
            )
    genre = _type(article)
    if genre:
        ajouter(*genre)
    if revues & set(article.issns):
        ajouter(1, "revue de pharmacovigilance suivie par le site")
    if FRANCE.search(plier(article.titre)) or "fre" in article.langues:
        ajouter(1, "France ou en français")
    return Retenu(article, points, tuple(raisons))
