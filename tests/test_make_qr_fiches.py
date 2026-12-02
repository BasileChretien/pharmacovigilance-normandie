"""The QR code a page prints beside its address (tools/build/make_qr_fiches.py).

What these tests hold:
- the code holds the address the printed line gives, by the same rule as the filter
  (assets/filters/page-meta.lua): `site-url` and the page's path, an index page being the
  address of its folder;
- one code per page that has a `statut`, and no other file in the folder;
- the day `site-url` changes, every code changes with it;
- a scanner reads the address back.
The filter's side (the code placed in the page, for paper only) is in
tests/test_page_meta_filter.py; the rendered site is held by tools/checks/check_qr_fiches.py.
"""

import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import segno
from check_contrast import parse_scss_tokens
from kit_qr import code_qr
from liens_postprocess import site_url
from make_qr_fiches import ROOT, a_un_statut, adresse_imprimee, dans_le_site, dossiers_exclus, fabriquer, pages
from PIL import Image
from test_kit_qr import lire_codes

SITE = "https://exemple.test/site/"
THEME = "$pv-ink: #10283a !default;\n$pv-paper: #ffffff !default;\n"
BROUILLON = "---\ntitle: Fiche\nstatut: brouillon\n---\n\nTexte.\n"


def _site(racine: Path, adresse: str = SITE) -> Path:
    """A site of four pages: two sheets, a section index, and a page without statut."""
    (racine / "assets").mkdir(parents=True)
    (racine / "assets" / "theme.scss").write_text(THEME, encoding="utf-8")
    (racine / "_quarto.yml").write_text(
        'project:\n  type: website\n  render:\n    - "*.qmd"\n    - "!docs/"\n    - "!README.md"\n'
        f'website:\n  title: "Site"\n  site-url: "{adresse}"\n',
        encoding="utf-8",
    )
    for page, texte in {
        "medicaments/classes/ains.qmd": BROUILLON,
        "bon-usage/index.qmd": BROUILLON,
        "bon-usage/glossaire-index.qmd": BROUILLON.replace("brouillon", "relu"),
        "index.qmd": "---\ntitle: Accueil\n---\n\nTexte.\n",
        "comprendre/sans.qmd": "---\ntitle: Sans\nstatut: null\n---\n\nTexte.\n",
        "docs/note.qmd": BROUILLON,
    }.items():
        (racine / page).parent.mkdir(parents=True, exist_ok=True)
        (racine / page).write_text(texte, encoding="utf-8")
    return racine


# The addresses tests/test_page_meta_filter.py expects of the filter for the same pages.
@pytest.mark.parametrize(
    ("page", "adresse"),
    [
        ("medicaments/fiche.qmd", SITE + "medicaments/fiche.html"),
        ("bon-usage/index.qmd", SITE + "bon-usage/"),
        ("index.qmd", SITE),
        ("bon-usage/glossaire-index.qmd", SITE + "bon-usage/glossaire-index.html"),
    ],
)
def test_the_address_is_the_one_the_printed_line_gives(page, adresse):
    assert adresse_imprimee(SITE, page) == adresse
    assert adresse_imprimee(SITE.rstrip("/"), page) == adresse


def test_only_a_page_with_a_statut_prints_its_address(tmp_path):
    racine = _site(tmp_path / "site")
    assert a_un_statut(racine / "medicaments/classes/ains.qmd")
    assert not a_un_statut(racine / "index.qmd")
    assert not a_un_statut(racine / "comprendre/sans.qmd")
    assert pages(racine) == ["bon-usage/glossaire-index.qmd", "bon-usage/index.qmd", "medicaments/classes/ains.qmd"]


def test_the_front_matter_is_read_as_quarto_reads_it(tmp_path):
    def page(nom: str, texte: str, encodage: str = "utf-8") -> Path:
        fichier = tmp_path / nom
        fichier.write_text(texte, encoding=encodage)
        return fichier

    # A byte order mark left by an editor, and a block closed by three dots.
    assert a_un_statut(page("bom.qmd", BROUILLON, "utf-8-sig"))
    assert a_un_statut(page("points.qmd", "---\ntitle: Fiche\nstatut: brouillon\n...\n\nTexte.\n"))
    assert a_un_statut(page("crlf.qmd", BROUILLON.replace("\n", "\r\n")))
    # A front matter that is not a mapping has no statut, and stops nothing.
    assert not a_un_statut(page("liste.qmd", "---\n- un\n- deux\n---\n\nTexte.\n"))
    assert not a_un_statut(page("vide.qmd", "Texte sans en-tête.\n"))


def test_the_folders_left_out_are_read_in_the_render_list(tmp_path):
    assert dossiers_exclus(ROOT / "_quarto.yml") == {"_templates", "docs", "bulletin"}
    # A file left out (« !README.md ») is not a folder; a site without a list leaves nothing out.
    assert dossiers_exclus(_site(tmp_path / "site") / "_quarto.yml") == {"docs"}
    sans = tmp_path / "_quarto.yml"
    sans.write_text('website:\n  title: "Site"\n', encoding="utf-8")
    assert dossiers_exclus(sans) == set()


@pytest.mark.parametrize(
    "motif",
    ["!crpv/brouillons/", "!/docs/", "!docs", "!v1.0", "!medicaments/essai.qmd", "!essai.qmd", "!Essai.QMD", "!brouillon-*/", "!*.md"],
)
def test_an_exclusion_the_builder_does_not_read_stops_it(tmp_path, motif):
    # Ignored, it would give a code to a page Quarto does not render.
    config = tmp_path / "_quarto.yml"
    config.write_text(f'project:\n  render:\n    - "*.qmd"\n    - "{motif}"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="n'est pas comprise"):
        dossiers_exclus(config)


def test_a_markdown_file_left_out_is_not_a_page_and_stops_nothing(tmp_path):
    config = tmp_path / "_quarto.yml"
    config.write_text('project:\n  render:\n    - "*.qmd"\n    - "!README.md"\n    - "!docs/NOTES.MD"\n    - "!docs/"\n', encoding="utf-8")
    assert dossiers_exclus(config) == {"docs"}


@pytest.mark.parametrize(
    ("page", "rendue"),
    [
        ("declarer.qmd", True),
        ("medicaments/classes/ains.qmd", True),
        ("docs/note.qmd", False),
        ("crpv/docs/guide.qmd", False),  # as a .gitignore: a folder of that name at any depth
        ("bulletin/numero.qmd", False),
        ("_templates/fiche.qmd", False),
        ("medicaments/_brouillons/essai.qmd", False),
        (".quarto/x.qmd", False),
        ("node_modules/paquet/x.qmd", False),
    ],
)
def test_a_page_is_in_the_site_as_the_render_list_says(page, rendue):
    assert dans_le_site(page, {"_templates", "docs", "bulletin"}) is rendue


def test_quarto_renders_the_pages_the_codes_are_made_for():
    # Quarto's own list of the pages it renders: every page that gets a code is in it, and
    # every page of that list that has a statut gets a code.
    quarto = shutil.which("quarto")
    if quarto is None:
        if os.environ.get("CI"):
            pytest.fail("Quarto is not installed: in CI, run pytest after quarto-actions/setup")
        pytest.skip("Quarto is not installed")
    sortie = subprocess.run([quarto, "inspect"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
    rendues = {Path(f).resolve().relative_to(ROOT).as_posix() for f in json.loads(sortie.stdout)["files"]["input"]}
    assert len(rendues) > 60
    assert set(pages(ROOT)) == {page for page in rendues if page.endswith(".qmd") and a_un_statut(ROOT / page)}


def test_each_page_gets_the_code_of_its_address_and_the_folder_holds_nothing_else(tmp_path):
    racine = _site(tmp_path / "site")
    ancien = racine / "data" / "qr" / "medicaments" / "disparue.svg"
    ancien.parent.mkdir(parents=True)
    ancien.write_text("<svg/>", encoding="utf-8")
    faits = fabriquer(racine)
    assert sorted(faits) == pages(racine)
    assert faits["medicaments/classes/ains.qmd"] == racine / "data" / "qr" / "medicaments" / "classes" / "ains.svg"
    for page, fichier in faits.items():
        assert fichier.read_text(encoding="utf-8") == code_qr(adresse_imprimee(SITE, page), "#10283a", "#ffffff", sans_taille=True)
    assert not ancien.exists(), "a code left by a page that is gone is removed"
    assert sorted(racine.joinpath("data", "qr").rglob("*.svg")) == sorted(faits.values())


def test_the_code_has_no_size_of_its_own_and_draws_what_the_sized_one_draws():
    adresse = SITE + "medicaments/classes/ains.html"
    libre = code_qr(adresse, "#10283a", "#ffffff", sans_taille=True)
    fixe = code_qr(adresse, "#10283a", "#ffffff")
    assert re.search(r'<svg[^>]* viewBox="0 0 (\d+) \1"', libre) and " width=" not in libre.split(">")[0]
    dessin = re.compile(r'<path class="qrline"[^>]* d="([^"]+)"')
    assert dessin.search(libre).group(1) == dessin.search(fixe).group(1)


def test_a_scanner_reads_the_printed_address_back():
    adresse = adresse_imprimee(SITE, "bon-usage/index.qmd")
    # The same code as the file holds (same content, same error correction), as pixels.
    pixels = io.BytesIO()
    segno.make(adresse, error="q", micro=False).save(pixels, kind="png", border=4, scale=4, dark="#10283a", light="#ffffff")
    assert lire_codes(Image.open(pixels)) == [SITE + "bon-usage/"]


def test_moving_the_site_changes_every_code(tmp_path):
    avant = {p: f.read_text(encoding="utf-8") for p, f in fabriquer(_site(tmp_path / "avant")).items()}
    apres = {p: f.read_text(encoding="utf-8") for p, f in fabriquer(_site(tmp_path / "apres", "https://autre.example/")).items()}
    assert avant.keys() == apres.keys()
    assert all(avant[page] != apres[page] for page in avant)
    assert apres["bon-usage/index.qmd"] == code_qr("https://autre.example/bon-usage/", "#10283a", "#ffffff", sans_taille=True)


# ---------- the site ----------------------------------------------------------------------


def test_the_site_s_codes_are_those_of_its_pages_at_its_address(tmp_path):
    faits = fabriquer(sortie=tmp_path / "qr")
    assert sorted(faits) == pages(ROOT) and len(faits) > 60
    couleurs = parse_scss_tokens((ROOT / "assets" / "theme.scss").read_text(encoding="utf-8"))
    for page in ("declarer.qmd", "medicaments/classes/ains.qmd", "crpv/index.qmd"):
        attendu = code_qr(adresse_imprimee(site_url(), page), couleurs["pv-ink"], couleurs["pv-paper"], sans_taille=True)
        assert faits[page].read_text(encoding="utf-8") == attendu, page


def test_the_codes_are_built_not_committed_and_built_before_each_render():
    assert "data/qr/" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()
    for workflow in ("ci.yml", "pages.yml"):
        texte = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
        assert texte.index("tools/build/make_qr_fiches.py") < texte.index("run: quarto render"), workflow
    assert "tools/checks/check_qr_fiches.py" in (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
