"""The clinical tools on trial (outils/): on the prototype, and what each page must hold.

Step 4 of the plan of 02/12/2026 (docs/STATUS.md). The tools are on the prototype since
02/12/2026, each marked « en essai »: nothing that is built stays in a local preview only
(docs/outils.md). The written opinion on the medical device question is wanted before the
launch of the site, not before the prototype.

These tests hold that the tools are reachable, and what the plan asks of each page: its
formula and sources, no dose, and the link to report an adverse effect always there.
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
# A dose: a number and a unit of mass or of activity. « mg/dL » and « µmol/L » are units of a
# laboratory result, not a dose.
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


# ---------- on the prototype ---------------------------------------------------------------


def test_one_site_is_built_and_no_profile_hides_a_part_of_it():
    assert "profile" not in _yaml("_quarto.yml")
    assert not list(ROOT.glob("_quarto-*.y*ml")), "a profile file would bring back a site that differs from the preview"
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        texte = workflow.read_text(encoding="utf-8")
        assert "--profile" not in texte and "QUARTO_PROFILE" not in texte, workflow.name


def test_the_site_ships_the_scripts_of_the_tools():
    assert "outils/js/" in _yaml("_quarto.yml")["project"]["resources"]
    for page in PAGES:
        for script in re.findall(r'<script src="(js/[\w-]+\.js)"', page.read_text(encoding="utf-8")):
            assert (OUTILS / script).is_file(), f"{page.name} : {script}"


def test_the_tools_are_in_the_menu_and_on_the_home_page():
    menu = _yaml("_quarto.yml")["website"]["navbar"]
    entrees = [e.get("href") for e in menu["left"] + menu["right"]]
    assert "outils/index.qmd" in entrees
    accueil = (ROOT / "index.qmd").read_text(encoding="utf-8")
    assert 'href="outils/index.html"' in accueil, "professionals find the tools from the home page"


def test_quarto_renders_every_tool(quarto):
    rendues = _pages_rendues(quarto)
    for page in OUTILS.glob("*.qmd"):
        assert page.relative_to(ROOT).as_posix() in rendues, page.name
    assert "index.qmd" in rendues and "declarer.qmd" in rendues


# ---------- what each page holds ----------------------------------------------------------


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_tool_says_that_it_is_on_trial(page):
    # What makes a tool acceptable on the prototype: its notice, in a warning box.
    texte = page.read_text(encoding="utf-8")
    assert re.search(r"::: \{\.callout-warning\}\n## Un outil en essai", texte.replace("\r\n", "\n")), page.name


def test_the_list_of_the_tools_says_that_they_are_on_trial():
    index = _front_matter(OUTILS / "index.qmd")
    assert "en essai" in index["title"]
    assert "en essai" in (ROOT / "index.qmd").read_text(encoding="utf-8").split('href="outils/index.html">')[1].split("</a>")[0]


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


def test_the_dose_pattern_knows_a_dose_from_a_laboratory_unit():
    assert DOSE.search("prendre 500 mg par jour") and DOSE.search("10 mg/kg") and DOSE.search("la posologie")
    assert not DOSE.search("créatinine en mg/dL") and not DOSE.search("1 mg/dL = 88,4 µmol/L")
    assert not DOSE.search("0,7 mg / dL")
