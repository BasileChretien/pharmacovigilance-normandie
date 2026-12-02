"""The communication kit (data/kit.yml, tools/build/make_kit.py, kit/*.typ).

What these tests hold:
- a document only prints what a page, data/contacts.yml or _quarto.yml gives: no address,
  no phone number and no colour is typed in the kit's own files;
- its QR code leads to a page that exists, at the address of `site-url`: the day that line
  changes, the printed code changes with it (read back from the compiled page);
- it is a proof while the address is the prototype's or a page it reads is not reviewed.
The compiled pages need Quarto (its Typst): skipped where it is missing, except in CI.
"""

import os
import re
import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml
from check_contrast import parse_scss_tokens
from kit_qr import adresse_page
from liens_postprocess import site_url
from make_kit import MOTIF_ADRESSE, MOTIF_PAGE, ROOT, ErreurKit, contacts, documents, donnees, fabriquer, motifs_epreuve
from PIL import Image
from test_kit_qr import lire_codes

DOCUMENTS = documents(ROOT)
GABARITS = sorted((ROOT / "kit").glob("*.typ"))
NOUVELLE_ADRESSE = "https://pharmacovigilance-normandie.example/"
JOUR = date(2026, 12, 2)


def _config(dossier: Path, adresse: str) -> Path:
    """The site's configuration, moved to another address."""
    texte = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
    assert site_url() in texte
    config = dossier / "_quarto.yml"
    config.write_text(texte.replace(site_url(), adresse), encoding="utf-8")
    return config


@pytest.fixture(scope="module")
def quarto() -> str:
    chemin = shutil.which("quarto")
    if chemin is None:
        if os.environ.get("CI"):
            pytest.fail("Quarto is not installed: in CI, run pytest after quarto-actions/setup")
        pytest.skip("Quarto is not installed")
    return chemin


# ---------- data/kit.yml ---------------------------------------------------------------


def test_documents_have_distinct_names_and_a_template():
    assert len({d["id"] for d in DOCUMENTS}) == len(DOCUMENTS)
    assert len({d["fichier"] for d in DOCUMENTS}) == len(DOCUMENTS)
    for document in DOCUMENTS:
        assert (ROOT / "kit" / f"{document['gabarit']}.typ").is_file(), document["id"]
        assert document["fichier"].endswith(".pdf")


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda d: d["id"])
def test_a_qr_code_leads_to_a_page_of_the_site(document):
    pages = {document["cible"], *(bloc.get("page", document["cible"]) for bloc in document["blocs"])}
    for page in pages:
        assert (ROOT / page).is_file(), page
    assert adresse_page(site_url(), document["cible"]).startswith(site_url())


def test_the_kit_types_no_address_no_phone_and_no_colour():
    sources = [ROOT / "data" / "kit.yml", *GABARITS]
    for source in sources:
        texte = source.read_text(encoding="utf-8")
        assert not re.search(r"https?://|www\.|\.github\.io|@", texte), source.name
        assert not re.search(r"\d\d[  ]\d\d[  ]\d\d", texte), source.name
        assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgb\(\s*\d", texte), source.name


def test_templates_only_name_colours_of_the_theme():
    jetons = parse_scss_tokens((ROOT / "assets" / "theme.scss").read_text(encoding="utf-8"))
    nommes = set(re.findall(r'couleur\("([\w-]+)"\)', (ROOT / "kit" / "commun.typ").read_text(encoding="utf-8")))
    assert nommes and nommes <= set(jetons)


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda d: d["id"])
def test_a_document_gathers_its_sentences_its_code_and_the_contacts(document):
    contenu = donnees(ROOT, document, ROOT / "_quarto.yml", JOUR)
    assert contenu["adresse"] == adresse_page(site_url(), document["cible"])
    assert contenu["qr"].startswith("<svg")
    assert contenu["blocs"] and all(bloc["puces"] for bloc in contenu["blocs"])
    assert contenu["centres"] == contacts(ROOT)["centres"]
    assert contenu["edition"] == "02/12/2026"
    brut = yaml.safe_load((ROOT / "data" / "contacts.yml").read_text(encoding="utf-8"))
    assert [c["telephone"].replace(" ", " ") for c in contenu["centres"]] == [c["telephone"] for c in brut["crpv"]]


def test_a_card_takes_its_title_from_its_page():
    (fiche,) = [d for d in DOCUMENTS if d["id"] == "fiche-methotrexate"]
    assert "titre" not in fiche
    assert donnees(ROOT, fiche, ROOT / "_quarto.yml", JOUR)["titre"].startswith("Le méthotrexate")


# ---------- proof or document to hand out ---------------------------------------------


def test_a_document_is_a_proof_until_the_address_and_the_pages_are_final():
    prototype = "https://quelquun.github.io/pharmacovigilance-normandie/"
    assert motifs_epreuve(prototype, {"a.qmd": "relu"}) == [MOTIF_ADRESSE]
    assert motifs_epreuve(NOUVELLE_ADRESSE, {"a.qmd": "relu", "b.qmd": "brouillon"}) == [MOTIF_PAGE]
    assert motifs_epreuve(prototype, {"a.qmd": ""}) == [MOTIF_ADRESSE, MOTIF_PAGE]
    assert motifs_epreuve(NOUVELLE_ADRESSE, {"a.qmd": "relu", "b.qmd": "publie"}) == []


def test_moving_the_site_changes_every_address_and_nothing_else(tmp_path):
    config = _config(tmp_path, NOUVELLE_ADRESSE)
    for document in DOCUMENTS:
        avant = donnees(ROOT, document, ROOT / "_quarto.yml", JOUR)
        apres = donnees(ROOT, document, config, JOUR)
        assert apres["adresse"] == adresse_page(NOUVELLE_ADRESSE, document["cible"])
        assert apres["qr"] != avant["qr"]
        assert MOTIF_ADRESSE not in apres["epreuve"]
        memes = set(avant) - {"adresse", "adresse_lisible", "qr", "epreuve"}
        assert all(avant[cle] == apres[cle] for cle in memes)


# ---------- the compiled pages ----------------------------------------------------------


def test_the_poster_s_code_follows_the_site_to_its_new_address(quarto, tmp_path):
    faits = fabriquer(config=_config(tmp_path, NOUVELLE_ADRESSE), sortie=tmp_path, extension="png", seulement=("affiche",))
    pages = sorted(tmp_path.glob("affiche-declarer-*.png"))
    assert list(faits) == ["affiche"] and len(pages) == 1, "the poster holds on one page"
    assert lire_codes(Image.open(pages[0])) == [NOUVELLE_ADRESSE + "declarer.html"]


def test_a_sheet_of_cards_holds_four_cards_with_the_same_code(quarto, tmp_path):
    fabriquer(sortie=tmp_path, extension="png", seulement=("fiche-methotrexate",))
    pages = sorted(tmp_path.glob("fiche-methotrexate-*.png"))
    assert len(pages) == 1, "four cards on one page"
    attendu = adresse_page(site_url(), "medicaments/classes/methotrexate.qmd")
    assert lire_codes(Image.open(pages[0])) == [attendu] * 4


def test_a_content_that_no_longer_fits_stops_the_build(quarto, tmp_path):
    racine = tmp_path / "site"
    for dossier in ("data", "kit", "assets/img", "bulletin/_extensions/vigiking"):
        shutil.copytree(ROOT / dossier, racine / dossier, ignore=shutil.ignore_patterns("kit", "figures", "logos"))
    shutil.copy(ROOT / "assets" / "theme.scss", racine / "assets" / "theme.scss")
    shutil.copy(ROOT / "_quarto.yml", racine / "_quarto.yml")
    page = "medicaments/classes/methotrexate.qmd"
    (racine / page).parent.mkdir(parents=True)
    longue = (ROOT / page).read_text(encoding="utf-8").replace(
        "::: {.a-retenir}\n", "::: {.a-retenir}\n" + "- Une phrase de plus, assez longue pour tenir sur deux lignes de la fiche.\n" * 6
    )
    (racine / page).write_text(longue, encoding="utf-8")
    with pytest.raises(ErreurKit, match="fiche-methotrexate : Typst a refusé(.|\n)*le contenu dépasse de"):
        fabriquer(racine=racine, sortie=tmp_path / "sortie", seulement=("fiche-methotrexate",))


def test_an_unknown_document_is_named(tmp_path):
    with pytest.raises(ErreurKit, match="document inconnu de data/kit.yml : absent"):
        fabriquer(sortie=tmp_path, seulement=("absent",))
