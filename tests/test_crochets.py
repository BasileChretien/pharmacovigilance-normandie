"""Bracketed placeholders and demonstration pages (maquette: true).

The rule is written twice: in assets/filters/page-meta.lua, which draws the badges, and in
tools/checks/crochets.py, which reports the placeholders the filter cannot reach. The cases
below run through both, so that the two cannot drift apart. The filter runs through Quarto:
skipped where it is missing, except in CI (see test_page_meta_filter.py).
"""

import re

import check_content as cc
import crochets
import pytest
from test_page_meta_filter import FILTER, ROOT, _run

# One bracket each, in running prose of an ordinary page.
MARQUES = [
    "Dose [à compléter : source].",
    "[Les prochaines dates seront publiées ici.]",
    "Contact : [Prénom Nom].",
    "Le rôle de l'[organisme] est décrit.",
    "Une phrase ([source officielle]).",
    "Le titre est [Titre « cité » du livre].",
    "Voir [une *ligne* de résumé].",
    "Voir [le texte (entre parenthèses)] plus bas.",
    "Voir [la note [suivante] et la fin].",
    "Le taux est de [à compléter : 1,5 % ou 2,5 %].",
    "Il y a eu [XX] cas.",
    "« Le [traitement à préciser] est arrêté »",
    "Un cas.[Réponse et explication.]",
    "Réponse : [to confirm with each centre]",
    r"Un texte \[entre crochets\].",
    "Voir **[Prénom** Nom] ici.",
]
REELS = [
    "Liste REMEDI[e]S des médicaments.",
    "Les patient[e]s concernés.",
    "Le risque est multiplié par 2 (IC 95 % [1,2 ; 3,4]).",
    "Un risque [RR ajusté 1,5] observé.",
    "D'après deux études [1, 2].",
    "Voir la référence [12].",
    "« [Le patient] va mieux depuis »",
    "« *Il est dit que [le patient] va mieux* »",
    'Il dit "que [le patient] va mieux".',
    "« Le début […] et la fin »",
    "Le début [...] et la fin.",
    "Une faute [sic] dans le texte.",
    "Le rapport annuel [PDF, 300 Ko].",
    "Un article de l'OMS [en anglais].",
    "Un site [consulté le 3 mai 2026].",
    "La concentration [mg/L] mesurée.",
    "Le traceur [99mTc] injecté.",
    "Métabolisé par [CYP2D6] surtout.",
    "Le [18F]fluorodésoxyglucose est injecté.",
    "L'acide 2-[4-(2-méthylpropyl)phényl]propanoïque.",
    "L'acide (RS)-2-[méthylphényl]-propanoïque.",
    "`[un code à lire]`",
    "Voir [un lien](https://ansm.sante.fr).",
    "Voir [[un titre entre crochets]](https://ansm.sante.fr).",
    "Un texte [[entre crochets, voulu]]{.crochets}.",
    "Un texte [[à vérifier, cité tel quel]]{.crochets}.",
    "Un texte [en petites capitales]{.smallcaps}.",
    "Une note[^n].\n\n[^n]: Le texte de la note.",
    "Une citation [@auteur2020].",
]
TABLEAU = "| Centre | Valeur |\n|---|---|\n| Caen | {} |\n"
TABLEAU_MARQUE = ["[à compléter]", "[coordonnées à compléter]"]
TABLEAU_REEL = ["[0 ; 5]", "[non disponible]", "[1,2 ; 3,4]"]
# On a page with maquette: true, every bracket that holds something is an example.
MAQUETTE_MARQUES = [
    "[Source]",
    "[12] déclarations.",
    "« [Titre de l'article] »",
    "Un risque [RR ajusté 1,5] observé.",
    "Voir [[Titre de la page]](https://ansm.sante.fr).",
    TABLEAU.format("[0 ; 5]"),
    TABLEAU.format("[nom du service]"),
]
MAQUETTE_REELS = [
    "Liste REMEDI[e]S des médicaments.",
    "Le début […] et la fin.",
    "Voir [un lien](https://ansm.sante.fr).",
    "`[un code à lire]`",
    "Un texte [[entre crochets, voulu]]{.crochets}.",
]


def rendre(tmp_path, corps: str, entete: str = "") -> str:
    (tmp_path / "page.md").write_text(
        f"---\ntitle: Page\n{entete}---\n\n{corps}", encoding="utf-8"
    )
    _run(
        ["pandoc", "page.md", "-t", "html", "--wrap=none", "-o", "out.html"]
        + ["--lua-filter", str(FILTER)],
        tmp_path,
    )
    return (tmp_path / "out.html").read_text(encoding="utf-8")


def rendre_cas(tmp_path, cas: list[str], entete: str = "") -> list[str]:
    """The HTML of each case, rendered together on one page."""
    corps = "\n\n".join(
        f"CAS{n}\n\n" + c.replace("[^n]", f"[^n{n}]") for n, c in enumerate(cas)
    )
    html = rendre(tmp_path, corps, entete)
    return re.findall(r"<p>CAS\d+</p>(.*?)(?=<p>CAS\d+</p>|\Z)", html, flags=re.DOTALL)


# --- the filter ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("cas", "entete", "attendu"),
    [
        (MARQUES, "", 1),
        (REELS, "", 0),
        ([TABLEAU.format(c) for c in TABLEAU_MARQUE], "", 1),
        ([TABLEAU.format(c) for c in TABLEAU_REEL], "", 0),
        (MAQUETTE_MARQUES, "maquette: true\n", 1),
        (MAQUETTE_REELS, "maquette: true\n", 0),
    ],
    ids=[
        "marques",
        "reels",
        "tableau-marque",
        "tableau-reel",
        "maquette-marques",
        "maquette-reels",
    ],
)
def test_the_filter_badges_placeholders_and_nothing_else(
    tmp_path, cas, entete, attendu
):
    rendus = rendre_cas(tmp_path, cas, entete)
    assert len(rendus) == len(cas)
    obtenus = {c: h.count('class="a-completer"') for c, h in zip(cas, rendus)}
    assert obtenus == dict.fromkeys(cas, attendu)


def test_the_text_around_a_badge_is_kept(tmp_path):
    source = "Avant ([source officielle]), REMEDI[e]S, [1 ; 2] et [Prénom Nom]. Après."
    html = rendre(tmp_path, source + "\n")
    texte = re.sub(r"<[^>]+>", "", html.replace("À compléter : ", ""))
    assert source in " ".join(texte.split())


def test_a_badge_says_in_words_that_it_is_a_placeholder(tmp_path):
    # Not colour alone: a screen reader hears it, unless the bracket already says so.
    html = rendre(tmp_path, "[Prénom Nom] puis [à compléter : source]\n")
    badges = re.findall(r'<span class="a-completer"[^>]*>(.*?\])</span>', html)
    assert badges == [
        '<span class="visually-hidden">À compléter : </span>[Prénom Nom]',
        "[à compléter : source]",
    ]


def test_several_placeholders_in_one_run_of_characters_each_get_a_badge(tmp_path):
    html = rendre(tmp_path, "[Prénom]/[Nom de famille], [Fonction].\n")
    assert html.count('class="a-completer"') == 3


def test_a_heading_keeps_its_anchor(tmp_path):
    html = rendre(tmp_path, "## [Prénom Nom]\n")
    assert re.search(r'<h2[^>]*id="prénom-nom"[^>]*><span class="a-completer"', html)


def test_a_placeholder_title_or_description_gets_a_badge_in_the_banner(tmp_path):
    (tmp_path / "gabarit.html").write_text("$title$|$description$", encoding="utf-8")
    (tmp_path / "page.md").write_text(
        '---\ntitle: "Les [classe de médicaments]"\n'
        'description: "[Une phrase.]"\n---\n\nTexte.\n',
        encoding="utf-8",
    )
    _run(
        ["pandoc", "page.md", "-t", "html", "--wrap=none", "-o", "out.html"]
        + ["--template", "gabarit.html", "--lua-filter", str(FILTER)],
        tmp_path,
    )
    html = (tmp_path / "out.html").read_text(encoding="utf-8")
    titre, description = html.split("|")
    assert titre.startswith("Les <span") and "a-completer" in titre
    assert "a-completer" in description


# --- maquette: true --------------------------------------------------------------

NOTICE = 'class="notice-maquette"'


def test_a_demonstration_page_says_so_before_the_draft_banner(tmp_path):
    html = rendre(
        tmp_path,
        "Texte.\n",
        "statut: brouillon\nmise_a_jour: 2026-11-29\nmaquette: true\n",
    )
    assert html.count(NOTICE) == 1
    ordre = [NOTICE, "statut-brouillon", "mise-a-jour", "Texte."]
    positions = [html.index(repere) for repere in ordre]
    assert positions == sorted(positions)
    notice = html[positions[0] : positions[1]]
    assert 'role="note"' in notice and 'aria-label="Page de démonstration"' in notice
    assert "entre crochets ne sont pas des informations réelles" in notice


@pytest.mark.parametrize("entete", ["", "maquette: false\n", "maquette: null\n"])
def test_an_ordinary_page_has_no_demonstration_notice(tmp_path, entete):
    assert NOTICE not in rendre(tmp_path, "Texte.\n", entete + "statut: brouillon\n")


def test_a_quoted_true_still_shows_the_notice(tmp_path):
    # check_content.py refuses it; a reader must not miss the notice meanwhile.
    assert NOTICE in rendre(tmp_path, "Texte.\n", 'maquette: "true"\n')


def test_an_english_page_gets_the_notice_in_english(tmp_path):
    html = rendre(tmp_path, "[Name of the centre]\n", "lang: en\nmaquette: true\n")
    assert 'aria-label="Demonstration page"' in html
    assert "To be completed: " in html and "compléter" not in html


def test_a_dead_link_of_a_demonstration_page_is_not_a_link(tmp_path):
    corps = "[Lire l'article](#) · [Le site](https://ansm.sante.fr) · [Plus bas](#a)\n"
    html = rendre(tmp_path, corps, "maquette: true\n")
    assert 'href="#"' not in html
    assert re.search(
        r'<span class="lien-exemple">Lire l’article \(lien d’exemple\)</span>', html
    )
    assert 'href="https://ansm.sante.fr"' in html and 'href="#a"' in html
    # An ordinary page is left alone.
    assert 'href="#"' in rendre(tmp_path, corps)


# --- the check, on the same cases ---------------------------------------------------


def test_the_filter_and_the_check_share_their_word_lists():
    lua = FILTER.read_text(encoding="utf-8")
    for nom in ("MOTS_A_COMPLETER", "ETIQUETTES_REELLES"):
        bloc = re.search(rf"local {nom} = \{{(.*?)\}}", lua, re.DOTALL).group(1)
        assert tuple(re.findall(r'"([^"]+)"', bloc)) == getattr(crochets, nom)


@pytest.mark.parametrize("cas", MARQUES)
def test_the_check_reads_a_placeholder_as_the_filter_does(cas):
    assert [c for c in crochets.trouver(cas) if crochets.est_a_completer(c)]


@pytest.mark.parametrize("cas", MARQUES + REELS)
def test_prose_is_never_reported(cas):
    # A placeholder there has its badge, and a real bracket needs none.
    assert crochets.sans_badge(cas, maquette=False) == []


@pytest.mark.parametrize("cas", MAQUETTE_MARQUES + MAQUETTE_REELS)
def test_a_demonstration_page_with_its_badges_is_not_reported(cas):
    assert crochets.sans_badge(cas, maquette=True) == []


SANS_BADGE = [
    # raw HTML reaches the page as it is
    (
        "```{=html}\n<p>[Réponse et explication]</p>\n```\n",
        "[Réponse et explication]",
    ),
    # … with tags inside the bracket too
    (
        '```{=html}\n<ul><li>[Réponse, voir <a href="x.html">la <em>fiche</em></a>.]'
        "</li></ul>\n```\n",
        "[Réponse, voir la fiche.]",
    ),
    # words the filter takes for a table value
    (TABLEAU.format("[nom du service]"), "[nom du service]"),
]
RACCOURCI = (
    '{{< figure-svg x-1 alt="Un schéma" legende="[Légende à écrire]" >}}\n',
    "[Légende à écrire]",
)


@pytest.mark.parametrize(("source", "attendu"), [*SANS_BADGE, RACCOURCI])
def test_a_placeholder_that_would_render_without_a_badge_is_reported(source, attendu):
    assert crochets.sans_badge(source, maquette=False) == [attendu]


@pytest.mark.parametrize(("source", "attendu"), SANS_BADGE)
def test_what_the_check_reports_gets_no_badge_from_the_filter(
    tmp_path, source, attendu
):
    html = rendre(tmp_path, source)
    assert "a-completer" not in html


HTML_BRUT = [
    ("<p>[Prénom Nom]<br>Pharmacologue</p>", ["[Prénom Nom]"]),
    ("<p>Contact<br>[Prénom Nom]</p>", ["[Prénom Nom]"]),
    ("<p>[Prénom<br>Nom]</p>", ["[Prénom Nom]"]),
    # ]( and ][ make no Markdown link in HTML
    ("<p><b>[Prénom Nom]</b><small>(pharmacien)</small></p>", ["[Prénom Nom]"]),
    (
        "<span>[Prénom]</span><span>[Nom de famille]</span>",
        ["[Prénom]", "[Nom de famille]"],
    ),
    ("<span>Contact</span><span>[Prénom Nom]</span>", ["[Prénom Nom]"]),
    ("<p>[Réponse, voir\n<br>\nla fiche]</p>", ["[Réponse, voir la fiche]"]),
    (
        "<p>[Réunion du <time>1er mai</time> à Caen]</p>",
        ["[Réunion du 1er mai à Caen]"],
    ),
    ("<p>REMEDI<em>[e]</em>S et REMEDI[e]S</p>", []),
    ("<ul><li>[12]</li><li>[1,2 ; 3,4]</li></ul>", []),
    ("<p>De [0 ; 5[ ans à la</p><p>fin [12]</p>", []),
]


@pytest.mark.parametrize(("html", "attendus"), HTML_BRUT)
def test_the_tags_of_raw_html_neither_hide_nor_join_placeholders(html, attendus):
    source = f"```{{=html}}\n{html}\n```\n"
    assert crochets.sans_badge(source, maquette=False) == attendus


def test_scripts_and_comments_are_not_read():
    source = (
        "<!-- [Prénom Nom] -->\n"
        '```{=html}\n<script>var x = ["Prénom Nom"];</script>\n```\n\n'
        '```r\nx["nom du service"]\n```\n'
    )
    assert crochets.sans_badge(source, maquette=False) == []


# --- check_content.py ------------------------------------------------------------

PAGE = (
    '---\ntitle: "{titre}"\ndescription: "{description}"\ntype: institutionnel\n'
    "statut: {statut}\nrelu_par: {relu}\nrelu_le: {date}\n{cle}---\n\n{corps}\n"
)


def constats(
    corps="Texte.",
    cle="",
    titre="Une page",
    description="Une phrase.",
    statut="brouillon",
):
    relu, date = ("null", "null")
    if statut != "brouillon":
        relu, date = ("Dr X", "2026-11-25")
    texte = PAGE.format(
        titre=titre,
        description=description,
        statut=statut,
        relu=relu,
        date=date,
        cle=cle,
        corps=corps,
    )
    trouves = cc.check_text(texte, ROOT / "crpv" / "page.qmd", jargon={})
    return [(f.level, f.rule) for f in trouves if f.rule in ("FM-MAQUETTE", "CROCHETS")]


def test_the_demonstration_key_is_true_or_false():
    demo = "Le digest (démonstration)"
    assert constats(cle="maquette: true\n", titre=demo) == []
    assert constats(cle="maquette: false\n") == []
    for valeur in ("oui", '"true"', "1", "[true]"):
        trouves = constats(cle=f"maquette: {valeur}\n", titre=demo)
        assert trouves == [("error", "FM-MAQUETTE")]


def test_a_demonstration_page_cannot_be_reviewed_or_published():
    for statut in ("relu", "publie"):
        trouves = constats(cle="maquette: true\n", titre="Démonstration", statut=statut)
        assert trouves == [("error", "FM-MAQUETTE")]


def test_the_title_or_the_description_of_a_demonstration_page_says_so():
    # A listing shows only these two. A warning: other people fill these pages.
    cle = "maquette: true\n"
    assert constats(cle=cle) == [("warning", "FM-MAQUETTE")]
    assert constats(cle=cle, description="Page de démonstration : le format.") == []


def test_the_key_is_checked_on_navigation_pages_too():
    texte = "---\ntitle: T\ndescription: D\nmaquette: oui\n---\n\nTexte.\n"
    trouves = cc.check_text(texte, ROOT / "crpv" / "index.qmd", jargon={})
    assert ("error", "FM-MAQUETTE") in [(f.level, f.rule) for f in trouves]


def test_a_placeholder_without_a_badge_is_a_warning_on_a_draft_then_an_error():
    corps = "```{=html}\n<p>[Réponse et explication]</p>\n```"
    assert constats(corps) == [("warning", "CROCHETS")]
    assert constats(corps, statut="relu") == [("error", "CROCHETS")]


def test_a_placeholder_in_the_title_or_the_description_is_reported():
    # The browser tab and the search show them without a badge.
    attendu = [("warning", "CROCHETS")]
    assert constats(titre="Les [classe de médicaments]") == attendu
    assert constats(description="[Une phrase : ce que dit la fiche.]") == attendu
    assert constats(titre="Liste REMEDI[e]S") == []


def test_a_source_left_as_in_the_template_is_reported():
    cle = 'sources:\n  - titre: "[Source officielle : ANSM]"\n    url: "[URL]"\n'
    assert constats(cle=cle) == [("warning", "CROCHETS")]
    # A bracketed title is how PubMed writes a translated one: real, with its address.
    cle = (
        'sources:\n  - titre: "[Drug interactions]. Presse Med"\n'
        '    url: "https://doi.org/10.1000/x"\n'
    )
    assert constats(cle=cle) == []


def test_every_bracket_of_the_templates_would_get_its_badge():
    for gabarit in sorted((ROOT / "_templates").glob("*.qmd")):
        _, corps = cc.parse_front_matter(gabarit.read_text(encoding="utf-8"))
        trouves = crochets.trouver(corps)
        assert trouves, gabarit.name
        assert [c.texte for c in trouves if not crochets.est_a_completer(c)] == []
        assert crochets.sans_badge(corps, maquette=False) == []
