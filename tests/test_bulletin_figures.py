"""Figures stay readable once printed (bulletin/_extensions/vigiking/typst-template.typ,
the figures check of bulletin/word/verifier.py).

A figure's labels are readable when it is printed at no more than 80 pixels per cm: the
layout never prints a PNG or GIF figure narrower than that (up to its column's width),
lets it grow when its column has room, and reports the article as too long rather than
shrinking its figures. The check flags what is left: a figure narrower than readable."""

import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BULLETIN = ROOT / "bulletin"
sys.path.insert(0, str(BULLETIN))
sys.path.insert(0, str(BULLETIN / "word"))

import fabriquer
import verifier as ver

CM = 72 / 2.54  # points per cm
LISIBLE = ver.PX_PAR_CM_LISIBLE


def _png(largeur: int, hauteur: int) -> bytes:
    """A real PNG (white, RGB) that Typst can decode."""

    def bloc(nature: bytes, donnees: bytes) -> bytes:
        return (
            struct.pack(">I", len(donnees)) + nature + donnees
            + struct.pack(">I", zlib.crc32(nature + donnees) & 0xFFFFFFFF)
        )  # fmt: skip

    lignes = (b"\x00" + b"\xff" * (largeur * 3)) * hauteur
    return (
        b"\x89PNG\r\n\x1a\n"
        + bloc(b"IHDR", struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0))
        + bloc(b"IDAT", zlib.compress(lignes, 9))
        + bloc(b"IEND", b"")
    )


# --- The check, from the widths the template leaves -----------------------------------


def _numero(tmp_path: Path, fichiers: dict[str, bytes]) -> Path:
    (tmp_path / "images").mkdir()
    lignes = ["---", "title: T", "---", "", '## Un article {auteur="A. Nom"}', ""]
    for nom, donnees in fichiers.items():
        (tmp_path / "images" / nom).write_bytes(donnees)
        lignes += [f"![Figure de {nom}^1^](images/{nom}){{fig-alt=\"Une figure\"}}", ""]
    qmd = tmp_path / "n.qmd"
    qmd.write_text("\n".join(lignes), encoding="utf-8")
    return qmd


def _figure(nom: str, largeur_cm: float, colonne_cm: float = 14.5) -> dict:
    return {"source": f"images/{nom}", "largeur": largeur_cm * CM, "colonne": colonne_cm * CM, "page": 4}


MESURES = [{"titre": "Un article", "page": 4, "taille": 13.0, "deborde": False}]


def test_a_figure_printed_narrower_than_readable_must_be_fixed(tmp_path):
    # Page 4 of the October 2025 issue as it was: 881 pixels on 3.8 cm (232 per cm).
    qmd = _numero(tmp_path, {"potentiel.png": _png(881, 826)})
    (alerte,) = ver.verifier_figures([_figure("potentiel.png", 3.8)], MESURES, qmd)
    assert alerte.niveau == "corriger"
    assert alerte.message.startswith(
        "Article « Un article » (page 4) : la figure « Figure de potentiel.png » est "
        "imprimée sur 3,8 cm de large (il en faudrait 11 cm)"
    )


def test_a_figure_at_its_readable_width_or_more_passes(tmp_path):
    qmd = _numero(tmp_path, {"potentiel.png": _png(881, 826)})
    lisible = 881 / LISIBLE
    for largeur in (lisible, lisible * 0.98, 14.5):
        assert ver.verifier_figures([_figure("potentiel.png", largeur)], MESURES, qmd) == []


def test_a_figure_that_fills_its_column_but_stays_dense_is_to_check(tmp_path):
    # 2 400 pixels need 30 cm; the column has 14.5: nothing more the layout can do.
    qmd = _numero(tmp_path, {"large.png": _png(2400, 300)})
    (alerte,) = ver.verifier_figures([_figure("large.png", 14.5)], MESURES, qmd)
    assert alerte.niveau == "verifier"
    assert "occupe toute la largeur de sa colonne (14,5 cm)" in alerte.message


def test_photos_and_missing_files_are_left_aside(tmp_path):
    qmd = _numero(tmp_path, {"photo.jpg": b"\xff\xd8\xff\xd9"})
    figures = [_figure("photo.jpg", 2.0), _figure("absente.png", 2.0)]
    assert ver.verifier_figures(figures, MESURES, qmd) == []


def test_the_figures_are_read_back_from_the_pdf(monkeypatch, tmp_path):
    (tmp_path / "n.typ").write_text("", encoding="utf-8")
    vu = {}

    def faux(commande, **_):
        vu["requete"] = commande[3]
        return subprocess.CompletedProcess(commande, 0, b'[{"source": "images/a.png"}]', b"")

    monkeypatch.setattr(fabriquer.subprocess, "run", faux)
    assert fabriquer.figures(tmp_path / "n.qmd") == [{"source": "images/a.png"}]
    assert vu["requete"] == "query(<vigiking-figure>).map(it => it.value)"


# --- The layout, rendered by Typst ----------------------------------------------------

TEXTE = (
    "L'intervalle QT correspond au temps nécessaire pour la dépolarisation et la "
    "repolarisation des ventricules ; il se mesure sur un électrocardiogramme. "
) * 9
NUMERO = f"""---
title: "Essai des figures"
numero: "Janvier 2099"
format:
  vigiking-typst:
    output-file: vigiking-2099-01.pdf
---

## Une figure dans une colonne libre {{auteur="A. Nom"}}

{TEXTE}

::: {{.saut-colonne}}
:::

![Schéma](images/schema.png){{width=30% fig-alt="Un schéma"}}

## Une figure trop dense pour sa colonne {{auteur="A. Nom"}}

Un court texte.

::: {{.saut-colonne}}
:::

![Bandeau](images/large.png){{width=50% fig-alt="Un bandeau"}}

## Deux grandes figures dans une colonne {{auteur="A. Nom"}}

{TEXTE}

::: {{.saut-colonne}}
:::

![Premier carré](images/carre-1.png){{width=52% fig-alt="Un carré"}}

![Second carré](images/carre-2.png){{width=62% fig-alt="Un carré"}}

## Une petite image avec de la place {{auteur="A. Nom"}}

Un court texte.

::: {{.saut-colonne}}
:::

![Icône](images/icone.png){{width=20% fig-alt="Une icône"}}
"""
IMAGES = {
    "schema.png": (900, 600),
    "large.png": (2400, 300),
    "carre-1.png": (881, 826),
    "carre-2.png": (850, 800),
    "icone.png": (300, 100),
}


@pytest.fixture(scope="module")
def rendu(tmp_path_factory):
    """A small issue rendered to PDF with the bulletin's own extension."""
    if shutil.which("quarto") is None:
        pytest.skip("needs Quarto")
    projet = tmp_path_factory.mktemp("bulletin")
    shutil.copy(BULLETIN / "_quarto.yml", projet / "_quarto.yml")
    shutil.copytree(BULLETIN / "_extensions", projet / "_extensions")
    dossier = projet / "numeros" / "2099-01"
    (dossier / "images").mkdir(parents=True)
    for nom, (largeur, hauteur) in IMAGES.items():
        (dossier / "images" / nom).write_bytes(_png(largeur, hauteur))
    qmd = dossier / "vigiking-2099-01.qmd"
    qmd.write_text(NUMERO, encoding="utf-8")
    subprocess.run(
        ["quarto", "render", "numeros/2099-01/vigiking-2099-01.qmd", "--to", "vigiking-typst"],
        cwd=projet, check=True, capture_output=True,
    )  # fmt: skip
    figures = {Path(f["source"]).name: f for f in fabriquer.figures(qmd)}
    mesures = {m["titre"]: m for m in fabriquer.mesures(qmd)}
    return qmd, figures, mesures


def _cm(figure: dict, cle: str = "largeur") -> float:
    return figure[cle] / CM


def test_every_figure_is_measured(rendu):
    _, figures, mesures = rendu
    assert set(figures) == set(IMAGES)
    assert len(mesures) == 4


def test_no_png_figure_is_printed_narrower_than_readable_unless_its_column_is(rendu):
    _, figures, _ = rendu
    for nom, figure in figures.items():
        lisible = IMAGES[nom][0] / LISIBLE
        assert _cm(figure) >= min(lisible, _cm(figure, "colonne")) * 0.99, nom


def test_a_figure_is_not_shrunk_because_the_other_column_has_much_text(rendu):
    # The old layout shrank figures with the text (to 55 % at 11 pt) whatever the room.
    _, figures, mesures = rendu
    schema = figures["schema.png"]
    assert _cm(schema) >= 900 / LISIBLE * 0.99
    article = mesures["Une figure dans une colonne libre"]
    assert article["taille"] <= 14 and not article["deborde"]  # the text is small


def test_a_figure_too_dense_for_its_column_takes_all_of_it_and_is_to_check(rendu):
    qmd, figures, mesures = rendu
    large = figures["large.png"]
    assert _cm(large) == pytest.approx(_cm(large, "colonne"), rel=0.01)
    alertes = ver.verifier_figures([large], list(mesures.values()), qmd)
    assert [a.niveau for a in alertes] == ["verifier"]
    assert "Une figure trop dense pour sa colonne" in alertes[0].message


def test_figures_too_big_together_make_the_article_too_long_not_unreadable(rendu):
    qmd, figures, mesures = rendu
    assert mesures["Deux grandes figures dans une colonne"]["deborde"]
    carres = [figures["carre-1.png"], figures["carre-2.png"]]
    assert ver.verifier_figures(carres, list(mesures.values()), qmd) == []


def test_a_small_picture_grows_with_room_but_not_until_blurred(rendu):
    _, figures, _ = rendu
    icone = figures["icone.png"]
    voulue = 0.20 * _cm(icone, "colonne")
    assert voulue < _cm(icone) <= 300 / 40 * 1.01  # 40 pixels per cm at least


def test_the_rendered_issue_raises_no_figure_to_fix(rendu):
    qmd, figures, mesures = rendu
    alertes = ver.verifier_figures(list(figures.values()), list(mesures.values()), qmd)
    assert not [a for a in alertes if a.niveau == "corriger"]
