"""Tests for tools/build/make_revues_page.py, and for what keeps the journal feed apart:
its label, its place, and the build it must never break."""

import copy
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import make_revues_page as mp
import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "actualites" / "revues.qmd"

ARTICLE = {
    "doi": "10.1002/pds.70536",
    "titre": "A study of something",
    "date": "2026-11-20",
    "langue": "en",
    "nature": None,
    "etat": None,
}
DATA = {
    "approuvee_par": None,
    "approuvee_le": None,
    "jours": 30,
    "non_suivies": ["British Journal of Clinical Pharmacology"],
    "revues": [
        {
            "id": "pds",
            "nom": "Pharmacoepidemiology and Drug Safety",
            "editeur": "Wiley",
            "origine": "crossref",
            "releve_le": "2026-11-30",
            "depuis": "2026-10-31",
            "echec_le": None,
            "total": 1,
            "articles": [ARTICLE],
        }
    ],
}


def page(articles=None, **bloc):
    data = copy.deepcopy(DATA)
    if articles is not None:
        bloc = {"articles": articles, "total": len(articles), **bloc}
    data["revues"][0].update(bloc)
    return mp.contenu(data)


class Balises(HTMLParser):
    def __init__(self):
        super().__init__()
        self.vues = []

    def handle_starttag(self, tag, attrs):
        self.vues.append((tag, dict(attrs)))


def balises(texte):
    lecteur = Balises()
    for bloc in re.findall(r"```\{=html\}\n(.*?)\n```", texte, re.DOTALL):
        lecteur.feed(bloc)
    return lecteur.vues


def test_an_article_shows_its_date_then_its_title_linked_to_its_doi():
    texte = page()
    # The long word may break with a hyphen on a 320 px screen.
    assert "## Pharmaco&shy;epidemiology and Drug Safety {#revue-pds}" in texte
    assert '<time datetime="2026-11-20">20/11/2026</time>' in texte
    assert (
        '<p class="fil-titre" lang="en"><a href="https://doi.org/10.1002/pds.70536">'
        "A study of something</a></p>" in texte
    )


def test_each_list_says_when_and_where_it_was_read_and_since_when():
    texte = page()
    assert (
        'Relevé le <time datetime="2026-11-30">30/11/2026</time> sur Crossref' in texte
    )
    assert 'depuis le <time datetime="2026-10-31">31/10/2026</time>' in texte
    assert "1 article" in texte and "1 articles" not in texte


def test_a_french_title_is_not_marked_as_english():
    texte = page(
        [{**ARTICLE, "langue": "fr", "titre": "Méthadone\xa0: état des lieux"}]
    )
    assert '<p class="fil-titre"><a' in texte and 'lang="' not in texte


@pytest.mark.parametrize(
    "titre",
    [
        "<script>alert(1)</script>",
        '"><img src=x onerror=alert(1)>',
        "' onmouseover='alert(1)",
        "```\n\n# Titre\n\n```{=html}\n<script>",
        "{{< include ../secret.md >}}",
        "{{< meta title >}} ::: {.a-retenir}",
        "[lien](javascript:alert(1)) **gras** $x$ <!-- -->",
        "</p></li></ul>",
        "&lt;script&gt;",
    ],
)
def test_a_hostile_title_stays_text(titre):
    texte = page([{**ARTICLE, "titre": titre}])
    attendu = {"p", "a", "ul", "li", "time", "strong"}
    vues = balises(texte)
    assert {tag for tag, _ in vues} <= attendu
    assert all(not a.startswith("on") for _, attrs in vues for a in attrs)
    liens = [attrs["href"] for tag, attrs in vues if tag == "a"]
    assert liens == ["https://doi.org/10.1002/pds.70536"]
    assert "{{<" not in texte and "<script" not in texte
    # Nothing closes the raw HTML block early: its fences stay in pairs.
    assert len(re.findall(r"^```", texte, re.MULTILINE)) % 2 == 0
    corps = re.sub(r"```\{=html\}\n.*?\n```", "", texte, flags=re.DOTALL)
    assert "alert" not in corps and "secret" not in corps


@pytest.mark.parametrize(
    "doi", ["javascript:alert(1)", 'x" onclick="', "10.1/a", None, 3]
)
def test_an_article_without_a_valid_doi_is_never_linked(doi):
    texte = page([{**ARTICLE, "doi": doi}, ARTICLE])
    assert texte.count("<li") == 1
    assert "javascript" not in texte and "onclick" not in texte


@pytest.mark.parametrize(
    ("champs", "texte_attendu"),
    [
        ({"nature": "retractation"}, "Avis de rétractation d'un article"),
        ({"nature": "mise-en-garde"}, "Mise en garde de la revue sur un article"),
        ({"nature": "correction"}, "Correction d'un article"),
        ({"etat": "retracte"}, "Article rétracté"),
        ({"etat": "mise-en-garde"}, "Article sous mise en garde de la revue"),
        ({"etat": "corrige"}, "Article corrigé depuis"),
        ({"etat": "retracte-en-partie"}, "Article rétracté en partie"),
        ({"etat": "a-verifier"}, "Rétractation et rétablissement signalés"),
        ({"nature": "retractation-partielle"}, "Avis de rétractation partielle"),
        ({"nature": "a-verifier"}, "Avis de rétractation possible"),
    ],
)
def test_retractions_and_corrections_are_marked_before_the_title(champs, texte_attendu):
    texte = page([{**ARTICLE, **champs}])
    assert f"<strong>{texte_attendu}" in texte
    assert texte.index(texte_attendu) < texte.index("A study of something")
    assert "<strong>" not in page([ARTICLE])


def test_a_title_of_undetermined_language_has_no_language_of_its_own():
    assert ' lang="en"' in page([ARTICLE])
    assert " lang=" not in page([{**ARTICLE, "langue": None}])


def test_a_failure_is_said_with_the_date_of_the_list_kept():
    texte = page(echec_le="2026-12-07")
    # A failure may also be an answer that could not be read (a changed ISSN).
    assert "lecture de Crossref a échoué le" in texte and "07/12/2026" in texte
    assert "liste précédente est gardée" in texte and "30/11/2026" in texte


def test_a_list_from_the_feed_says_so():
    texte = page(origine="rss", echec_le="2026-11-30", repris=0)
    assert "flux RSS de l'éditeur" in texte and "lecture de Crossref a échoué" in texte
    assert "ne signale pas" in texte  # a feed does not say what was retracted
    assert "liste précédente" not in texte
    texte = page(origine="rss", echec_le="2026-11-30", repris=1)
    assert "1 article repris de la liste précédente" in texte


def test_a_journal_never_read_says_so_instead_of_an_empty_list():
    texte = page([], releve_le=None, depuis=None, origine=None, echec_le="2026-12-07")
    assert "pas encore pu être relevée" in texte and "<ul" not in texte


def test_a_journal_without_recent_articles_says_so():
    texte = page([])
    assert "aucun article" in texte.lower() and "<ul" not in texte


def test_a_list_cut_short_says_how_many_are_missing():
    assert "les 1 plus récents sur 47" not in page(total=1)
    texte = page(total=47)
    assert "47 articles" in texte and "seuls les 1 plus récents" in texte


def test_the_choice_of_journals_is_a_proposal_until_both_centres_approve_it():
    assert "[Liste des revues à valider par les deux CRPV]" in mp.contenu(DATA)
    ok = {
        **DATA,
        "approuvee_par": "CRPV de Caen et de Rouen",
        "approuvee_le": "2027-01-15",
    }
    texte = mp.contenu(ok)
    assert "à valider" not in texte
    assert "CRPV de Caen et de Rouen" in texte and "15/01/2027" in texte


def test_the_journals_left_out_are_named():
    assert "British Journal of Clinical Pharmacology" in mp.contenu(DATA)
    assert "Ne sont pas suivies" not in mp.contenu({**DATA, "non_suivies": []})


@pytest.mark.parametrize("data", [None, {}, [], {"revues": None}, {"revues": [3]}])
def test_no_data_says_the_lists_have_not_been_read(data):
    assert "pas encore pu être relevées" in mp.contenu(data)


def test_a_damaged_file_leaves_the_published_list_in_place(tmp_path, monkeypatch):
    sortie = tmp_path / "revues.md"
    sortie.write_text("avant", encoding="utf-8")
    donnees = tmp_path / "revues-articles.json"
    donnees.write_text("{", encoding="utf-8")
    monkeypatch.setattr(mp, "DATA", donnees)
    monkeypatch.setattr(mp, "OUT", sortie)
    assert mp.main() == 1
    assert sortie.read_text(encoding="utf-8") == "avant"


def test_the_committed_include_is_the_one_of_the_committed_data():
    data = json.loads(mp.DATA.read_text(encoding="utf-8"))
    assert mp.OUT.read_text(encoding="utf-8") == mp.fichier(data)


# --- safeguards --------------------------------------------------------------


def test_the_page_says_it_is_automatic_unreviewed_and_for_professionals():
    texte = PAGE.read_text(encoding="utf-8")
    assert "public: [professionnels]" in texte
    assert "statut: brouillon" in texte
    corps = texte.split("---", 2)[2]
    boite = corps[: corps.index("{{< include")]  # above the list
    for phrase in (
        "Liste automatique, non relue",
        "professionnels de santé",
        "Un titre seul ne doit jamais faire modifier un traitement",
        "Personne ne relit",
    ):
        assert phrase in boite, phrase


def test_the_page_stays_out_of_the_site_search():
    # Measured on 29/11/2026 (docs/relecture.md): a patient who searches rosuvastatine would
    # have been shown the title of a case report.
    assert re.search(r"^search: false$", PAGE.read_text(encoding="utf-8"), re.MULTILINE)


def test_nothing_of_the_feed_is_on_the_home_page_or_in_patient_sections():
    permis = {
        "actualites/revues.qmd",
        "actualites/index.qmd",
        "a-propos/politique-editoriale.qmd",
    }
    for source in ROOT.rglob("*.qmd"):
        chemin = source.relative_to(ROOT).as_posix()
        if chemin.startswith((".", "_", "docs/", "node_modules/")) or chemin in permis:
            continue
        texte = source.read_text(encoding="utf-8")
        assert "_includes/revues.md" not in texte, chemin
        assert not re.search(r"\brevues\.(?:qmd|html)", texte), chemin


def test_the_editorial_policy_and_the_news_page_say_it_is_not_reviewed():
    for nom in ("actualites/index.qmd", "a-propos/politique-editoriale.qmd"):
        texte = (ROOT / nom).read_text(encoding="utf-8")
        assert "revues de pharmacovigilance" in texte, nom
        assert "à valider par les deux CRPV" in texte, nom
        assert "Seul le fil des alertes" not in texte, nom
        assert "Deux listes sont mises à jour" not in texte, nom
        # Markup is removed and an endless title is cut: not "tels quels".
        assert "tels quels" not in texte, nom


def test_the_feed_cannot_break_the_pages_build():
    flux = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    etape = flux[flux.index("Refresh the journal feed") :].split("- name:", 1)[0]
    assert "continue-on-error: true" in etape
    assert "timeout-minutes:" in etape
    for script in ("fetch_revues.py ||", "make_revues_page.py ||"):
        assert script in etape
