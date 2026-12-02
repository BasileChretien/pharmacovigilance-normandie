"""The clinical tools on trial (outils/): not published, and what each page must hold.

Step 4 of the plan of 02/12/2026 (docs/STATUS.md): the tools are built and tested, but they
are not public before the written opinion on the medical device question. What keeps them
out is a Quarto profile: the default one, « public », leaves outils/ out of the render; the
profile « essai » shows them, for a preview and for the checks (docs/outils.md).

These tests hold that, and what the plan asks of each page: its formula and sources, no
dose, and the link to report an adverse effect always there.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
OUTILS = ROOT / "outils"
PAGES = sorted(p for p in OUTILS.glob("*.qmd") if p.name != "index.qmd")
SKIPPED = {"_site", "_templates", "docs", "node_modules", "bulletin", ".venv", ".quarto", "outils"}
# A dose: a number and a unit of mass or of activity. « mg/dL » and « µmol/L » are units of a
# laboratory result, not a dose.
# A link to a page of outils/, inline, by reference or in HTML, from the root or a folder.
LIEN_VERS_UN_OUTIL = re.compile(r"""(?:\]\(\s*<?|href=["']|^ {0,3}\[[^\]\n]+\]:[ \t]*<?)(?:\.{0,2}/)*outils/""", re.MULTILINE)
DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:mg|g|µg|UI)\b(?!\s*/\s*d?[Ll])|\bposologie\b|\bmg/kg\b", re.IGNORECASE)


def _yaml(nom: str) -> dict:
    return yaml.safe_load((ROOT / nom).read_text(encoding="utf-8"))


def _front_matter(page: Path) -> dict:
    return yaml.safe_load(page.read_text(encoding="utf-8").split("---")[1])


@pytest.fixture(scope="module")
def quarto() -> str:
    chemin = shutil.which("quarto")
    if chemin is None:
        if os.environ.get("CI"):
            pytest.fail("Quarto is not installed: in CI, run pytest after quarto-actions/setup")
        pytest.skip("Quarto is not installed")
    return chemin


def _pages_rendues(quarto: str, *options: str) -> list[str]:
    sortie = subprocess.run([quarto, "inspect", *options], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
    entrees = json.loads(sortie.stdout)["files"]["input"]
    return [Path(e).resolve().relative_to(ROOT).as_posix() for e in entrees]


# ---------- not published ---------------------------------------------------------------


def test_the_published_site_is_the_profile_that_leaves_the_tools_out():
    assert _yaml("_quarto.yml")["profile"]["default"] == "public"
    assert "!outils/" in _yaml("_quarto-public.yml")["project"]["render"]


def test_the_pages_build_renders_the_default_profile():
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        texte = workflow.read_text(encoding="utf-8")
        if "deploy-pages" in texte:
            assert "--profile" not in texte and "QUARTO_PROFILE" not in texte, workflow.name
            assert "test ! -e _site/outils" in texte, "the build stops if a tool reaches the published site"


def test_the_site_configuration_does_not_ship_the_tools():
    config = _yaml("_quarto.yml")
    assert not [r for r in config["project"]["resources"] if "outils" in r]
    assert "outils/" not in (ROOT / "_quarto.yml").read_text(encoding="utf-8").split("\nprofile:")[0]
    assert not list((ROOT / "assets" / "js").glob("outil*")), "the tools' scripts stay in outils/js/"


def test_no_published_page_links_to_a_tool():
    liens = [
        page.relative_to(ROOT).as_posix()
        for page in ROOT.rglob("*.qmd")
        if not SKIPPED & set(page.relative_to(ROOT).parts) and LIEN_VERS_UN_OUTIL.search(page.read_text(encoding="utf-8"))
    ]
    assert liens == []


def test_quarto_renders_no_tool_by_default_and_all_of_them_on_trial(quarto):
    publiees = _pages_rendues(quarto)
    en_essai = _pages_rendues(quarto, "--profile", "essai")
    outils = sorted(p.relative_to(ROOT).as_posix() for p in OUTILS.glob("*.qmd"))
    assert not [p for p in publiees if p.startswith("outils/")]
    assert sorted(p for p in en_essai if p.startswith("outils/")) == outils
    # The default profile still renders the site: everything but the tools, the home page
    # included. A profile that emptied the render would otherwise pass every check of a
    # pull request, which renders the trial profile, and fail only on the Pages build.
    assert "index.qmd" in publiees and "declarer.qmd" in publiees
    assert sorted(publiees) == sorted(p for p in en_essai if p not in outils)


# ---------- what each page holds ----------------------------------------------------------


def test_there_are_tools_and_an_index_that_lists_them():
    assert PAGES, "outils/*.qmd"
    listing = _front_matter(OUTILS / "index.qmd")["listing"]
    assert listing["contents"] == "*.qmd", "every page of the folder is listed"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_tool_is_a_draft_for_professionals_with_its_sources(page):
    en_tete = _front_matter(page)
    assert en_tete["statut"] == "brouillon"
    assert en_tete["public"] == ["professionnels"]
    assert en_tete.get("sources"), "the formula and its thresholds come from sources that were read"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_tool_always_shows_the_link_to_report(page):
    texte = page.read_text(encoding="utf-8")
    assert "(../declarer.qmd)" in texte, "in the page's own text, with or without JavaScript"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_tool_gives_no_dose(page):
    corps = page.read_text(encoding="utf-8").split("---", 2)[2]
    trouves = [m.group(0) for m in DOSE.finditer(corps)]
    assert trouves == [], "a tool computes and quotes its source; it prescribes nothing"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_tool_loads_the_shared_script_then_its_own_and_starts_hidden(page):
    texte = page.read_text(encoding="utf-8")
    scripts = re.findall(r'<script src="(js/[\w-]+\.js)" defer></script>', texte)
    assert scripts[0] == "js/outils-commun.js" and len(scripts) == 2, scripts
    assert (OUTILS / scripts[1]).is_file()
    assert re.search(r'<form id="[\w-]+" class="outil" hidden novalidate>', texte), "shown by its script: without JavaScript, the formula remains"
    assert 'role="status" aria-live="polite"' in texte


def test_the_link_pattern_knows_a_link_to_a_tool():
    liens = [
        "[QT](outils/qt-corrige.qmd)",
        "[QT](../outils/qt-corrige.qmd)",
        "[QT](./outils/qt-corrige.qmd)",
        "[QT](/outils/qt-corrige.qmd)",
        '<a href="../../outils/index.html">',
        "Voir [le QT][qt].\n\n[qt]: ../outils/qt-corrige.qmd",
        "[QT](<../outils/qt-corrige.qmd>)",
        "[QT]( ../outils/qt-corrige.qmd)",
        "Voir [le QT][qt].\n\n  [qt]: <../outils/qt-corrige.qmd>",
    ]
    for texte in liens:
        assert LIEN_VERS_UN_OUTIL.search(texte), texte
    for texte in ("des outils/calculs en ligne", "[GPR](https://www.vidal.fr/gpr.html) (outils sur connexion)", "tools/outils/"):
        assert not LIEN_VERS_UN_OUTIL.search(texte), texte


def test_the_dose_pattern_knows_a_dose_from_a_laboratory_unit():
    assert DOSE.search("prendre 500 mg par jour") and DOSE.search("10 mg/kg") and DOSE.search("la posologie")
    assert not DOSE.search("créatinine en mg/dL") and not DOSE.search("1 mg/dL = 88,4 µmol/L")
    assert not DOSE.search("0,7 mg / dL")
