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
    hote,
    normaliser,
    site,
    suite,
)

SAUTS_MAX = 6  # redirects followed
A_REVOIR = ("silence", "dns", "trop")  # asked again at the end of the run
TEMOINS = 5  # sites asked again, at most, to tell that the network works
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
    r"/(?:(?:fr|en|de|es|it|nl|pt)(?:[-_][a-z]{2})?/?)?"
    r"(?:(?:index|accueil|home|homepage|default)(?:\.[a-z]{2,5})?/?)?",
    re.IGNORECASE,
)
# A whole step of the path: "en-cas-durgence" is not a login page.
_CONNEXION = re.compile(
    r"/(?:login|logon|signin|sign-in|connexion|sso|auth|authentification)"
    r"(?:\.[a-z]{2,5})?(?:/|$)",
    re.IGNORECASE,
)
# The last step of the path: "/declarer-une-erreur-medicamenteuse" is a page like another.
_ADRESSE_ERREUR = re.compile(
    r"/(?:(?:[\w-]*[a-z][-_])?404(?:[-_][\w-]*)?"
    r"|(?:page[-_]?)?(?:d[-_]?)?(?:erreurs?|errors?)(?:[-_]?(?:404|page)[\w-]*)?"
    r"|(?:page[-_]?)?not[-_]?found[\w-]*"
    r"|page[-_]?(?:404|introuvable|non[-_]trouvee)[\w-]*)(?:\.[a-z]{2,5})?/?$",
    re.IGNORECASE,
)
# Words of a title or a first heading, without accents, in lower case.
_TITRE_ROBOT = re.compile(
    r"just a moment|attention required|verification de securite|security check"
    r"|bot verification|not a (?:ro)?bot|pas un robot|etes-vous un robot"
    r"|are you (?:a )?(?:robot|human)|you are human|access denied|acces refuse|\bcaptcha\b"
)
# A doubt is enough: the report quotes the title, and says nothing more of the page. Only
# what is sure to be a text of this site is left out (the number of a decree, pharmacies
# allowed to sell).
_ABSENT = (
    r"(?:introuvables?|inexistante?s?|indisponibles?|non (?:trouvee?s?|disponibles?)"
    r"|n'existe (?:pas|plus)|n'a pas (?:pu etre|ete) trouvee?"
    r"|n'est (?:pas|plus) (?:disponible|accessible|en ligne)"
    r"|a ete (?:supprimee|retiree|deplacee)"
    r"|not found|(?:cannot|can't|could not|couldn't) be found"
    r"|does(?: not|n't) exist|no longer (?:exists|available)|not available)\b"
)
_TITRE_ABSENT = re.compile(
    # "La page que vous recherchez n'existe pas": the page itself, in one sentence.
    rf"\bpage\b[^.:;!?|–—]{{0,80}}?\b{_ABSENT}"
    # "Document non trouvé": the words must touch ("un médicament introuvable" is a subject).
    r"|\b(?:document|contenu|ressource|article|fiche|fichier|content|file|resource)s?"
    rf"(?: demandee?s?| requested)?(?: est| sont| is)? {_ABSENT}"
    r"|\bnot found\b|\bpas trouve (?:la|cette) page\b"
    r"|\b(?:can't|cannot|couldn't|could not) find (?:the|that|this) page\b"
    # Not "Décret n° 2011-404", "Règlement n° 404/2011" nor "art. R. 404-1".
    r"|(?<!\d-)(?<!\d - )(?<!\d)(?<!r\. )(?<!l\. )(?<!d\. )\b404\b(?![/-]\d)"
    r"|^\W*410(?:\W*$|\W+gone\b)"
)
_TITRE_REPRIS = re.compile(
    r"\bcasinos?\b|\bgacor\b|\btogel\b|\bjudi\b|\bbetting\b|\bfor sale\b"
    r"|(?<!time )\bslots?\b|\bhugedomains\b|\bdomain (?:has )?expired\b"
    r"|\bdomaine expire\b|^\W*a vendre\b|\b(?:domaine?|site)\b.*\ba vendre\b"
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
    "robots": "Le fichier robots.txt du site ne peut pas être lu : lien pas ouvert.",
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
    """A DOI exists when the resolver sends it somewhere else than to itself."""
    url = depart
    for _ in range(SAUTS_MAX):
        try:
            reponse = client.demander("HEAD", url)
        except SansReponse as exc:
            raise SansReponse(exc.genre, depart) from exc  # still the resolver
        prochaine = suite(reponse, url)
        if prochaine is None:
            return classer(url, _Fin(url, reponse))
        if site(prochaine) not in RESOLVEURS:
            return Resultat(Etat.BON, "Le DOI existe.")
        url = prochaine
    raise SansReponse("boucle", url)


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
            f"Le site refuse l'outil, ou vérifie qu'il n'est pas un robot (réponse {statut}).",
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
        return Resultat(Etat.SUSPECT, "Renvoie vers une adresse à regarder.", arrivee)
    return _d_apres_le_titre(reponse, parti)


def _d_apres_le_titre(reponse: Reponse, parti: str | None) -> Resultat:
    for titre in _titres(reponse):
        mots = _plier(titre)
        if _TITRE_ABSENT.search(mots) or _TITRE_REPRIS.search(mots):
            cite = titre[:TITRE_MAX]
            return Resultat(Etat.SUSPECT, f"Titre à regarder : « {cite} ».", parti)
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
    brut = re.split(rf"</{balise}", reste, maxsplit=1, flags=re.IGNORECASE)[0]
    # titre_propre gives nothing for a title without a letter: "404".
    chiffres = re.sub(r"<[^<>]{0,200}>", "", brut).strip()
    return titre_propre(brut) or (chiffres if chiffres in ("404", "410") else None)


def _plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte.lower().replace("’", "'"))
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
    for rang, url in enumerate(groupe):
        # "a.fr" may not exist, or not answer, when "www.a.fr" does.
        autre = rang and hote(url) != hote(groupe[rang - 1])
        if dernier and autre and dernier.genre in ("dns", "silence"):
            de_suite, dernier = 0, None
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
    """A missing name is a dead site only if a site that answered still does: otherwise the
    network of this computer is down. A request, not the search of a name: the system may
    remember the name."""
    if not any(r.genre == "dns" for r in resultats.values()):
        return resultats
    temoins: dict[
        str, str
    ] = {}  # one address of each host that answered without refusing
    for url, r in resultats.items():
        if r.etat not in (Etat.MAIN, Etat.MUET) and r.genre != "dns":
            temoins.setdefault(hote(url), url)
    if any(_repond_encore(url, client) for url in list(temoins.values())[:TEMOINS]):
        return resultats
    coupe = Resultat(
        Etat.MUET,
        "Nom du site introuvable, mais la connexion de ce poste semble coupée.",
        genre="silence",
    )
    return {url: coupe if r.genre == "dns" else r for url, r in resultats.items()}


def _repond_encore(url: str, client: Client) -> bool:
    try:
        client.demander("HEAD" if client.tete_possible(url) else "GET", url)
    except SansReponse:
        return False
    return True
