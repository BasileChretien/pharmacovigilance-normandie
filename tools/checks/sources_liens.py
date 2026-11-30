"""What the answer of a site says of a link, for tools/checks/check_sources.py.

A link is dead only when the site says so (404, 410) or no longer exists (its name), moved
when it ends on another site or on a home page. A refusal (403…) or an anti-robot check is
for a reader to look at: never got round, and never called dead. No answer is not dead.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "build"))

from revues_commun import titre_propre
from sources_reseau import (
    Client,
    Reponse,
    SansReponse,
    adresse,
    normaliser,
    site,
    suite,
)

SAUTS_MAX = 6  # redirects followed
A_REVOIR = ("silence", "dns", "trop")  # asked again at the end of the run
REFUS_MAX = 3  # refusals or silences in a row before a site is left alone
TITRE_MAX = 120
CONTENU_MAX = 2_000  # characters read of a title
CONTROLE_MAX = 30_000  # bytes: a page that only checks the reader is short
# Their answer is a redirect to the publisher, which is not opened.
RESOLVEURS = {"doi.org", "dx.doi.org"}


class Etat(Enum):
    BON = "bon"
    MORT = "mort"
    DEPLACE = "déplacé"
    SUSPECT = "suspect"
    MAIN = "à vérifier à la main"
    MUET = "sans réponse"


@dataclass(frozen=True)
class Resultat:
    etat: Etat
    constat: str  # in French, for the report
    arrivee: str | None = None  # where the link ends, when it is elsewhere
    genre: str | None = None  # "refus", "trop", "silence", "dns": may stop the site


@dataclass(frozen=True)
class _Fin:
    """Where a link ends, and whether a redirect said that it has moved for good."""

    url: str
    reponse: Reponse
    definitif: bool = False


class _Interdit(Exception):
    """robots.txt of the site asks not to open this address."""

    def __init__(self, url: str) -> None:
        super().__init__(url)
        self.url = url


_ACCUEIL = re.compile(
    r"/(?:[a-z]{2}(?:[-_][a-z]{2})?/?)?"
    r"(?:(?:index|accueil|home|homepage|default)(?:\.[a-z]{2,5})?/?)?",
    re.IGNORECASE,
)
# A whole step of the path: "en-cas-durgence" is not a login page.
_CONNEXION = re.compile(
    r"/(?:login|logon|signin|sign-in|connexion|sso|cas|auth|authentification)"
    r"(?:\.[a-z]{2,5})?(?:/|$)",
    re.IGNORECASE,
)
_ADRESSE_ERREUR = re.compile(
    r"(?:^|[/_-])(?:404|erreur|page-?introuvable|(?:page-?)?not-?found)(?:[/._-]|$)",
    re.IGNORECASE,
)
# Words of a title or a first heading, without accents, in lower case.
_TITRE_ROBOT = re.compile(
    r"just a moment|attention required|verification de securite|security check"
    r"|bot verification|not a (?:ro)?bot|pas un robot|etes-vous un robot"
    r"|are you (?:a )?(?:robot|human)|you are human|access denied|acces refuse|\bcaptcha\b"
)
_TITRE_ABSENT = re.compile(
    r"\b404\b|\bnot found\b|\b(?:page|document|contenu|ressource|article|fiche)s?"
    r"(?: demandee?)? (?:introuvable|non trouvee?|inexistante?)"
    r"|\bpage\b.{0,40}n['’]existe (?:pas|plus)"
)
_TITRE_REPRIS = re.compile(
    r"\bcasinos?\b|\bslots?\b|\bgacor\b|\btogel\b|\bbetting\b|\bfor sale\b|\ba vendre\b"
    r"|\bhugedomains\b|\bdomain (?:has )?expired\b|\bdomaine expire\b"
)
# In the code of pages that only check that the reader is not a robot.
_CODE_ROBOT = (
    b"captcha-delivery.com",
    b"_Incapsula_Resource",
    b"awsWafCookieDomainList",
    b"AwsWafIntegration",
    b"cf_chl_opt",
)
_ENTETES_ROBOT = {"cf-mitigated": "challenge", "x-amzn-waf-action": ""}
_SILENCES = {
    "dns_temporaire": "Le nom du site n'a pas pu être cherché (panne passagère).",
    "delai": "Le site ne répond pas à temps.",
    "connexion": "La connexion au site échoue.",
    "certificat": "Le certificat de sécurité du site n'est pas reconnu.",
    "boucle": "Le lien tourne en rond (redirections sans fin).",
    "adresse": "Le lien renvoie vers une adresse que l'outil n'ouvre pas.",
    "robots": "Le site est en panne (son fichier robots.txt répond par une erreur).",
}


# --- one link ----------------------------------------------------------------


def verifier(url: str, client: Client) -> Resultat:
    """What a link gives today."""
    depart = normaliser(url)
    try:
        if site(depart) in RESOLVEURS:
            return _resolveur(depart, client)
        fin = _lire(depart, client)
    except _Interdit as exc:
        if site(exc.url) != site(depart):
            return _ailleurs(exc.url)
        return Resultat(
            Etat.MAIN,
            "Le site demande aux robots de ne pas ouvrir cette page (robots.txt).",
        )
    except SansReponse as exc:
        return _silence(depart, exc)
    return classer(depart, fin)


def _resolveur(depart: str, client: Client) -> Resultat:
    reponse = client.demander("HEAD", depart)
    if suite(reponse, depart):
        return Resultat(Etat.BON, "Le DOI existe.")
    return classer(depart, _Fin(depart, reponse))


def _lire(depart: str, client: Client) -> _Fin:
    """HEAD first. Then GET when HEAD fails (some sites only answer GET), or to read the
    title of a page."""
    essaye = client.tete_possible(depart)
    if essaye:
        try:
            fin = _suivre("HEAD", depart, client)
        except SansReponse as exc:
            if exc.genre not in ("delai", "connexion"):
                raise
        else:
            if controle_robot(fin.reponse) or fin.reponse.statut == 429:
                return fin
            if _repond(fin.reponse):
                if _est_page(fin.reponse):
                    lue = _suivre("GET", fin.url, client)
                    return replace(lue, definitif=lue.definitif or fin.definitif)
                return fin
    fin = _suivre("GET", depart, client)
    if essaye and _repond(fin.reponse):
        client.refuse_tete(depart)
    return fin


def _suivre(methode: str, url: str, client: Client) -> _Fin:
    """The last address and answer of a link, its redirects followed one request at a time."""
    vues, definitif = {url}, False
    for _ in range(SAUTS_MAX):
        if not client.autorise(url):
            raise _Interdit(url)
        reponse = client.demander(methode, url)
        prochaine = suite(reponse, url)
        if prochaine is None:
            return _Fin(url, reponse, definitif)
        if prochaine in vues:
            break
        vues.add(prochaine)
        definitif = definitif or reponse.statut in (301, 308)
        url = prochaine
    raise SansReponse("boucle", url)


def _silence(depart: str, exc: SansReponse) -> Resultat:
    ailleurs = exc.url and site(exc.url) != site(depart)
    if exc.genre == "dns":
        renvoi = f"Renvoie vers {site(exc.url)}, qui" if ailleurs else "Le site"
        return Resultat(
            Etat.MORT,
            f"{renvoi} n'existe plus (nom introuvable).",
            exc.url if ailleurs else None,
            "dns",
        )
    if ailleurs and exc.genre != "adresse":
        return _ailleurs(exc.url)
    return Resultat(Etat.MUET, _SILENCES[exc.genre], genre="silence")


def _ailleurs(arrivee: str) -> Resultat:
    return Resultat(
        Etat.DEPLACE, f"Renvoie vers un autre site : {site(arrivee)}.", arrivee
    )


def classer(depart: str, fin: _Fin) -> Resultat:
    """The state of a link, from where it ends and what is answered there."""
    arrivee, reponse, statut = fin.url, fin.reponse, fin.reponse.statut
    parti = None if _meme_adresse(depart, arrivee) else arrivee
    if controle_robot(reponse):
        return Resultat(
            Etat.MAIN,
            f"Le site répond par une vérification anti-robot (réponse {statut}).",
            None if site(arrivee) == site(depart) else arrivee,
            "refus",
        )
    if statut in (404, 410):
        return Resultat(Etat.MORT, f"La page n'existe plus (réponse {statut}).", parti)
    if parti and _CONNEXION.search(urlsplit(arrivee).path):
        return Resultat(Etat.MAIN, "Le lien mène à une page de connexion.", parti)
    if site(arrivee) != site(depart):
        # A file handed over by a store, under an address that stays the one to give.
        if not fin.definitif and _repond(reponse) and not _est_page(reponse):
            return Resultat(Etat.BON, "Répond.")
        return _ailleurs(arrivee)
    if statut >= 500 or statut == 408:
        return Resultat(
            Etat.MUET, f"Le site est en panne (réponse {statut}).", genre="silence"
        )
    if not _repond(reponse):
        return Resultat(
            Etat.MAIN,
            f"Le site refuse d'ouvrir la page à l'outil (réponse {statut}).",
            genre="trop" if statut == 429 else "refus",
        )
    if est_accueil(arrivee) and not est_accueil(depart):
        return Resultat(Etat.DEPLACE, "Renvoie vers l'accueil du site.", arrivee)
    if parti and _ADRESSE_ERREUR.search(urlsplit(arrivee).path):
        return Resultat(Etat.SUSPECT, "Renvoie vers une page d'erreur.", arrivee)
    return _d_apres_le_titre(reponse, parti)


def _d_apres_le_titre(reponse: Reponse, parti: str | None) -> Resultat:
    for titre in _titres(reponse):
        mots, cite = _plier(titre), titre[:TITRE_MAX]
        if _TITRE_ABSENT.search(mots):
            return Resultat(
                Etat.SUSPECT, f"La page s'ouvre, mais s'intitule « {cite} ».", parti
            )
        if _TITRE_REPRIS.search(mots):
            return Resultat(
                Etat.SUSPECT,
                f"Le site semble avoir changé de main : « {cite} ».",
                parti,
            )
    return Resultat(Etat.BON, "Répond.", parti)


def controle_robot(reponse: Reponse) -> bool:
    """Whether the answer is a check that the reader is not a robot (or a page put off until
    one has passed it: 202)."""
    for nom, valeur in _ENTETES_ROBOT.items():
        if nom in reponse.entetes and valeur in reponse.entetes[nom].lower():
            return True
    if reponse.statut == 202:
        return True
    if len(reponse.corps) > CONTROLE_MAX:
        return False
    if any(code in reponse.corps for code in _CODE_ROBOT):
        return True
    return any(_TITRE_ROBOT.search(_plier(t)) for t in _titres(reponse))


def est_accueil(url: str) -> bool:
    parts = urlsplit(url)
    return not parts.query and _ACCUEIL.fullmatch(parts.path) is not None


def _meme_adresse(a: str, b: str) -> bool:
    pa, pb = urlsplit(a), urlsplit(b)
    cle_a = (site(a), pa.path.rstrip("/"), pa.query)
    return cle_a == (site(b), pb.path.rstrip("/"), pb.query)


def _repond(reponse: Reponse) -> bool:
    return 200 <= reponse.statut < 300


def _est_page(reponse: Reponse) -> bool:
    nature = reponse.entetes.get("content-type", "")
    return not nature or "html" in nature.lower()


def _titres(reponse: Reponse) -> list[str]:
    """The title and the first heading of a page, as plain text."""
    nature = re.search(r"charset=([\w-]+)", reponse.entetes.get("content-type", ""))
    try:
        texte = reponse.corps.decode(nature.group(1) if nature else "utf-8", "replace")
    except LookupError:
        texte = reponse.corps.decode("utf-8", "replace")
    return [t for balise in ("title", "h1") if (t := _premier(texte, balise))]


def _premier(texte: str, balise: str) -> str | None:
    """The text of the first such element. Bounded: the page may be anything."""
    debut = re.search(rf"<{balise}\b[^>]{{0,500}}>", texte, re.IGNORECASE)
    if not debut:
        return None
    reste = texte[debut.end() : debut.end() + CONTENU_MAX]
    return titre_propre(
        re.split(rf"</{balise}", reste, maxsplit=1, flags=re.IGNORECASE)[0]
    )


def _plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


# --- every link --------------------------------------------------------------


def verifier_tout(
    urls: Iterable[str],
    client: Client,
    suivi: Callable[[str], object] | None = None,
) -> dict[str, Resultat]:
    """Every address once, site after site. Once more at the end, without an answer or put
    off by "too many requests" (429)."""
    demandees = {url: adresse(url) for url in urls}
    adresses = [a for a in dict.fromkeys(demandees.values()) if a]
    resultats = _passe(adresses, client, suivi)
    a_revoir = [u for u, r in resultats.items() if r.genre in A_REVOIR]
    if a_revoir:
        if suivi:
            suivi(f"Second essai : {len(a_revoir)} adresse(s)")
        resultats = {**resultats, **_passe(a_revoir, client, suivi)}
    resultats = _noms_confirmes(resultats, client)
    mal_ecrite = Resultat(Etat.SUSPECT, "Adresse mal écrite.")
    return {u: resultats[a] if a else mal_ecrite for u, a in demandees.items()}


def _passe(
    adresses: list[str], client: Client, suivi: Callable[[str], object] | None
) -> dict[str, Resultat]:
    par_site: dict[str, list[str]] = {}
    for url in adresses:
        par_site.setdefault(site(url), []).append(url)
    resultats: dict[str, Resultat] = {}
    for rang, (nom, groupe) in enumerate(par_site.items(), start=1):
        if suivi:
            suivi(f"[{rang}/{len(par_site)}] {nom} : {len(groupe)} adresse(s)")
        resultats.update(_site(groupe, client))
    return resultats


def _site(groupe: list[str], client: Client) -> dict[str, Resultat]:
    """The links of one site. After a few refusals or silences in a row it is left alone."""
    resultats: dict[str, Resultat] = {}
    de_suite: int = 0
    dernier: Resultat | None = None
    for url in groupe:
        if dernier and (de_suite >= REFUS_MAX or dernier.genre == "trop"):
            resultats[url] = replace(
                dernier,
                constat=f"{dernier.constat} Ce lien n'a pas été ouvert : le site n'a pas "
                "donné les pages précédentes.",
            )
            continue
        resultat = verifier(url, client)
        resultats[url] = resultat
        if resultat.genre == "trop":
            client.ralentir(url)
        # An answer of another site, at the end of a redirect, says nothing of this one.
        if resultat.genre and not resultat.arrivee:
            de_suite, dernier = de_suite + 1, resultat
        else:
            de_suite, dernier = 0, None
    return resultats


def _noms_confirmes(
    resultats: dict[str, Resultat], client: Client
) -> dict[str, Resultat]:
    """A missing name is a dead site only if the name of a site that answered is found now:
    otherwise the network of this computer is down."""
    temoin = next(
        (site(u) for u, r in resultats.items() if r.genre not in ("silence", "dns")),
        None,
    )
    if temoin and client.resoudre(temoin):
        return resultats
    coupe = Resultat(
        Etat.MUET,
        "Nom du site introuvable, mais la connexion de ce poste semble coupée.",
        genre="silence",
    )
    return {url: coupe if r.genre == "dns" else r for url, r in resultats.items()}
