"""Tests for assets/filters/page-meta.lua, run through Quarto.

Two ways: plain `quarto pandoc` on a file outside any project (the page's path is then
unknown), and `quarto render` of a minimal project, where the filter knows the page's path
as make_bdpm_liens.py writes it. Skipped where Quarto is not installed, except in CI, where
the job installs Quarto before running pytest: a skip there would hide the tests.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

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
    tmp_path: Path, donnees: dict | None, page: str = "medicaments/fiche.qmd"
) -> tuple[str, str]:
    """A page (medicaments/fiche.qmd) in a minimal Quarto project, with the data file
    unless donnees is None: its HTML and what was printed."""
    if donnees is not None:
        _data(tmp_path, donnees)
    shutil.copy(FILTER, tmp_path / "page-meta.lua")
    (tmp_path / "_quarto.yml").write_text(
        "project:\n  type: default\nformat: html\nfilters:\n  - page-meta.lua\n",
        encoding="utf-8",
    )
    (tmp_path / page).parent.mkdir(parents=True)
    (tmp_path / page).write_text(PAGE, encoding="utf-8")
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
