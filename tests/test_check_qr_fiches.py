"""The check of the QR codes in the rendered site (tools/checks/check_qr_fiches.py)."""

from check_qr_fiches import adresse_de_la_page, probleme, problemes
from kit_qr import code_qr

ENCRE, PAPIER = "#10283a", "#ffffff"
ADRESSE = "https://exemple.test/site/medicaments/classes/ains.html"


def _page(adresse: str | None = ADRESSE, code_de: str | None = ADRESSE, texte: str = "Page imprimée depuis %s. Pas encore relu.") -> str:
    ligne = texte % adresse if adresse else "Pas encore relu. Vérifiez en ligne qu’elle est à jour."
    code = f'<div class="qr-impression" aria-hidden="true">{code_qr(code_de, ENCRE, PAPIER, sans_taille=True)}</div>\n' if code_de else ""
    return f'<main>\n{code}<div class="ligne-impression" data-texte="{ligne}"></div>\n<p>Texte.</p></main>'


def test_the_address_is_read_in_the_page_s_own_line():
    assert adresse_de_la_page(_page()) == ADRESSE
    assert adresse_de_la_page(_page(texte="Printed from %s. Not reviewed yet.")) == ADRESSE
    # The address of a folder ends with a slash, and its sentence with a full stop.
    dossier = "https://exemple.test/site/bon-usage/"
    assert adresse_de_la_page(_page(dossier, dossier)) == dossier
    assert adresse_de_la_page(_page(adresse=None, code_de=None)) is None
    assert adresse_de_la_page("<main><p>Une page sans ligne.</p></main>") is None


def test_a_page_with_the_code_of_its_address_is_right():
    assert probleme(_page()) is None


def test_a_page_that_prints_no_address_needs_no_code():
    assert probleme(_page(adresse=None, code_de=None)) is None


def test_a_page_without_its_code_is_reported():
    assert "pas de code QR" in probleme(_page(code_de=None))


def test_a_code_of_another_address_is_reported():
    ancienne = "https://ancien.example/medicaments/classes/ains.html"
    assert "n'est pas celui de l'adresse imprimée" in probleme(_page(code_de=ancienne))


def test_the_site_is_read_page_by_page(tmp_path):
    site = tmp_path / "_site"
    (site / "medicaments").mkdir(parents=True)
    (site / "medicaments" / "bonne.html").write_text(_page(), encoding="utf-8")
    (site / "medicaments" / "sans-code.html").write_text(_page(code_de=None), encoding="utf-8")
    (site / "index.html").write_text("<main><p>Accueil.</p></main>", encoding="utf-8")
    trouves, imprimees = problemes(site)
    assert imprimees == 2
    assert len(trouves) == 1 and trouves[0].startswith("medicaments/sans-code.html : pas de code QR")


def test_the_colours_of_the_code_play_no_part(tmp_path):
    # The page's code is in the theme's colours, the check draws its own in black: the
    # drawing is the same, and a change of colour token breaks nothing here.
    autre = _page().replace(ENCRE, "#123456")
    assert "#123456" in autre and probleme(autre) is None


def test_a_site_with_no_printed_page_is_empty_handed(tmp_path):
    site = tmp_path / "_site"
    site.mkdir()
    assert problemes(site) == ([], 0)
