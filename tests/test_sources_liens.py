"""Tests for tools/checks/sources_reseau.py and sources_liens.py (docs/controle-sources.md).

No network: every answer is made up, and time does not pass.
"""

import http.client
import io
import socket
import ssl
import time
import urllib.error
import urllib.response
from email.message import Message

import pytest
import sources_liens as sl
import sources_reseau as sr
from sources_liens import Etat

PAGE = b"<html><head><title>ANSM - Les interactions</title></head><body><h1>Interactions</h1>"
INVERSE = chr(0x202E)  # a right-to-left override, invisible
ROBOTS_LIBRES = sr.Reponse(404, {})


def html(corps=PAGE, statut=200, **entetes):
    return sr.Reponse(statut, {"content-type": "text/html", **entetes}, corps)


def pdf():
    return sr.Reponse(200, {"content-type": "application/pdf"})


def vers(adresse, statut=301):
    return sr.Reponse(statut, {"location": adresse})


class Faux:
    """A web that answers from a table; a list gives one answer per call, the last one kept."""

    def __init__(self, table=None, robots=None):
        self.table = {k: v for k, v in (table or {}).items()}
        self.robots = robots or {}
        self.appels = []

    def __call__(self, methode, url):
        self.appels.append((methode, url))
        if url.endswith("/robots.txt"):
            reponse = self.robots.get(sr.site(url), ROBOTS_LIBRES)
        else:
            reponse = self.table.get((methode, url), self.table.get(url))
        if isinstance(reponse, list):
            reponse = reponse.pop(0) if len(reponse) > 1 else reponse[0]
        if isinstance(reponse, Exception):
            raise reponse
        assert reponse is not None, f"unexpected request: {methode} {url}"
        return reponse

    @property
    def pages(self):
        return [a for a in self.appels if not a[1].endswith("/robots.txt")]


def client(table=None, robots=None):
    web = Faux(table, robots)
    pauses = []
    c = sr.Client(ouvrir=web, dormir=pauses.append)
    c.web, c.pauses = web, pauses
    return c


def verifier(url, table=None, **kw):
    return sl.verifier(url, client(table, **kw))


# --- the request itself ------------------------------------------------------


def test_the_user_agent_is_the_project_one_and_never_a_browser_one():
    for methode in ("HEAD", "GET"):
        requete = sr.requete(methode, "https://ansm.sante.fr/a")
        assert requete.get_header("User-agent") == "pharmacovigilance-normandie-build"
        assert requete.get_method() == methode
        assert "mozilla" not in str(requete.header_items()).lower()
        assert {n.lower() for n, _ in requete.header_items()} == {
            "user-agent",
            "accept",
        }


@pytest.mark.parametrize(
    "brut, attendu",
    [
        ("https://a.fr/page#partie", "https://a.fr/page"),
        ("https://a.fr", "https://a.fr/"),
        ("https://a.fr/été et hiver", "https://a.fr/%C3%A9t%C3%A9%20et%20hiver"),
        ("https://a.fr/d%C3%A9j%C3%A0", "https://a.fr/d%C3%A9j%C3%A0"),
        ("https://a.fr/?a=1&b=<x>\"'", "https://a.fr/?a=1&b=%3Cx%3E%22'"),
        ("https://A.FR/Page,12.html", "https://a.fr/Page,12.html"),
        ("https://a.fr:443/x", "https://a.fr/x"),
        ("http://a.fr:80/x", "http://a.fr/x"),
        ("https://a.fr:8443/x", "https://a.fr:8443/x"),
        ("https://santé.fr/", "https://xn--sant-epa.fr/"),
        (
            "https://a.fr/r?redirectTo=%2F%3Fp%3D1",
            "https://a.fr/r?redirectTo=%2F%3Fp%3D1",
        ),
    ],
)
def test_an_address_is_made_safe_to_send_without_its_fragment(brut, attendu):
    assert sr.normaliser(brut) == attendu


def _reponse_urllib(statut, entetes, corps=b""):
    message = Message()
    for nom, valeur in entetes.items():
        message[nom] = valeur
    return urllib.response.addinfourl(
        io.BytesIO(corps), message, "https://a.fr/", statut
    )


class _Ouvreur:
    def __init__(self, resultat):
        self.resultat = resultat

    def open(self, requete, timeout):
        assert timeout == sr.DELAI
        if isinstance(self.resultat, BaseException):
            raise self.resultat
        return self.resultat


def test_an_error_status_is_an_answer_and_a_page_is_read_up_to_a_limit(monkeypatch):
    corps = b"x" * (sr.LU_MAX + 5000)
    monkeypatch.setattr(
        sr, "_OUVREUR", _Ouvreur(_reponse_urllib(404, {"Content-Type": "a/b"}, corps))
    )
    reponse = sr.ouvrir("GET", "https://a.fr/")
    assert (reponse.statut, reponse.entetes["content-type"]) == (404, "a/b")
    assert len(reponse.corps) == sr.LU_MAX


def test_a_page_that_never_ends_is_cut_short(monkeypatch):
    class SansFin(io.BytesIO):
        def read1(self, taille=-1):
            return b"x"

    reponse = _reponse_urllib(200, {})
    reponse.fp = SansFin()
    reponse.read1 = reponse.fp.read1
    horloge = iter(range(0, 10_000, 7))
    monkeypatch.setattr(sr, "_OUVREUR", _Ouvreur(reponse))
    monkeypatch.setattr(sr, "_maintenant", lambda: next(horloge))
    assert 0 < len(sr.ouvrir("GET", "https://a.fr/").corps) < 20


def test_urllib_is_told_not_to_follow_redirects_nor_to_raise_on_errors():
    import urllib.request

    noms = [type(h) for h in sr._OUVREUR.handlers]
    assert not any(issubclass(n, urllib.request.HTTPCookieProcessor) for n in noms)
    traitants = [
        h
        for h in sr._OUVREUR.handlers
        if isinstance(h, urllib.request.HTTPErrorProcessor)
    ]
    reponse = _reponse_urllib(302, {"Location": "https://b.fr/"})
    assert traitants and all(
        h.https_response(None, reponse) is reponse for h in traitants
    )


@pytest.mark.parametrize(
    "erreur, genre",
    [
        (urllib.error.URLError(socket.gaierror(socket.EAI_NONAME, "absent")), "dns"),
        (urllib.error.URLError(socket.gaierror(11001, "absent")), "dns"),
        # "Temporary failure": seen on Windows for has-sante.fr, which exists.
        (
            urllib.error.URLError(socket.gaierror(socket.EAI_AGAIN, "plus tard")),
            "dns_temporaire",
        ),
        (urllib.error.URLError(socket.gaierror(11002, "plus tard")), "dns_temporaire"),
        (urllib.error.URLError(ssl.SSLCertVerificationError("expired")), "certificat"),
        (urllib.error.URLError(TimeoutError("timed out")), "delai"),
        (TimeoutError("timed out"), "delai"),
        (ConnectionResetError("reset"), "connexion"),
        (http.client.RemoteDisconnected("closed"), "connexion"),
        (http.client.BadStatusLine("?"), "connexion"),
        (UnicodeError("label too long"), "connexion"),
    ],
)
def test_a_site_that_does_not_answer_says_why(monkeypatch, erreur, genre):
    monkeypatch.setattr(sr, "_OUVREUR", _Ouvreur(erreur))
    with pytest.raises(sr.SansReponse) as exc:
        sr.ouvrir("HEAD", "https://a.fr/")
    assert exc.value.genre == genre


# --- politeness --------------------------------------------------------------


def test_there_is_a_pause_before_every_request():
    c = client({"https://a.fr/x": pdf(), "https://a.fr/y": pdf()})
    sl.verifier_tout(["https://a.fr/x", "https://a.fr/y"], c)
    assert len(c.pauses) == len(c.web.appels) == 3  # robots.txt once, then two links
    assert all(p >= sr.PAUSE for p in c.pauses)


def test_a_longer_pause_asked_for_by_the_site_is_kept_up_to_a_limit():
    lent = sr.Reponse(200, {}, b"User-agent: *\nCrawl-delay: 10\n")
    c = client({"https://a.fr/x": pdf()}, {"a.fr": lent})
    sl.verifier_tout(["https://a.fr/x"], c)
    assert c.pauses[-1] == 10
    c = client(
        {"https://a.fr/x": pdf()},
        {"a.fr": sr.Reponse(200, {}, b"User-agent: *\nCrawl-delay: 900")},
    )
    sl.verifier_tout(["https://a.fr/x"], c)
    assert c.pauses[-1] == sr.PAUSE_MAX


def test_one_site_at_a_time_and_each_address_once():
    adresses = [
        "https://a.fr/1",
        "https://b.fr/1",
        "https://a.fr/2",
        "https://a.fr/1#p",
    ]
    c = client({u.split("#")[0]: pdf() for u in adresses})
    resultats = sl.verifier_tout(adresses, c)
    assert [sr.site(u) for _, u in c.web.pages] == ["a.fr", "a.fr", "b.fr"]
    assert set(resultats) == set(adresses)


def test_a_site_whose_robots_txt_refuses_is_left_to_the_reader():
    c = client(
        {},
        {
            "lecrat.fr": sr.Reponse(
                200, {}, b"User-agent: *\nUser-agent: GPTBot\nDisallow: /\n"
            )
        },
    )
    r = sl.verifier("https://www.lecrat.fr/15339/", c)
    assert r.etat is Etat.MAIN and "robots.txt" in r.constat
    assert c.web.pages == []


def test_a_robots_txt_that_is_missing_or_refused_allows_the_page():
    refus = b"User-agent: *\nDisallow: /"
    for robots in (
        sr.Reponse(404, {}, refus),
        sr.Reponse(403, {}, refus),
        html(b"<html>a page</html>"),
    ):
        r = verifier(
            "https://a.fr/x", {"https://a.fr/x": pdf()}, robots={"a.fr": robots}
        )
        assert r.etat is Etat.BON


def test_a_robots_txt_in_error_is_read_as_no_answer():
    r = verifier("https://a.fr/x", {}, robots={"a.fr": sr.Reponse(503, {})})
    assert r.etat is Etat.MUET
    r = verifier("https://a.fr/x", {}, robots={"a.fr": sr.SansReponse("delai")})
    assert r.etat is Etat.MUET


def test_the_robots_txt_of_the_site_is_read_where_it_has_moved():
    c = client({"https://a.fr/x": pdf()}, {})
    c.web.robots = {
        "a.fr": [
            vers("https://a.fr/autre/robots.txt"),
            sr.Reponse(200, {}, b"User-agent: *\nDisallow: /"),
        ]
    }
    assert sl.verifier("https://a.fr/x", c).etat is Etat.MAIN


@pytest.mark.parametrize("genre", ["dns", "delai", "connexion"])
def test_a_robots_txt_moved_to_a_site_that_is_silent_says_nothing_of_the_link(genre):
    ailleurs = {"a.fr": vers("https://b.fr/robots.txt"), "b.fr": sr.SansReponse(genre)}
    r = verifier("https://a.fr/x", {"https://a.fr/x": pdf()}, robots=ailleurs)
    assert r.etat is Etat.MUET and r.arrivee is None

    # The same, when only the form without "www." does not exist.
    class SansWww(Faux):
        def __call__(self, methode, url):
            if url.startswith("https://a.fr/"):
                raise sr.SansReponse(genre)
            return super().__call__(methode, url)

    web = SansWww(
        {"https://www.a.fr/x": pdf()}, {"a.fr": vers("https://a.fr/robots.txt")}
    )
    c = sr.Client(ouvrir=web, dormir=lambda s: None)
    assert sl.verifier("https://www.a.fr/x", c).etat is Etat.MUET


@pytest.mark.parametrize("genre", ["dns", "delai"])
def test_the_address_shown_is_the_page_not_the_robots_txt(genre):
    r = verifier(
        "https://a.fr/x",
        {"https://a.fr/x": vers("https://b.fr/y")},
        robots={"b.fr": sr.SansReponse(genre)},
    )
    assert r.arrivee == "https://b.fr/y"
    assert r.etat is (Etat.MORT if genre == "dns" else Etat.DEPLACE)


def test_after_three_refusals_the_site_is_not_asked_again():
    adresses = [f"https://legifrance.gouv.fr/{i}" for i in range(10)]
    c = client({u: sr.Reponse(403, {}) for u in adresses})
    resultats = sl.verifier_tout(adresses, c)
    demandees = {u for _, u in c.web.pages}
    assert len(demandees) == sl.REFUS_MAX == 3
    assert {r.etat for r in resultats.values()} == {Etat.MAIN}
    assert "pas été ouvert" in resultats[adresses[9]].constat


def test_a_site_that_says_too_many_requests_is_left_alone_until_the_end():
    """The EMA answered 429 to one request on 30/11/2026, and all the others after it."""
    adresses = [f"https://a.fr/{i}" for i in range(4)]
    table = {u: pdf() for u in adresses} | {"https://b.fr/x": pdf()}
    table[adresses[0]] = [sr.Reponse(429, {"retry-after": "0"}), pdf()]
    c = client(table)
    resultats = sl.verifier_tout([*adresses, "https://b.fr/x"], c)
    assert {r.etat for r in resultats.values()} == {Etat.BON}
    vus = [sr.site(u) for _, u in c.web.pages]
    assert vus == ["a.fr", "b.fr", "a.fr", "a.fr", "a.fr", "a.fr"]
    assert c.pauses[-1] == sr.PAUSE_LENTE > sr.PAUSE


def test_a_site_that_says_it_twice_is_for_the_reader():
    adresses = [f"https://a.fr/{i}" for i in range(4)]
    c = client({u: sr.Reponse(429, {}) for u in adresses})
    resultats = sl.verifier_tout(adresses, c)
    assert len(c.web.pages) == 2
    assert {r.etat for r in resultats.values()} == {Etat.MAIN}


def test_a_site_left_alone_is_so_with_and_without_www():
    """medicaments/maux-courants/angine-mal-de-gorge.qmd cites www.sante.fr and sante.fr."""
    adresses = [f"https://{w}a.fr/{i}" for i in range(4) for w in ("www.", "")]
    c = client({u: sr.Reponse(429, {}) for u in adresses})
    assert {r.etat for r in sl.verifier_tout(adresses, c).values()} == {Etat.MAIN}
    assert len(c.web.pages) == 2
    c = client({u: sr.Reponse(403, {}) for u in adresses})
    sl.verifier_tout(adresses, c)
    assert len({u for _, u in c.web.pages}) == sl.REFUS_MAX


def test_a_missing_name_says_nothing_of_the_one_with_www():
    table = {f"https://a.fr/{i}": sr.SansReponse("dns") for i in range(4)}
    table |= {"https://www.a.fr/x": pdf(), "https://b.fr/x": pdf()}

    class SansNu(Faux):
        def __call__(self, methode, url):
            if url == "https://a.fr/robots.txt":
                self.appels.append((methode, url))
                raise sr.SansReponse("dns")
            return super().__call__(methode, url)

    c = sr.Client(ouvrir=SansNu(table), dormir=lambda s: None)
    resultats = sl.verifier_tout(list(table), c)
    assert resultats["https://www.a.fr/x"].etat is Etat.BON
    assert resultats["https://a.fr/3"].etat is Etat.MORT


def test_refusals_must_follow_one_another_to_stop():
    adresses = [f"https://a.fr/{i}" for i in range(6)]
    table = {
        u: (pdf() if i % 2 else sr.Reponse(403, {})) for i, u in enumerate(adresses)
    }
    resultats = sl.verifier_tout(adresses, client(table))
    assert [resultats[u].etat for u in adresses] == [Etat.MAIN, Etat.BON] * 3


def test_what_another_site_answers_does_not_stop_this_one():
    for ailleurs in (
        sr.SansReponse("dns"),
        html(b"<title>Just a moment...</title>", 403),
    ):
        table = {f"https://a.fr/{i}": vers(f"https://b.fr/{i}") for i in range(5)}
        table |= {f"https://b.fr/{i}": ailleurs for i in range(5)}
        table["https://a.fr/5"] = pdf()
        resultats = sl.verifier_tout([u for u in table if "a.fr" in u], client(table))
        assert resultats["https://a.fr/5"].etat is Etat.BON
        assert not any("pas été ouvert" in r.constat for r in resultats.values())


# --- HEAD, then GET ----------------------------------------------------------


def test_head_is_enough_for_a_document():
    c = client({("HEAD", "https://a.fr/x.pdf"): pdf()})
    assert sl.verifier("https://a.fr/x.pdf", c).etat is Etat.BON
    assert c.web.pages == [("HEAD", "https://a.fr/x.pdf")]


def test_a_page_is_read_to_know_its_title():
    c = client({"https://a.fr/x": html()})
    assert sl.verifier("https://a.fr/x", c).etat is Etat.BON
    assert [m for m, _ in c.web.pages] == ["HEAD", "GET"]


@pytest.mark.parametrize(
    "tete",
    [
        sr.Reponse(405, {}),
        sr.Reponse(404, {}),
        sr.Reponse(403, {}),
        sr.Reponse(500, {}),
        sr.SansReponse("delai"),
    ],
)
def test_a_failed_head_is_asked_again_with_get_before_saying_anything(tete):
    r = verifier(
        "https://a.fr/x",
        {("HEAD", "https://a.fr/x"): tete, ("GET", "https://a.fr/x"): html()},
    )
    assert r.etat is Etat.BON


def test_a_site_that_fails_head_and_answers_get_is_asked_get_only_afterwards():
    table = {}
    for i in (1, 2):
        table[("HEAD", f"https://a.fr/{i}")] = sr.Reponse(405, {})
        table[("GET", f"https://a.fr/{i}")] = html()
    c = client(table)
    sl.verifier_tout(["https://a.fr/1", "https://a.fr/2"], c)
    assert [m for m, _ in c.web.pages] == ["HEAD", "GET", "GET"]


def test_a_name_that_does_not_exist_is_not_asked_twice():
    c = client(
        {"https://a.fr/x": sr.SansReponse("dns")}, {"a.fr": sr.SansReponse("dns")}
    )
    assert sl.verifier("https://a.fr/x", c).etat is Etat.MORT
    assert len(c.web.appels) == 1


# --- dead --------------------------------------------------------------------


@pytest.mark.parametrize("statut", [404, 410])
def test_a_page_that_is_gone_is_dead(statut):
    r = verifier("https://a.fr/x", {"https://a.fr/x": html(statut=statut)})
    assert r.etat is Etat.MORT and str(statut) in r.constat


def test_a_redirect_to_a_page_that_is_gone_is_dead():
    r = verifier(
        "https://a.fr/x",
        {"https://a.fr/x": vers("/y"), "https://a.fr/y": html(statut=404)},
    )
    assert r.etat is Etat.MORT and r.arrivee == "https://a.fr/y"


def test_a_missing_name_is_dead_only_when_the_network_works():
    table = {"https://disparu.fr/": sr.SansReponse("dns"), "https://a.fr/x": pdf()}
    adresses = list(table)
    vivant = sl.verifier_tout(adresses, client(dict(table)))
    assert vivant["https://disparu.fr/"].etat is Etat.MORT
    # The connection is lost on the way: the site that answered does so no more.
    table["https://a.fr/x"] = [pdf(), sr.SansReponse("dns")]
    coupe = sl.verifier_tout(adresses, client(dict(table)))
    assert coupe["https://disparu.fr/"].etat is Etat.MUET
    assert coupe["https://a.fr/x"].etat is Etat.BON
    seul = sl.verifier_tout(["https://disparu.fr/"], client(dict(table)))
    assert seul["https://disparu.fr/"].etat is Etat.MUET


def test_the_witness_is_an_address_that_answered_and_there_are_several():
    perdu = [pdf(), sr.SansReponse("connexion")]
    table = {
        "https://www.a.fr/x": list(perdu),
        "https://b.fr/x": pdf(),
        "https://disparu.fr/": sr.SansReponse("dns"),
    }
    c = client(dict(table))
    assert sl.verifier_tout(list(table), c)["https://disparu.fr/"].etat is Etat.MORT
    assert c.web.pages[-2:] == [
        ("HEAD", "https://www.a.fr/x"),
        ("HEAD", "https://b.fr/x"),
    ]
    nombreux = {f"https://s{i}.fr/x": list(perdu) for i in range(30)}
    c = client({**nombreux, "https://disparu.fr/": sr.SansReponse("dns")})
    resultats = sl.verifier_tout([*nombreux, "https://disparu.fr/"], c)
    assert resultats["https://disparu.fr/"].etat is Etat.MUET
    assert len(c.web.pages) == 30 + 2 + sl.TEMOINS  # the dead one is tried twice


def test_the_witness_is_asked_the_way_it_answers():
    table = {
        ("HEAD", "https://a.fr/x"): sr.SansReponse("delai"),
        ("GET", "https://a.fr/x"): html(),
        "https://disparu.fr/": sr.SansReponse("dns"),
    }
    r = sl.verifier_tout(["https://a.fr/x", "https://disparu.fr/"], client(table))
    assert r["https://disparu.fr/"].etat is Etat.MORT


def test_a_site_that_refuses_is_no_witness():
    table = {
        "https://a.fr/x": sr.Reponse(403, {}),
        "https://disparu.fr/": sr.SansReponse("dns"),
    }
    c = client(table, {"c.fr": sr.Reponse(200, {}, b"User-agent: *\nDisallow: /")})
    sl.verifier_tout([*table, "https://c.fr/x"], c)
    assert c.web.pages[-1] == ("HEAD", "https://disparu.fr/")


def test_a_temporary_name_failure_is_never_dead():
    r = verifier(
        "https://www.has-sante.fr/x",
        {"https://www.has-sante.fr/x": sr.SansReponse("dns_temporaire")},
    )
    assert r.etat is Etat.MUET


# --- moved -------------------------------------------------------------------


def test_a_link_that_ends_on_another_site_has_moved():
    r = verifier(
        "https://a.fr/x",
        {"https://a.fr/x": vers("https://b.fr/x"), "https://b.fr/x": html()},
    )
    assert (
        r.etat is Etat.DEPLACE and r.arrivee == "https://b.fr/x" and "b.fr" in r.constat
    )


def test_a_moved_link_says_so_even_when_the_new_site_refuses_or_is_silent():
    for arrivee in (sr.Reponse(403, {}), sr.SansReponse("delai")):
        r = verifier(
            "https://a.fr/x",
            {"https://a.fr/x": vers("https://b.fr/x"), "https://b.fr/x": arrivee},
        )
        assert r.etat is Etat.DEPLACE and r.arrivee == "https://b.fr/x"
    c = client(
        {"https://a.fr/x": vers("https://b.fr/x")},
        {"b.fr": sr.Reponse(200, {}, b"User-agent: *\nDisallow: /")},
    )
    assert sl.verifier("https://a.fr/x", c).etat is Etat.DEPLACE
    assert ("GET", "https://b.fr/x") not in c.web.pages


def test_a_file_served_from_storage_by_a_temporary_redirect_is_good():
    """The map outlines of etalab-datasets.geo.data.gouv.fr (30/11/2026)."""
    url, ailleurs = "https://a.fr/x.geojson", "https://stockage.net:443/x.geojson"
    final = "https://stockage.net/x.geojson"
    r = verifier(url, {url: vers(ailleurs, 302), final: pdf()})
    assert r.etat is Etat.BON and r.arrivee is None
    for statut, reponse in ((301, pdf()), (302, html()), (302, sr.Reponse(403, {}))):
        r = verifier(url, {url: vers(ailleurs, statut), final: reponse})
        assert r.etat is Etat.DEPLACE and r.arrivee == final


def test_www_and_https_are_the_same_site():
    table = {
        "http://a.fr/x": vers("https://www.a.fr/x/"),
        "https://www.a.fr/x/": html(),
    }
    r = verifier("http://a.fr/x", table)
    assert r.etat is Etat.BON and r.arrivee is None


@pytest.mark.parametrize(
    "accueil",
    ["/", "/fr", "/fr/", "/index.html", "/accueil", "/en/homepage", "/fr/accueil.html"],
)
def test_a_link_sent_back_to_a_home_page_has_moved(accueil):
    r = verifier(
        "https://a.fr/doc/x",
        {"https://a.fr/doc/x": vers(accueil), f"https://a.fr{accueil}": html()},
    )
    assert r.etat is Etat.DEPLACE and "accueil" in r.constat


def test_a_link_to_a_home_page_may_land_on_a_home_page():
    r = verifier(
        "https://a.fr/",
        {"https://a.fr/": vers("/fr/accueil"), "https://a.fr/fr/accueil": html()},
    )
    assert r.etat is Etat.BON


def test_another_address_on_the_same_site_is_good_and_noted():
    r = verifier(
        "https://a.fr/x", {"https://a.fr/x": vers("/y"), "https://a.fr/y": html()}
    )
    assert r.etat is Etat.BON and r.arrivee == "https://a.fr/y"


def test_a_doi_is_asked_to_the_resolver_only():
    url = "https://doi.org/10.1000/x"
    c = client({url: vers("https://editeur.com/x", 302)})
    assert sl.verifier(url, c).etat is Etat.BON
    assert c.web.pages == [("HEAD", url)]
    assert verifier(url, {url: html(statut=404)}).etat is Etat.MORT


@pytest.mark.parametrize(
    "forme", ["https://dx.doi.org/", "http://doi.org/", "https://www.doi.org/"]
)
def test_an_old_form_of_a_doi_is_followed_to_the_resolver(forme):
    url, neuf = f"{forme}10.1000/x", "https://doi.org/10.1000/x"
    assert verifier(url, {url: vers(neuf), neuf: html(statut=404)}).etat is Etat.MORT
    for genre in ("delai", "connexion", "dns_temporaire", "dns"):
        r = verifier(url, {url: vers(neuf), neuf: sr.SansReponse(genre)})
        assert r.etat is Etat.MUET and r.arrivee is None
    r = verifier(url, {url: vers(neuf), neuf: vers(neuf)})
    assert r.etat is Etat.MUET and r.arrivee is None
    c = client({url: vers(neuf), neuf: vers("https://editeur.com/x", 302)})
    assert sl.verifier(url, c).etat is Etat.BON
    assert {sr.site(u) for _, u in c.web.pages} <= {"dx.doi.org", "doi.org"}
    assert (
        verifier(
            url,
            {url: vers(url.replace("/x", "/y")), url.replace("/x", "/y"): vers(url)},
        ).etat
        is Etat.MUET
    )


# --- not verifiable ----------------------------------------------------------


@pytest.mark.parametrize("statut", [401, 403, 407, 429, 451])
def test_a_refusal_is_checked_by_hand_never_dead(statut):
    r = verifier("https://a.fr/x", {"https://a.fr/x": html(statut=statut)})
    assert r.etat is Etat.MAIN and str(statut) in r.constat


@pytest.mark.parametrize(
    "controle",
    [
        html(b"<title>Just a moment...</title>", 403),
        html(b"<title>Just a moment...</title>", 503),
        html(PAGE, 404, **{"cf-mitigated": "challenge"}),
        html(b"", 202, **{"x-amzn-waf-action": "challenge"}),
        html(b"", 202),  # EUR-Lex
        html(b"<html><script>window.awsWafCookieDomainList = [];</script></html>", 202),
        html(
            b"<title>ameli.fr</title><script src='https://geo.captcha-delivery.com/c.js'></script>"
        ),
        html(b"<html><iframe src='/_Incapsula_Resource?x=1'></iframe></html>"),
        html("<title>Vérification de sécurité</title>".encode()),
        html(b"<title>Making sure you&#39;re not a bot!</title>"),
        html("<title>Êtes-vous un robot ?</title>".encode()),
    ],
)
def test_an_anti_robot_check_is_for_the_reader_whatever_its_status(controle):
    r = verifier("https://www.ameli.fr/x", {"https://www.ameli.fr/x": controle})
    assert r.etat is Etat.MAIN and "robot" in r.constat


def test_a_challenge_seen_on_head_is_not_asked_again():
    c = client(
        {("HEAD", "https://a.fr/x"): sr.Reponse(403, {"cf-mitigated": "challenge"})}
    )
    assert sl.verifier("https://a.fr/x", c).etat is Etat.MAIN
    assert len(c.web.pages) == 1


def test_a_contact_form_with_a_captcha_is_not_an_anti_robot_check():
    corps = (
        PAGE
        + b"<script src='https://www.google.com/recaptcha/api.js'></script>"
        + b"mot " * 3000
    )
    corps += b"<script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script>"
    assert verifier("https://a.fr/x", {"https://a.fr/x": html(corps)}).etat is Etat.BON


def test_a_long_page_about_robots_is_not_an_anti_robot_check():
    corps = b"<title>Le captcha, pas un robot ?</title>" + b"mot " * 10_000
    r = verifier("https://a.fr/x", {"https://a.fr/x": html(corps)})
    assert r.etat is Etat.BON


def test_a_word_of_an_address_is_not_a_login_page():
    """https://www.sante.fr/node/1488679 (30/11/2026)."""
    arrivee = "https://www.sante.fr/normandie-numeros-utiles-en-cas-durgence"
    for cible in (
        arrivee,
        "https://www.sante.fr/panne-de-connexion",
        "https://www.sante.fr/declarer-une-erreur-medicamenteuse",
        "https://www.sante.fr/erreurs-medicamenteuses/guide",
        "https://www.sante.fr/erreur/medicamenteuse",
        "https://www.sante.fr/cas/valproate",
        "https://www.sante.fr/decret-2011-404",
        "https://www.sante.fr/rm",
    ):
        table = {"https://www.sante.fr/node/1": vers(cible), cible: html()}
        assert verifier("https://www.sante.fr/node/1", table).etat is Etat.BON


def test_a_login_page_is_for_the_reader():
    r = verifier(
        "https://a.fr/cours/12",
        {
            "https://a.fr/cours/12": vers("/login?next=12"),
            "https://a.fr/login?next=12": html(),
        },
    )
    assert r.etat is Etat.MAIN and "connexion" in r.constat


@pytest.mark.parametrize("statut", [500, 502, 503, 504])
def test_a_site_in_error_is_silent_not_dead(statut):
    assert (
        verifier("https://a.fr/x", {"https://a.fr/x": sr.Reponse(statut, {})}).etat
        is Etat.MUET
    )


@pytest.mark.parametrize("genre", ["delai", "connexion", "certificat"])
def test_no_answer_is_silent_not_dead(genre):
    assert (
        verifier("https://a.fr/x", {"https://a.fr/x": sr.SansReponse(genre)}).etat
        is Etat.MUET
    )


def test_redirects_that_never_end_are_silent():
    boucle = {"https://a.fr/x": vers("/y"), "https://a.fr/y": vers("/x")}
    assert verifier("https://a.fr/x", boucle).etat is Etat.MUET
    c = client(boucle)
    sl.verifier("https://a.fr/x", c)
    assert len(c.web.pages) == 2  # each address once
    longue = {f"https://a.fr/{i}": vers(f"/{i + 1}") for i in range(20)}
    assert verifier("https://a.fr/0", longue).etat is Etat.MUET


@pytest.mark.parametrize(
    "cible",
    [
        "file:///etc/passwd",
        "ftp://a.fr/x",
        "http://127.0.0.1/x",
        "http://localhost/x",
        "http://[::1]/",
        "http://routeur/x",
        "http://poste.local/",
    ],
)
def test_a_redirect_to_a_private_or_odd_address_is_never_opened(cible):
    c = client({"https://a.fr/x": vers(cible)})
    assert sl.verifier("https://a.fr/x", c).etat is Etat.MUET
    assert {sr.site(u) for _, u in c.web.appels} == {"a.fr"}


def test_a_silent_site_is_tried_again_once_at_the_end():
    table = {
        "https://a.fr/x": [sr.SansReponse("delai"), sr.SansReponse("delai"), pdf()],
        "https://b.fr/x": pdf(),
    }
    c = client(table)
    assert (
        sl.verifier_tout(["https://a.fr/x", "https://b.fr/x"], c)["https://a.fr/x"].etat
        is Etat.BON
    )
    assert [sr.site(u) for _, u in c.web.pages] == ["a.fr", "a.fr", "b.fr", "a.fr"]


def test_a_silent_site_is_not_asked_for_all_its_pages():
    adresses = [f"https://a.fr/{i}" for i in range(10)]
    c = client({u: sr.SansReponse("delai") for u in adresses})
    resultats = sl.verifier_tout(adresses, c)
    assert {r.etat for r in resultats.values()} == {Etat.MUET}
    assert len({u for _, u in c.web.pages}) == 3


# --- answers, but looks wrong ------------------------------------------------


@pytest.mark.parametrize(
    "titre",
    [
        "Page introuvable - ANSM",
        "Erreur 404",
        "404 Not Found",
        "Page non trouvée",
        "Cette page n'existe plus",
        "Page not found | EMA",
        "Cette page est introuvable",
        "La page demandée n'a pas été trouvée",
        "La page demandée n’a pas pu être trouvée",
        "La page que vous recherchez n'existe pas",
        "La page à laquelle vous tentez d'accéder n’existe plus",
        "Désolé, cette page n'est plus disponible",
        "Cette page a été supprimée",
        "Document non trouvé",
        "Le contenu demandé est introuvable",
        "Nous n'avons pas trouvé cette page",
        "The page you are looking for doesn't exist",
        "The page you requested could not be found",
        "Sorry, we can't find that page",
        "404",
        "410 Gone",
        "CHU de Caen - 404",
        "Error 404",
        "Oups ! Erreur n° 404",
        "404 | Haute Autorité de santé",
        "404 - CHU de Caen",
        "404 Introuvable",
        "Error404",
        "Erreur404",
        "HTTP404 - CHU",
        "Erreur. 404",
        "CHU Montréal. 404",
        "Covid-19 - 404",
        "Congrès 2026 - 404",
        "410 - Page supprimée",
        "410 Error",
        "Page (404)",
        "CHU de Caen : 404 page",
        "Article introuvable",
        "Articles introuvables",
        "Fiche non trouvée",
        "Documents introuvables",
        "Ressource non disponible",
    ],
)
def test_a_missing_page_served_as_a_good_one_is_to_be_looked_at(titre):
    r = verifier(
        "https://a.fr/x", {"https://a.fr/x": html(f"<title>{titre}</title>".encode())}
    )
    assert r.etat is Etat.SUSPECT and titre[:12] in r.constat


@pytest.mark.parametrize(
    "titre",
    [
        "Casino en ligne France 2026",
        "sitegpr.com is for sale",
        "Situs slot gacor",
        "Situs Judi Slot Terpercaya",
        "Slot Dana 5000",
        "Best slots 2026",
        "Ce nom de domaine est à vendre",
        "For sale: sitegpr.com",
        "À vendre : nom de domaine",
        "Site à vendre",
        "sitegpr.com est à vendre",
        "sitegpr.com à vendre",
        "Anytime slots online",
        "example.health is for sale",
        "Sports betting",
        "Judi bola online",
    ],
)
def test_a_site_taken_over_is_to_be_looked_at(titre):
    """sitegpr.com answers on its own address, and hosts an online casino (docs/STATUS.md)."""
    corps = f"<title>{titre}</title>".encode()
    r = verifier("https://sitegpr.com/fr/", {"https://sitegpr.com/fr/": html(corps)})
    assert r.etat is Etat.SUSPECT


@pytest.mark.parametrize("balise", ["<h1>404</h1>", "<h1><span>404</span></h1>"])
def test_a_heading_that_is_only_a_number_is_read(balise):
    corps = f"<title>CHU</title>{balise}".encode()
    r = verifier("https://a.fr/x", {"https://a.fr/x": html(corps)})
    assert r.etat is Etat.SUSPECT and "404" in r.constat


def test_a_heading_tells_when_the_title_does_not():
    corps = b"<title>CHU</title><h1 class='a'>Page <b>introuvable</b></h1>"
    assert (
        verifier("https://a.fr/x", {"https://a.fr/x": html(corps)}).etat is Etat.SUSPECT
    )


def test_the_title_of_another_site_is_plain_text_and_short():
    corps = (
        "<title>Page introuvable &lt;script&gt;alert(1)&lt;/script&gt; "
        + INVERSE
        + "x" * 900
        + "</title>"
    ).encode()
    r = verifier("https://a.fr/x", {"https://a.fr/x": html(corps)})
    assert "<" not in r.constat and INVERSE not in r.constat and len(r.constat) < 260


@pytest.mark.parametrize(
    "cible",
    [
        "/erreur-404",
        "/404",
        "/fr/404.html",
        "/erreur",
        "/error.aspx",
        "/page-not-found/",
        "/page_introuvable",
        "/notfound",
        "/404-page-not-found",
        "/page-erreur",
        "/page-d-erreur-404",
        "/http-404",
        "/errors/404",
        "/erreur-404-page-introuvable",
    ],
)
def test_an_error_address_is_to_be_looked_at(cible):
    table = {"https://a.fr/doc/x": vers(cible), f"https://a.fr{cible}": html()}
    assert verifier("https://a.fr/doc/x", table).etat is Etat.SUSPECT


@pytest.mark.parametrize(
    "titre",
    [
        "Arrêté du 4 avril, article 4040",
        "Joueurs Info Service",
        "Décision n° 1404",
        "Médicament introuvable en pharmacie : que faire ?",
        "Article : médicaments introuvables, les ruptures de stock",
        "Page patient : un médicament qui a été retiré du marché",
        "Document d'information sur un médicament non disponible",
        "Fiche de bon usage : ce médicament n'est plus disponible en France",
        "No evidence found for this indication",
    ],
)
def test_an_ordinary_title_that_holds_a_number_or_a_word_is_good(titre):
    r = verifier(
        "https://a.fr/x", {"https://a.fr/x": html(f"<title>{titre}</title>".encode())}
    )
    assert r.etat is Etat.BON


@pytest.mark.parametrize(
    "titre",
    [
        "Casinos et jeux d'argent : se faire interdire",
        "Pharmacies autorisées à vendre en ligne",
        "Décret n° 2011-404",
        "Time slots for the PRAC meeting",
    ],
)
def test_a_doubt_has_no_exception_and_says_nothing_but_the_title(titre):
    corps = f"<title>{titre}</title>".encode()
    r = verifier("https://a.fr/x", {"https://a.fr/x": html(corps)})
    assert r.etat is Etat.SUSPECT and r.constat == f"Titre à regarder : « {titre} »."


def test_progress_is_told_site_by_site():
    vu = []
    sl.verifier_tout(
        ["https://a.fr/1", "https://b.fr/1"],
        client({"https://a.fr/1": pdf(), "https://b.fr/1": pdf()}),
        vu.append,
    )
    assert len(vu) == 2 and "a.fr" in vu[0]


def test_an_address_that_is_not_one_is_said_and_stops_nothing():
    adresses = ["https://[mal/x", "https://a.fr:99999/", "https://a.fr/x"]
    resultats = sl.verifier_tout(adresses, client({"https://a.fr/x": pdf()}))
    assert [resultats[u].etat for u in adresses] == [
        Etat.SUSPECT,
        Etat.SUSPECT,
        Etat.BON,
    ]


@pytest.mark.parametrize("morceau", [b"<title>", b"<title", b"<h1", b"<title x='"])
def test_a_page_made_to_be_slow_is_read_fast(morceau):
    debut = time.perf_counter()
    verifier("https://a.fr/x", {"https://a.fr/x": html(morceau * 30_000)})
    assert time.perf_counter() - debut < 5
