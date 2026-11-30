"""Tests for tools/veille/ (reading list of recent articles per page, docs/veille.md).

Everything here is made up: no real search result is stored in the repository.
"""

import copy
import dataclasses
import datetime as dt
import http.client
import re
import subprocess
import urllib.error
import urllib.parse
from html.parser import HTMLParser

import classement
import pubmed
import pytest
import rendu
import requetes
import veille

DEBUT, FIN = dt.date(2026, 11, 22), dt.date(2026, 11, 29)


def notice(
    pmid="1", titre="Ibuprofen and the risk of bleeding: a cohort study", **autres
):
    return {
        "uid": pmid,
        "title": titre,
        "source": "Drug Saf",
        "fulljournalname": "Drug safety",
        "issn": "0114-5916",
        "essn": "1179-1942",
        "pubdate": "2026 Nov 27",
        "pubtype": ["Journal Article"],
        "lang": ["eng"],
        "articleids": [
            {"idtype": "pubmed", "value": pmid},
            {"idtype": "doi", "value": f"10.1234/a.{pmid}"},
        ],
        "history": [
            {"pubstatus": "received", "date": "2026/04/15 00:00"},
            {"pubstatus": "entrez", "date": "2026/11/28 00:11"},
        ],
        "references": [],
        "authors": [{"name": "Doe J"}],
        **autres,
    }


def article(titre, **autres):
    return pubmed.lire_notice(notice(titre=titre, **autres))


# --- PubMed ------------------------------------------------------------------


def test_only_what_the_list_prints_is_kept_of_a_record():
    a = pubmed.lire_notice(notice(pmid="43104580"))
    assert a == pubmed.Article(
        pmid="43104580",
        titre="Ibuprofen and the risk of bleeding: a cohort study",
        revue="Drug Saf",
        parution="2026 Nov 27",
        ajoute_le="2026-11-28",
        types=("Journal Article",),
        langues=("eng",),
        doi="10.1234/a.43104580",
        avis=(),
        issns=("0114-5916", "1179-1942"),
    )
    assert "Doe" not in repr(a)


@pytest.mark.parametrize(
    "brut",
    [
        None,
        "x",
        {},
        notice(pmid="../../etc"),
        notice(pmid="1?x=<script>"),
        notice(pmid=None),
        notice(titre=""),
        notice(titre=None),
    ],
)
def test_a_record_without_a_pmid_or_a_title_is_dropped(brut):
    assert pubmed.lire_notice(brut) is None


def test_a_damaged_record_loses_only_the_damaged_fields():
    a = pubmed.lire_notice(
        notice(
            articleids="x",
            history=None,
            pubtype=None,
            lang=[3],
            references=[None, {"reftype": None}],
            source=None,
            fulljournalname="The Journal",
        )
    )
    assert (a.doi, a.ajoute_le, a.types, a.langues, a.avis, a.revue) == (
        None,
        "",
        (),
        (),
        (),
        "The Journal",
    )
    a = pubmed.lire_notice(
        notice(articleids=[{"idtype": "doi", "value": "javascript:alert(1)"}])
    )
    assert a.doi is None


def test_a_search_asks_for_a_window_without_an_email_and_reads_the_answer():
    vus = []

    def appel(service, params):
        vus.append((service, params))
        return {
            "esearchresult": {
                "count": "12",
                "idlist": ["3", "2", "pas un pmid", 4],
                "warninglist": {
                    "quotedphrasesnotfound": ['"with food"[ti]'],
                    "outputmessages": ["No items found."],
                },
            }
        }

    pmids, total, ignores = pubmed.chercher("q", DEBUT, FIN, appel)
    assert pmids == ["3", "2"] and total == 12
    assert ignores == ['"with food"[ti]']
    service, params = vus[0]
    assert service == "esearch.fcgi" and params["term"] == "q"
    assert (params["mindate"], params["maxdate"]) == ("2026/11/22", "2026/11/29")
    assert not {"email", "api_key"} & set(params)


def test_an_odd_count_or_warning_does_not_lose_the_answer():
    reponse = {
        "esearchresult": {
            "idlist": ["3"],
            "count": None,
            "warninglist": ["x"],
            "errorlist": {"phrasesnotfound": "abc", "fieldsnotfound": None},
        }
    }
    assert pubmed.chercher("q", DEBUT, FIN, lambda *_: reponse) == (["3"], 1, [])


@pytest.mark.parametrize(
    "reponse",
    [{}, {"esearchresult": {}}, {"esearchresult": {"idlist": [], "ERROR": "down"}}],
)
def test_an_answer_that_is_not_a_list_is_an_error_not_an_empty_week(reponse):
    with pytest.raises(pubmed.ErreurPubMed):
        pubmed.chercher("q", DEBUT, FIN, lambda *_: reponse)


def test_records_are_read_in_batches_once_each(monkeypatch):
    monkeypatch.setattr(pubmed, "PAR_LOT", 2)
    lots = []

    def appel(service, params):
        lots.append(params["id"])
        ids = params["id"].split(",")
        return {"result": {"uids": ids, **{i: notice(pmid=i) for i in ids}}}

    lues = pubmed.notices(["1", "2", "1", "3"], appel)
    assert lots == ["1,2", "3"] and set(lues) == {"1", "2", "3"}
    with pytest.raises(pubmed.ErreurPubMed):
        pubmed.notices(["1"], lambda *_: {})


class Reponse:
    def __init__(self, octets):
        self.octets = octets

    def read(self, n):
        return self.octets[:n]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def _reseau(monkeypatch, reponses):
    demandes, pauses = [], []

    def urlopen(demande, timeout):
        demandes.append(demande)
        r = reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return Reponse(r)

    monkeypatch.setattr(pubmed.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(pubmed.time, "sleep", pauses.append)
    return demandes, pauses


def _http(code):
    return urllib.error.HTTPError("u", code, "x", None, None)


def test_requests_are_paced_posted_to_ncbi_and_carry_no_personal_data(monkeypatch):
    demandes, pauses = _reseau(monkeypatch, [b"{}"])
    assert pubmed.appeler("esearch.fcgi", {"db": "pubmed", "term": "a b"}) == {}
    assert pauses == [pubmed.PAUSE] and 1 / pubmed.PAUSE <= 3
    (demande,) = demandes
    assert (
        demande.full_url == "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    )
    assert demande.get_header("User-agent") == "pharmacovigilance-normandie-build"
    corps = urllib.parse.parse_qs(demande.data.decode())
    assert corps == {"db": ["pubmed"], "term": ["a b"], "retmode": ["json"]}


def test_a_busy_server_is_asked_again_later_twice_at_most(monkeypatch):
    demandes, pauses = _reseau(monkeypatch, [_http(502), _http(429), b"{}"])
    assert pubmed.appeler("e", {}) == {}
    assert len(demandes) == 3 and pauses[1:] == list(pubmed.ATTENTES)
    _reseau(monkeypatch, [_http(502), _http(502), _http(503)])
    with pytest.raises(pubmed.ErreurPubMed):
        pubmed.appeler("e", {})
    demandes, _ = _reseau(monkeypatch, [_http(400)])
    with pytest.raises(pubmed.ErreurPubMed):
        pubmed.appeler("e", {})
    assert len(demandes) == 1


def test_a_connection_cut_mid_read_is_an_error_not_a_crash(monkeypatch):
    _reseau(monkeypatch, [http.client.IncompleteRead(b"")])
    with pytest.raises(pubmed.ErreurPubMed):
        pubmed.appeler("e", {})


@pytest.mark.parametrize("octets", [b"<html>", b"[]", b"x" * 50])
def test_an_unreadable_or_endless_answer_is_an_error(monkeypatch, octets):
    monkeypatch.setattr(pubmed, "TAILLE_MAX", 40)
    _reseau(monkeypatch, [octets])
    with pytest.raises(pubmed.ErreurPubMed):
        pubmed.appeler("e", {})


# --- queries -----------------------------------------------------------------

CONF = {
    "substances": {"ibuprofène": ["ibuprofen"], "paracétamol": ["paracetamol"]},
    "securite": {"titre": ["safety", "bleeding", "hemorrhag*"], "resume": ["FAERS"]},
    "exclure": "rat[ti]\n OR mice[ti]",
    "pages": {
        "medicaments/classes/ains.qmd": {"termes": ["NSAID*"], "sauf": ["topical"]},
        "bon-usage/interactions.qmd": {
            "requete": '"drug interaction*"[ti]',
            "mots": ["drug interaction*"],
        },
    },
    "sans_veille": {"medicaments/chercher.qmd": "outil"},
}


@pytest.fixture
def site(tmp_path):
    for chemin, entete in {
        "medicaments/index.qmd": "title: Index",
        "medicaments/chercher.qmd": "title: Chercher",
        "medicaments/classes/ains.qmd": "title: Les AINS\nsubstances: [ibuprofène, kétoprofène]",
        "medicaments/maux-courants/fievre.qmd": "title: Fièvre\nsubstances: [paracétamol]",
        "bon-usage/interactions.qmd": "title: Interactions",
        "bon-usage/oubliee.qmd": "title: Oubliée",
    }.items():
        page = tmp_path / chemin
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(f"---\n{entete}\n---\n\nTexte.\n", encoding="utf-8")
    return tmp_path


def test_a_sheet_s_query_is_its_substances_and_its_class(site):
    pages = {p.chemin: p for p in requetes.pages(CONF, site)}
    ains = pages["medicaments/classes/ains.qmd"]
    assert ains.titre == "Les AINS" and ains.fiche
    assert ains.mots == ("ibuprofen", "ketoprofene", "NSAID*")
    # Not translated in requetes.yml: searched as written, and reported.
    assert ains.sans_traduction == ("kétoprofène",)
    assert '("ibuprofen"[ti] OR "ketoprofene"[ti] OR "NSAID*"[ti])' in ains.requete
    assert '"safety"[ti]' in ains.requete and '"FAERS"[tiab]' in ains.requete
    assert 'NOT ("topical"[ti])' in ains.requete
    assert ains.requete.endswith("NOT (rat[ti] OR mice[ti])")
    # The current name of PubMed's type (it was "Retraction of Publication").
    assert '"Retraction Notice"[pt]' in ains.requete


def test_the_other_pages_use_the_query_written_for_them(site):
    pages = {p.chemin: p for p in requetes.pages(CONF, site)}
    page = pages["bon-usage/interactions.qmd"]
    assert page.requete.startswith('(("drug interaction*"[ti]))') and not page.fiche
    assert page.mots == ("drug interaction*",)


def test_a_page_with_neither_a_query_nor_a_reason_is_reported(site):
    assert requetes.pages_oubliees(CONF, site) == ["bon-usage/oubliee.qmd"]
    conf = copy.deepcopy(CONF)
    conf["sans_veille"] |= {"bon-usage/oubliee.qmd": "x", "bon-usage/partie.qmd": "x"}
    assert requetes.pages_oubliees(conf, site) == ["bon-usage/partie.qmd"]


def test_every_content_page_of_the_site_is_followed_or_has_a_reason_not_to_be():
    conf = requetes.lire()
    assert requetes.pages_oubliees(conf) == []
    sans_traduction = {
        p.chemin: p.sans_traduction for p in requetes.pages(conf) if p.sans_traduction
    }
    assert sans_traduction == {}  # add the substance to tools/veille/requetes.yml
    parties = [c for c in conf["pages"] if not (requetes.ROOT / c).exists()]
    assert parties == []


@pytest.mark.parametrize(
    ("terme", "titre", "trouve"),
    [
        ("ibuprofen", "Ibuprofen in children", True),
        ("ibuprofen", "Dexibuprofen in children", False),
        ("NSAID*", "NSAIDs and kidney", True),
        ("statin", "Nystatin for thrush", False),
        ("proton pump inhibitor*", "Proton‐pump inhibitors and fractures", True),
        ("drug-drug interaction*", "Drug–drug interactions", True),
        ("Z-drug*", "z drugs and falls", True),
        ("ibuprofen", "Ibuprofène", False),
    ],
)
def test_words_are_found_whole_whatever_the_hyphen(terme, titre, trouve):
    assert bool(requetes.trouves((terme,), titre)) is trouve


@pytest.mark.parametrize(
    "casse",
    [
        lambda c: c.pop("pages"),
        lambda c: c.update(exclure=""),
        lambda c: c["substances"].update({"x": ['a"[ti] OR "b']}),
        lambda c: c["securite"]["titre"].append("a[tiab]"),
        lambda c: c["pages"]["medicaments/classes/ains.qmd"].update(termes=["(a"]),
        lambda c: c["pages"]["medicaments/classes/ains.qmd"].update(sauf=["a OR b)"]),
        lambda c: c["pages"]["bon-usage/interactions.qmd"].pop("mots"),
        lambda c: c["pages"]["bon-usage/interactions.qmd"].update(mots=["(a"]),
        lambda c: c.update(substances=["ibuprofène"]),
        # A word instead of a list would be read letter by letter.
        lambda c: c["substances"].update({"ibuprofène": "ibuprofen"}),
        lambda c: c["substances"].update({"ibuprofène": [1234]}),
        lambda c: c["pages"]["bon-usage/interactions.qmd"].update(mots="driving"),
        lambda c: c["pages"]["medicaments/classes/ains.qmd"].update(termes="NSAID"),
        lambda c: c["securite"].update(titre="safety"),
        lambda c: c["pages"]["bon-usage/interactions.qmd"].update(requete=["x"]),
        lambda c: c["securite"].pop("resume"),
        lambda c: c["pages"].update({"x.qmd": None}),
    ],
)
def test_a_mistake_in_requetes_yml_is_refused(tmp_path, casse):
    import yaml

    conf = copy.deepcopy(CONF)
    casse(conf)
    fichier = tmp_path / "requetes.yml"
    fichier.write_text(yaml.safe_dump(conf, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError):
        requetes.lire(fichier)


# --- ranking -----------------------------------------------------------------

FICHE = requetes.Page("medicaments/x.qmd", "X", "q", ("ibuprofen", "NSAID*"), True)
THEME = requetes.Page("bon-usage/x.qmd", "Y", "q", ("drug interaction*",))
SECURITE = ("safety", "bleeding", "risk of")


def classer(titre, page=FICHE, revues=frozenset(), **autres):
    return classement.classer(article(titre, **autres), page, SECURITE, set(revues))


def test_points_are_the_sum_of_the_reasons_given():
    r = classer(
        "Ibuprofen and the risk of bleeding: a nationwide cohort in France",
        revues={"1179-1942"},
    )
    assert r.raisons == (
        "dans le titre : ibuprofen (+2)",
        "mot de sécurité dans le titre : bleeding, risk of (+2)",
        "étude observationnelle (+2)",
        "revue de pharmacovigilance suivie par le site (+1)",
        "France ou en français (+1)",
    )
    assert (
        r.points
        == 8
        == sum(int(p) for p in re.findall(r"\(\+(\d)\)", " ".join(r.raisons)))
    )


@pytest.mark.parametrize(
    ("types", "titre", "attendu"),
    [
        (["Practice Guideline"], "Ibuprofen", "recommandation (+4)"),
        (
            ["Review", "Systematic Review"],
            "Ibuprofen",
            "revue systématique ou méta-analyse (+3)",
        ),
        (["Randomized Controlled Trial"], "Ibuprofen", "essai randomisé (+3)"),
        (
            [],
            "Ibuprofen: a systematic review",
            "revue systématique ou méta-analyse (+3)",
        ),
        ([], "Ibuprofen in VigiBase", "étude de pharmacovigilance (+2)"),
        (["Review"], "Ibuprofen", "revue (+1)"),
        (["Case Reports"], "Ibuprofen", "cas rapporté (+0)"),
        # Whatever else it is, a letter, a preprint, an erratum or a protocol loses points.
        (
            ["Letter", "Meta-Analysis"],
            "Ibuprofen",
            "lettre, éditorial ou commentaire (−1)",
        ),
        (
            ["Preprint"],
            "Ibuprofen: a cohort study",
            "prépublication, non relue par des pairs (−1)",
        ),
        (
            ["Published Erratum"],
            "Correction: ibuprofen",
            "correction d'un article (−1)",
        ),
        (
            [],
            "Ibuprofen: protocol for a randomised trial",
            "protocole, sans résultat (−2)",
        ),
        (
            [],
            "Authors' reply: ibuprofen, a meta-analysis",
            "lettre, éditorial ou commentaire (−1)",
        ),
        (
            [],
            "Ibuprofen: a meta-analysis-Reply",
            "lettre, éditorial ou commentaire (−1)",
        ),
        # PubMed's types win over the title.
        (
            ["Randomized Controlled Trial"],
            "Ibuprofen tapering protocol: a trial",
            "essai randomisé (+3)",
        ),
        (
            ["Meta-Analysis"],
            "Authors' reply: ibuprofen",
            "revue systématique ou méta-analyse (+3)",
        ),
        # Titles that only look like a protocol, a letter or a randomised trial.
        ([], "Ibuprofen tapering protocol in children", None),
        ([], "Response to ibuprofen in migraine", None),
        ([], "Commented prescriptions of ibuprofen", None),
        ([], "A non-randomized trial of ibuprofen", None),
        ([], "Ibuprofen: study protocol", "protocole, sans résultat (−2)"),
        (
            [],
            "Response to Han et al., ibuprofen",
            "lettre, éditorial ou commentaire (−1)",
        ),
        ([], "Comment on: ibuprofen", "lettre, éditorial ou commentaire (−1)"),
        (
            [],
            "Letter to the Editor: ibuprofen",
            "lettre, éditorial ou commentaire (−1)",
        ),
        (
            [],
            "A nationwide cohort of ibuprofen and immune response",
            "étude observationnelle (+2)",
        ),
        (
            [],
            "Ibuprofen and bleeding: a dose-response meta-analysis",
            "revue systématique ou méta-analyse (+3)",
        ),
        ([], "Ibuprofen and the dose-response", None),
        ([], "Correspondence between ibuprofen levels and bleeding", None),
        (
            [],
            "Correction of ibuprofen overdose: a cohort",
            "étude observationnelle (+2)",
        ),
        ([], "Correction: Ibuprofen and bleeding", "correction d'un article (−1)"),
        ([], "Erratum to: ibuprofen", "correction d'un article (−1)"),
        ([], "Reply to comments on ibuprofen", "lettre, éditorial ou commentaire (−1)"),
        (
            [],
            "Ibuprofen in migraine: protocol for a double-blind, placebo-controlled, randomised trial",
            "protocole, sans résultat (−2)",
        ),
        (
            [],
            "Ibuprofen: protocol for two randomised trials",
            "protocole, sans résultat (−2)",
        ),
        (
            [],
            "Ibuprofen: a systematic review and meta-analysis protocol",
            "protocole, sans résultat (−2)",
        ),
        ([], "Ibuprofen: a scoping review protocol", "protocole, sans résultat (−2)"),
        (
            [],
            "A medication review protocol for ibuprofen: a cohort study",
            "étude observationnelle (+2)",
        ),
        (
            [],
            "Ibuprofen tapering protocol for adults: a cohort study",
            "étude observationnelle (+2)",
        ),
        # Not a guideline: an article about one.
        ([], "Ibuprofen use based on the 2026 guideline", None),
    ],
)
def test_the_kind_of_article_counts_once(types, titre, attendu):
    genres = [
        r for r in classer(titre, pubtype=["Journal Article", *types]).raisons
        if "titre :" not in r
    ]  # fmt: skip
    assert genres == ([attendu] if attendu else [])


@pytest.mark.parametrize(
    ("titre", "attendu"),
    [
        ("NSAID-induced enteropathy", "effet attribué : NSAID*-induced (+2)"),
        (
            "Efficacy and safety of ibuprofen",
            "titre « efficacité et tolérance » (−1)",
        ),
        ("Safety and efficacy of ibuprofen", "titre « efficacité et tolérance » (−1)"),
        (
            "Ibuprofen for prevention of cisplatin-induced bleeding",
            "médicament donné contre un effet d'un autre (−1)",
        ),
    ],
)
def test_the_medicine_as_cause_or_as_treatment(titre, attendu):
    assert attendu in classer(titre).raisons


def test_a_page_word_that_already_says_induced_is_the_cause():
    page = requetes.Page("x.qmd", "X", "q", ("glucocorticoid-induced",), True)
    for titre in (
        "Glucocorticoid-induced osteoporosis",
        "Prevention of glucocorticoid‐induced fractures",
    ):
        assert (
            "effet attribué : glucocorticoid-induced (+2)"
            in classer(titre, page).raisons
        )


def test_a_french_article_and_a_followed_journal_are_seen_as_pubmed_writes_them():
    assert "France ou en français (+1)" in classer("Ibuprofen", lang=["fre"]).raisons
    assert "France ou en français (+1)" not in classer("Ibuprofen").raisons
    suivie = "revue de pharmacovigilance suivie par le site (+1)"
    # Known by its ISSN, printed or electronic: PubMed abbreviates the names.
    assert suivie in classer("Ibuprofen", revues={"0114-5916"}).raisons
    assert suivie not in classer("Ibuprofen", revues={"1099-1557"}).raisons
    assert "1179-1942" in veille.revues_suivies()


def test_a_subject_page_does_not_count_safety_words_twice():
    assert classer("Drug interactions and safety", THEME).raisons == (
        "dans le titre : drug interaction* (+2)",
    )


@pytest.mark.parametrize(
    ("champs", "titre", "attendu"),
    [
        ({"pubtype": ["Retracted Publication"]}, "Ibuprofen", "Article rétracté"),
        ({"references": [{"reftype": "Retraction in"}]}, "Ibuprofen", "Article rétracté"),
        ({"pubtype": ["Retraction Notice"]}, "Ibuprofen", "Avis de rétractation"),
        ({"references": [{"reftype": "Retraction of"}]}, "Ibuprofen", "Avis de rétractation"),
        # PubMed typed this notice as the retracted article itself.
        ({"pubtype": ["Retracted Publication"]}, "Retraction: Ibuprofen", "Avis de rétractation"),
        ({"pubtype": ["Expression of Concern"]}, "Ibuprofen", "Mise en garde"),
        ({"references": [{"reftype": "Expression of concern in"}]}, "Ibuprofen", "Article sous mise en garde"),
        ({}, "RETRACTED: Ibuprofen", "Article rétracté (d'après son titre)"),
        ({}, "[Retracted] Ibuprofen", "Article rétracté (d'après son titre)"),
        # Cochrane withdraws reviews that are out of date: not a retraction.
        ({}, "WITHDRAWN: Ibuprofen for stroke", "Article retiré (« withdrawn »)"),
        ({}, "(WITHDRAWN) Ibuprofen for stroke", "Article retiré (« withdrawn »)"),
        ({}, "[Withdrawn] Ibuprofen for stroke", "Article retiré (« withdrawn »)"),
        # Other ways of writing it: to be checked, and never "retracted".
        ({}, "[WITHDRAWN: Ibuprofen for stroke].", "Retrait à vérifier"),
        ({}, "[Withdrawn article] Ibuprofen for stroke", "Retrait à vérifier"),
        ({}, "Withdrawn paper: Ibuprofen for stroke", "Retrait à vérifier"),
        ({}, "WITHDRAWN - Ibuprofen for stroke", "Retrait à vérifier"),
        ({}, "WITHDRAWN– Ibuprofen for stroke", "Retrait à vérifier"),
        ({}, "WITHDRAWN. Ibuprofen for stroke", "Retrait à vérifier"),
        ({"pubtype": ["Retracted Publication"]}, "[WITHDRAWN: Ibuprofen].", "Article rétracté"),
        ({}, "Withdrawn medicines in France: ibuprofen", None),
        ({}, "Withdrawn-drug lists: ibuprofen", None),
        ({}, "Patients withdrawn: ibuprofen in a cohort", None),
        ({}, "Retraction notice to “Ibuprofen”", "Avis de rétractation"),
        ({}, "[Expression of Concern] Ibuprofen", "Mise en garde"),
        ({}, "Ibuprofen and bleeding", None),
        ({"references": [{"reftype": "Erratum in"}]}, "Ibuprofen", None),
    ],
)  # fmt: skip
def test_retractions_and_concerns_are_flagged(champs, titre, attendu):
    texte = classement.alerte(article(titre, **champs))
    assert (texte or "").startswith(attendu or "") and bool(texte) is bool(attendu)


# --- one run -----------------------------------------------------------------

PAGES = [
    requetes.Page("medicaments/a.qmd", "Page A", "qa", ("ibuprofen",), True),
    requetes.Page(
        "medicaments/b.qmd", "Page B", "qb", ("paracetamol", "ibuprofen"), True
    ),
]
CONF_RUN = {"securite": {"titre": list(SECURITE), "resume": []}}


def faux_pubmed(par_requete, notices):
    def appel(service, params):
        if service == "esearch.fcgi":
            pmids = par_requete[params["term"]]
            if isinstance(pmids, Exception):
                raise pmids
            return {"esearchresult": {"count": str(len(pmids)), "idlist": pmids}}
        ids = params["id"].split(",")
        return {"result": {"uids": ids, **{i: notices[i] for i in ids if i in notices}}}

    return appel


def relever(par_requete, notices):
    appel = faux_pubmed(par_requete, {n["uid"]: n for n in notices})
    return veille.relever(PAGES, CONF_RUN, set(), DEBUT, FIN, appel)


def test_an_article_is_listed_once_under_its_best_page_and_named_in_the_other():
    liste = relever(
        {"qa": ["1"], "qb": ["1", "2"]},
        [notice("1", "Ibuprofen and bleeding"), notice("2", "Paracetamol safety")],
    )
    a, b = liste.sections
    assert [r.article.pmid for r in a.retenus] == ["1"]
    assert [r.article.pmid for r in b.retenus] == ["2"]
    assert b.ailleurs == (("Ibuprofen and bleeding", "Page A"),)
    assert b.total == 2


def test_two_records_with_the_same_doi_are_one_article():
    doublon = notice("9", "Ibuprofen and bleeding")
    doublon["articleids"] = [{"idtype": "doi", "value": "10.1234/A.1"}]
    liste = relever(
        {"qa": ["1", "9"], "qb": []}, [notice("1", "Ibuprofen and bleeding"), doublon]
    )
    assert len(liste.sections[0].retenus) == 1


def test_the_best_come_first_then_the_latest():
    vieux = notice("2", "Ibuprofen")
    vieux["history"] = [{"pubstatus": "entrez", "date": "2026/11/23 00:00"}]
    liste = relever(
        {"qa": ["1", "2", "3"], "qb": []},
        [notice("1", "Ibuprofen"), vieux, notice("3", "Ibuprofen and bleeding")],
    )
    assert [r.article.pmid for r in liste.sections[0].retenus] == ["3", "1", "2"]


def test_a_retraction_goes_to_the_head_once_with_every_page_it_concerns():
    liste = relever(
        {"qa": ["1"], "qb": ["1"]},
        [notice("1", "Retraction: Ibuprofen", pubtype=["Retraction Notice"])],
    )
    ((texte, retenu, pages),) = liste.alertes
    assert texte.startswith("Avis de rétractation") and retenu.article.pmid == "1"
    assert pages == ("Page A", "Page B")
    assert all(not s.retenus and not s.ailleurs for s in liste.sections)


def test_a_notice_is_not_lost_behind_the_article_whose_doi_it_shares():
    avis = notice("9", "Retraction: Ibuprofen", pubtype=["Retraction Notice"])
    avis["articleids"] = [{"idtype": "doi", "value": "10.1234/a.1"}]
    liste = relever(
        {"qa": ["1", "9"], "qb": []}, [notice("1", "Ibuprofen and bleeding"), avis]
    )
    assert [r.article.pmid for _, r, _ in liste.alertes] == ["9"]
    assert [r.article.pmid for r in liste.sections[0].retenus] == ["1"]


def test_a_page_that_fails_is_said_and_the_others_go_on():
    liste = relever(
        {"qa": pubmed.ErreurPubMed("502"), "qb": ["2"]},
        [notice("2", "Paracetamol safety")],
    )
    assert liste.sections[0].erreur == "502" and liste.sections[1].retenus
    assert "PubMed n'a pas répondu" in rendu.html_page(liste)
    assert "PubMed n'a pas répondu" in rendu.markdown(liste)


def test_when_nothing_answers_there_is_no_list():
    with pytest.raises(pubmed.ErreurPubMed):
        relever({"qa": pubmed.ErreurPubMed("x"), "qb": pubmed.ErreurPubMed("y")}, [])


# --- what is written, and where ----------------------------------------------

HOSTILES = [
    "<script>alert(1)</script> ibuprofen",
    '"><img src=x onerror=alert(1)> ibuprofen',
    "[x](javascript:alert(1)) **ibuprofen** `code` # titre",
    "](https://evil.example) ibuprofen",
    "ibuprofen\n\n# Titre\n\n<b>x</b>",
]


class Balises(HTMLParser):
    def __init__(self):
        super().__init__()
        self.vues = []

    def handle_starttag(self, tag, attrs):
        self.vues.append((tag, dict(attrs)))


@pytest.mark.parametrize("titre", HOSTILES)
@pytest.mark.parametrize("champ", ["title", "source", "pubdate"])
def test_a_hostile_record_stays_text(titre, champ):
    brut = notice("1", "Ibuprofen and bleeding")
    brut[champ] = titre
    liste = relever({"qa": ["1"], "qb": []}, [brut])
    lecteur = Balises()
    page = rendu.html_page(liste)
    lecteur.feed(page)
    assert not {"script", "img", "b", "iframe"} & {t for t, _ in lecteur.vues}
    hrefs = [a["href"] for t, a in lecteur.vues if t == "a"]
    assert hrefs == [
        "https://pubmed.ncbi.nlm.nih.gov/1/",
        "https://doi.org/10.1234/a.1",
    ]
    md = rendu.markdown(liste)
    liens = re.findall(r"(?<!\\)\]\((\S+?)\)", md)
    assert set(liens) <= set(hrefs)
    assert not re.search(r"^# Titre", md, re.MULTILINE)
    assert "<script" not in md and "<b>" not in md


def test_a_link_is_only_made_from_digits_and_a_valid_doi():
    assert rendu.lien_pubmed("123") == "https://pubmed.ncbi.nlm.nih.gov/123/"
    for mauvais in ("1/../2", "x", "", "1" * 10):
        with pytest.raises(ValueError):
            rendu.lien_pubmed(mauvais)


def test_the_list_says_it_is_private_and_gives_every_reason():
    liste = relever({"qa": ["1"], "qb": []}, [notice("1", "Ibuprofen and bleeding")])
    for texte in (rendu.html_page(liste), rendu.markdown(liste).replace("\\", "")):
        assert "Ne pas publier" in texte and "22/11/2026" in texte
        assert "dans le titre : ibuprofen (+2)" in texte
        assert "28/11/2026" in texte and "Drug Saf" in texte
    assert 'content="noindex' in rendu.html_page(liste)


def _depot(dossier, ignore):
    subprocess.run(["git", "init", "-q", str(dossier)], check=True)
    (dossier / ".gitignore").write_text(ignore, encoding="utf-8")
    return dossier


def test_the_list_goes_to_a_folder_git_ignores(tmp_path):
    veille.dossier_prive(veille.SORTIE)  # the default folder is ignored…
    for expose in ("docs", "assets", "actualites/veille", "."):  # …these are not
        with pytest.raises(ValueError):
            veille.dossier_prive(veille.ROOT / expose)
    veille.dossier_prive(tmp_path / "pas" / "encore")  # in no repository
    # Another checkout, or another repository: the same rule.
    autre = _depot(tmp_path / "autre", "prive/\n")
    veille.dossier_prive(autre / "prive")
    with pytest.raises(ValueError):
        veille.dossier_prive(autre / "public")


def test_every_file_of_the_list_must_be_ignored_not_only_one(tmp_path):
    with pytest.raises(ValueError):  # the Markdown would be taken
        veille.dossier_prive(_depot(tmp_path / "html", "*.html\n"))
    # An ignored folder that holds a file added by force: git follows that one.
    depot = _depot(tmp_path / "force", "prive/\n")
    nom = veille.fichiers(dt.date(2026, 11, 29), 7, (), depot / "prive")[1]
    nom.parent.mkdir()
    nom.write_text("x", encoding="utf-8")
    subprocess.run(["git", "-C", str(depot), "add", "-f", str(nom)], check=True)
    with pytest.raises(ValueError):
        veille.dossier_prive(depot / "prive", [nom])


@pytest.mark.parametrize(
    "reponse",
    [
        subprocess.CompletedProcess(
            [], 128, "", "fatal: detected dubious ownership in repository"
        ),
        subprocess.CompletedProcess(
            [], 128, "", "fatal: Pathspec 'x' is in submodule 'y'"
        ),
        subprocess.CompletedProcess([], 3, "", ""),
    ],
)
def test_when_git_cannot_tell_the_folder_is_refused(tmp_path, monkeypatch, reponse):
    monkeypatch.setattr(veille.subprocess, "run", lambda *a, **k: reponse)
    with pytest.raises(ValueError):
        veille.dossier_prive(tmp_path)


def test_a_folder_on_no_existing_drive_is_refused(monkeypatch):
    monkeypatch.setattr(veille.Path, "is_dir", lambda self: False)
    with pytest.raises(ValueError):
        veille.dossier_prive(veille.ROOT / "x")


def test_weekly_runs_leave_no_day_out():
    """PubMed goes on adding articles on the day of a run, and the day before counts in
    American time: the next weekly run must cover both again."""
    lundi = dt.date(2026, 11, 30)
    args = veille._arguments([])
    debut_suivant = lundi + dt.timedelta(days=7 - (args.jours - 1))
    assert debut_suivant <= lundi - dt.timedelta(days=1)


def test_a_partial_run_does_not_replace_the_full_list_of_the_day(tmp_path):
    liste = relever({"qa": ["1"], "qb": []}, [notice("1", "Ibuprofen and bleeding")])
    plein = veille.ecrire(liste, veille.fichiers(FIN, 7, (), tmp_path))
    partiel = veille.ecrire(
        dataclasses.replace(liste, choix=("ipp", "../statines")),
        veille.fichiers(FIN, 7, ("ipp", "../statines"), tmp_path),
    )
    assert [p.name for p in plein] == [
        "veille-2026-11-29-7j.html",
        "veille-2026-11-29-7j.md",
    ]
    assert re.fullmatch(
        r"veille-2026-11-29-7j-statines-ipp-[0-9a-f]{8}\.html", partiel[0].name
    )
    assert partiel[1].name == partiel[0].with_suffix(".md").name
    assert all(p.parent == tmp_path for p in plein + partiel)
    for p in partiel:
        assert "seulement les pages" in p.read_text(encoding="utf-8").replace("\\", "")


def test_different_runs_never_share_a_name(tmp_path):
    longs = tuple(
        f"medicaments/maux-courants/page-tres-longue-{i}.qmd" for i in range(4)
    )
    runs = [
        (),
        ("-",),
        ("_",),
        ("ipp", "statines"),
        ("ipp-statines",),
        longs,
        (*longs[:3], longs[3] + "x"),
    ]
    noms = [veille.fichiers(FIN, 7, r, tmp_path)[0].name for r in runs]
    assert len(set(noms)) == len(runs) and max(map(len, noms)) < 120
    # The same pages in another order are the same list.
    assert veille.fichiers(FIN, 7, ("b", "a"), tmp_path) == veille.fichiers(
        FIN, 7, ("a", "b", "a"), tmp_path
    )


def test_nothing_of_a_reading_list_is_in_the_repository():
    suivis = subprocess.run(
        ["git", "ls-files"], cwd=veille.ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    assert not [f for f in suivis if f.startswith("_veille/") or "/veille-20" in f]
    for flux in (veille.ROOT / ".github" / "workflows").glob("*.yml"):
        assert "veille" not in flux.read_text(encoding="utf-8"), flux.name


def test_the_command_writes_the_list_and_names_the_failures(
    tmp_path, monkeypatch, capsys
):
    liste = relever(
        {"qa": ["1"], "qb": pubmed.ErreurPubMed("502")}, [notice("1", "Ibuprofen")]
    )
    periodes = []
    monkeypatch.setattr(veille.requetes, "pages", lambda conf: PAGES)
    monkeypatch.setattr(
        veille, "relever", lambda *a, **k: periodes.append(a[3:5]) or liste
    )
    assert veille.main(["--sortie", str(tmp_path), "--fin", "2026-11-29"]) == 1
    sortie = capsys.readouterr()
    assert "1 articles pour 2 pages" in sortie.out and "medicaments/b.qmd" in sortie.err
    assert len(list(tmp_path.iterdir())) == 2
    # Nine days, both ends included.
    assert periodes == [(dt.date(2026, 11, 21), dt.date(2026, 11, 29))]


@pytest.mark.parametrize(
    "argv", [["--jours", "0"], ["--jours", "999"], ["--pages", "inexistante"]]
)
def test_a_command_that_makes_no_sense_is_refused(tmp_path, argv):
    assert veille.main([*argv, "--sortie", str(tmp_path)]) == 2


def test_the_command_refuses_a_folder_git_would_take():
    assert veille.main(["--sortie", str(veille.ROOT / "docs")]) == 2
