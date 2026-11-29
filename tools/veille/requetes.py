"""The PubMed query of each page, built from the site itself.

A sheet's query comes from its front matter (substances:), translated by requetes.yml,
plus the words of its class; the other pages have a query written in requetes.yml. A
content page with neither, and no reason given under sans_veille, is an oversight that
pages_oubliees reports (and tests/test_veille.py refuses).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FICHIER = Path(__file__).with_name("requetes.yml")
# The sections whose pages hold medical content to keep up to date.
RUBRIQUES = ("medicaments", "bon-usage", "comprendre")
_FRONT = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
# What may appear between quotes in a query: no quote, bracket nor operator.
_TERME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 '-]*\*?")
# Notices about an article need no safety word: "Retraction: …" has none.
AVIS = (
    '"Retraction Notice"[pt] OR "Retracted Publication"[pt] OR '
    '"Expression of Concern"[pt]'
)


@dataclass(frozen=True)
class Page:
    chemin: str
    titre: str
    requete: str
    mots: tuple[str, ...]  # words that, in a title, show the article is on the subject
    fiche: bool = (
        False  # query made from substances and class words, not written by hand
    )
    sans_traduction: tuple[str, ...] = field(default=())


def plier(texte: str) -> str:
    """Lower case, without diacritics, with ordinary hyphens and single spaces."""
    texte = re.sub(r"[‐‑–—]", "-", unicodedata.normalize("NFD", texte))
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", texte).lower()


def motif(terme: str) -> re.Pattern[str]:
    """The word of requetes.yml as a pattern: whole word, * for any ending, a space or a
    hyphen for either."""
    base = plier(terme).removesuffix("*")
    parties = [re.escape(p) for p in re.split(r"[ -]", base)]
    fin = r"\w*" if terme.endswith("*") else ""
    return re.compile(r"(?<!\w)" + "[ -]".join(parties) + fin + r"(?!\w)")


def trouves(mots: tuple[str, ...], titre: str) -> list[str]:
    """The words of the list that are in the title."""
    plie = plier(titre)
    return [m for m in mots if motif(m).search(plie)]


def lire(fichier: Path = FICHIER) -> dict:
    """requetes.yml, or ValueError naming the mistakes."""
    try:
        conf = yaml.safe_load(fichier.read_text(encoding="utf-8"))
        _verifier(conf, fichier.name)
    except (yaml.YAMLError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"{fichier.name} : forme inattendue ({exc})") from exc
    return conf


def _verifier(conf: dict, nom: str) -> None:
    cles = ("substances", "securite", "exclure", "pages", "sans_veille")
    manquent = [k for k in cles if not conf.get(k)]
    if manquent:
        raise ValueError(f"{nom} : manque {', '.join(manquent)}")
    listes = [*conf["substances"].values(), conf["securite"]["titre"]]
    listes.append(conf["securite"]["resume"])
    for page in conf["pages"].values():
        listes += [page.get(cle) or [] for cle in ("termes", "sauf", "mots")]
        if page.get("requete") and not page.get("mots"):
            raise ValueError(f"{nom} : une requête sans « mots »")
        if not isinstance(page.get("requete", ""), str):
            raise ValueError(f"{nom} : une requête qui n'est pas un texte")
    # A word instead of a list would be read letter by letter.
    pas_listes = [x for x in listes if not isinstance(x, list)]
    if pas_listes:
        raise ValueError(f"{nom} : liste attendue {pas_listes}")
    termes = [t for liste in listes for t in liste]
    mauvais = [t for t in termes if not (isinstance(t, str) and _TERME.fullmatch(t))]
    if mauvais:
        raise ValueError(f"{nom} : terme refusé {mauvais}")


def _entete(page: Path) -> dict:
    trouve = _FRONT.match(page.read_text(encoding="utf-8"))
    return (yaml.safe_load(trouve.group(1)) or {}) if trouve else {}


def _ou(termes: list[str] | tuple[str, ...], champ: str) -> str:
    return " OR ".join(f'"{t}"[{champ}]' for t in termes)


def _requete_fiche(termes: list[str], securite: dict) -> str:
    surete = (
        f"{_ou(securite['titre'], 'ti')} OR {_ou(securite['resume'], 'tiab')} OR {AVIS}"
        # Which medicine is the cause is for the ranking to see ("methotrexate-induced").
        " OR induced[ti]"
    )
    return f"({_ou(termes, 'ti')}) AND ({surete})"


def _page(chemin: str, entete: dict, conf: dict) -> Page | None:
    reglage = conf["pages"].get(chemin) or {}
    titre = str(entete.get("title") or chemin)
    if reglage.get("requete"):
        requete = f"({reglage['requete'].strip()})"
        return Page(
            chemin, titre, _avec_exclusions(requete, conf), tuple(reglage["mots"])
        )
    substances = [str(s) for s in entete.get("substances") or []]
    traductions, inconnues = [], []
    for s in substances:
        connues = conf["substances"].get(s)
        if not connues:
            inconnues.append(s)
            connues = [plier(s)]
        traductions += connues
    termes = list(dict.fromkeys(traductions + list(reglage.get("termes") or [])))
    if not termes:
        return None
    requete = _requete_fiche(termes, conf["securite"])
    if reglage.get("sauf"):
        requete = f"({requete}) NOT ({_ou(reglage['sauf'], 'ti')})"
    requete = _avec_exclusions(requete, conf)
    return Page(chemin, titre, requete, tuple(termes), True, tuple(inconnues))


def _avec_exclusions(requete: str, conf: dict) -> str:
    return f"({requete}) NOT ({' '.join(conf['exclure'].split())})"


def _chemins(root: Path, conf: dict) -> list[str]:
    """Content pages in site order, then the pages of requetes.yml outside of it."""
    contenus = [
        p.relative_to(root).as_posix()
        for rubrique in RUBRIQUES
        for p in sorted((root / rubrique).rglob("*.qmd"))
        if p.name != "index.qmd"
    ]
    return list(dict.fromkeys(contenus + list(conf["pages"])))


def pages(conf: dict, root: Path = ROOT) -> list[Page]:
    """Every page the screening follows."""
    suivies = []
    for chemin in _chemins(root, conf):
        if chemin in conf["sans_veille"] or not (root / chemin).exists():
            continue
        page = _page(chemin, _entete(root / chemin), conf)
        if page:
            suivies.append(page)
    return suivies


def pages_oubliees(conf: dict, root: Path = ROOT) -> list[str]:
    """Content pages with no query and no reason, and entries whose page has gone."""
    suivies = {p.chemin for p in pages(conf, root)}
    sans = [
        c for c in _chemins(root, conf) if c not in suivies | set(conf["sans_veille"])
    ]
    parties = [c for c in conf["sans_veille"] if not (root / c).exists()]
    return sans + parties
