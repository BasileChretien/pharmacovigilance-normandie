"""The kit in the rendered site: each document published and linked (check_kit.py)."""

import re
from pathlib import Path

import yaml
from check_kit import PAGE, main, problemes

ROOT = Path(__file__).resolve().parents[1]
FICHIERS = [d["fichier"] for d in yaml.safe_load((ROOT / "data" / "kit.yml").read_text(encoding="utf-8"))["documents"]]


def _site(dossier: Path, fichiers: list[str], liens: list[str]) -> Path:
    (dossier / "assets" / "kit").mkdir(parents=True)
    for fichier in fichiers:
        (dossier / "assets" / "kit" / fichier).write_bytes(b"%PDF-1.7\n")
    (dossier / PAGE).parent.mkdir(parents=True)
    corps = "".join(f'<a href="../assets/kit/{lien}">x</a>' for lien in liens)
    (dossier / PAGE).write_text(f"<html><body>{corps}</body></html>", encoding="utf-8")
    return dossier


def test_a_complete_kit_passes(tmp_path, capsys):
    site = _site(tmp_path, FICHIERS, FICHIERS)
    assert problemes(site) == []
    assert main(["check_kit.py", str(site)]) == 0
    assert "chaque document est publié" in capsys.readouterr().out


def test_a_document_that_was_not_built_is_named(tmp_path, capsys):
    site = _site(tmp_path, FICHIERS[1:], FICHIERS)
    assert problemes(site) == [f"{FICHIERS[0]} : absent de assets/kit (lancer tools/build/make_kit.py avant le rendu)"]
    assert main(["check_kit.py", str(site)]) == 1
    assert capsys.readouterr().out.startswith("KIT  ")


def test_a_file_that_is_not_a_pdf_is_named(tmp_path):
    site = _site(tmp_path, FICHIERS, FICHIERS)
    (site / "assets" / "kit" / FICHIERS[0]).write_text("<html>", encoding="utf-8")
    assert problemes(site) == [f"{FICHIERS[0]} : n'est pas un PDF"]


def test_a_document_without_its_link_and_a_link_without_its_document_are_named(tmp_path):
    site = _site(tmp_path, FICHIERS, [*FICHIERS[1:], "ancien.pdf"])
    assert problemes(site) == [
        f"{FICHIERS[0]} : pas de lien sur la page du kit",
        "ancien.pdf : lien de la page du kit vers un document inconnu de data/kit.yml",
    ]


def test_a_site_without_the_kit_page_says_so(tmp_path):
    site = _site(tmp_path, FICHIERS, FICHIERS)
    (site / PAGE).unlink()
    assert problemes(site) == ["crpv/kit-communication.html : page du kit absente du site"]


def test_the_page_of_the_kit_links_every_document_of_the_data():
    page = (ROOT / "crpv" / "kit-communication.qmd").read_text(encoding="utf-8")
    assert sorted(re.findall(r"\]\(\.\./assets/kit/([^)]+)\)", page)) == sorted(FICHIERS)
