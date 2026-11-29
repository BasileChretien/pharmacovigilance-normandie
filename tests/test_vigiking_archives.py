"""Tests for tools/build/fetch_vigiking.py and make_vigiking_page.py (archive of Vigiking)."""

import re

import fetch_vigiking as fv
import make_vigiking_page as mp

# Same structure as https://www.rfcrpv.fr/bulletins-des-crpv/vigiking-rouen-caen/
PAGE = """
<main>
<article>
<header>
<h2>
<a href="https://www.rfcrpv.fr/bulletins-des-crpv/vigiking-rouen-caen/avril-2025/">
Avril 2025                    </a>
</h2>
</header>
<div class="content">
<p>
<p>Rappel sur les benzodiazépines et leurs risques ;<br />
Syndrome de sevrage et nécessité d&rsquo;un arrêt progressif ;</p>
</p>
</div>
<footer>
<div class="wp-block-button">
<a href="https://www.rfcrpv.fr/wp-content/uploads/2025/11/Vigiking-2025-04.pdf" class="wp-block-button__link" target="_blank">Télécharger le fichier</a>
</div>
</footer>
</article>
<article>
<header><h2><a href="https://www.rfcrpv.fr/bulletins-des-crpv/vigiking-rouen-caen/septembre-octobre-2018/">
Septembre – Octobre 2018 </a></h2></header>
<div class="content"><p>
</p></div>
<footer><div class="wp-block-button">
<a href="https://www.rfcrpv.fr/wp-content/uploads/2017/08/VIGIKING-2018-09-10.pdf" class="wp-block-button__link">Télécharger le fichier</a>
</div></footer>
</article>
<article>
<header><h2><a href="https://elsewhere.example/vigiking/">Mars 2018</a></h2></header>
<div class="content"><p>Un lien hors du site du réseau</p></div>
<footer><a href="https://elsewhere.example/x.pdf" class="wp-block-button__link">Télécharger</a></footer>
</article>
<article>
<header><h2><a href="https://www.rfcrpv.fr/actualites/autre-chose/">Une actualité</a></h2></header>
<div class="content"><p>Pas un numéro : pas de PDF.</p></div>
</article>
</main>
"""


def test_each_issue_keeps_its_title_month_topics_and_links():
    numeros = fv.parse_numeros(PAGE)
    assert len(numeros) == 2  # the off-site one and the one without a PDF are dropped
    avril = numeros[0]
    assert avril == {
        "titre": "Avril 2025",
        "mois": "2025-04",
        "page": "https://www.rfcrpv.fr/bulletins-des-crpv/vigiking-rouen-caen/avril-2025/",
        "pdf": "https://www.rfcrpv.fr/wp-content/uploads/2025/11/Vigiking-2025-04.pdf",
        "sujets": [
            "Rappel sur les benzodiazépines et leurs risques",
            "Syndrome de sevrage et nécessité d’un arrêt progressif",
        ],
    }


def test_a_double_issue_takes_its_first_month_and_may_list_no_topic():
    double = fv.parse_numeros(PAGE)[1]
    assert double["titre"] == "Septembre – Octobre 2018"
    assert double["mois"] == "2018-09"
    assert double["sujets"] == []


def test_the_table_links_each_issue_and_says_when_topics_are_missing():
    data = {
        "source": fv.SOURCE,
        "consulte_le": "2026-11-27",
        "numeros": fv.parse_numeros(PAGE),
    }
    html = mp.table(data)
    assert html.count("<tr>") == 3  # header + 2 issues
    assert (
        '<a href="https://www.rfcrpv.fr/bulletins-des-crpv/vigiking-rouen-caen/avril-2025/">Avril 2025</a>'
        in html
    )
    assert (
        '>PDF<span class="visually-hidden"> d’avril 2025</span></a>' in html
    )  # unique link names
    assert "<li>Rappel sur les benzodiazépines et leurs risques</li>" in html
    assert "Sommaire non indiqué sur le site du réseau" in html


def test_the_topics_column_gets_most_of_the_width():
    """Quarto shares out columns without widths evenly (33 % each)."""
    data = {"source": fv.SOURCE, "consulte_le": "2026-11-27", "numeros": fv.parse_numeros(PAGE)}
    widths = [int(w) for w in re.findall(r'<col style="width: (\d+)%">', mp.table(data))]
    assert len(widths) == 3 and sum(widths) == 100 and widths[1] == max(widths)


def test_issue_text_from_the_network_is_escaped():
    data = {
        "source": fv.SOURCE,
        "consulte_le": "2026-11-27",
        "numeros": [
            {
                "titre": "Mai 2024",
                "mois": "2024-05",
                "page": fv.SOURCE,
                "pdf": fv.SOURCE + "x.pdf",
                "sujets": ["<script>x</script>"],
            }
        ],
    }
    assert "<script>" not in mp.table(data)


def test_the_page_says_when_and_where_the_list_was_read():
    data = {
        "source": fv.SOURCE,
        "consulte_le": "2026-11-27",
        "numeros": fv.parse_numeros(PAGE),
    }
    assert "relevée le 27/11/2026" in mp.releve(data)
    assert f'href="{fv.SOURCE}"' in mp.releve(data)
    assert "2 numéros" in mp.releve(data)


def test_the_month_is_found_when_the_title_goes_on_after_the_year():
    assert fv._mois("Janvier – Février 2020 – N°38") == "2020-01"
    assert fv._mois("Sans date") is None


def _article(contenu, classe="content"):
    return (
        '<article><header><h2><a href="https://www.rfcrpv.fr/bulletins-des-crpv/vigiking-rouen-caen/mai-2024/">'
        f'Mai 2024</a></h2></header><div class="{classe}">{contenu}</div>'
        '<footer><div class="wp-block-button"><a href="https://www.rfcrpv.fr/wp-content/uploads/2024/06/Vigiking-2024-05.pdf" '
        'class="wp-block-button__link">Télécharger le fichier</a></div></footer></article>'
    )


def test_topics_in_separate_paragraphs_stay_separate():
    numero = fv.parse_numeros(
        _article("<p>Troubles de la pigmentation</p>\n<p>Neuropathie périphérique</p>")
    )[0]
    assert numero["sujets"] == [
        "Troubles de la pigmentation",
        "Neuropathie périphérique",
    ]


def test_the_pdf_is_the_download_button_not_a_link_inside_the_topics():
    contenu = '<p>Voir <a href="https://ansm.sante.fr/document.pdf">la lettre de l’ANSM</a> ; Autre sujet</p>'
    numero = fv.parse_numeros(_article(contenu))[0]
    assert (
        numero["pdf"]
        == "https://www.rfcrpv.fr/wp-content/uploads/2024/06/Vigiking-2024-05.pdf"
    )
    assert numero["sujets"] == ["Voir la lettre de l’ANSM", "Autre sujet"]


def test_a_content_block_with_another_class_or_a_nested_block_keeps_its_topics():
    contenu = '<div class="extrait"><p>Premier sujet</p></div><p>Second sujet</p>'
    assert fv.parse_numeros(_article(contenu, "content entry"))[0]["sujets"] == [
        "Premier sujet",
        "Second sujet",
    ]


def test_no_elision_before_h():
    assert mp._de("Hors-série 2021") == "de hors-série 2021"
    assert mp._de("Avril 2025") == "d’avril 2025"


def test_a_block_whose_class_only_starts_with_content_is_not_the_content():
    contenu = "<p>Sujet</p>"
    article = _article(contenu).replace(
        '<div class="content">',
        '<div class="content-header"><p>En-tête</p></div>'
        '<div class="entry-content-meta"><p>Méta</p></div><div class="content">',
    )
    assert fv.parse_numeros(article)[0]["sujets"] == ["Sujet"]


def test_content_among_other_classes_is_the_content():
    article = _article("<p>Sujet</p>", classe="entry content wp-block")
    assert fv.parse_numeros(article)[0]["sujets"] == ["Sujet"]


# --- data/vigiking-complements.json, kept by hand -------------------------------------

RESEAU = {
    "source": fv.SOURCE,
    "consulte_le": "2026-11-27",
    "numeros": [
        {
            "titre": "Avril 2025",
            "mois": "2025-04",
            "page": fv.SOURCE + "avril-2025/",
            "pdf": fv.PDF_PREFIX + "2025/11/Vigiking-2025-04.pdf",
            "sujets": ["Un sujet du réseau"],
        },
        {
            "titre": "Avril 2018",
            "mois": "2018-04",
            "page": fv.SOURCE + "avril-2018/",
            "pdf": fv.PDF_PREFIX + "2017/08/VIGIKING-2018-04.pdf",
            "sujets": [],
        },
    ],
}
COMPLEMENTS = {
    "consulte_le": "2026-11-29",
    "source": "https://www.chu-caen.fr/page-services/pharmacologie/",
    "sommaires": {
        fv.PDF_PREFIX + "2025/11/Vigiking-2025-04.pdf": ["Jamais à la place du réseau"],
        fv.PDF_PREFIX + "2017/08/VIGIKING-2018-04.pdf": ["Warfarine et calciphylaxie"],
    },
    "numeros": [
        {
            "titre": "Juin 2019",
            "mois": "2019-06",
            "page": "https://www.chu-caen.fr/page-services/pharmacologie/",
            "pdf": "https://www.chu-caen.fr/wp-content/uploads/2023/06/VIGIKING-2019-06.pdf",
            "sujets": ["Fibrates"],
        }
    ],
}


def test_topics_read_in_the_pdf_fill_an_issue_without_topics_only():
    numeros = mp.completer(RESEAU, COMPLEMENTS)
    sujets = {n["mois"]: n["sujets"] for n in numeros}
    assert sujets["2018-04"] == ["Warfarine et calciphylaxie"]
    assert sujets["2025-04"] == ["Un sujet du réseau"]  # the network's own list wins


def test_an_issue_of_the_chu_takes_its_place_by_date():
    assert [n["mois"] for n in mp.completer(RESEAU, COMPLEMENTS)] == [
        "2025-04",
        "2019-06",
        "2018-04",
    ]


def test_an_issue_the_network_lists_is_not_listed_twice():
    doublon = {**COMPLEMENTS["numeros"][0], "mois": "2025-04"}
    numeros = mp.completer(RESEAU, {**COMPLEMENTS, "numeros": [doublon]})
    assert [n["mois"] for n in numeros] == ["2025-04", "2018-04"]


def test_completing_the_list_leaves_the_network_s_data_as_it_was():
    avant = repr(RESEAU)
    mp.completer(RESEAU, COMPLEMENTS)
    assert repr(RESEAU) == avant


def test_the_page_says_which_issues_come_from_the_chu():
    texte = mp.releve(RESEAU, COMPLEMENTS)
    assert "2 numéros, de avril 2018 à avril 2025" in texte  # the network's own span
    assert "S’y ajoute le numéro de juin 2019, lu le 29/11/2026 sur" in texte
    assert f'href="{COMPLEMENTS["source"]}"' in texte


def test_several_issues_of_the_chu_are_named_together():
    autre = {**COMPLEMENTS["numeros"][0], "titre": "Juin 2026", "mois": "2026-06"}
    texte = mp.releve(RESEAU, {**COMPLEMENTS, "numeros": [autre, *COMPLEMENTS["numeros"]]})
    assert "S’y ajoutent les numéros de juin 2026 et de juin 2019, lus le 29/11/2026" in texte


def test_the_kept_summaries_match_the_network_s_list():
    data, complements = mp.charger()
    pdfs = {n["pdf"] for n in data["numeros"]}
    assert set(complements["sommaires"]) <= pdfs, "a summary's PDF is no longer in the list"
    assert all(n["sujets"] for n in mp.completer(data, complements))
    for numero in complements["numeros"]:
        assert numero["page"].startswith("https://www.chu-caen.fr/")
        assert numero["pdf"].startswith("https://www.chu-caen.fr/wp-content/uploads/")
