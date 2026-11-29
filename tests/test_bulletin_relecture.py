"""What the review of the bulletin found before its merge: citations that were changed,
left raw or misread without a word, and text printed under another author's name."""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BULLETIN = ROOT / "bulletin"
sys.path.insert(0, str(BULLETIN))
sys.path.insert(0, str(BULLETIN / "word"))

import assembler
import fabriquer
import importer as imp
import references as ref
import verifier as ver

avec_pandoc = pytest.mark.skipif(
    shutil.which("quarto") is None and shutil.which("pandoc") is None,
    reason="needs pandoc (Quarto's)",
)
FILTRE_IMPORT = BULLETIN / "word" / "word-vers-vigiking.lua"
FILTRE_RENDU = BULLETIN / "_extensions" / "vigiking" / "vigiking.lua"


def _chercher(url: str) -> dict:
    """PubMed knows every PMID, Crossref every DOI."""
    if url.startswith(ref.PUBMED):
        ids = url[len(ref.PUBMED) :].split(",")
        return {"result": {"uids": ids, **{i: {
            "uid": i, "authors": [{"name": "Nom A"}], "title": f"Titre {i}", "source": "J",
            "pubdate": "2020", "volume": "1", "issue": "1", "pages": "1-2", "articleids": [],
        } for i in ids}}}  # fmt: skip
    return {"message": {
        "title": [f"Titre {url[len(ref.CROSSREF):]}"], "author": [{"family": "Nom", "given": "A"}],
        "container-title": ["J"], "issued": {"date-parts": [[2020]]},
    }}  # fmt: skip


def _resoudre(texte: str, tmp_path: Path) -> tuple[str, list[str]]:
    return ref.resoudre(texte, tmp_path / "references.json", _chercher)


def _pandoc(markdown: str, filtre: Path, sortie: str) -> str:
    return subprocess.run(
        [*imp.commande_pandoc(), "-f", "markdown", "-t", sortie, f"--lua-filter={filtre}", "--wrap=none"],
        input=markdown, capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip


def _pandoc_modele(markdown: str, modele: str) -> str:
    with tempfile.TemporaryDirectory() as dossier:
        fichier = Path(dossier) / "modele.typ"
        fichier.write_text(modele, encoding="utf-8")
        return subprocess.run(
            [*imp.commande_pandoc(), "-f", "markdown", "-t", "typst", "--standalone",
             f"--template={fichier}", f"--lua-filter={FILTRE_RENDU}"],
            input=markdown, capture_output=True, text=True, encoding="utf-8", check=True,
        ).stdout  # fmt: skip


# --- References -----------------------------------------------------------------------


def test_a_hand_made_list_before_a_citation_does_not_shift_it(tmp_path):
    texte, _ = _resoudre(
        '## A {auteur="X"}\n\n::: references\n1. PMID 14999113\n:::\n\n'
        '## B {auteur="Y"}\n\nUn texte [PMID 33122410]. Fin.\n',
        tmp_path,
    )
    assert '## B {auteur="Y"}\n\nUn texte^1^. Fin.\n' in texte
    assert "1. Nom A. Titre 14999113." in texte


def test_citations_inside_a_hand_made_list_stay_in_place(tmp_path):
    texte, alertes = _resoudre(
        "Texte [PMID 33122410].\n\n::: references\n"
        "1. Dupont A. Titre. (PMID 12345)\n2. [PMID 14999113]\n:::\n",
        tmp_path,
    )
    assert "Texte^1^." in texte
    assert "1. Dupont A. Titre. (PMID 12345)" in texte
    assert "2. Nom A. Titre 14999113." in texte  # an item that is only a citation
    assert ref.MELANGE in alertes


@pytest.mark.parametrize(
    ("tape", "attendu"),
    [
        (r"\[PMID [14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)\]", "Titre 14999113"),
        (r"\[[PMID 14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)\]", "Titre 14999113"),
        (r"\[DOI [10.1136/x](https://doi.org/10.1136/x)\]", "Titre 10.1136"),
        (r"\[PMID [14999113](https://a.fr/1); DOI [10.1136/x](https://doi.org/10.1136/x)\]", "Titre 14999113"),
        (r"\[10.1136/x\]", "Titre 10.1136"),
        (r"\[DOI [lien](https://doi.org/10.1136/x)\]", "Titre 10.1136"),
        (r"\[DOI : [https://doi.org/10.1136/x](https://doi.org/10.1136/x)\]", "Titre 10.1136"),
        (r"\[PMID [ici](https://pubmed.ncbi.nlm.nih.gov/14999113/)\]", "Titre 14999113"),
        ("[PMIDs 14999113, 33122410]", "Titre 33122410"),
        ("[DOIs 10.1136/x]", "Titre 10.1136"),
        ("[https://pubmed.ncbi.nlm.nih.gov/14999113/]", "Titre 14999113"),
        (r"\[Réf : [www.ansm.fr](http://www.ansm.fr)\]", "[www.ansm.fr](http://www.ansm.fr)"),
        (r"\[Réf : ANSM, [page](https://a.fr/p_(2).html), 2025\]", "ANSM, [page](https://a.fr/p_(2).html), 2025"),
    ],
)  # fmt: skip
def test_a_citation_that_word_made_a_link_is_numbered(tape, attendu, tmp_path):
    texte, alertes = _resoudre(f"Un texte {tape}. Fin.\n", tmp_path)
    assert re.search(r"Un texte\^1(,2)?\^\. Fin\.", texte), texte
    assert attendu in texte.split("::: {.references}")[1]
    assert alertes == []


@pytest.mark.parametrize(
    "tape",
    ["DOI 10.1136/xyz", "PMID [14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)"],
)
def test_an_identifier_outside_brackets_is_reported_even_linked_or_without_colon(tape, tmp_path):
    texte, (alerte,) = _resoudre(f"Un texte {tape} fin.\n", tmp_path)
    assert tape in texte and "n'est pas entre crochets" in alerte


@pytest.mark.parametrize("tape", ["(PMID 31234567, 2019)", "[PMID 31234567, 2019]", "[PMID 31234567, 12]"])
def test_a_year_or_a_page_after_a_pmid_is_not_cited(tape, tmp_path):
    texte, alertes = _resoudre(f"Un texte {tape}.\n", tmp_path)
    assert "Titre 2019" not in texte and "Titre 12" not in texte
    assert len(alertes) == 1 and "31234567" in alertes[0]


def test_several_pmids_after_one_word_are_still_read():
    cles = [c for c, _ in ref.lire_crochet("PMID 31234567, 14999113; 33122410")]
    assert cles == ["pmid:31234567", "pmid:14999113", "pmid:33122410"]


@pytest.mark.parametrize("tape", ["1,73 m²", "1,73m²", "1,73 m^2^", "30 kg/m²", "5cm³", "10⁹ par litre", "10¹² par litre", "10⁻⁹ mol", "150x10⁹/L", "10⁹", "2⁵", "10⁻⁹"])
def test_units_and_powers_are_not_hand_typed_citations(tape, tmp_path):
    _, alertes = _resoudre(f"Une valeur de {tape} et un texte [PMID 33122410].\n", tmp_path)
    assert alertes == []


def test_a_platelet_count_beside_a_citation_is_not_a_hand_typed_one(tmp_path):
    texte, alertes = _resoudre("Plaquettes à 150x10⁹/L [PMID 33122410].\n", tmp_path)
    assert "150x10⁹/L^1^." in texte and alertes == []


@pytest.mark.parametrize("tape", ["un effet¹", "un effet^3^", "un effet^1,2^"])
def test_hand_typed_citations_are_still_reported(tape, tmp_path):
    _, alertes = _resoudre(f"Il y a {tape} et un texte [PMID 33122410].\n", tmp_path)
    assert alertes == [ref.MELANGE]


@pytest.mark.parametrize("mot", ["doivent être surveillés", "doit", "dois-je arrêter ?", "Dois-je arrêter ?", "doigts bleus"])
def test_a_word_that_starts_like_an_identifier_is_not_a_citation(mot, tmp_path):
    texte = f"Ils [{mot}].\n"
    assert _resoudre(texte, tmp_path) == (texte, [])


@pytest.mark.parametrize("tape", ["[PMID abc]", "[PMID]", "[PMIDx 123]", "[DOI à compléter]", "[DOIs à compléter]", "[doi.org/x]"])
def test_a_bracket_that_looks_like_a_citation_is_never_left_without_a_word(tape, tmp_path):
    _, alertes = _resoudre(f"Un texte {tape}.\n", tmp_path)
    assert any("Citation non comprise" in a for a in alertes)


def _liste_a_la_main(contenu: str) -> str:
    return f"Texte.\n\n::: references\n{contenu}\n:::\n"


def _corriger(alerte: str) -> bool:
    return any(m in alerte.lower() for m in fabriquer.A_CORRIGER)


@pytest.mark.parametrize(
    "tape",
    [
        "[PMID 14999113]",
        "1) [PMID 14999113]",
        "- [PMID 14999113]",
        r"\- \[PMID 14999113\]",
        r"• \[PMID 14999113\]",
        "\\[PMID 14999113\\]\\",
        "1. [PMID 14999113]\\",
        "1. [PMID 14999113].",
        "1. Dupont A. Titre. [PMID 14999113]",
        "1. [PMID 14999113; PMID 33122410]",
        "1. [Réf : ANSM]",
        r"1. \[Réf : ANSM, [page](https://a.fr/p)\]",
        r"\[[PMID 14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)\]",
        r"1\. Dupont A. \[PMID [14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)\]",
    ],
)
def test_any_other_citation_in_a_hand_made_list_is_left_and_reported(tape, tmp_path):
    source = _liste_a_la_main(tape)
    texte, alertes = _resoudre(source, tmp_path)
    assert texte == source
    (alerte,) = alertes
    assert _corriger(alerte) and "« 1. [PMID 12345678] »" in alerte
    assert ("[Réf : ANSM" if "ANSM" in tape else "14999113") in alerte


def test_each_bracket_of_a_hand_made_list_has_its_alert(tmp_path):
    source = "::: references\n1. Dupont A. Titre.\n[DOI 10.1136/x]\n[PMID 14999113]\n:::\n"
    texte, alertes = _resoudre(source, tmp_path)
    assert texte == source
    assert ["[DOI 10.1136/x]" in a for a in alertes] == [True, False]
    assert ["[PMID 14999113]" in a for a in alertes] == [False, True]


def test_several_brackets_on_a_line_have_an_alert_each(tmp_path):
    source = _liste_a_la_main("1. [PMID 14999113] [PMID 33122410]")
    texte, alertes = _resoudre(source, tmp_path)
    assert texte == source and len(alertes) == 2


@pytest.mark.parametrize("tape", ["1. [PMID abc]", "[PMID abc]", r"\[PMID [abc](https://a.fr)\]"])
def test_a_bracket_that_cannot_be_read_has_one_alert_in_a_list_too(tape, tmp_path):
    source = _liste_a_la_main(tape)
    texte, alertes = _resoudre(source, tmp_path)
    (alerte,) = alertes
    assert texte == source and "Citation non comprise : [PMID" in alerte


@pytest.mark.parametrize(
    "tape",
    [
        "1\\. Dupont A. Titre. J. 2020.\n\n[doi:10.1136/x](https://doi.org/10.1136/x)",
        "1. Dupont A. Titre. (PMID 14999113)",
        "1. Dupont A. Titre. PMID: 14999113",
        "PMID 14999113",
        "1. Dupont A. Titre\nsur deux lignes. doi:10.1136/x",
    ],
)
def test_the_rest_of_a_hand_made_list_is_neither_touched_nor_reported(tape, tmp_path):
    source = _liste_a_la_main(tape)
    assert _resoudre(source, tmp_path) == (source, [])


@pytest.mark.parametrize(
    "tape",
    [
        "1. PMID 14999113",
        "1. [PMID 14999113]",
        r"1\. \[PMID 14999113\]",
        "1. https://pubmed.ncbi.nlm.nih.gov/14999113/",
        "1. [PMID 14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)",
        r"1. \[PMID [14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)\]",
        "1. [PMID [14999113](https://pubmed.ncbi.nlm.nih.gov/14999113/)]",
    ],
)
def test_a_numbered_line_that_is_one_identifier_is_formatted_in_place(tape, tmp_path):
    texte, alertes = _resoudre(_liste_a_la_main(tape), tmp_path)
    numero = tape.split(" ")[0]
    assert f"::: references\n{numero} Nom A. Titre 14999113. J. 2020;1(1):1-2.\n:::" in texte
    assert alertes == []


def test_a_list_with_formatted_lines_keeps_the_others_as_typed(tmp_path):
    reste = r"2. Dupont A. \[PMID [33122410](https://a.fr/1)\]"
    texte, alertes = _resoudre(
        f"Un texte [PMID 12345678].\n\n{_liste_a_la_main('1. [PMID 14999113]' + chr(10) + reste)}", tmp_path
    )
    assert "1. Nom A. Titre 14999113." in texte and reste in texte
    assert "Un texte^1^." in texte
    assert len(alertes) == 2 and ref.MELANGE in alertes


# --- The Word import ------------------------------------------------------------------


@avec_pandoc
@pytest.mark.parametrize("espace", [" ", " ", " ", ""])
def test_the_no_break_space_word_puts_before_a_colon_is_read(espace):
    texte = _pandoc(
        f"# Article\n\nAuteur{espace}: A. Nom\n\nRubrique{espace}: Litterature\n\nTexte.\n",
        FILTRE_IMPORT, "markdown",
    )  # fmt: skip
    assert '## Article {auteur="A. Nom" rubrique="Littérature"}' in texte


@avec_pandoc
def test_two_author_lines_name_both_authors():
    texte = _pandoc(
        "# Article\n\nAuteur : A. Dupont\n\nAuteur : B. Martin\n\nRelecture : C. Roy\n\n"
        "Relecture : D. Bel\n\nTexte.\n", FILTRE_IMPORT, "markdown",
    )  # fmt: skip
    assert 'auteur="A. Dupont, B. Martin"' in texte
    assert 'relecture="C. Roy, D. Bel"' in texte


@avec_pandoc
def test_the_templates_author_beside_a_real_one_is_to_fix(tmp_path):
    texte = _pandoc(
        "# Article\n\nAuteur : Initiale. Nom\n\nAuteur : A. Dupont\n\nTexte.\n", FILTRE_IMPORT, "markdown"
    )
    qmd = tmp_path / "n.qmd"
    qmd.write_text("---\ntitle: T\n---\n\n" + texte, encoding="utf-8")
    assert [a.niveau for a in ver.verifier_numero(qmd) if "Initiale" in a.message] == ["corriger"]


@pytest.mark.parametrize(
    ("auteur", "niveaux"),
    [
        ("A. Dupont,", []),
        (", A. Dupont", []),
        ("A. Dupont, B. Martin", []),
        ("", ["verifier"]),
        (" , ", ["verifier"]),
        ("A. Dupont, [auteur]", ["verifier"]),
        ("Initiale. Nom", ["corriger"]),
        ("[auteur], Initiale. Nom", ["corriger"]),
        ("Initiale. Nom, A. Dupont", ["corriger"]),
    ],
)
def test_the_author_is_checked_part_by_part(auteur, niveaux):
    alertes = ver._signature("Article « A »", f'auteur="{auteur}"', "Texte.")
    assert [a.niveau for a in alertes] == niveaux


@pytest.mark.parametrize("tape", ["[A compléter]", "[à completer : dose]", r"\[À compléter\]", "[a compléter]"])
def test_a_placeholder_is_found_with_or_without_accents(tape):
    assert ver.A_COMPLETER.search(f"Texte {tape}.")


# --- The PDF --------------------------------------------------------------------------


@avec_pandoc
def test_a_superscript_in_a_key_figure_stays_one():
    typst = _pandoc("::: chiffres\n66 % des cas, n = 150^1^\n\n10^9^ bactéries\n\n**3** patients\n\n66 % [des cas](https://a.fr)\n:::\n", FILTRE_RENDU, "typst")
    assert "1501" not in typst and "109" not in typst
    assert '("66 %", [des cas, n = 150#super[1]])' in typst
    assert '([10#super[9]], "bactéries")' in typst
    assert '("3", "patients")' in typst
    assert '("66 %", [#link(' in typst
    retour = _pandoc("::: chiffres\n66 %\\\ndes cas\n:::\n", FILTRE_RENDU, "typst")
    assert '("66 %", "des cas")' in retour
    web = _pandoc("::: chiffres\n66 % des cas, n = 150^1^\n:::\n", FILTRE_RENDU, "html")
    assert '<span class="nombre">66 %</span> <span class="libelle">des cas, n = 150<sup>1</sup></span>' in web


@avec_pandoc
def test_an_empty_cover_is_no_cover():
    modele = "$if(couverture)$[$couverture$]$else$aucune$endif$ $if(couverture-alt)$[$couverture-alt$]$endif$"
    rendu = _pandoc_modele('---\ncouverture: ""\ncouverture-alt: "a"\n---\n\nTexte.\n', modele)
    assert rendu.split("\n")[0].strip() == 'aucune ["a"]'


def test_any_cover_text_and_file_name_make_a_pdf(tmp_path):
    if shutil.which("quarto") is None:
        pytest.skip("needs Quarto")
    shutil.copy(BULLETIN / "_quarto.yml", tmp_path / "_quarto.yml")
    shutil.copytree(BULLETIN / "_extensions", tmp_path / "_extensions")
    dossier = tmp_path / "numeros" / "2099-01"
    (dossier / "images").mkdir(parents=True)
    shutil.copy(BULLETIN / "guide" / "img" / "exemple-1.png", dossier / "images" / "ma_photo 1.png")
    qmd = dossier / "vigiking-2099-01.qmd"
    qmd.write_text(
        '---\ntitle: "Essai"\nnumero: "Janvier 2099"\ncouverture: "images/ma_photo 1.png"\n'
        "couverture-alt: 'Site \"CredibleMeds\", 50 % n_1 #2 \\ $x$'\n"
        "format:\n  vigiking-typst:\n    output-file: vigiking-2099-01.pdf\n---\n\n"
        '## A {auteur="X"}\n\nTexte.\n',
        encoding="utf-8",
    )
    sortie = subprocess.run(
        ["quarto", "render", "numeros/2099-01/vigiking-2099-01.qmd", "--to", "vigiking-typst"],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )  # fmt: skip
    assert sortie.returncode == 0, sortie.stderr[-1500:]
    assert 'couverture: "images/ma_photo 1.png"' in qmd.with_suffix(".typ").read_text(encoding="utf-8")


# --- One file per author --------------------------------------------------------------

COUVERTURE = '---\ntitle: "Le QTc"\nsubtitle: "Octobre 2099"\n---\n\n::: {custom-style="Éditorial"}\nBonne lecture.\n:::\n'
DUPONT = "# Article de Dupont\n\nAuteur : A. Dupont\n\nTexte de Dupont.\n"


def _dossier(tmp_path: Path, fichiers: dict[str, str]) -> Path:
    dossier = tmp_path / "Vigiking octobre 2099"
    dossier.mkdir()
    shutil.copy(BULLETIN / "guide" / "img" / "exemple-1.png", dossier / "point.png")
    for nom, markdown in fichiers.items():
        (dossier / "source.md").write_text(markdown, encoding="utf-8")
        subprocess.run([*imp.commande_pandoc(), "source.md", "-o", nom], cwd=dossier, check=True)
    (dossier / "source.md").unlink()
    return dossier


def _assembler(tmp_path: Path, fichiers: dict[str, str]) -> tuple[assembler.Numero, str]:
    dossier = _dossier(tmp_path, fichiers)
    numero = assembler.assembler(assembler.fichiers_du_dossier(dossier), "2099-10", tmp_path / "bulletin")
    return numero, numero.qmd.read_text(encoding="utf-8")


def _article(texte: str, titre: str) -> str:
    """The text of one article, up to the next one."""
    return re.split(r"(?m)^## ", texte.split(f"## {titre}")[1])[0]


@avec_pandoc
def test_text_before_an_authors_title_is_not_printed_under_the_previous_author(tmp_path):
    numero, texte = _assembler(tmp_path, {
        "00 Couverture.docx": COUVERTURE, "01 Dupont.docx": DUPONT,
        "02 Martin_B.docx": "**Le titre de Martin, en gras**\n\nTexte de Martin.\n",
    })  # fmt: skip
    assert "Martin" not in _article(texte, "Article de Dupont")
    assert numero.sans_titre == ("02 Martin_B.docx",)
    assert "Texte de Martin." in _article(texte, r"[à compléter")
    assert ver.A_COMPLETER.search(texte)


@avec_pandoc
def test_a_picture_before_an_authors_title_goes_in_their_article(tmp_path):
    numero, texte = _assembler(tmp_path, {
        "00 Couverture.docx": COUVERTURE, "01 Dupont.docx": DUPONT,
        "02 Martin.docx": "![Schéma](point.png)\n\n# Article de Martin\n\nAuteur : B. Martin\n\nTexte.\n",
    })  # fmt: skip
    assert "Schéma" not in _article(texte, "Article de Dupont")
    assert "Schéma" in _article(texte, "Article de Martin")
    assert numero.sans_titre == ()


@avec_pandoc
def test_a_file_with_only_a_picture_is_reported_too(tmp_path):
    numero, texte = _assembler(tmp_path, {
        "00 Couverture.docx": COUVERTURE, "01 Dupont.docx": DUPONT, "02 Martin.docx": "![Schéma](point.png)\n",
    })  # fmt: skip
    assert "Schéma" not in _article(texte, "Article de Dupont")
    assert numero.sans_titre == ("02 Martin.docx",)


@avec_pandoc
def test_the_editorial_is_before_the_first_article_whatever_the_cover_files_name(tmp_path):
    _, texte = _assembler(tmp_path, {"01 Dupont.docx": DUPONT, "Couverture.docx": COUVERTURE})
    assert texte.index("Bonne lecture.") < texte.index("## Article de Dupont")


@avec_pandoc
def test_a_file_without_a_title_is_to_fix_under_its_name(tmp_path, monkeypatch):
    dossier = _dossier(tmp_path, {
        "00 Couverture.docx": COUVERTURE, "01 Dupont.docx": DUPONT, "02 Martin.docx": "Texte de Martin.\n",
    })  # fmt: skip
    original = assembler.assembler
    monkeypatch.setattr(fabriquer.assembler, "assembler", lambda d, m: original(d, m, tmp_path / "bulletin"))
    monkeypatch.setattr(fabriquer, "trouver_references", lambda qmd: [])
    _, alertes = fabriquer.preparer_plusieurs(assembler.fichiers_du_dossier(dossier), dossier, None)
    (alerte,) = [a for a in alertes if "premier titre" in a.message]
    assert alerte.niveau == "corriger" and alerte.message.startswith("« 02 Martin.docx » : ")


# --- The build ------------------------------------------------------------------------


def test_an_alert_names_the_article_with_exactly_that_title(tmp_path):
    numero = assembler.Numero(tmp_path / "n.qmd", None, {
        "01.docx": '## Statines et grossesse {auteur="A"}\n', "02.docx": '## Statines {auteur="B"}\n',
    })  # fmt: skip
    assert fabriquer.fichiers_concernes("Article « Statines » (page 4) : trop long.", numero) == ["02.docx"]
    assert fabriquer.fichiers_concernes("Article « Statines et… » : trop long.", numero) == ["01.docx"]


def test_an_alert_about_a_file_without_a_title_names_that_file(tmp_path):
    nom = "02 Martin_B.docx"
    numero = assembler.Numero(tmp_path / "n.qmd", None, {"01.docx": "## A\n", nom: "Texte."}, (), (nom,))
    titre = ver._extrait(assembler.titre_provisoire(nom), 60)
    assert fabriquer.fichiers_concernes(f"Article « {titre} » (page 4) : trop long.", numero) == [nom]


def test_a_layout_that_could_not_be_measured_is_to_check(tmp_path, monkeypatch):
    qmd = tmp_path / "n.qmd"
    qmd.write_text('---\ntitle: T\n---\n\n## A {auteur="A. Bé"}\n\nTexte.\n', encoding="utf-8")
    monkeypatch.setattr(fabriquer, "mesures", lambda _: [])
    (alerte,) = [a for a in fabriquer.verifier_numero(qmd, False, True) if "relue" in a.message]
    assert alerte.niveau == "verifier"
    assert not fabriquer.verdict([alerte], "n.pdf", "n.txt").startswith("✔")


@pytest.mark.parametrize("erreur", [fabriquer.Echec("pas de titre"), SystemExit("verifier : illisible"), ValueError("?"), PermissionError(13, "ouvert")])
def test_a_failure_in_the_first_steps_sets_the_previous_pdf_aside(tmp_path, monkeypatch, erreur):
    docx = tmp_path / "Vigiking octobre 2099.docx"
    docx.write_bytes(b"x")
    ancien = tmp_path / "vigiking-2099-10.pdf"
    ancien.write_bytes(b"ancien")

    def echoue(*_):
        raise erreur

    monkeypatch.setattr(fabriquer, "preparer_word", echoue)
    monkeypatch.setattr(fabriquer, "verifier_entree", lambda _: None)
    monkeypatch.setattr(fabriquer, "mois_du_numero", lambda *_: "2099-10")
    with pytest.raises(type(erreur)) as leve:
        fabriquer.fabriquer(docx, None, False)
    assert not ancien.exists()
    assert (tmp_path / "vigiking-2099-10 (ancienne version).pdf").exists()
    assert "ancienne version" in fabriquer.message_d_erreur(leve.value, tmp_path)


def test_files_that_cannot_be_read_set_nothing_aside(tmp_path):
    docx = tmp_path / "Vigiking octobre 2099.docx"
    docx.write_bytes(b"pas un docx")
    ancien = tmp_path / "vigiking-2099-10.pdf"
    ancien.write_bytes(b"ancien")
    with pytest.raises(fabriquer.Echec) as leve:
        fabriquer.fabriquer(docx, None, False)
    assert ancien.exists() and "ancienne version" not in str(leve.value)


def test_a_word_file_and_the_bulletins_pdf_dropped_together_set_nothing_aside(tmp_path):
    dossier = tmp_path / "Vigiking octobre 2099"
    dossier.mkdir()
    docx, pdf = dossier / "01 Dupont.docx", dossier / "vigiking-2099-10.pdf"
    docx.write_bytes(b"x")
    pdf.write_bytes(b"le bon")
    with pytest.raises(fabriquer.Echec, match="seulement des fichiers Word"):
        fabriquer.fabriquer([docx, pdf], None, False)
    assert pdf.exists()


def test_the_bulletins_own_pdf_dropped_by_mistake_is_left_alone(tmp_path):
    pdf = tmp_path / "vigiking-2099-10.pdf"
    pdf.write_bytes(b"le bon")
    with pytest.raises(fabriquer.Echec, match="C'est un PDF"):
        fabriquer.fabriquer(pdf, None, False)
    assert pdf.exists()


def test_a_folder_with_one_file_is_built_as_a_folder(tmp_path, monkeypatch):
    dossier = tmp_path / "Vigiking octobre 2099"
    dossier.mkdir()
    (dossier / "01 Dupont.docx").write_bytes(b"x")
    vu = {}

    def plusieurs(docxs, ou, mois):
        vu["appel"] = ([d.name for d in docxs], ou, mois)
        raise fabriquer.Echec("assez vu")

    monkeypatch.setattr(fabriquer, "preparer_plusieurs", plusieurs)
    monkeypatch.setattr(fabriquer, "mois_des_fichiers", lambda *_: "2099-10")
    with pytest.raises(fabriquer.Echec):
        fabriquer.fabriquer([dossier], None, False)
    assert vu["appel"] == (["01 Dupont.docx"], dossier, None)
