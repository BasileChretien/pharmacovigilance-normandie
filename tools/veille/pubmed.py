"""PubMed through NCBI's E-utilities, politely: one request at a time, two a second (NCBI
allows three without a key), no key, no email address, generic agent name.

Only what the reading list prints is kept of a record: title, journal, dates, publication
types, language, DOI, and the notices PubMed links to it (retraction, expression of
concern, erratum). Authors and abstracts are never read.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import re
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from revues_commun import doi_valide, titre_propre

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
USER_AGENT = "pharmacovigilance-normandie-build"
PAUSE = 0.5
ATTENTES = (5.0, 20.0)  # seconds before the second and the third try
DELAI = 60
TAILLE_MAX = 10_000_000
PAR_LOT = 100  # records per esummary request
MAX_PAR_PAGE = 100  # articles read per page: the most recent

_PMID = re.compile(r"[0-9]{1,9}")
_ISSN = re.compile(r"[0-9]{4}-[0-9]{3}[0-9X]")
_JOUR = re.compile(r"([0-9]{4})/([0-9]{2})/([0-9]{2})")

Appel = Callable[[str, dict[str, str]], dict]


class ErreurPubMed(Exception):
    """PubMed did not answer, or answered something else than a list."""


@dataclass(frozen=True)
class Article:
    pmid: str
    titre: str
    revue: str
    parution: str  # as PubMed gives it: "2026 Nov 27"
    ajoute_le: str  # YYYY-MM-DD, day it entered PubMed
    types: tuple[str, ...]
    langues: tuple[str, ...]
    doi: str | None
    avis: tuple[str, ...]  # "retraction in", "expression of concern for"…
    issns: tuple[str, ...] = ()  # printed and electronic


def appeler(service: str, params: dict[str, str]) -> dict:
    """One E-utilities request (POST: queries are long), as JSON. NCBI answers 429 or 5xx
    when it is busy: such a request is made again, later, twice at most."""
    time.sleep(PAUSE)
    for attente in ATTENTES:
        try:
            return _appeler(service, params)
        except ErreurPubMed as exc:
            code = getattr(exc.__cause__, "code", None)
            if not (code == 429 or (isinstance(code, int) and code >= 500)):
                raise
        time.sleep(attente)
    return _appeler(service, params)


def _appeler(service: str, params: dict[str, str]) -> dict:
    donnees = urllib.parse.urlencode({**params, "retmode": "json"}).encode("utf-8")
    demande = urllib.request.Request(
        BASE + service, data=donnees, headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(demande, timeout=DELAI) as reponse:
            octets = reponse.read(TAILLE_MAX + 1)
        if len(octets) > TAILLE_MAX:
            raise ErreurPubMed("réponse trop longue")
        data = json.loads(octets.decode("utf-8"), strict=False)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise ErreurPubMed(f"{service} : {type(exc).__name__} {exc}") from exc
    if not isinstance(data, dict):
        raise ErreurPubMed(f"{service} : réponse inattendue")
    return data


def chercher(
    requete: str, debut: dt.date, fin: dt.date, appel: Appel = appeler
) -> tuple[list[str], int, list[str]]:
    """PMIDs entered in PubMed from debut to fin (the most recent first), how many there
    are in all, and the words of the query PubMed ignored (a mistake in requetes.yml)."""
    data = appel(
        "esearch.fcgi",
        {
            "db": "pubmed",
            "term": requete,
            "retmax": str(MAX_PAR_PAGE),
            "datetype": "edat",
            "mindate": debut.strftime("%Y/%m/%d"),
            "maxdate": fin.strftime("%Y/%m/%d"),
        },
    )
    resultat = data.get("esearchresult")
    if not isinstance(resultat, dict) or not isinstance(resultat.get("idlist"), list):
        raise ErreurPubMed(f"esearch : réponse inattendue {str(data)[:200]}")
    if resultat.get("ERROR"):
        raise ErreurPubMed(f"esearch : {resultat['ERROR']}")
    pmids = [p for p in resultat["idlist"] if isinstance(p, str) and _PMID.fullmatch(p)]
    ignores = [
        str(m)
        for liste in ("warninglist", "errorlist")
        for cle, mots in _objet(resultat.get(liste)).items()
        if cle != "outputmessages" and isinstance(mots, list)  # "No items found."
        for m in mots
    ]
    compte = str(resultat.get("count"))
    return pmids, int(compte) if compte.isdecimal() else len(pmids), ignores


def _objet(valeur: object) -> dict:
    return valeur if isinstance(valeur, dict) else {}


def _jour(valeur: object) -> str | None:
    trouve = _JOUR.match(valeur) if isinstance(valeur, str) else None
    return "-".join(trouve.groups()) if trouve else None


def _textes(valeur: object, forme: re.Pattern[str] | None = None) -> tuple[str, ...]:
    if not isinstance(valeur, list):
        return ()
    if forme:
        return tuple(v for v in valeur if isinstance(v, str) and forme.fullmatch(v))
    return tuple(t for v in valeur if (t := titre_propre(v)))


def lire_notice(brut: object) -> Article | None:
    """One esummary record, or None if it has no title or no PMID."""
    if not isinstance(brut, dict):
        return None
    pmid, titre = brut.get("uid"), titre_propre(brut.get("title"))
    if not (isinstance(pmid, str) and _PMID.fullmatch(pmid) and titre):
        return None
    vernaculaire = titre_propre(brut.get("vernaculartitle"))
    if vernaculaire:
        titre = f"{titre} ({vernaculaire})"
    dois = [
        doi_valide(i.get("value"))
        for i in brut.get("articleids") or []
        if isinstance(i, dict) and i.get("idtype") == "doi"
    ]
    entrees = [
        _jour(h.get("date"))
        for h in brut.get("history") or []
        if isinstance(h, dict) and h.get("pubstatus") == "entrez"
    ]
    avis = [
        str(r.get("reftype")).lower()
        for r in brut.get("references") or []
        if isinstance(r, dict) and r.get("reftype")
    ]
    revue = titre_propre(brut.get("source")) or titre_propre(
        brut.get("fulljournalname")
    )
    return Article(
        pmid=pmid,
        titre=titre,
        revue=revue or "",
        parution=_parution(brut.get("pubdate")),
        ajoute_le=next((e for e in entrees if e), "") or "",
        types=_textes(brut.get("pubtype")),
        langues=_textes(brut.get("lang")),
        doi=next((d for d in dois if d), None),
        avis=tuple(avis),
        issns=_textes([brut.get("issn"), brut.get("essn")], _ISSN),
    )


def _parution(valeur: object) -> str:
    return " ".join(valeur.split())[:40] if isinstance(valeur, str) else ""


def notices(pmids: list[str], appel: Appel = appeler) -> dict[str, Article]:
    """The records of these PMIDs, by PMID, in batches."""
    lues: dict[str, Article] = {}
    uniques = list(dict.fromkeys(pmids))
    for i in range(0, len(uniques), PAR_LOT):
        data = appel(
            "esummary.fcgi",
            {"db": "pubmed", "id": ",".join(uniques[i : i + PAR_LOT])},
        )
        resultat = data.get("result")
        if not isinstance(resultat, dict):
            raise ErreurPubMed(f"esummary : réponse inattendue {str(data)[:200]}")
        for pmid, brut in resultat.items():
            article = lire_notice(brut) if pmid != "uids" else None
            if article:
                lues[article.pmid] = article
    return lues
