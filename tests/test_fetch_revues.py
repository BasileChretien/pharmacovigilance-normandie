"""Tests for tools/build/fetch_revues.py (articles of the pharmacovigilance journals)."""

import copy
import datetime as dt
import http.client
import json
import urllib.error
import urllib.request

import fetch_revues as fr
import pytest

AUJOURD_HUI = dt.date(2026, 11, 30)


def config(**autres):
    base = {
        "approuvee_par": None,
        "approuvee_le": None,
        "jours": 30,
        "maximum": 25,
        "revues": [
            {
                "id": "pds",
                "nom": "Pharmacoepidemiology and Drug Safety",
                "editeur": "Wiley",
                "issn": "1099-1557",
                "langue": "en",
                "rss": "https://onlinelibrary.wiley.com/feed/10991557/most-recent",
            },
            {
                "id": "therapies",
                "nom": "Therapies",
                "editeur": "Elsevier",
                "issn": "0040-5957",
                "langue": None,
                "rss": None,
            },
        ],
        "titres_ecartes": ["Issue Information", "Thanks to reviewers", "In Memoriam*"],
        "non_suivies": [],
    }
    return {**base, **autres}


def oeuvre(doi, titre="A study of something", cree="2026-11-20", **autres):
    return {
        "DOI": doi,
        "title": [titre],
        "type": "journal-article",
        "created": {"date-time": cree + "T01:02:03Z"},
        "published": {"date-parts": [[2026, 11]]},
        "author": [{"family": "Doe", "given": "Jane"}],
        **autres,
    }


def crossref(*oeuvres):
    return json.dumps(
        {"message": {"total-results": len(oeuvres), "items": list(oeuvres)}}
    )


def reseau(pages):
    """A fetch that answers from a dict: journal ISSN or feed address -> text or error."""
    vus = []

    def fetch(url):
        vus.append(url)
        for cle, page in pages.items():
            if cle in url:
                if isinstance(page, Exception):
                    raise page
                return page
        raise OSError("adresse inconnue")

    fetch.vus = vus
    return fetch


def relever(pages, precedent=None, conf=None, aujourd_hui=AUJOURD_HUI):
    return fr.releve(conf or config(), precedent or {}, reseau(pages), aujourd_hui)


def bloc(data, ident):
    return next(r for r in data["revues"] if r["id"] == ident)


DEUX_OK = {
    "1099-1557": crossref(oeuvre("10.1002/pds.70536")),
    "0040-5957": crossref(oeuvre("10.1016/j.therap.2026.11.006")),
}


# --- Crossref ----------------------------------------------------------------


def test_an_article_keeps_its_title_date_doi_and_language_and_nothing_else():
    data, erreurs = relever(DEUX_OK)
    assert erreurs == []
    assert bloc(data, "pds")["articles"] == [
        {
            "doi": "10.1002/pds.70536",
            "titre": "A study of something",
            "date": "2026-11-20",
            "langue": "en",
            "nature": None,
            "etat": None,
        }
    ]
    assert "Doe" not in json.dumps(data)  # no author is stored
    pds = bloc(data, "pds")
    assert pds["origine"] == "crossref"
    assert pds["releve_le"] == "2026-11-30"
    assert pds["depuis"] == "2026-10-31"
    assert pds["total"] == 1 and pds["echec_le"] is None


def test_only_crossref_is_asked_when_it_answers_and_without_any_email():
    fetch = reseau(DEUX_OK)
    fr.releve(config(), {}, fetch, AUJOURD_HUI)
    assert len(fetch.vus) == 2
    for url in fetch.vus:
        assert url.startswith("https://api.crossref.org/journals/")
        assert "mailto" not in url and "@" not in url and "%40" not in url


@pytest.mark.parametrize(
    "ecarte",
    [
        oeuvre("10.1002/pds.1", author=[]),  # a table of contents has no author
        oeuvre("10.1002/pds.1", titre="Issue Information"),
        oeuvre("10.1002/pds.1", titre="ISSUE INFORMATION – Editorial Board"),
        oeuvre("10.1002/pds.1", titre="In Memoriam Somebody"),
        oeuvre("10.1002/pds.1", titre=" "),
        oeuvre("10.1002/pds.1", title=[]),
        oeuvre("10.1002/pds.1", title=None),
        oeuvre("javascript:alert(1)"),
        oeuvre("10.1002/pds.1", type="journal-issue"),
        oeuvre("10.1002/pds.1", cree="2026-10-01"),  # before the window
        oeuvre("10.1002/pds.1", created={"date-time": "hier"}),
        oeuvre("10.1002/pds.1", created=None),
        # A backfile: an old article whose DOI was registered this month.
        oeuvre("10.1002/pds.1", published={"date-parts": [[1998, 3]]}),
        "pas un objet",
    ],
)
def test_what_is_not_a_recent_article_is_left_out(ecarte):
    pages = {**DEUX_OK, "1099-1557": crossref(ecarte, oeuvre("10.1002/pds.70536"))}
    data, erreurs = relever(pages)
    assert erreurs == []
    assert [a["doi"] for a in bloc(data, "pds")["articles"]] == ["10.1002/pds.70536"]


def test_a_title_that_only_starts_like_a_left_out_one_is_kept():
    pages = {
        **DEUX_OK,
        "1099-1557": crossref(
            oeuvre("10.1002/a", titre="Issue information needs of patients: a survey"),
            oeuvre("10.1002/b", titre="Issue Information: Cover"),
            oeuvre("10.1002/c", titre="(Re)starting clozapine: a cohort study"),
        ),
    }
    data, _ = relever(pages)
    vus = {a["doi"] for a in bloc(data, "pds")["articles"]}
    assert vus == {"10.1002/a", "10.1002/c"}


def test_the_date_is_the_online_date_else_the_doi_registration():
    en_ligne = {"published-online": {"date-parts": [[2026, 11, 18]]}}
    a_venir = {"published-online": {"date-parts": [[2026, 12, 4]]}}
    mois_seul = {"published-online": {"date-parts": [[2026, 11]]}}
    pages = {
        **DEUX_OK,
        "1099-1557": crossref(
            oeuvre("10.1002/a", cree="2026-11-19", **en_ligne),
            oeuvre("10.1002/b", cree="2026-11-27", **a_venir),
            oeuvre("10.1002/c", cree="2026-11-21", **mois_seul),
        ),
    }
    data, _ = relever(pages)
    dates = {a["doi"]: a["date"] for a in bloc(data, "pds")["articles"]}
    assert dates == {
        "10.1002/a": "2026-11-18",
        "10.1002/b": "2026-11-27",
        "10.1002/c": "2026-11-21",
    }


def test_the_latest_come_first_once_each_and_the_list_is_capped_openly():
    oeuvres = [
        oeuvre(
            f"10.1002/pds.{i}", titre=f"Study {chr(65 + i)}", cree=f"2026-11-{i + 1:02}"
        )
        for i in range(9)
    ]
    pages = {**DEUX_OK, "1099-1557": crossref(*oeuvres, oeuvres[3])}
    data, _ = relever(pages, conf=config(maximum=5))
    pds = bloc(data, "pds")
    assert [a["date"] for a in pds["articles"]] == [
        f"2026-11-{j:02}" for j in (9, 8, 7, 6, 5)
    ]
    assert pds["total"] == 9


def test_markup_in_a_title_becomes_text():
    titre = "Risk of\n <i>C. difficile</i>\n infection &amp; <script>alert(1)</script>"
    pages = {**DEUX_OK, "1099-1557": crossref(oeuvre("10.1002/a", titre=titre))}
    data, _ = relever(pages)
    assert (
        bloc(data, "pds")["articles"][0]["titre"]
        == "Risk of C. difficile infection & alert(1)"
    )


def test_notices_are_kept_and_marked_even_without_an_author():
    pages = {
        **DEUX_OK,
        "1099-1557": crossref(
            oeuvre(
                "10.1002/retr",
                titre="Retraction Note: Some study",
                author=[],
                **{"update-to": [{"type": "retraction", "DOI": "10.1002/old"}]},
            ),
            oeuvre(
                "10.1002/corr",
                titre="Correction to “Some study”",
                author=None,
                **{"update-to": [{"type": "correction", "DOI": "10.1002/old"}]},
            ),
            oeuvre(
                "10.1002/retire",
                **{"updated-by": [{"type": "retraction", "DOI": "10.1002/x"}]},
            ),
            oeuvre("10.1002/titre", titre="RETRACTED: Some study", author=[]),
            # Damaged metadata must not hide the article.
            oeuvre("10.1002/bizarre", **{"update-to": "x", "updated-by": [3, {}]}),
        ),
    }
    data, _ = relever(pages)
    vus = {a["doi"]: (a["nature"], a["etat"]) for a in bloc(data, "pds")["articles"]}
    assert vus["10.1002/retr"] == ("retractation", None)
    assert vus["10.1002/corr"] == ("correction", None)
    assert vus["10.1002/retire"] == (None, "retracte")
    assert vus["10.1002/titre"] == (None, "retracte")
    assert vus["10.1002/bizarre"] == (None, None)


def test_the_language_is_fixed_by_the_list_or_read_from_the_title():
    pages = {
        **DEUX_OK,
        "0040-5957": crossref(
            oeuvre(
                "10.1016/a",
                titre="Vers une meilleure utilisation des données",
            ),
            oeuvre("10.1016/b", titre="Onset of vitiligo during treatment"),
            oeuvre("10.1016/c", titre="Éditorial"),
        ),
    }
    data, _ = relever(pages)
    assert {a["doi"]: a["langue"] for a in bloc(data, "therapies")["articles"]} == {
        "10.1016/a": "fr",
        "10.1016/b": "en",
        "10.1016/c": None,
    }


def test_a_record_that_updates_itself_is_the_article_not_a_notice():
    # Crossref allows a correction or a retraction made in place (its own DOI).
    pages = {
        **DEUX_OK,
        "1099-1557": crossref(
            oeuvre(
                "10.1002/a",
                **{"update-to": [{"type": "retraction", "DOI": "10.1002/A"}]},
            ),
            oeuvre(
                "10.1002/b",
                **{
                    "update-to": [
                        {"type": "correction", "DOI": "10.1002/b"},
                        {"type": "retraction", "DOI": "10.1002/old"},
                    ]
                },
            ),
        ),
    }
    data, _ = relever(pages)
    vus = {a["doi"]: (a["nature"], a["etat"]) for a in bloc(data, "pds")["articles"]}
    assert vus["10.1002/a"] == (None, "retracte")
    assert vus["10.1002/b"] == ("retractation", "corrige")


def test_every_article_shown_is_dated_within_the_days_announced():
    pages = {
        **DEUX_OK,
        "1099-1557": crossref(
            # Registered in the window, online the day before: shown last week.
            oeuvre(
                "10.1002/a",
                cree="2026-10-31",
                **{"published-online": {"date-parts": [[2026, 10, 30]]}},
            ),
            # Registered before the window, online within it.
            oeuvre(
                "10.1002/b",
                cree="2026-10-29",
                **{"published-online": {"date-parts": [[2026, 11, 3]]}},
            ),
        ),
    }
    data, _ = relever(pages)
    pds = bloc(data, "pds")
    assert [a["doi"] for a in pds["articles"]] == ["10.1002/b"]
    assert all(a["date"] >= pds["depuis"] for a in pds["articles"])


def test_a_journal_without_a_recent_article_is_an_empty_list_not_a_failure():
    pages = {**DEUX_OK, "1099-1557": crossref(oeuvre("10.1002/a", cree="2026-09-15"))}
    data, erreurs = relever(pages)
    assert erreurs == []
    assert bloc(data, "pds")["articles"] == [] and bloc(data, "pds")["echec_le"] is None


# --- failures ----------------------------------------------------------------

PANNES = [
    OSError("timeout"),
    urllib.error.HTTPError("u", 429, "Too Many Requests", None, None),
    http.client.IncompleteRead(b""),
    "<html>maintenance</html>",
    "[]",
    "{}",
    '{"message": {"items": "x"}}',
    '{"message": null}',
    crossref(),  # nothing at all for 90 days: the ISSN has probably changed
    # An answer without what the page needs must not read as "no article".
    crossref({}),
    crossref({**oeuvre("10.1002/a"), "created": None}),
    crossref({**oeuvre("10.1002/a"), "author": None}),
    crossref({**oeuvre("10.1002/a"), "title": None}),
]

ANCIEN = {
    "pds": {
        "id": "pds",
        "nom": "Ancien nom",
        "origine": "crossref",
        "releve_le": "2026-11-23",
        "depuis": "2026-10-24",
        "echec_le": None,
        "total": 1,
        "articles": [
            {
                "doi": "10.1002/ancien",
                "titre": "Older study",
                "date": "2026-11-20",
                "langue": "en",
                "nature": None,
                "etat": "retracte",
            }
        ],
    }
}


@pytest.mark.parametrize("panne", PANNES)
def test_a_journal_that_fails_keeps_its_list_its_date_and_says_so(panne):
    data, erreurs = relever(
        {
            "0040-5957": DEUX_OK["0040-5957"],
            "1099-1557": panne,
            "wiley": OSError("feed down"),
        },
        precedent=copy.deepcopy(ANCIEN),
    )
    pds = bloc(data, "pds")
    assert pds["articles"] == ANCIEN["pds"]["articles"]
    assert pds["releve_le"] == "2026-11-23" and pds["echec_le"] == "2026-11-30"
    assert pds["nom"] == "Pharmacoepidemiology and Drug Safety"
    assert len(erreurs) == 1 and erreurs[0].startswith("pds")
    assert bloc(data, "therapies")["releve_le"] == "2026-11-30"  # the other goes on


def test_a_journal_never_read_that_fails_has_no_list():
    data, erreurs = relever(
        {"0040-5957": OSError("x"), "1099-1557": DEUX_OK["1099-1557"]}
    )
    therapies = bloc(data, "therapies")
    assert therapies["articles"] == [] and therapies["releve_le"] is None
    assert therapies["echec_le"] == "2026-11-30" and erreurs


def test_a_journal_taken_off_the_list_goes():
    ancien = {**copy.deepcopy(ANCIEN), "parti": {**ANCIEN["pds"], "id": "parti"}}
    data, _ = relever(DEUX_OK, precedent=ancien)
    assert [r["id"] for r in data["revues"]] == ["pds", "therapies"]


# --- backup: the publisher's RSS ---------------------------------------------

RSS2 = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0"><channel>
<title>Wiley: PDS</title>
<item><link>https://onlinelibrary.wiley.com/doi/10.1002/pds.70540?af=R</link>
 <pubDate>Tue, 24 Nov 2026 05:33:53 -0800</pubDate>
 <dc:date>2026-11-24T05:33:53-08:00</dc:date>
 <guid isPermaLink="false">10.1002/pds.70540</guid>
 <title>From the &lt;i&gt;feed&lt;/i&gt; &amp;amp; back</title>
 <dc:description>An abstract that is never read.</dc:description>
 <dc:creator>Jane Doe</dc:creator></item>
<item><link>https://onlinelibrary.wiley.com/doi/10.1002/ancien</link>
 <pubDate>Fri, 20 Nov 2026 05:33:53 -0800</pubDate><title>Older study</title></item>
<item><link>https://onlinelibrary.wiley.com/doi/10.1002/pds.1</link>
 <pubDate>Mon, 24 Nov 2025 05:33:53 -0800</pubDate><title>Too old</title></item>
<item><link>https://onlinelibrary.wiley.com/doi/10.1002/pds.2</link>
 <dc:date>2026-11-25</dc:date><title>Issue Information</title></item>
<item><link>https://example.org/no-doi</link><dc:date>2026-11-25</dc:date><title>No DOI</title></item>
<item><link>https://onlinelibrary.wiley.com/doi/10.1002/pds.3</link><title>No date</title></item>
<item><link>https://onlinelibrary.wiley.com/doi/10.1002/pds.4</link>
 <dc:date>2026-11-25</dc:date><title>Retraction: Some study</title></item>
</channel></rss>"""

RDF = """<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
 xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel rdf:about="x"><title>EODS</title></channel>
<item rdf:about="/doi/full/10.1080/14740338.2026.2758532?af=R">
 <title>Ocular hyperemia</title>
 <link>https://www.tandfonline.com/doi/full/10.1080/14740338.2026.2758532?af=R</link>
 <dc:identifier>doi:10.1080/14740338.2026.2758532</dc:identifier>
 <dc:date>2026-11-17T05:05:51Z</dc:date></item></rdf:RDF>"""

ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><title>T</title>
<entry><title type="html">An entry</title><link href="https://x.org/doi/10.1234/abc"/>
<updated>2026-11-12T00:00:00Z</updated></entry></feed>"""


def test_feeds_of_three_formats_are_read():
    assert fr.lire_flux(RDF) == [
        {
            "doi": "10.1080/14740338.2026.2758532",
            "titre": "Ocular hyperemia",
            "date": "2026-11-17",
        }
    ]
    assert fr.lire_flux(ATOM) == [
        {"doi": "10.1234/abc", "titre": "An entry", "date": "2026-11-12"}
    ]
    assert [a["doi"] for a in fr.lire_flux(RSS2)] == [
        "10.1002/pds.70540",
        "10.1002/ancien",
        "10.1002/pds.1",
        "10.1002/pds.2",
        "10.1002/pds.4",
    ]
    assert fr.lire_flux(RSS2)[0]["titre"] == "From the feed & back"


@pytest.mark.parametrize(
    "texte",
    [
        # Springer's answer to Python on 29/11/2026: a bot check, not a feed.
        "<!DOCTYPE html><html><body>JavaScript is disabled</body></html>",
        # Entities that grow ("billion laughs"), external entities.
        '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss>&a;</rss>',
        '<?xml version="1.0"?><!doctype r SYSTEM "file:///etc/passwd"><rss/>',
        "<rss><channel>",
        "",
        "<rss><channel/></rss>",
    ],
)
def test_a_feed_that_is_not_a_plain_list_is_refused(texte):
    with pytest.raises(ValueError):
        fr.lire_flux(texte)


def test_the_feed_completes_the_previous_list_when_crossref_fails():
    data, erreurs = relever(
        {
            "0040-5957": DEUX_OK["0040-5957"],
            "api.crossref.org/journals/1099-1557": OSError("down"),
            "onlinelibrary.wiley.com": RSS2,
        },
        precedent=copy.deepcopy(ANCIEN),
    )
    pds = bloc(data, "pds")
    assert pds["origine"] == "rss"
    assert pds["releve_le"] == "2026-11-30" and pds["echec_le"] == "2026-11-30"
    vus = {a["doi"]: a for a in pds["articles"]}
    assert set(vus) == {"10.1002/pds.70540", "10.1002/pds.4", "10.1002/ancien"}
    # What Crossref knew is not lost: a feed does not say an article is retracted.
    assert vus["10.1002/ancien"]["etat"] == "retracte"
    assert vus["10.1002/pds.4"]["nature"] == "retractation"
    assert vus["10.1002/pds.70540"]["langue"] == "en"
    assert "Doe" not in json.dumps(data) and "abstract" not in json.dumps(data)
    assert len(erreurs) == 1  # the run still shows a warning


def test_a_feed_without_a_recent_article_keeps_the_previous_list():
    vieux = RSS2.replace("2026-11-2", "2026-01-2").replace("Nov 2026", "Jan 2026")
    ancien = copy.deepcopy(ANCIEN)
    ancien["pds"]["articles"][0]["date"] = "2026-08-01"
    data, _ = relever(
        {
            "0040-5957": DEUX_OK["0040-5957"],
            "api.crossref.org/journals/1099-1557": OSError("down"),
            "onlinelibrary.wiley.com": vieux,
        },
        precedent=ancien,
    )
    pds = bloc(data, "pds")
    assert pds["articles"] == ancien["pds"]["articles"]
    assert pds["origine"] == "crossref" and pds["releve_le"] == "2026-11-23"


def test_the_feed_list_says_how_many_articles_come_from_the_previous_one():
    pages = {
        "0040-5957": DEUX_OK["0040-5957"],
        "api.crossref.org/journals/1099-1557": OSError("down"),
        "onlinelibrary.wiley.com": RSS2,
    }
    data, _ = relever(pages, precedent=copy.deepcopy(ANCIEN))
    assert bloc(data, "pds")["repris"] == 1
    data, _ = relever(pages)
    assert bloc(data, "pds")["repris"] == 0


def test_previous_articles_out_of_the_window_are_not_carried_into_the_feed_list():
    ancien = copy.deepcopy(ANCIEN)
    ancien["pds"]["articles"][0]["date"] = "2026-08-01"
    ancien["pds"]["articles"][0]["doi"] = "10.1002/vieux"
    data, _ = relever(
        {
            "0040-5957": DEUX_OK["0040-5957"],
            "api.crossref.org/journals/1099-1557": OSError("down"),
            "onlinelibrary.wiley.com": RSS2,
        },
        precedent=ancien,
    )
    assert "10.1002/vieux" not in [a["doi"] for a in bloc(data, "pds")["articles"]]


# --- previous file, configuration, network -----------------------------------


def test_what_a_run_writes_is_read_back_as_the_next_previous_list(tmp_path):
    data, _ = relever(DEUX_OK)
    chemin = tmp_path / "revues-articles.json"
    chemin.write_text(json.dumps(data), encoding="utf-8")
    assert fr.precedent(chemin) == {r["id"]: r for r in data["revues"]}


def test_a_damaged_previous_file_or_block_is_dropped(tmp_path):
    chemin = tmp_path / "x.json"
    assert fr.precedent(chemin) == {}
    for texte in ("{", "[]", '{"revues": 3}', '{"revues": [3, {"id": 4}]}'):
        chemin.write_text(texte, encoding="utf-8")
        assert fr.precedent(chemin) == {}
    sain = ANCIEN["pds"]
    for abime in (
        {**sain, "releve_le": "hier"},
        {**sain, "origine": "ailleurs"},
        {**sain, "total": "1"},
        {**sain, "articles": [{**sain["articles"][0], "doi": "javascript:alert(1)"}]},
        {**sain, "articles": [{**sain["articles"][0], "titre": None}]},
        {**sain, "articles": [{**sain["articles"][0], "date": "2026-02-30"}]},
        {**sain, "articles": [{**sain["articles"][0], "langue": '"><script>'}]},
        {**sain, "articles": [{**sain["articles"][0], "langue": "de"}]},
        {
            **sain,
            "articles": [
                {k: v for k, v in sain["articles"][0].items() if k != "langue"}
            ],
        },
        {**sain, "articles": [{**sain["articles"][0], "nature": "inconnue"}]},
        {**sain, "articles": [{**sain["articles"][0], "etat": 3}]},
        {**sain, "articles": "x"},
    ):
        chemin.write_text(json.dumps({"revues": [abime]}), encoding="utf-8")
        assert fr.precedent(chemin) == {}, abime


def test_an_article_of_undetermined_language_is_sound(tmp_path):
    sain = ANCIEN["pds"]
    bloc_ = {**sain, "articles": [{**sain["articles"][0], "langue": None}]}
    chemin = tmp_path / "x.json"
    chemin.write_text(json.dumps({"revues": [bloc_]}), encoding="utf-8")
    assert set(fr.precedent(chemin)) == {"pds"}


def test_the_committed_list_of_journals_is_sound():
    conf = fr.lire_config(fr.CONFIG)
    assert [r["id"] for r in conf["revues"]][:1] == ["drug-safety"]


def test_the_committed_articles_are_sound_and_hold_no_author():
    data = json.loads(fr.OUT.read_text(encoding="utf-8"))
    assert set(fr.precedent(fr.OUT)) == {r["id"] for r in data["revues"]}
    cles = {"doi", "titre", "date", "langue", "nature", "etat"}
    assert all(set(a) == cles for r in data["revues"] for a in r["articles"])


@pytest.mark.parametrize(
    "casse",
    [
        lambda c: c.pop("revues"),
        lambda c: c.update(revues=[]),
        lambda c: c.update(jours=0),
        lambda c: c.update(jours=400),
        lambda c: c.update(jours=True),
        lambda c: c.update(maximum="25"),
        lambda c: c.update(titres_ecartes="x"),
        lambda c: c.update(titres_ecartes=[""]),
        lambda c: c.update(titres_ecartes=["*"]),
        lambda c: c.update(approuvee_le="hier"),
        lambda c: c.update(approuvee_par="Les deux CRPV"),  # without its date
        lambda c: c["revues"][0].update(issn="1099-1558"),  # wrong check digit
        lambda c: c["revues"][0].update(issn="../works"),
        lambda c: c["revues"][0].update(id="Pas Un Id"),
        lambda c: c["revues"][0].update(id="therapies"),  # twice
        lambda c: c["revues"][0].update(nom="<script>"),
        lambda c: c["revues"][0].update(nom="[lien](https://example.org)"),
        lambda c: c["revues"][0].update(nom=""),
        lambda c: c["revues"][0].update(langue="de"),
        lambda c: c["revues"][0].update(rss="http://example.org/feed"),
        lambda c: c["revues"][0].update(rss="file:///etc/passwd"),
        lambda c: c["revues"][0].pop("editeur"),
    ],
)
def test_a_mistake_in_the_list_of_journals_is_refused(tmp_path, casse):
    conf = config()
    casse(conf)
    chemin = tmp_path / "revues.json"
    chemin.write_text(json.dumps(conf), encoding="utf-8")
    with pytest.raises(ValueError):
        fr.lire_config(chemin)


def test_a_broken_list_of_journals_leaves_the_articles_untouched(
    tmp_path, monkeypatch, capsys
):
    mauvais = tmp_path / "revues.json"
    mauvais.write_text('{"revues": [', encoding="utf-8")
    sortie = tmp_path / "revues-articles.json"
    sortie.write_text("avant", encoding="utf-8")
    monkeypatch.setattr(fr, "CONFIG", mauvais)
    monkeypatch.setattr(fr, "OUT", sortie)
    assert fr.main() == 1
    assert sortie.read_text(encoding="utf-8") == "avant"
    assert "revues.json" in capsys.readouterr().err


def test_the_run_writes_the_list_and_returns_1_when_a_journal_failed(
    tmp_path, monkeypatch
):
    conf, sortie = tmp_path / "revues.json", tmp_path / "data" / "articles.json"
    conf.write_text(json.dumps(config()), encoding="utf-8")
    monkeypatch.setattr(fr, "CONFIG", conf)
    monkeypatch.setattr(fr, "OUT", sortie)
    monkeypatch.setattr(fr, "PAUSE", 0)
    recent = dt.datetime.now(dt.timezone.utc).date().isoformat()
    ok = {
        "1099-1557": crossref(oeuvre("10.1002/pds.70536", cree=recent, published=None)),
        "0040-5957": crossref(oeuvre("10.1016/x", cree=recent, published=None)),
    }
    monkeypatch.setattr(fr, "telecharger", reseau(ok))
    assert fr.main() == 0
    assert len(json.loads(sortie.read_text(encoding="utf-8"))["revues"]) == 2
    monkeypatch.setattr(fr, "telecharger", reseau({"0040-5957": ok["0040-5957"]}))
    assert fr.main() == 1
    assert fr.precedent(sortie)["pds"]["articles"][0]["doi"] == "10.1002/pds.70536"
    assert not list(sortie.parent.glob("*.tmp"))


def test_a_redirection_away_from_https_is_refused():
    garde = fr.RedirectionHttps()
    demande = urllib.request.Request("https://api.crossref.org/x")
    for url in ("http://example.org/", "ftp://example.org/x", "file:///etc/passwd"):
        with pytest.raises(OSError):
            garde.redirect_request(demande, None, 302, "Found", {}, url)
    suite = garde.redirect_request(
        demande, None, 302, "Found", {}, "https://example.org/y"
    )
    assert suite.full_url == "https://example.org/y"


def test_an_endless_answer_is_refused(monkeypatch):
    class Reponse:
        def read(self, n):
            return b"x" * n

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    demandes = []

    class Ouvreur:
        def open(self, demande, timeout):
            demandes.append((demande, timeout))
            return Reponse()

    monkeypatch.setattr(fr, "_OUVREUR", Ouvreur())
    with pytest.raises(ValueError):
        fr.telecharger("https://api.crossref.org/x")
    demande, timeout = demandes[0]
    assert demande.get_header("User-agent") == "pharmacovigilance-normandie-build"
    assert timeout and timeout <= 60
    with pytest.raises(ValueError):
        fr.telecharger("file:///etc/passwd")
