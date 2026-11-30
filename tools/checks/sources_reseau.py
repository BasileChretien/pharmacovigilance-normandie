"""Requests of tools/checks/check_sources.py, politely: one at a time, a pause before each,
a timeout, the project's own agent name, no cookie, no browser agent, no way around a refusal.

A site that asks robots to stay away (robots.txt) is not opened. Redirects are followed by
sources_liens.py, one request each, and never to a private address.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
import urllib.error
import urllib.request
import urllib.robotparser
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

USER_AGENT = "pharmacovigilance-normandie-build"
PAUSE = 1.0  # seconds before each request
PAUSE_LENTE = 5.0  # for a site that answered "too many requests" (429)
PAUSE_MAX = 30.0  # a longer Crawl-delay is not waited for
DELAI = 20.0  # seconds without a word from the site
LECTURE_MAX = 60.0  # seconds to read a page
LU_MAX = 200_000  # bytes read of a page: its title is at the top
SAUTS_ROBOTS = 5

# Errors of getaddrinfo that say "this name does not exist", on Linux and on Windows (11001,
# 11004). Any other one (11002, EAI_AGAIN…) is temporary, and never makes a link dead.
_NOM_ABSENT = {socket.EAI_NONAME, 11001, 11004, getattr(socket, "EAI_NODATA", 11001)}
# Left as they are in an address, on top of letters and digits ("%" is already an escape).
_SURS = "%/:@!$&'()*+,;=~-._"
_PRIVES = (".local", ".localhost", ".lan", ".internal", ".home", ".arpa")


class SansReponse(Exception):
    """No answer. genre: "dns" (the name does not exist), "dns_temporaire", "delai",
    "connexion", "certificat", "boucle", "adresse" (an address this tool never opens),
    "robots" (its robots.txt cannot be read). url: the address that did not answer."""

    def __init__(self, genre: str, url: str = "") -> None:
        super().__init__(genre)
        self.genre = genre
        self.url = url


@dataclass(frozen=True)
class Reponse:
    statut: int
    entetes: Mapping[str, str]  # names in lower case
    corps: bytes = b""


def normaliser(url: str) -> str:
    """The address as it is sent: host in lower case, odd characters escaped, no fragment."""
    parts = urlsplit(url.strip())
    hote = parts.hostname or ""
    try:
        hote = hote.encode("idna").decode("ascii")
    except UnicodeError:
        pass  # left as it is: it will not resolve
    if ":" in hote:
        hote = f"[{hote}]"
    usuel = {"http": 80, "https": 443}.get(parts.scheme.lower())
    port = f":{parts.port}" if parts.port not in (None, usuel) else ""
    return urlunsplit(
        (
            parts.scheme.lower(),
            hote + port,
            quote(parts.path, safe=_SURS) or "/",
            quote(parts.query, safe=_SURS + "?"),
            "",
        )
    )


def adresse(url: str) -> str | None:
    """The address as it is sent, or None when it cannot be read as one."""
    try:
        return normaliser(url)
    except ValueError:
        return None


def site(url: str) -> str:
    """The site of an address: its host without "www."; nothing for what is no address."""
    return hote(url).removeprefix("www.")


def hote(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def suite(reponse: Reponse, url: str) -> str | None:
    """Where the answer redirects to, if it does."""
    cible = reponse.entetes.get("location", "")
    if reponse.statut not in (301, 302, 303, 307, 308) or not cible:
        return None
    # http.client reads headers as Latin-1; sites write them in UTF-8.
    cible = cible.encode("latin-1", "ignore").decode("utf-8", "replace")
    try:
        return adresse(urljoin(url, cible))
    except ValueError:
        return None


def ouvrable(url: str) -> bool:
    """A web address with a public host name: not a file, not an IP address, not a machine
    of the local network (a redirect may point anywhere)."""
    parts = urlsplit(url)
    hote = parts.hostname or ""
    if parts.scheme not in ("http", "https") or "." not in hote:
        return False
    try:
        ipaddress.ip_address(hote)
    except ValueError:
        return not hote.endswith(_PRIVES)
    return False


class _ToutEstReponse(urllib.request.HTTPErrorProcessor):
    """Errors and redirects are answers like the others."""

    def http_response(self, request, response):
        return response

    https_response = http_response


_OUVREUR = urllib.request.build_opener(_ToutEstReponse)
_maintenant = time.monotonic


def requete(methode: str, url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url, method=methode, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}
    )


def _lire(reponse: http.client.HTTPResponse) -> bytes:
    """The beginning of a page, whatever its length and however slowly it comes."""
    fin, morceaux, lus = _maintenant() + LECTURE_MAX, [], 0
    while lus < LU_MAX and _maintenant() < fin:
        morceau = reponse.read1(min(65_536, LU_MAX - lus))
        if not morceau:
            break
        morceaux.append(morceau)
        lus += len(morceau)
    return b"".join(morceaux)


def _genre(exc: BaseException) -> str:
    cause = getattr(exc, "reason", exc)
    if isinstance(cause, socket.gaierror):
        return "dns" if cause.errno in _NOM_ABSENT else "dns_temporaire"
    if isinstance(cause, ssl.SSLCertVerificationError):
        return "certificat"
    return "delai" if isinstance(cause, TimeoutError) else "connexion"


def ouvrir(methode: str, url: str) -> Reponse:
    """One request on the network. SansReponse when nothing comes back."""
    try:
        with _OUVREUR.open(requete(methode, url), timeout=DELAI) as reponse:
            return Reponse(
                reponse.status,
                {nom.lower(): valeur for nom, valeur in reponse.headers.items()},
                _lire(reponse) if methode == "GET" else b"",
            )
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise SansReponse(_genre(exc), url) from exc


class Client:
    """What is known of the sites during a run: their robots.txt, and those that fail HEAD."""

    def __init__(
        self,
        ouvrir: Callable[[str, str], Reponse] = ouvrir,
        dormir: Callable[[float], object] = time.sleep,
    ) -> None:
        self._ouvrir = ouvrir
        self._dormir = dormir
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._sans_tete: set[str] = set()
        self._lents: set[str] = set()

    def demander(self, methode: str, url: str) -> Reponse:
        """One request, after the pause."""
        if not ouvrable(url):
            raise SansReponse("adresse", url)
        self._dormir(self._pause(url))
        try:
            return self._ouvrir(methode, url)
        except SansReponse as exc:
            raise SansReponse(exc.genre, url) from exc

    def autorise(self, url: str) -> bool:
        """Whether the robots.txt of the site lets this tool open the address."""
        if not ouvrable(url):
            raise SansReponse("adresse", url)
        racine = _racine(url)
        if racine not in self._robots:
            try:
                self._robots[racine] = self._lire_robots(racine)
            except SansReponse as exc:
                raise SansReponse(exc.genre, url) from exc  # the page, not robots.txt
        return self._robots[racine].can_fetch(USER_AGENT, url)

    def refuse_tete(self, url: str) -> None:
        """This site fails HEAD and answers GET: HEAD is not tried again."""
        self._sans_tete.add(site(url))

    def tete_possible(self, url: str) -> bool:
        return site(url) not in self._sans_tete

    def ralentir(self, url: str) -> None:
        """This site said "too many requests": the pause before the next ones is longer."""
        self._lents.add(site(url))

    def _pause(self, url: str) -> float:
        regles = self._robots.get(_racine(url))
        demandee = regles.crawl_delay(USER_AGENT) if regles else None
        ordinaire = PAUSE_LENTE if site(url) in self._lents else PAUSE
        return min(max(ordinaire, float(demandee or 0)), PAUSE_MAX)

    def _lire_robots(self, racine: str) -> urllib.robotparser.RobotFileParser:
        """The rules of a site. Missing or refused, they allow everything; in error, the site
        is said not to answer (RFC 9309)."""
        url = f"{racine}/robots.txt"
        reponse = self.demander("GET", url)
        for _ in range(SAUTS_ROBOTS):
            prochaine = suite(reponse, url)
            if prochaine is None:
                break
            url = prochaine
            try:
                reponse = self.demander("GET", url)
            except SansReponse as exc:
                # The host robots.txt has moved to says nothing of this one.
                raise SansReponse("robots", racine) from exc
        if reponse.statut >= 500:
            raise SansReponse("robots", racine)
        lisible = 200 <= reponse.statut < 300
        texte = reponse.corps.decode("utf-8-sig", "replace") if lisible else ""
        regles = urllib.robotparser.RobotFileParser()
        regles.parse(texte.splitlines())
        return regles


def _racine(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"
