"""Fetch the recent articles of the pharmacovigilance journals (actualites/revues.qmd).

Which journals: data/revues.json, a list the two centres edit and approve. For each one,
Crossref's API gives, by ISSN, the articles whose DOI was registered in the last "jours"
days: title, date and DOI, and whether the record is a retraction or correction notice, or
an article retracted since. Nothing else is kept (no author, no abstract).

Left out: records that are not articles, without an author (tables of contents, thanks to
reviewers; notices are kept), without a usable DOI or title, with a title of
"titres_ecartes", or old articles whose DOI is new.

When Crossref does not answer for a journal, the publisher's RSS feed, if the list gives
one, completes the previous list; without it the previous list and its date are kept, and
the page says so. Either way the script exits with 1, so the build
(.github/workflows/pages.yml) shows a warning. A mistake in data/revues.json leaves the
previous file untouched. Standard library only: the build runs it with the runner's python3.

Usage: python tools/build/fetch_revues.py
Then: python tools/build/make_revues_page.py
"""

from __future__ import annotations

import datetime as dt
import email.utils
import http.client
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

from revues_commun import doi_dans, doi_valide, etat, langue_titre, nature, titre_propre

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "data" / "revues.json"
OUT = ROOT / "data" / "revues-articles.json"
USER_AGENT = "pharmacovigilance-normandie-build"
CROSSREF = "https://api.crossref.org/journals/{}/works"
SELECT = "DOI,title,type,created,published,published-online,author,update-to,updated-by"
VEILLE = 90  # days asked to Crossref: nothing at all in 90 days means a changed ISSN
LIGNES = 200
TAILLE_MAX = 5_000_000
DELAI = 30  # seconds, for each network operation
PAUSE = 1.0  # seconds between requests (Crossref allows 5 a second)

NATURES = {
    None,
    "retractation",
    "retractation-partielle",
    "a-verifier",
    "mise-en-garde",
    "correction",
}
ETATS = {
    None,
    "retracte",
    "retracte-en-partie",
    "a-verifier",
    "mise-en-garde",
    "corrige",
}
LANGUES = {"fr", "en"}  # of a journal; that of a title may be undetermined (None)
ORIGINES = {"crossref", "rss"}

# ASCII digits only: \d would also take other scripts' digits.
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ISSN = re.compile(r"[0-9]{4}-[0-9]{3}[0-9X]")
_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# A name goes into a Markdown heading: letters, digits and plain punctuation only.
_NOM = re.compile(r"(?:[^\W_]|[ &,.:;'’()–-]){2,80}")
_SUITE = re.compile(r"\s*[:(|–—-]")
_DTD = re.compile(r"<!\s*(?:doctype|entity)", re.IGNORECASE)


def _date_iso(valeur: object) -> bool:
    """A real date written YYYY-MM-DD: '2026-99-99' is refused."""
    if not (isinstance(valeur, str) and _ISO.fullmatch(valeur)):
        return False
    try:
        dt.date.fromisoformat(valeur)
    except ValueError:
        return False
    return True


# --- the list of journals ----------------------------------------------------


def issn_valide(issn: object) -> bool:
    """The form and the check digit of an ISSN."""
    if not (isinstance(issn, str) and _ISSN.fullmatch(issn)):
        return False
    chiffres = issn.replace("-", "")
    total = sum((8 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(chiffres))
    return total % 11 == 0


def _nom(valeur: object) -> bool:
    return isinstance(valeur, str) and bool(_NOM.fullmatch(valeur))


def _entier(valeur: object, mini: int, maxi: int) -> bool:
    return type(valeur) is int and mini <= valeur <= maxi


def _erreurs_revue(revue: object) -> list[str]:
    if not isinstance(revue, dict):
        return ["une revue n'est pas un objet"]
    rss = revue.get("rss")
    controles = {
        "id": isinstance(revue.get("id"), str) and bool(_ID.fullmatch(revue["id"])),
        "nom": _nom(revue.get("nom")),
        "editeur": _nom(revue.get("editeur")),
        "issn": issn_valide(revue.get("issn")),
        "langue": revue.get("langue") is None or revue.get("langue") in LANGUES,
        "rss": rss is None or (isinstance(rss, str) and rss.startswith("https://")),
    }
    return [f"revue {revue.get('id')!r} : {k}" for k, ok in controles.items() if not ok]


def _erreurs_config(conf: object) -> list[str]:
    if not isinstance(conf, dict) or not isinstance(conf.get("revues"), list):
        return ["« revues » manque"]
    par, le = conf.get("approuvee_par"), conf.get("approuvee_le")
    titres, autres = conf.get("titres_ecartes"), conf.get("non_suivies")
    controles = {
        "revues": bool(conf["revues"]),
        "jours": _entier(conf.get("jours"), 7, VEILLE),
        "maximum": _entier(conf.get("maximum"), 5, 100),
        "approuvee_par, approuvee_le": (par is None and le is None)
        or (_nom(par) and _date_iso(le)),
        "titres_ecartes": isinstance(titres, list)
        # A lone * would leave every article out.
        and all(isinstance(t, str) and len(t.strip(" *")) >= 4 for t in titres),
        "non_suivies": isinstance(autres, list)
        and all(isinstance(a, dict) and _nom(a.get("nom")) for a in autres),
    }
    erreurs = [k for k, ok in controles.items() if not ok]
    for revue in conf["revues"]:
        erreurs += _erreurs_revue(revue)
    ids = [r.get("id") for r in conf["revues"] if isinstance(r, dict)]
    if len(ids) != len(set(map(str, ids))):
        erreurs.append("deux revues ont le même id")
    return erreurs


def lire_config(chemin: Path) -> dict:
    """data/revues.json, or ValueError naming every mistake."""
    try:
        conf = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{chemin.name} illisible ({exc})") from exc
    erreurs = _erreurs_config(conf)
    if erreurs:
        raise ValueError(f"{chemin.name} : " + " ; ".join(erreurs))
    return conf


# --- Crossref ----------------------------------------------------------------


def url_crossref(issn: str, aujourd_hui: dt.date) -> str:
    depuis = aujourd_hui - dt.timedelta(days=VEILLE)
    params = {
        "filter": f"from-created-date:{depuis.isoformat()},type:journal-article",
        "rows": str(LIGNES),
        "sort": "created",
        "order": "desc",
        "select": SELECT,
    }
    return CROSSREF.format(issn) + "?" + urllib.parse.urlencode(params)


def _dict(valeur: object) -> dict:
    return valeur if isinstance(valeur, dict) else {}


def _liste(valeur: object) -> list:
    return valeur if isinstance(valeur, list) else []


def _parties(valeur: object) -> list:
    """[2026, 11, 27] from a Crossref date, or []."""
    return _liste(next(iter(_liste(_dict(valeur).get("date-parts"))), []))


def _jour(valeur: object) -> str | None:
    """The date of a Crossref field when it gives the day."""
    try:
        return dt.date(*_parties(valeur)).isoformat()
    except (TypeError, ValueError):
        return None


def _mises_a_jour(o: dict, cle: str) -> list[dict]:
    return [u for u in map(_dict, _liste(o.get(cle))) if isinstance(u.get("type"), str)]


def _ecarte(titre: str, titres: list[str]) -> bool:
    """A title of the list, alone or followed by a dash, a colon or a bracket: "Issue
    Information – Editorial Board", not "Index of suspicion for…". An entry that ends
    with * takes every title that starts so."""
    bas = titre.casefold()
    for entree in (t.strip().casefold() for t in titres):
        debut = entree.removesuffix("*")
        if bas.startswith(debut) and (
            bas == debut or debut != entree or _SUITE.match(bas, len(debut))
        ):
            return True
    return False


def article(o: object, conf: dict, revue: dict, aujourd_hui: dt.date) -> dict | None:
    """What the page prints of a Crossref record of any date, or None for a record that is
    not an article."""
    o = _dict(o)
    doi = doi_valide(o.get("DOI"))
    titre = titre_propre(next(iter(_liste(o.get("title"))), None))
    cree = str(_dict(o.get("created")).get("date-time"))[:10]
    if not (o.get("type") == "journal-article" and doi and titre and _date_iso(cree)):
        return None
    if _ecarte(titre, conf["titres_ecartes"]):
        return None
    annee = next(iter(_parties(o.get("published"))), None)
    if isinstance(annee, int) and annee < aujourd_hui.year - 1:
        return None  # an old article whose DOI is new
    # A record may update itself in place: its own DOI is then not another article's.
    vers = _mises_a_jour(o, "update-to")
    autres = [u["type"] for u in vers if doi_valide(u.get("DOI")) != doi]
    sienne = [u["type"] for u in vers if doi_valide(u.get("DOI")) == doi]
    avis = nature(autres, titre)
    suite = etat(sienne + [u["type"] for u in _mises_a_jour(o, "updated-by")], titre)
    if not (_liste(o.get("author")) or avis or suite):
        return None  # a table of contents, an editorial board
    en_ligne = _jour(o.get("published-online"))
    return {
        "doi": doi,
        "titre": titre,
        # Some online dates are still to come when the DOI is registered.
        "date": en_ligne if en_ligne and en_ligne <= aujourd_hui.isoformat() else cree,
        "langue": revue["langue"] or langue_titre(titre),
        "nature": avis,
        "etat": suite,
    }


def lire_crossref(
    texte: str, conf: dict, revue: dict, aujourd_hui: dt.date
) -> list[dict]:
    items = _dict(_dict(json.loads(texte)).get("message")).get("items")
    if not isinstance(items, list):
        raise ValueError("réponse inattendue de Crossref")
    lus = [a for o in items if (a := article(o, conf, revue, aujourd_hui))]
    if not lus:
        # Nothing at all, or records without what the page needs: not "no article".
        raise ValueError(
            f"aucun article lisible depuis {VEILLE} jours ; l'ISSN a-t-il changé ?"
        )
    depuis = (aujourd_hui - dt.timedelta(days=conf["jours"])).isoformat()
    return [a for a in lus if a["date"] >= depuis]


# --- RSS, the backup ---------------------------------------------------------


def _local(balise: object) -> str:
    return str(balise).rsplit("}", 1)[-1]


def _date_flux(textes: dict[str, list[str]]) -> str | None:
    for nom in ("date", "publicationDate", "updated", "published", "pubDate"):
        for texte in textes.get(nom, []):
            if _date_iso(texte[:10]):
                return texte[:10]
            try:
                return email.utils.parsedate_to_datetime(texte).date().isoformat()
            except (TypeError, ValueError):
                continue
    return None


def _entree(element: ET.Element) -> dict | None:
    textes: dict[str, list[str]] = {}
    for enfant in element:
        texte = "".join(enfant.itertext()).strip() or enfant.get("href", "")
        textes.setdefault(_local(enfant.tag), []).append(texte)
    dois = (
        doi_dans(t)
        for nom in ("identifier", "doi", "guid", "id", "link")
        for t in textes.get(nom, [])
    )
    doi = next((d for d in dois if d), None)
    titre = titre_propre(next(iter(textes.get("title", [])), None))
    date = _date_flux(textes)
    return (
        {"doi": doi, "titre": titre, "date": date} if doi and titre and date else None
    )


def lire_flux(texte: str) -> list[dict]:
    """The articles of an RSS 1.0, RSS 2.0 or Atom feed. A document type declaration is
    refused before parsing: feeds have none, HTML pages and entity bombs do."""
    if _DTD.search(texte):
        raise ValueError("le flux est une page HTML ou déclare des entités")
    try:
        racine = ET.fromstring(texte)
    except ET.ParseError as exc:
        raise ValueError(f"flux illisible ({exc})") from exc
    entrees = [_entree(e) for e in racine.iter() if _local(e.tag) in ("item", "entry")]
    lus = [e for e in entrees if e]
    if not lus:
        raise ValueError("aucun article avec un DOI dans le flux")
    return lus


def articles_du_flux(
    texte: str, conf: dict, revue: dict, aujourd_hui: dt.date, anciens: list[dict]
) -> list[dict]:
    """The feed's recent articles, with the still recent ones of the previous list: a
    feed may be short, and does not say whether an article was retracted."""
    depuis = (aujourd_hui - dt.timedelta(days=conf["jours"])).isoformat()
    gardes = {a["doi"]: a for a in anciens if a["date"] >= depuis}
    for e in lire_flux(texte):
        if not depuis <= e["date"] <= aujourd_hui.isoformat():
            continue
        if e["doi"] in gardes or _ecarte(e["titre"], conf["titres_ecartes"]):
            continue
        gardes[e["doi"]] = {
            **e,
            "langue": revue["langue"] or langue_titre(e["titre"]),
            "nature": nature([], e["titre"]),
            "etat": etat([], e["titre"]),
        }
    if not gardes:
        raise ValueError("aucun article récent dans le flux")
    return list(gardes.values())


# --- one run -----------------------------------------------------------------

PANNES = (OSError, ValueError, TypeError, http.client.HTTPException)


def _bloc(revue: dict, conf: dict, aujourd_hui: dt.date, articles: list[dict]) -> dict:
    uniques = {a["doi"]: a for a in articles}
    tries = sorted(uniques.values(), key=lambda a: a["titre"])
    tries.sort(key=lambda a: a["date"], reverse=True)
    return {
        "id": revue["id"],
        "nom": revue["nom"],
        "editeur": revue["editeur"],
        "origine": "crossref",
        "releve_le": aujourd_hui.isoformat(),
        "depuis": (aujourd_hui - dt.timedelta(days=conf["jours"])).isoformat(),
        "echec_le": None,
        "total": len(tries),
        "articles": tries[: conf["maximum"]],
    }


def _secours(
    revue: dict, conf: dict, ancien: dict | None, fetch: Callable[[str], str],
    aujourd_hui: dt.date,
) -> dict:  # fmt: skip
    """Crossref failed: the feed, else the previous list, else nothing."""
    anciens = ancien["articles"] if ancien else []
    echec = {"echec_le": aujourd_hui.isoformat()}
    if revue["rss"]:
        try:
            lus = articles_du_flux(
                fetch(revue["rss"]), conf, revue, aujourd_hui, anciens
            )
            return {
                **_bloc(revue, conf, aujourd_hui, lus),
                "origine": "rss",
                "repris": len({a["doi"] for a in lus} & {a["doi"] for a in anciens}),
                **echec,
            }
        except PANNES as exc:
            print(f"fetch_revues : {revue['id']}, flux RSS : {exc}", file=sys.stderr)
    identite = {k: revue[k] for k in ("id", "nom", "editeur")}
    vide: dict[str, object] = {
        "origine": None,
        "releve_le": None,
        "depuis": None,
        "total": 0,
        "articles": [],
    }
    return {**(ancien or vide), **identite, **echec}


def releve(
    conf: dict,
    anciens: dict[str, dict],
    fetch: Callable[[str], str],
    aujourd_hui: dt.date,
) -> tuple[dict, list[str]]:
    """The lists of every journal, and the journals Crossref did not give."""
    blocs, erreurs = [], []
    for revue in conf["revues"]:
        try:
            texte = fetch(url_crossref(revue["issn"], aujourd_hui))
            articles = lire_crossref(texte, conf, revue, aujourd_hui)
            blocs.append(_bloc(revue, conf, aujourd_hui, articles))
        except PANNES as exc:
            erreurs.append(f"{revue['id']} : {type(exc).__name__} {exc}")
            ancien = anciens.get(revue["id"])
            blocs.append(_secours(revue, conf, ancien, fetch, aujourd_hui))
    entete = {k: conf[k] for k in ("approuvee_par", "approuvee_le", "jours")}
    non_suivies = [a["nom"] for a in conf["non_suivies"]]
    return {**entete, "non_suivies": non_suivies, "revues": blocs}, erreurs


# --- the previous file -------------------------------------------------------


def _article_sain(a: object) -> bool:
    if not isinstance(a, dict):
        return False
    return (
        isinstance(a.get("doi"), str)
        and doi_valide(a["doi"]) == a["doi"]
        and titre_propre(a.get("titre")) is not None
        and _date_iso(a.get("date"))
        and a.get("langue", "") in LANGUES | {None}
        and a.get("nature") in NATURES
        and a.get("etat") in ETATS
    )


def _bloc_sain(b: object) -> bool:
    return (
        isinstance(b, dict)
        and isinstance(b.get("id"), str)
        and b.get("origine") in ORIGINES
        and _date_iso(b.get("releve_le"))
        and _date_iso(b.get("depuis"))
        and (b.get("echec_le") is None or _date_iso(b["echec_le"]))
        and type(b.get("total")) is int
        and isinstance(b.get("articles"), list)
        and all(_article_sain(a) for a in b["articles"])
    )


def precedent(chemin: Path) -> dict[str, dict]:
    """The lists of the previous run by journal; a missing or damaged file counts as
    empty, and so does a damaged list."""
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {b["id"]: b for b in _liste(_dict(data).get("revues")) if _bloc_sain(b)}


# --- network and main --------------------------------------------------------


class RedirectionHttps(urllib.request.HTTPRedirectHandler):
    """Follows a redirection to https only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise OSError(f"redirection refusée ({code})")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OUVREUR = urllib.request.build_opener(RedirectionHttps())


def telecharger(url: str) -> str:
    """The text at an https address, 5 MB at most."""
    if not url.startswith("https://"):
        raise ValueError("adresse refusée")
    demande = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with _OUVREUR.open(demande, timeout=DELAI) as reponse:
        octets = reponse.read(TAILLE_MAX + 1)
    if len(octets) > TAILLE_MAX:
        raise ValueError("réponse trop longue")
    return octets.decode("utf-8")


def _telecharger_poliment(url: str) -> str:
    time.sleep(PAUSE)
    return telecharger(url)


def _ecrire(data: dict) -> None:
    """Whole file or nothing: a run stopped midway leaves the previous one."""
    OUT.parent.mkdir(exist_ok=True)
    provisoire = OUT.with_suffix(".tmp")
    provisoire.write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    os.replace(provisoire, OUT)


def main() -> int:
    try:
        conf = lire_config(CONFIG)
    except ValueError as exc:
        print(f"fetch_revues : {exc} ; listes précédentes gardées.", file=sys.stderr)
        return 1
    # Local date of the machine that ran the fetch (timezone-aware).
    aujourd_hui = dt.datetime.now(dt.timezone.utc).astimezone().date()
    data, erreurs = releve(conf, precedent(OUT), _telecharger_poliment, aujourd_hui)
    _ecrire(data)
    for b in data["revues"]:
        print(
            f"{b['id']} : {len(b['articles'])} articles sur {b['total']} "
            f"({b['origine']}, relevé le {b['releve_le']})."
        )
    for erreur in erreurs:
        print(f"fetch_revues : {erreur} (Crossref).", file=sys.stderr)
    return 1 if erreurs else 0


if __name__ == "__main__":
    raise SystemExit(main())
