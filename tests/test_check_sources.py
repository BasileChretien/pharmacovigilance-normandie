"""Tests for tools/checks/check_sources.py, sources_ages.py and sources_rapport.py."""

import datetime as dt
import json
import re
import subprocess
from html.parser import HTMLParser

import check_sources as cs
import pytest
import sources_ages as sa
import sources_pages as sp
import sources_rapport as srap
from sources_liens import Etat, Resultat

JOUR = dt.date(2026, 11, 30)

PAGE = """---
title: "Le méthotrexate"
statut: brouillon
sources:
  - titre: "ANSM, Thésaurus"
    url: "https://ansm.sante.fr/thesaurus#p1"
    consulte_le: 2026-11-28
  - titre: "Sans date"
    url: "https://a.fr/x"
  - titre: "À remplacer"
    url: "[URL de la source]"
pour_aller_plus_loin:
  - titre: "GPR"
    url: "https://www.vidal.fr/gpr.html"
    site: VIDAL
---
Corps avec [un lien](https://corps.fr/).
"""


def lien(**autres):
    base = {
        "page": "medicaments/a.qmd",
        "titre_page": "Page A",
        "champ": "sources",
        "titre": "ANSM, Thésaurus",
        "url": "https://ansm.sante.fr/x",
        "consulte_le": dt.date(2026, 11, 28),
    }
    return cs.Lien(**{**base, **autres})


# --- reading the pages -------------------------------------------------------


def test_the_links_of_the_header_are_read_with_their_date():
    liens = cs.liens_de_page(PAGE, "medicaments/methotrexate.qmd")
    assert [(x.champ, x.url) for x in liens] == [
        ("sources", "https://ansm.sante.fr/thesaurus#p1"),
        ("sources", "https://a.fr/x"),
        ("pour_aller_plus_loin", "https://www.vidal.fr/gpr.html"),
    ]
    assert (
        liens[0].consulte_le == dt.date(2026, 11, 28) and liens[1].consulte_le is None
    )
    assert liens[0].titre_page == "Le méthotrexate"


def test_a_date_written_as_text_is_read_and_a_wrong_one_is_kept_as_written():
    for ecrit, lu in (('"2026-11-28"', dt.date(2026, 11, 28)), ('"hier"', "hier")):
        page = PAGE.replace("consulte_le: 2026-11-28", f"consulte_le: {ecrit}")
        assert cs.liens_de_page(page, "a.qmd")[0].consulte_le == lu


def test_a_page_without_a_header_or_with_a_broken_one_has_no_link():
    assert cs.liens_de_page("Bonjour", "a.qmd") == []
    assert cs.liens_de_page("---\ntitle: x\nsources: rien\n---\n", "a.qmd") == []


@pytest.mark.parametrize(
    "casse",
    [
        ("2026-11-28", "2026-02-30"),
        ('title: "Le', "title: [Le"),
        (PAGE, "---\nmot\n---\n"),
    ],
)
def test_a_header_that_cannot_be_read_names_its_page(casse):
    with pytest.raises(ValueError, match="medicaments/a.qmd"):
        cs.liens_de_page(PAGE.replace(*casse), "medicaments/a.qmd")


def test_the_copies_of_the_site_in_worktrees_are_not_read(tmp_path, monkeypatch):
    monkeypatch.setattr(sp.cc, "ROOT", tmp_path)
    for dossier in (".", ".claude/worktrees/x"):
        fichier = tmp_path / dossier / "actualites" / "revues.qmd"
        fichier.parent.mkdir(parents=True)
        fichier.write_text(PAGE, encoding="utf-8")
    assert {x.page for x in cs.liens_du_site()} == {"actualites/revues.qmd"}


def test_every_page_of_the_site_is_read():
    liens = cs.liens_du_site()
    assert len({x.page for x in liens}) > 60 and len(liens) > 500
    assert all(x.url.startswith("https://") for x in liens)


# --- ages --------------------------------------------------------------------


@pytest.mark.parametrize(
    "debut, mois, fin",
    [
        (dt.date(2026, 11, 30), 12, dt.date(2027, 11, 30)),
        (dt.date(2026, 1, 31), 1, dt.date(2026, 2, 28)),
        (dt.date(2027, 12, 31), 2, dt.date(2028, 2, 29)),
        (dt.date(2025, 12, 31), 18, dt.date(2027, 6, 30)),
    ],
)
def test_months_are_calendar_months(debut, mois, fin):
    assert sa.ajouter_mois(debut, mois) == fin


def test_a_source_is_old_the_day_after_its_twelve_months():
    veille, jour = dt.date(2025, 11, 29), dt.date(2025, 11, 30)
    liens = [
        lien(consulte_le=veille, titre="vieille"),
        lien(consulte_le=jour, titre="juste"),
    ]
    anciennes = sa.sources_anciennes(liens, JOUR, 12, {})
    assert [a.lien.titre for a in anciennes] == ["vieille"]
    assert "29/11/2025" in anciennes[0].constat


def test_a_missing_unreadable_or_future_date_is_said():
    liens = [
        lien(consulte_le=None),
        lien(consulte_le="hier"),
        lien(consulte_le=dt.date(2027, 1, 1)),
    ]
    constats = [a.constat for a in sa.sources_anciennes(liens, JOUR, 12, {})]
    assert (
        "sans date" in constats[0].lower()
        and "illisible" in constats[1]
        and "futur" in constats[2]
    )


def test_further_reading_has_no_date_and_a_page_may_be_excused_from_one():
    liens = [
        lien(champ="pour_aller_plus_loin", consulte_le=None),
        lien(page="actualites/fil.qmd", consulte_le=None),
    ]
    assert (
        sa.sources_anciennes(
            liens, JOUR, 12, {"actualites/fil.qmd": "relevé chaque semaine"}
        )
        == []
    )
    # Excused from having a date, not from its age when there is one.
    vieux = [lien(page="actualites/fil.qmd", consulte_le=dt.date(2020, 1, 1))]
    assert len(sa.sources_anciennes(vieux, JOUR, 12, {"actualites/fil.qmd": "x"})) == 1


def jeu(**autres):
    return {
        "nom": "BDPM",
        "fichier": "data/x.json",
        "champ": "mis_a_jour",
        "mois": 1,
        "commande": "cmd",
        "pages": "a",
        **autres,
    }


def test_a_data_file_past_its_rhythm_is_listed(tmp_path):
    fichier = tmp_path / "data" / "x.json"
    fichier.parent.mkdir()
    for date, vieux in (("2026-10-29", True), ("2026-10-30", False)):
        fichier.write_text(json.dumps({"mis_a_jour": date}), encoding="utf-8")
        assert bool(sa.donnees_anciennes([jeu()], JOUR, tmp_path)) is vieux


def test_a_data_file_dated_in_the_future_is_listed(tmp_path):
    (tmp_path / "x.json").write_text('{"mis_a_jour": "2062-11-29"}', encoding="utf-8")
    vieilles = sa.donnees_anciennes([jeu(fichier="x.json")], JOUR, tmp_path)
    assert len(vieilles) == 1
    texte = srap.markdown(bilan(donnees=vieilles))
    assert "futur" in texte and "29/11/2062" in texte
    # The year of the data may not be over yet.
    (tmp_path / "x.json").write_text('{"annee": 2026}', encoding="utf-8")
    assert (
        sa.donnees_anciennes([jeu(fichier="x.json", champ="annee")], JOUR, tmp_path)
        == []
    )


def test_a_year_of_data_runs_from_its_last_day(tmp_path):
    (tmp_path / "x.json").write_text('{"annee": 2025}', encoding="utf-8")
    entree = jeu(fichier="x.json", champ="annee", mois=18)
    assert sa.donnees_anciennes([entree], dt.date(2027, 6, 30), tmp_path) == []
    assert len(sa.donnees_anciennes([entree], dt.date(2027, 7, 1), tmp_path)) == 1


@pytest.mark.parametrize(
    "contenu", [None, "pas du json", "{}", '{"mis_a_jour": "hier"}', "[]"]
)
def test_a_data_file_without_a_readable_date_is_listed(tmp_path, contenu):
    if contenu is not None:
        (tmp_path / "x.json").write_text(contenu, encoding="utf-8")
    vieilles = sa.donnees_anciennes([jeu(fichier="x.json")], JOUR, tmp_path)
    assert len(vieilles) == 1 and vieilles[0].date is None


# --- the limits of the project -----------------------------------------------


def test_the_limits_file_names_files_fields_and_commands_that_exist():
    limites = sa.lire_limites()
    assert limites["sources_mois"] == 12
    noms = {d["fichier"] for d in limites["donnees"]}
    assert {
        "data/bdpm-liens.json",
        "data/openmedic-normandie.json",
        "data/crpv-france.json",
        "data/vigiking-archives.json",
    } <= noms
    vieilles = sa.donnees_anciennes(limites["donnees"], JOUR, cs.ROOT)
    assert all(v.date is not None for v in vieilles)
    for d in limites["donnees"]:
        assert d["mois"] >= 1
        for script in re.findall(r"tools/build/\w+\.py", d["commande"]):
            assert (cs.ROOT / script).exists(), script
    for page in limites["pages_sans_date"]:
        assert (cs.ROOT / page).exists(), page


def test_a_page_excused_from_a_date_has_a_source_without_one():
    limites = sa.lire_limites()
    sans = {
        x.page
        for x in cs.liens_du_site()
        if x.champ == "sources" and x.consulte_le is None
    }
    assert set(limites["pages_sans_date"]) <= sans


@pytest.mark.parametrize(
    "casse",
    [
        "",
        "sources_mois: douze",
        "sources_mois: 12\ndonnees:\n  - nom: x",
        "sources_mois: 0\ndonnees: []\npages_sans_date: {}",
        "a: [",
        "sources_mois: true\ndonnees: []\npages_sans_date: {}",
    ],
)
def test_a_broken_limits_file_is_refused(tmp_path, casse):
    fichier = tmp_path / "limites.yml"
    fichier.write_text(casse, encoding="utf-8")
    with pytest.raises(ValueError):
        sa.lire_limites(fichier)


# --- report ------------------------------------------------------------------

LIENS = [
    lien(url="https://a.fr/mort", titre="Source morte"),
    lien(
        url="https://a.fr/bouge",
        titre="Source déplacée",
        page="bon-usage/b.qmd",
        titre_page="Page B",
    ),
    lien(url="https://a.fr/main", titre="Source refusée"),
    lien(url="https://a.fr/muet", titre="Source muette"),
    lien(url="https://a.fr/ok", titre="Source bonne"),
    lien(url="https://a.fr/suit", titre="Source qui suit"),
    lien(
        url="https://a.fr/mort",
        titre="Même lien ailleurs",
        page="bon-usage/b.qmd",
        titre_page="Page B",
        champ="pour_aller_plus_loin",
    ),
]
RESULTATS = {
    "https://a.fr/mort": Resultat(Etat.MORT, "N'existe plus (réponse 404)."),
    "https://a.fr/bouge": Resultat(
        Etat.DEPLACE, "Renvoie vers un autre site : b.fr.", "https://b.fr/?a=1&b=2"
    ),
    "https://a.fr/main": Resultat(Etat.MAIN, "Le site refuse le script (réponse 403)."),
    "https://a.fr/muet": Resultat(Etat.MUET, "Pas de réponse."),
    "https://a.fr/ok": Resultat(Etat.BON, "Répond."),
    "https://a.fr/suit": Resultat(Etat.BON, "Répond.", "https://a.fr/nouveau"),
}


def bilan(resultats=RESULTATS, liens=LIENS, anciennes=(), donnees=()):
    return srap.Bilan(JOUR, tuple(liens), resultats, tuple(anciennes), tuple(donnees))


def test_the_report_counts_links_and_addresses():
    b = bilan()
    assert b.compte(Etat.MORT) == (1, 2)  # one address, two links
    assert b.compte(Etat.BON) == (2, 2)


def test_the_report_says_by_page_what_is_wrong_and_what_to_do():
    texte = srap.markdown(bilan())
    corriger = re.split(r"^## ", texte, flags=re.MULTILINE)[2]
    assert corriger.startswith("À corriger")
    assert corriger.index("### Page B") < corriger.index(
        "### Page A"
    )  # in the order of the paths
    assert (
        "Même lien ailleurs" in corriger
        and "Source morte" in corriger
        and "Source déplacée" in corriger
    )
    assert corriger.count("Que faire") == 3
    assert "Source refusée" not in corriger and "Source refusée" in texte
    assert "Source bonne" not in texte


def test_the_report_lists_old_sources_and_data_with_what_to_do():
    ancien = sa.Ancienne(lien(titre="Vieille"), "Consultée le 01/01/2020.")
    donnee = sa.Donnee(
        "Base BDPM",
        "data/x.json",
        dt.date(2026, 1, 1),
        1,
        "uv run python cmd.py",
        "fiches",
    )
    for rendre in (srap.markdown, srap.html_page):
        texte = rendre(bilan(anciennes=[ancien], donnees=[donnee]))
        assert (
            "Vieille" in texte
            and "Base BDPM" in texte
            and "cmd.py" in texte
            and "01/01/2026" in texte
        )


def test_a_report_without_anything_to_do_says_so():
    texte = srap.markdown(
        bilan({"https://a.fr/ok": RESULTATS["https://a.fr/ok"]}, [LIENS[4]])
    )
    assert "Rien à corriger" in texte


def test_a_report_without_the_links_says_they_were_not_looked_at():
    texte = srap.markdown(bilan({}, LIENS))
    assert "n'ont pas été ouverts" in texte and "Rien à corriger" not in texte


class _Balises(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ouvertes, self.liens = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ("meta", "br"):
            self.ouvertes.append(tag)
        if tag == "a":
            self.liens.append(dict(attrs)["href"])

    def handle_endtag(self, tag):
        assert self.ouvertes.pop() == tag


def test_the_html_report_is_whole_and_safe():
    mechant = {
        "https://a.fr/mort": Resultat(
            Etat.DEPLACE, "Titre <script>x</script> & co", "javascript:alert(1)"
        )
    }
    liens = [
        lien(url="https://a.fr/mort", titre='Titre "cité" <b>', titre_page="P <i>")
    ]
    page = srap.html_page(bilan(mechant, liens))
    lecteur = _Balises()
    lecteur.feed(page)
    assert lecteur.ouvertes == []
    assert "<script" not in page and "<b>" not in page and "<i>" not in page
    assert lecteur.liens and all(
        h.startswith(("https://", "http://", "#")) for h in lecteur.liens
    )
    assert '<html lang="fr">' in page and "noindex" in page


def test_an_address_that_is_not_one_is_shown_without_a_link():
    url = "https://[mal/x"
    b = bilan({url: Resultat(Etat.SUSPECT, "Adresse mal écrite.")}, [lien(url=url)])
    assert b.compte(Etat.SUSPECT) == (1, 1)
    for rendre in (srap.markdown, srap.html_page):
        assert "Adresse mal écrite" in rendre(b) and "[mal" not in rendre(b)


def test_the_markdown_report_neither_notifies_nor_runs_html():
    mechant = {
        "https://a.fr/mort": Resultat(
            Etat.SUSPECT, "Titre : « @equipe #12 <img src=x> [a](b) »"
        )
    }
    texte = srap.markdown(bilan(mechant, [lien(url="https://a.fr/mort")]))
    assert (
        "<img" not in texte
        and "\\@equipe" in texte
        and "\\#12" in texte
        and "](b)" not in texte
    )


def test_the_report_counts_in_french():
    texte = srap.markdown(bilan())
    assert re.search(r"mort : 1 adresse .{0,2}2 liens", texte)
    assert re.search(r"suspect : 0 adresse .{0,2}0 lien[^s]", texte)
    assert "7 liens" in texte and "2 pages" in texte


def test_the_links_to_check_by_hand_are_grouped_by_site_too():
    texte = srap.markdown(bilan())
    assert re.search(r"a\\?\.fr : 1 lien", texte)


# --- command -----------------------------------------------------------------


@pytest.fixture
def sortie(tmp_path, monkeypatch):
    monkeypatch.setattr(cs, "SORTIE", tmp_path / "rapport")
    monkeypatch.setattr(cs, "_aujourdhui", lambda: JOUR)
    monkeypatch.setattr(cs, "liens_du_site", lambda: list(LIENS))
    monkeypatch.setattr(
        sa,
        "lire_limites",
        lambda: {"sources_mois": 12, "donnees": [], "pages_sans_date": {}},
    )
    return tmp_path / "rapport"


def faux_reseau(monkeypatch, resultats):
    vues = []

    def verifier_tout(urls, client, suivi=None):
        vues.extend(urls)
        return {u: resultats[u] for u in urls}

    monkeypatch.setattr(cs.sources_liens, "verifier_tout", verifier_tout)
    return vues


def test_a_run_writes_both_reports_and_fails_when_there_is_something_to_correct(
    sortie, monkeypatch, capsys
):
    vues = faux_reseau(monkeypatch, RESULTATS)
    assert cs.main([]) == 1
    assert sorted(f.name for f in sortie.iterdir()) == [
        "sources-2026-11-30.html",
        "sources-2026-11-30.md",
    ]
    assert len(vues) == len(set(vues)) == 6
    assert "1 mort" in capsys.readouterr().out


def test_a_run_with_only_links_to_check_by_hand_passes(sortie, monkeypatch):
    monkeypatch.setattr(cs, "liens_du_site", lambda: [LIENS[2], LIENS[4]])
    faux_reseau(monkeypatch, RESULTATS)
    assert cs.main([]) == 0


def test_a_run_without_the_network_reads_the_dates_only(sortie, monkeypatch):
    vues = faux_reseau(monkeypatch, RESULTATS)
    assert cs.main(["--dates"]) == 0
    assert vues == [] and (sortie / "sources-2026-11-30-dates.html").exists()


def test_a_run_may_look_at_some_pages_only_without_replacing_the_whole_report(
    sortie, monkeypatch
):
    vues = faux_reseau(monkeypatch, RESULTATS)
    assert cs.main(["--pages", "bon-usage"]) == 1
    assert sorted(vues) == ["https://a.fr/bouge", "https://a.fr/mort"]
    noms = {f.name for f in sortie.iterdir()}
    assert len(noms) == 2 and "sources-2026-11-30.html" not in noms
    assert cs.main(["--pages", "nulle-part"]) == 2


def test_a_run_may_look_at_some_sites_only(sortie, monkeypatch):
    autre = lien(url="https://www.b.fr/x")
    monkeypatch.setattr(cs, "liens_du_site", lambda: [LIENS[4], autre])
    vues = faux_reseau(monkeypatch, {autre.url: Resultat(Etat.BON, "Répond.")})
    assert cs.main(["--sites", "b.fr"]) == 0
    assert vues == [autre.url]
    noms = {f.name for f in sortie.iterdir()}
    assert noms == {"sources-2026-11-30-b-fr.html", "sources-2026-11-30-b-fr.md"}
    assert "b.fr" in (sortie / "sources-2026-11-30-b-fr.md").read_text("utf-8")
    assert cs.main(["--sites", "nulle-part.fr"]) == 2


def test_a_run_on_one_site_passes_over_an_address_that_is_not_one(sortie, monkeypatch):
    bon = lien(url="https://a.fr/ok")
    monkeypatch.setattr(cs, "liens_du_site", lambda: [lien(url="https://[mal/x"), bon])
    vues = faux_reseau(monkeypatch, RESULTATS)
    assert cs.main(["--sites", "a.fr"]) == 0 and vues == ["https://a.fr/ok"]


def test_a_page_that_cannot_be_read_stops_the_run_and_is_named(
    sortie, monkeypatch, capsys
):
    def casse():
        raise ValueError("medicaments/a.qmd : en-tête illisible")

    monkeypatch.setattr(cs, "liens_du_site", casse)
    assert cs.main(["--dates"]) == 2
    assert "medicaments/a.qmd" in capsys.readouterr().err


def test_a_run_without_any_answer_is_a_network_failure_not_a_list_of_dead_links(
    sortie, monkeypatch, capsys
):
    faux_reseau(
        monkeypatch,
        {u: Resultat(Etat.MUET, "Pas de réponse.", genre="silence") for u in RESULTATS},
    )
    assert cs.main([]) == 2
    assert not sortie.exists() and "connexion" in capsys.readouterr().err


def test_a_broken_limits_file_stops_the_run(sortie, monkeypatch, capsys):
    def casse():
        raise ValueError("limites illisibles")

    monkeypatch.setattr(sa, "lire_limites", casse)
    assert cs.main(["--dates"]) == 2
    assert "limites illisibles" in capsys.readouterr().err


def test_the_report_folder_is_ignored_by_git():
    for nom in ("sources-2026-11-30.html", "sources-2026-11-30.md"):
        vu = subprocess.run(
            [
                "git",
                "-C",
                str(cs.ROOT),
                "check-ignore",
                "-q",
                str(cs.ROOT / "_controle-sources" / nom),
            ],
            check=False,
        )
        assert vu.returncode == 0
    assert cs.ROOT / "_controle-sources" == cs.SORTIE
