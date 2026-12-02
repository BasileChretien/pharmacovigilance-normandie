"""Tests for assets/filters/page-meta.lua, run through Quarto.

Two ways: plain `quarto pandoc` on a file outside any project (the page's path is then
unknown), and `quarto render` of a minimal project, where the filter knows the page's path
as make_bdpm_liens.py writes it. Skipped where Quarto is not installed, except in CI, where
the job installs Quarto before running pytest: a skip there would hide the tests.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from kit_qr import code_qr

ROOT = Path(__file__).resolve().parents[1]
FILTER = ROOT / "assets" / "filters" / "page-meta.lua"

PAGE = "---\ntitle: Fiche\nsubstances: [ibuprofène]\n---\n\nTexte.\n"
ADVIL = {
    "cis": "68634000",
    "nom": "ADVIL 200 mg, comprimé enrobé",
    "princeps": True,
    "association": False,
    "nb": 1,
}
ARROW = {
    "cis": "60000001",
    "nom": "IBUPROFENE ARROW 200 mg, comprimé pelliculé",
    "princeps": False,
    "association": False,
}
DONNEES = {
    "source": "BDPM",
    "mis_a_jour": "2026-11-20",
    "substances": {"ibuprofène": ADVIL},
    "pages": {},
    "cites": {},
}


def _quarto() -> str:
    quarto = shutil.which("quarto")
    if quarto is None:
        if os.environ.get("CI"):
            pytest.fail(
                "Quarto is not installed: in CI, run pytest after quarto-actions/setup"
            )
        pytest.skip("Quarto is not installed")
    return quarto


def _run(args: list[str], cwd: Path) -> str:
    """What Quarto printed (its warnings), after checking it succeeded."""
    result = subprocess.run(
        [_quarto(), *args],
        cwd=cwd,
        check=False,  # the return code is asserted below, with the output shown
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    printed = result.stdout + result.stderr
    assert result.returncode == 0, printed
    return printed


def _data(root: Path, donnees: dict) -> None:
    (root / "data").mkdir()
    (root / "data" / "bdpm-liens.json").write_text(
        json.dumps(donnees, ensure_ascii=False), encoding="utf-8"
    )


def _render(tmp_path: Path, donnees: dict) -> tuple[str, str]:
    """A page outside any project: its HTML and what the filter printed."""
    _data(tmp_path, donnees)
    (tmp_path / "fiche.md").write_text(PAGE, encoding="utf-8")
    # Written to a file: Quarto's wrapper re-encodes stdout on Windows.
    printed = _run(
        ["pandoc", "fiche.md", "-t", "html", "--wrap=none", "-o", "out.html"]
        + ["--lua-filter", str(FILTER)],
        tmp_path,
    )
    return (tmp_path / "out.html").read_text(encoding="utf-8"), printed


def _render_project(
    tmp_path: Path,
    donnees: dict | None,
    page: str = "medicaments/fiche.qmd",
    texte: str = PAGE,
    config: str = "",
) -> tuple[str, str]:
    """A page (medicaments/fiche.qmd) in a minimal Quarto project, with the data file
    unless donnees is None: its HTML and what was printed. config is added to
    _quarto.yml."""
    if donnees is not None:
        _data(tmp_path, donnees)
    shutil.copy(FILTER, tmp_path / "page-meta.lua")
    (tmp_path / "_quarto.yml").write_text(
        "project:\n  type: default\nformat: html\nfilters:\n  - page-meta.lua\n"
        + config,
        encoding="utf-8",
    )
    (tmp_path / page).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / page).write_text(texte, encoding="utf-8")
    printed = _run(["render"], tmp_path)
    html = (tmp_path / page).with_suffix(".html").read_text(encoding="utf-8")
    return html, printed


def test_a_page_missing_from_the_pages_read_warns_and_keeps_the_site_wide_example(
    tmp_path,
):
    # Outside a Quarto project the page's path is unknown, so it matches no page read.
    html, printed = _render(
        tmp_path, {**DONNEES, "pages_lues": ["medicaments/fiche.qmd"]}
    )
    assert "ADVIL 200 mg" in html
    assert "bdpm-liens.json" in printed


def test_data_without_the_list_of_pages_read_gives_no_warning(tmp_path):
    html, printed = _render(tmp_path, DONNEES)
    assert "ADVIL 200 mg" in html
    assert "bdpm-liens.json" not in printed


def test_a_page_read_by_the_script_gets_its_own_example_without_a_warning(tmp_path):
    # The key the script writes ("medicaments/fiche.qmd") must be the path the filter
    # computes: a leading "./" or a backslash on either side would fail here.
    html, printed = _render_project(
        tmp_path,
        {
            **DONNEES,
            "pages": {"medicaments/fiche.qmd": {"ibuprofène": ARROW}},
            "pages_lues": ["medicaments/fiche.qmd"],
        },
    )
    assert "IBUPROFENE ARROW 200 mg" in html
    assert "ADVIL 200 mg" not in html
    assert "bdpm-liens.json" not in printed


def test_a_project_page_missing_from_the_pages_read_is_named_in_the_warning(tmp_path):
    html, printed = _render_project(
        tmp_path, {**DONNEES, "pages_lues": ["medicaments/autre.qmd"]}
    )
    assert "ADVIL 200 mg" in html
    # Quoted as the warning writes it (Quarto's progress line names the file too).
    assert "« medicaments/fiche.qmd » absente de data/bdpm-liens.json" in printed


def test_a_project_under_an_odd_folder_finds_its_data_and_its_page(tmp_path):
    """Under a folder such as C:/Users/Chrétien/, Quarto 1.10 hands Lua the project
    directory in Latin-1, and on Windows its io.open wrapper made the render fail: the
    data file and the page's key come from the page's own path, read literally (no
    %-decoding, no cut at #). Seen on Windows; on Linux CI this guards the path logic
    only. The page sits two folders down, as the class sheets do."""
    root = tmp_path / "Basile Chrétien – site #2 %41"
    root.mkdir()
    cle = "medicaments/classes/fiche.qmd"
    html, printed = _render_project(
        root,
        {**DONNEES, "pages": {cle: {"ibuprofène": ARROW}}, "pages_lues": [cle]},
        page=cle,
    )
    assert "IBUPROFENE ARROW 200 mg" in html
    assert "bdpm-liens.json" not in printed


def test_a_page_with_substances_and_no_data_file_says_so(tmp_path):
    root = tmp_path / "Chrétien"
    root.mkdir()
    html, printed = _render_project(root, None)
    assert "Notices et RCP officiels" not in html
    # io.open's reason, without its path: on Windows, the path is in the ANSI code page.
    assert "data/bdpm-liens.json illisible : No such file or directory" in printed
    assert "�" not in printed


BOLK = (
    "Bolk N et al. Arch Intern Med 2010;170:1996-2003. 0.5 mg. Note: voir. "
    "doi:10.1001/archinternmed.2010.436"
)
PAGE_SOURCE = (
    "---\ntitle: Fiche\nsources:\n"
    f'  - titre: "{BOLK}"\n'
    '    url: "https://doi.org/10.1001/archinternmed.2010.436"\n'
    "---\n\nTexte.\n"
)


def test_a_reference_ending_in_an_identifier_can_wrap_inside_it(tmp_path):
    # « doi:10.1001/archinternmed.2010.436 » has no break opportunity: on a phone the
    # external-link icon was left alone on the next line. <wbr> after / : ; (and dots in a
    # word with a slash) lets the
    # identifier wrap with the icon, and adds no character to the copied text.
    _data(tmp_path, DONNEES)
    (tmp_path / "fiche.md").write_text(PAGE_SOURCE, encoding="utf-8")
    _run(
        ["pandoc", "fiche.md", "-t", "html", "--wrap=none", "-o", "out.html"]
        + ["--lua-filter", str(FILTER)],
        tmp_path,
    )
    html = (tmp_path / "out.html").read_text(encoding="utf-8")
    # Dots break too, but only in a word with a slash (a DOI, an address): never « 0.5 ».
    assert "doi:<wbr>10.<wbr>1001/<wbr>archinternmed.<wbr>2010.<wbr>436</a>" in html
    assert "2010;<wbr>170:<wbr>1996-2003." in html
    assert "0.5 mg." in html  # a decimal outside an identifier keeps no break point
    assert "Note: voir" in html  # no break point before a non-breaking space
    # The text reads the same without the tags (Pandoc's own non-breaking space after
    # « et al. » comes from its smart typography, not from this filter).
    sans_coupures = html.replace("<wbr>", "")
    assert "0.5 mg. Note: voir. doi:10.1001/archinternmed.2010.436</a>" in sans_coupures


# --- Paper: the print button and the line that only prints ------------------------------

SITE = 'website:\n  title: "Site"\n  site-url: "https://exemple.test/site/"  # the address\n'
# lang: fr as the site's _quarto.yml sets it (a bare Quarto project is in English).
BROUILLON = (
    "---\ntitle: Fiche\nlang: fr\nstatut: brouillon\nrelu_par: null\nrelu_le: null\n"
    "---\n\nTexte.\n"
)
LIGNE = '<div class="ligne-impression" data-texte="'


def _ligne(html: str) -> str:
    """The text of the line that only prints (theme.scss writes it in @media print)."""
    assert html.count(LIGNE) == 1, html
    return html.split(LIGNE)[1].split('"')[0]


def test_a_page_that_asks_for_it_gets_a_print_button(tmp_path):
    texte = BROUILLON.replace("statut:", "imprimer: true\nstatut:")
    html, _ = _render_project(tmp_path, DONNEES, texte=texte)
    assert html.count('<p class="imprimer"><button type="button"') == 1
    assert 'onclick="window.print()">Imprimer cette fiche</button>' in html


def test_a_page_that_does_not_ask_has_no_print_button(tmp_path):
    html, _ = _render_project(tmp_path, DONNEES, texte=BROUILLON)
    assert 'class="imprimer"' not in html


def test_the_printed_line_gives_the_address_of_the_page_and_its_review_state(tmp_path):
    html, _ = _render_project(
        tmp_path, DONNEES, page="bon-usage/fiche.qmd", texte=BROUILLON, config=SITE
    )
    assert _ligne(html) == (
        "Page imprimée depuis https://exemple.test/site/bon-usage/fiche.html. "
        "Pas encore relu. Vérifiez en ligne qu’elle est à jour."
    )
    # The box is empty: nothing to read on screen, for a screen reader or for the search
    # index (Pandoc puts a line break in an empty div).
    assert html.split(LIGNE + _ligne(html) + '">')[1].lstrip().startswith("</div>")


def test_the_printed_line_gives_the_date_of_a_reviewed_page(tmp_path):
    texte = BROUILLON.replace("statut: brouillon", "statut: relu").replace(
        "relu_par: null\nrelu_le: null",
        'relu_par: "Camille Martin"\nrelu_le: 2026-12-03\nprochaine_relecture: 2027-12-03',
    )
    html, _ = _render_project(tmp_path, DONNEES, texte=texte, config=SITE)
    assert _ligne(html) == (
        "Page imprimée depuis https://exemple.test/site/medicaments/fiche.html. "
        "Relu par Camille Martin le 03/12/2026. Prochaine relecture : 03/12/2027. "
        "Vérifiez en ligne qu’elle est à jour."
    )
    # The same sentence as in « Sources et relecture ».
    assert (
        "<p>Relu par Camille Martin le 03/12/2026. Prochaine relecture : 03/12/2027.</p>"
        in html
    )


def test_the_index_of_a_folder_prints_the_address_of_the_folder(tmp_path):
    html, _ = _render_project(
        tmp_path, DONNEES, page="bon-usage/index.qmd", texte=BROUILLON, config=SITE
    )
    assert _ligne(html).startswith(
        "Page imprimée depuis https://exemple.test/site/bon-usage/. "
    )


def test_an_index_at_the_root_of_the_project_prints_the_address_of_the_site(tmp_path):
    # How the address of a page at the root is built. The site's own home page has no
    # statut, so it prints no line; a page at the root with a statut would.
    html, _ = _render_project(
        tmp_path, DONNEES, page="index.qmd", texte=BROUILLON, config=SITE
    )
    assert _ligne(html).startswith("Page imprimée depuis https://exemple.test/site/. ")


def test_without_a_site_address_the_printed_line_keeps_the_review_state(tmp_path):
    html, _ = _render_project(tmp_path, DONNEES, texte=BROUILLON)
    assert _ligne(html) == "Pas encore relu. Vérifiez en ligne qu’elle est à jour."


def test_a_page_without_a_status_has_no_printed_line(tmp_path):
    html, _ = _render_project(tmp_path, DONNEES, config=SITE)
    assert "ligne-impression" not in html


def test_a_page_whose_name_ends_in_index_keeps_its_own_address(tmp_path):
    # Only a file named index gives the address of its folder: « glossaire-index » is a
    # page like any other (its address was cut to « …/bon-usage/glossaire- »).
    html, _ = _render_project(
        tmp_path,
        DONNEES,
        page="bon-usage/glossaire-index.qmd",
        texte=BROUILLON,
        config=SITE,
    )
    assert _ligne(html).startswith(
        "Page imprimée depuis https://exemple.test/site/bon-usage/glossaire-index.html. "
    )


# ---------- the QR code of the printed address ---------------------------------------------

QR = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9" class="segno"><path class="qrline" stroke="#10283a" d="M4 4.5h1"/></svg>'


def _avec_qr(tmp_path: Path, page: str = "medicaments/fiche.qmd") -> None:
    """The code tools/build/make_qr_fiches.py would have made for `page`."""
    fichier = (tmp_path / "data" / "qr" / page).with_suffix(".svg")
    fichier.parent.mkdir(parents=True)
    fichier.write_text(QR, encoding="utf-8")


def test_a_page_carries_the_qr_code_of_its_address_before_its_printed_line(tmp_path):
    _avec_qr(tmp_path)
    html, _ = _render_project(tmp_path, None, texte=BROUILLON, config=SITE)
    assert html.count('<div class="qr-impression" aria-hidden="true">') == 1
    bloc = html.split('<div class="qr-impression" aria-hidden="true">')[1].split("</div>")[0]
    assert 'd="M4 4.5h1"' in bloc and "<svg" in bloc
    # The code and its line are the two children of one block, the code first: floated at
    # the right of the line, wherever the block comes in the page.
    ensemble = re.search(r'<div class="bloc-impression">\s*(.*?)\s*</div>\s*</div>', html, re.DOTALL).group(1)
    assert ensemble.startswith('<div class="qr-impression" aria-hidden="true">')
    assert ensemble.count(LIGNE) == 1 and ensemble.rstrip().endswith('">'), "the line closes the block"
    assert html.count(LIGNE) == 1 and html.count('class="bloc-impression"') == 1


def test_the_code_the_generator_writes_is_the_one_the_filter_places(tmp_path):
    # The file as tools/build/make_qr_fiches.py writes it (two paths, the paper and the
    # modules), not the short code of these tests: a guard that grew too strict would drop
    # every code of the site, and only the check after a full render would say so.
    code = code_qr("https://exemple.test/site/medicaments/fiche.html", "#10283a", "#ffffff", sans_taille=True)
    fichier = tmp_path / "data" / "qr" / "medicaments" / "fiche.svg"
    fichier.parent.mkdir(parents=True)
    fichier.write_text(code, encoding="utf-8", newline="\n")
    html, _ = _render_project(tmp_path, None, texte=BROUILLON, config=SITE)
    dessin = re.search(r'<path class="qrline"[^>]* d="([^"]+)"', code).group(1)
    assert code.count("<path") == 2 and f'd="{dessin}"' in html
    assert html.count('<div class="qr-impression" aria-hidden="true">') == 1


def test_the_qr_code_of_a_page_in_a_folder_is_found_from_the_root(tmp_path):
    _avec_qr(tmp_path, "bon-usage/index.qmd")
    html, _ = _render_project(tmp_path, None, page="bon-usage/index.qmd", texte=BROUILLON, config=SITE)
    assert 'class="qr-impression"' in html


def test_without_its_code_a_page_still_prints_its_address(tmp_path):
    # The codes are built before the render; a preview without them shows the line alone.
    html, _ = _render_project(tmp_path, DONNEES, texte=BROUILLON, config=SITE)
    assert "qr-impression" not in html and "bloc-impression" not in html
    assert _ligne(html).startswith("Page imprimée depuis https://exemple.test/site/medicaments/fiche.html. ")


def test_a_page_that_prints_no_address_carries_no_code(tmp_path):
    # Without a statut there is no line; without a site-url the line has no address.
    _avec_qr(tmp_path)
    sans_statut, _ = _render_project(tmp_path, None, config=SITE)
    assert "qr-impression" not in sans_statut
    autre = tmp_path / "autre"
    autre.mkdir()
    _avec_qr(autre)
    sans_adresse, _ = _render_project(autre, None, texte=BROUILLON)
    assert "qr-impression" not in sans_adresse


@pytest.mark.parametrize(
    "contenu",
    [
        "<script>alert(1)</script>",
        # An svg at the start is not enough: the file is one svg of paths, and nothing else.
        "<svg/><script>alert(1)</script>",
        QR + "<script>alert(1)</script>",
        QR.replace("</svg>", "<script>alert(1)</script></svg>"),
        QR.replace('class="segno"', 'class="segno" onload="alert(1)"'),
        QR.replace('class="qrline"', 'class="qrline" onclick="alert(1)"'),
        # An HTML parser takes a slash for a separator between attributes, and a value
        # without quotes: the attributes are read one by one, name="value" and nothing else.
        QR.replace('d="M4 4.5h1"', 'd="M4 4.5h1"/onclick="alert(1)"'),
        QR.replace('class="segno"', "class=segno onload=alert(1)"),
        QR.replace('class="qrline"', "class='qrline' onclick='alert(1)'"),
    ],
    ids=[
        "not-svg",
        "svg-then-script",
        "code-then-script",
        "script-inside",
        "onload",
        "onclick",
        "slash-separator",
        "no-quotes",
        "single-quotes",
    ],
)
def test_a_file_that_is_not_a_code_is_not_placed_in_the_page(tmp_path, contenu):
    fichier = tmp_path / "data" / "qr" / "medicaments" / "fiche.svg"
    fichier.parent.mkdir(parents=True)
    fichier.write_text(contenu, encoding="utf-8")
    html, _ = _render_project(tmp_path, None, texte=BROUILLON, config=SITE)
    assert "qr-impression" not in html and "alert(1)" not in html
    assert LIGNE in html, "the page still prints its line"

