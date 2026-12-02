"""The contact shortcode (assets/filters/contact.lua), and the pages that must use it.

The phone number and the email of the two centres are written in one file,
data/contacts.yml. A page shows them through the shortcode; none types them. Three places
show them without it, and tests/test_contacts.py holds each to the same file: the site's
footer and its notice, in _quarto.yml, where a shortcode does not pass, and the list of
all the French centres made from the ANSM's (_includes/crpv-france.md), left out of the
guard below.

The shortcode is run through Quarto in a minimal project. Skipped where Quarto is not
installed, except in CI (tests/test_page_meta_filter.py).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from test_page_meta_filter import _quarto, _run

ROOT = Path(__file__).resolve().parents[1]
SHORTCODE = ROOT / "assets" / "filters" / "contact.lua"
CONTACTS = yaml.safe_load((ROOT / "data" / "contacts.yml").read_text(encoding="utf-8"))
CENTRES = {c["id"]: c for c in CONTACTS["crpv"]}
SKIPPED = {"_site", "_templates", "docs", "node_modules", "bulletin", ".venv", ".quarto", "_veille"}

PROJET = "project:\n  type: default\nformat: html\nshortcodes:\n  - contact.lua\n"
DONNEES = (
    "# A comment, as in the real file.\n"
    "crpv:\n"
    '  - id: caen\n    nom: "CRPV de Caen"\n    departements: [Calvados]\n'
    '    telephone: "02 31 06 46 72"\n    courriel: "pharmacovigilance@chu-caen.fr"\n'
    '  - id: rouen\n    nom: "CRPV de Rouen"\n    departements: [Eure]\n'
    '    telephone: "02 32 88 90 79"\n    courriel: "pharmacovigilance@chu-rouen.fr"\n'
    "urgences: []\n"
)
PAGE = (
    "---\ntitle: Contacts\n---\n\n"
    "Texte : {{< contact caen telephone >}}, {{< contact rouen courriel >}}.\n\n"
    "| Centre | Contact |\n|---|---|\n| Rouen | {{< contact rouen telephone >}} |\n\n"
    "```{=html}\n"
    '<a class="brut" href="tel:{{< contact caen tel >}}">{{< contact caen telephone insecable >}}</a>\n'
    "```\n"
)


def _projet(root: Path, page: str = PAGE) -> Path:
    root.mkdir()
    shutil.copy(SHORTCODE, root / "contact.lua")
    (root / "_quarto.yml").write_text(PROJET, encoding="utf-8")
    (root / "data").mkdir()
    (root / "data" / "contacts.yml").write_text(DONNEES, encoding="utf-8")
    (root / "page.qmd").write_text(page, encoding="utf-8")
    (root / "sous").mkdir()
    (root / "sous" / "page.qmd").write_text(page, encoding="utf-8")
    return root


def _refuse(root: Path) -> str:
    """What Quarto prints when the render stops. It must stop: in a shortcode, Quarto turns
    Lua's `error` into a message and goes on, so the shortcode raises with `assert`."""
    resultat = subprocess.run([_quarto(), "render"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    assert resultat.returncode != 0, "the render should have stopped"
    return resultat.stdout + resultat.stderr


def test_the_shortcode_writes_the_contacts_in_text_in_a_table_and_in_raw_html(tmp_path):
    """Also from a page one folder down, and under a folder with odd characters (see
    tests/test_figure_svg_shortcode.py for why the path is read from the page)."""
    root = _projet(tmp_path / "Basile Chrétien – site #2 %41")
    _run(["render"], root)
    for page in ("page.html", "sous/page.html"):
        html = (root / page).read_text(encoding="utf-8")
        assert "<p>Texte : 02 31 06 46 72, pharmacovigilance@chu-rouen.fr.</p>" in html, page
        assert re.search(r"<td[^>]*>02 32 88 90 79</td>", html), page
        # Pandoc writes a no-break space as its entity.
        assert '<a class="brut" href="tel:+33231064672">02&nbsp;31&nbsp;06&nbsp;46&nbsp;72</a>' in html, page


@pytest.mark.parametrize(
    ("appel", "message"),
    [
        ("{{< contact lille telephone >}}", "centre inconnu « lille »"),
        ("{{< contact caen fax >}}", "champ inconnu « fax »"),
        ("{{< contact caen >}}", "champ inconnu «  »"),
        ("{{< contact caen courriel insecable >}}", "« insecable » inconnu"),
        ("{{< contact caen telephone gras >}}", "« gras » inconnu"),
    ],
)
def test_a_wrong_call_stops_the_render_and_says_why(tmp_path, appel, message):
    root = _projet(tmp_path / "site", "---\ntitle: Contacts\n---\n\n" + appel + "\n")
    assert message in _refuse(root)


def test_a_number_that_is_not_ten_french_digits_has_no_tel_form(tmp_path):
    root = _projet(tmp_path / "site", "---\ntitle: Contacts\n---\n\n{{< contact caen tel >}}\n")
    donnees = root / "data" / "contacts.yml"
    donnees.write_text(donnees.read_text(encoding="utf-8").replace("02 31 06 46 72", "02 31 06 46"), encoding="utf-8")
    assert "n'est pas un numéro français à dix chiffres" in _refuse(root)


@pytest.mark.parametrize(
    ("ancien", "nouveau", "message"),
    [
        ('courriel: "pharmacovigilance@chu-caen.fr"', 'courriel: ""', "« courriel » manque pour « caen »"),
        ('    telephone: "02 31 06 46 72"\n', "", "« telephone » manque pour « caen »"),
        ("  - id: rouen", "  - id: caen", "`id` en double (« caen »)"),
        ("crpv:", "centres:", "aucun centre sous `crpv:`"),
    ],
)
def test_a_data_file_that_misses_a_value_stops_the_render(tmp_path, ancien, nouveau, message):
    root = _projet(tmp_path / "site", "---\ntitle: Contacts\n---\n\n{{< contact caen telephone >}}\n")
    donnees = root / "data" / "contacts.yml"
    texte = donnees.read_text(encoding="utf-8")
    assert ancien in texte
    donnees.write_text(texte.replace(ancien, nouveau, 1), encoding="utf-8")
    assert message in _refuse(root)


def test_a_value_is_shown_as_it_is_written(tmp_path):
    # Read as Markdown with `smart`, two hyphens would become a dash in an address.
    root = _projet(tmp_path / "site", "---\ntitle: Contacts\n---\n\nÉcrire à {{< contact caen courriel >}}.\n")
    donnees = root / "data" / "contacts.yml"
    donnees.write_text(donnees.read_text(encoding="utf-8").replace("pharmacovigilance@chu-caen.fr", "pharmaco--vigilance@chu-caen.fr"), encoding="utf-8")
    _run(["render"], root)
    assert "pharmaco--vigilance@chu-caen.fr" in (root / "page.html").read_text(encoding="utf-8")


def test_a_missing_data_file_stops_the_render_and_names_it(tmp_path):
    root = _projet(tmp_path / "site")
    (root / "data" / "contacts.yml").unlink()
    assert "contact : data/contacts.yml illisible" in _refuse(root)


# ---------- the site ----------------------------------------------------------------------


def test_the_site_declares_the_shortcode():
    config = yaml.safe_load((ROOT / "_quarto.yml").read_text(encoding="utf-8"))
    assert "assets/filters/contact.lua" in config["shortcodes"]


def _pages() -> list[Path]:
    return [p for p in sorted(ROOT.rglob("*.qmd")) if not SKIPPED & set(p.relative_to(ROOT).parts)]


# What may stand between two digits of a number someone types: spaces of every kind, written
# or as an entity, a line break in a wrapped paragraph, a dot, a hyphen.
_ENTRE_CHIFFRES = re.compile(r"(?<=\d)(?:&nbsp;|&#160;|&#xa0;|&#8239;|&#x202f;|[\s\u00a0\u202f.\-])+(?=\d)", re.IGNORECASE)
# The list of the French centres is copied from the ANSM (tools/build/make_crpv_page.py):
# it holds every centre's contacts, and tests/test_contacts.py holds data/contacts.yml to it.
GENERES = {"_includes/crpv-france.md"}


def _sources() -> list[Path]:
    """What a page is made of: the pages, the texts they include, the sections' metadata."""
    fichiers = [*_pages(), *sorted((ROOT / "_includes").glob("*.md")), *sorted(ROOT.glob("*/_metadata.yml"))]
    return [f for f in fichiers if f.relative_to(ROOT).as_posix() not in GENERES]


def ecrits_a_la_main(texte: str) -> list[str]:
    """The contacts of the centres found in a text, however they are typed."""
    sans_espaces = _ENTRE_CHIFFRES.sub("", texte)
    trouves = []
    for centre in CENTRES.values():
        national = centre["telephone"].replace(" ", "")
        if national in sans_espaces or "33" + national[1:] in sans_espaces:
            trouves.append(centre["telephone"])
        if centre["courriel"].lower() in texte.lower():
            trouves.append(centre["courriel"])
    return trouves


@pytest.mark.parametrize(
    "texte",
    [
        "Appelez le 02 31 06 46 72.",
        "Appelez le 02\u00a031\u00a006\u00a046\u00a072.",
        "02&nbsp;31&nbsp;06&nbsp;46&nbsp;72",
        "02&#160;31&#160;06&#160;46&#160;72",
        "02.31.06.46.72",
        "02-31-06-46-72",
        "0231064672",
        "Appelez le 02 31 06\n46 72.",
        "02&#8239;31&#8239;06&#8239;46&#8239;72",
        "[appeler](tel:+33231064672)",
        "+33 2 31 06 46 72",
        "Écrire à Pharmacovigilance@CHU-Caen.fr",
    ],
)
def test_a_contact_is_found_however_it_is_typed(texte):
    assert ecrits_a_la_main(texte), texte


@pytest.mark.parametrize(
    "texte",
    ["{{< contact caen telephone >}}", "Le 02 41 48 21 21 répond jour et nuit.", "pharmacovigilance@chu-angers.fr"],
)
def test_the_shortcode_and_other_numbers_are_not_taken_for_a_typed_contact(texte):
    assert ecrits_a_la_main(texte) == []


def test_no_page_types_a_centre_s_number_or_address():
    ecrites = [
        f"{source.relative_to(ROOT).as_posix()} : {valeur}"
        for source in _sources()
        for valeur in ecrits_a_la_main(source.read_text(encoding="utf-8"))
    ]
    assert ecrites == [], "use {{< contact caen telephone >}} (assets/filters/contact.lua)"


def test_the_pages_that_give_the_centres_contacts_use_the_shortcode():
    # Where a reader looks for them: the home page, Déclarer, the access page, the page to
    # ask a question, and « Qui contacter ».
    for page in ("index.qmd", "declarer.qmd", "crpv/acces.qmd", "poser-une-question.qmd", "normandie/qui-contacter.qmd"):
        texte = (ROOT / page).read_text(encoding="utf-8")
        for centre in CENTRES:
            assert f"{{{{< contact {centre} telephone" in texte, f"{page} : {centre}"


def test_every_call_of_the_shortcode_in_the_site_is_one_it_knows():
    appel = re.compile(r"\{\{< contact ([^>]*?) >\}\}")
    connus = {f"{c} {champ}" for c in CENTRES for champ in ("telephone", "courriel", "tel", "telephone insecable")}
    for page in _pages():
        for arguments in appel.findall(page.read_text(encoding="utf-8")):
            assert arguments in connus, f"{page.relative_to(ROOT).as_posix()} : {arguments}"
