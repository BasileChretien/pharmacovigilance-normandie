"""An issue written by several authors: one Word file each, plus the cover file, in one
folder (bulletin/word/assembler.py and the folder path of bulletin/fabriquer.py)."""

import base64
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bulletin"))
sys.path.insert(0, str(ROOT / "bulletin" / "word"))

import assembler
import fabriquer
import importer as imp
import verifier as ver

avec_pandoc = pytest.mark.skipif(
    shutil.which("quarto") is None and shutil.which("pandoc") is None,
    reason="needs pandoc (Quarto's)",
)
POINT = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="
)
COUVERTURE = """---
title: "Le QTc"
subtitle: "Octobre 2099"
---

![Un cœur](point.png)

::: {custom-style="Éditorial"}
Bonne lecture.
:::
"""
# An author who kept the template's title and subtitle, and put a picture before the title.
DUPONT = """---
title: "Titre du dossier du numéro"
subtitle: "Mois Année"
---

![Schéma de Dupont](point.png)

# Article de Dupont

Auteur : A. Dupont

Texte de Dupont.
"""
MARTIN = """# Article de Martin

Auteur : B. Martin

::: {custom-style="Mon style perso"}
Un paragraphe dans un style inconnu du modèle.
:::

![Figure de Martin](point.png)

Légende ici.
"""


def _docx(dossier: Path, nom: str, markdown: str) -> Path:
    (dossier / "point.png").write_bytes(POINT)
    (dossier / "source.md").write_text(markdown, encoding="utf-8")
    sortie = dossier / nom
    subprocess.run(
        [*imp.commande_pandoc(), "source.md", "-o", nom, "--resource-path", str(dossier)],
        cwd=dossier, check=True,
    )  # fmt: skip
    return sortie


def test_a_folder_gives_its_word_files_in_the_order_of_their_names(tmp_path):
    for nom in ("10 Durand.docx", "2 Martin.docx", "00 Couverture.docx", "~$Martin.docx", "notes.txt"):
        (tmp_path / nom).write_bytes(b"")
    assert [f.name for f in assembler.fichiers_du_dossier(tmp_path)] == [
        "00 Couverture.docx", "2 Martin.docx", "10 Durand.docx",
    ]  # fmt: skip


def test_an_empty_folder_or_a_mixed_drop_gets_a_plain_message(tmp_path):
    with pytest.raises(fabriquer.Echec, match="ne contient aucun fichier Word"):
        fabriquer.entrees([tmp_path])
    (tmp_path / "a.docx").write_bytes(b"PK")
    (tmp_path / "b.pdf").write_bytes(b"%PDF")
    with pytest.raises(fabriquer.Echec, match="seulement des fichiers Word"):
        fabriquer.entrees([tmp_path / "a.docx", tmp_path / "b.pdf"])


def test_the_month_comes_from_the_first_real_subtitle_then_the_folder(monkeypatch, tmp_path):
    soustitres = {"00 Couverture.docx": "Mois Année", "01 A.docx": "", "02 B.docx": "Novembre 2099"}
    monkeypatch.setattr(fabriquer, "sous_titre", lambda d: soustitres[d.name])
    docxs = [tmp_path / n for n in soustitres]
    assert fabriquer.mois_des_fichiers(docxs, tmp_path, None) == "2099-11"
    soustitres["02 B.docx"] = ""
    dossier = tmp_path / "Vigiking mars 2099"
    assert fabriquer.mois_des_fichiers(docxs, dossier, None) == "2099-03"
    with pytest.raises(fabriquer.Echec, match="Aucun fichier ne donne le mois"):
        fabriquer.mois_des_fichiers(docxs, tmp_path / "numero", None)


@pytest.fixture
def dossier_du_numero(tmp_path):
    dossier = tmp_path / "Vigiking octobre 2099"
    dossier.mkdir()
    _docx(dossier, "00 Couverture.docx", COUVERTURE)
    _docx(dossier, "01 Dupont.docx", DUPONT)
    _docx(dossier, "02 Martin.docx", MARTIN)
    bulletin = tmp_path / "bulletin"
    (bulletin / "commun").mkdir(parents=True)
    (bulletin / "commun" / "dos.md").write_text("## Dos {.dos}\n", encoding="utf-8")
    return dossier, bulletin


@avec_pandoc
def test_several_files_make_one_issue_in_their_order(dossier_du_numero):
    dossier, bulletin = dossier_du_numero
    numero = assembler.assembler(assembler.fichiers_du_dossier(dossier), "2099-10", bulletin)
    qmd, couverture = numero.qmd, numero.couverture
    texte = qmd.read_text(encoding="utf-8")
    assert couverture.name == "00 Couverture.docx"
    assert "title: Le QTc" in texte and "numero: Octobre 2099" in texte
    assert "Titre du dossier du numéro" not in texte and "Mois Année" not in texte
    assert re.search(r"couverture: images/01/", texte)
    assert "::: editorial" in texte
    titres = [l for l in texte.splitlines() if l.startswith("## ")]
    assert titres[0].startswith("## Article de Dupont") and titres[1].startswith("## Article de Martin")
    # Dupont's picture before the title is kept, in Dupont's article.
    debut, fin = texte.index("## Article de Dupont"), texte.index("## Article de Martin")
    assert debut < texte.index('fig-alt="Schéma de Dupont"') < fin
    # Each file's pictures in its own folder: two "image1" don't collide.
    images = set(re.findall(r"\]\((images/\d\d)/", texte))
    assert {"images/02", "images/03"} <= images
    assert texte.count("{{< include ../../commun/dos.md >}}") == 1


@avec_pandoc
def test_without_a_cover_file_the_issue_has_no_title_and_the_month_in_words(dossier_du_numero):
    dossier, bulletin = dossier_du_numero
    fichiers = [f for f in assembler.fichiers_du_dossier(dossier) if not f.name.startswith("00")]
    numero = assembler.assembler(fichiers, "2099-10", bulletin)
    qmd, couverture = numero.qmd, numero.couverture
    texte = qmd.read_text(encoding="utf-8")
    assert couverture is None
    entete = texte.split("---")[1]
    assert not re.search(r"(?m)^title:", entete) and "numero: Octobre 2099" in entete
    assert "couverture:" not in entete  # Dupont's picture stays in Dupont's article
    assert texte.index('fig-alt="Schéma de Dupont"') > texte.index("## Article de Dupont")


@avec_pandoc
def test_each_file_is_checked_under_its_own_name(dossier_du_numero, monkeypatch):
    dossier, bulletin = dossier_du_numero
    original = assembler.assembler
    monkeypatch.setattr(fabriquer.assembler, "assembler", lambda d, m: original(d, m, bulletin))
    monkeypatch.setattr(fabriquer, "trouver_references", lambda qmd: [])
    fichiers = assembler.fichiers_du_dossier(dossier)
    _, alertes = fabriquer.preparer_plusieurs(fichiers[1:], dossier, None)
    messages = [a.message for a in alertes]
    assert not any("sous-titre manque" in m for m in messages)
    assert any(m.startswith("« 02 Martin.docx » : Article « Article de Martin » : le style « Mon style perso »") for m in messages)
    assert any(m.startswith("Fichiers assemblés, dans cet ordre : « 01 Dupont.docx » ; « 02 Martin.docx »") for m in messages)
    (manque,) = [a for a in alertes if "Aucun fichier ne donne le titre" in a.message]
    assert manque.niveau == "corriger"


def test_the_cover_template_raises_nothing():
    assert ver.verifier_docx(ROOT / "bulletin" / "word" / "modele-couverture.docx") == []


def test_the_last_line_of_a_folder_names_the_authors_and_the_folder():
    corriger = ver.Alerte("corriger", "« 02 Martin.docx » : …")
    ligne = fabriquer.verdict([corriger], "n.pdf", "n - à vérifier.txt", plusieurs=True)
    assert "aux auteurs concernés" in ligne and "déposez à nouveau le dossier" in ligne
    assert "à l'auteur" in fabriquer.verdict([corriger], "n.pdf", "n - à vérifier.txt")


def test_an_alert_about_the_assembled_issue_names_the_authors_file(tmp_path):
    numero = assembler.Numero(
        tmp_path / "vigiking-2099-10.qmd",
        tmp_path / "00 Couverture.docx",
        {
            "00 Couverture.docx": "::: editorial\nBonne lecture.\n:::",
            "01 Dupont.docx": '## Le *QT* allongé chez la personne âgée, en pratique courante {auteur="A. Dupont"}\n\nVoir [PMID 14999113].',
            "02 Martin.docx": "## Article de Martin\n\nVoir https://ansm.sante.fr/page.",
        },
    )
    alertes = [
        ver.Alerte("corriger", "Article « Le QT allongé chez la personne âgée, en pratique… » (page 3) : trop long."),
        ver.Alerte("corriger", "Référence introuvable : [PMID 14999113] — vérifiez le numéro."),
        ver.Alerte("verifier", "Lien mort : https://ansm.sante.fr/page (404). Corrigez l'adresse."),
        ver.Alerte("verifier", "Couverture : l'image n'a pas de texte de remplacement."),
        ver.Alerte("info", "La taille du texte des articles n'a pas pu être relue."),
    ]
    noms = [a.message.split(" : ")[0] for a in fabriquer.nommer_les_fichiers(alertes, numero)]
    assert noms[:4] == ["« 01 Dupont.docx »", "« 01 Dupont.docx »", "« 02 Martin.docx »", "« 00 Couverture.docx »"]
    assert noms[4] == "La taille du texte des articles n'a pas pu être relue."


def test_two_versions_of_one_article_and_a_doc_file_are_flagged(tmp_path):
    numero = assembler.Numero(
        tmp_path / "n.qmd", None,
        {"02 Martin.docx": "## Le QT {auteur=\"B. Martin\"}\n", "02 Martin v2.docx": "## Le *QT*\n"},
    )  # fmt: skip
    (double,) = fabriquer.articles_en_double(numero)
    assert double.niveau == "corriger"
    assert double.message.startswith("« 02 Martin.docx » et « 02 Martin v2.docx » contiennent le même article")
    for nom in ("03 Durand.doc", "~$Durand.doc", "vigiking-2099-10.pdf", "04 Petit.odt"):
        (tmp_path / nom).write_bytes(b"")
    autres = fabriquer.autres_formats(tmp_path)
    assert [a.message.split(" » ")[0] for a in autres] == ["« 03 Durand.doc", "« 04 Petit.odt"]


@avec_pandoc
def test_only_the_cover_files_editorial_is_kept(dossier_du_numero):
    dossier, bulletin = dossier_du_numero
    modele = "Chaque auteur écrit son ou ses articles dans sa propre copie de ce modèle."
    _docx(dossier, "03 Durand.docx", f'::: {{custom-style="Éditorial"}}\n{modele}\n:::\n\n# Article de Durand\n\nAuteur : C. Durand\n')
    _docx(dossier, "04 Petit.docx", '::: {custom-style="Éditorial"}\nMon édito à moi.\n:::\n\n# Article de Petit\n\nAuteur : D. Petit\n')
    numero = assembler.assembler(assembler.fichiers_du_dossier(dossier), "2099-10", bulletin)
    texte = numero.qmd.read_text(encoding="utf-8")
    assert texte.count("::: editorial") == 1 and "Bonne lecture." in texte
    assert "copie de ce modèle" not in texte and "Mon édito" not in texte
    assert numero.editoriaux_ecartes == ("04 Petit.docx",)  # the template's goes silently


def test_an_editorial_left_from_a_template_is_to_fix(tmp_path):
    qmd = tmp_path / "n.qmd"
    qmd.write_text(
        '---\ntitle: T\n---\n\n::: editorial\nCe fichier donne la couverture du numéro : '
        'remplacez le titre.\n:::\n\n## A {auteur="A. Bé"}\n\nTexte.\n',
        encoding="utf-8",
    )
    (alerte,) = [a for a in ver.verifier_numero(qmd) if a.message.startswith("Éditorial")]
    assert alerte.niveau == "corriger" and "texte du modèle" in alerte.message


def test_a_citation_typed_without_brackets_names_only_the_file_that_typed_it(tmp_path):
    numero = assembler.Numero(
        tmp_path / "n.qmd", None,
        {"01 A.docx": "Voir [PMID 14999113].", "02 B.docx": "Voir PMID:14999113 et ^1^.\n\n::: references\n1. X\n:::"},
    )  # fmt: skip
    alertes = [
        ver.Alerte("corriger", "« PMID:14999113 » n'est pas entre crochets : écrivez [PMID 14999113]."),
        ver.Alerte("corriger", fabriquer.references.MELANGE),
    ]
    assert [a.message[:13] for a in fabriquer.nommer_les_fichiers(alertes, numero)] == ["« 02 B.docx »"] * 2
