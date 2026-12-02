"""Paper: what the site promises a reader who prints a page (docs/regles-redaction.md §1).

The print button and the line that only prints are written by assets/filters/page-meta.lua
(tests/test_page_meta_filter.py). Here: the print rules of assets/theme.scss that go with
them, and which pages ask for the button.
"""

import re
from pathlib import Path

import check_content as cc
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
THEME = (ROOT / "assets" / "theme.scss").read_text(encoding="utf-8")
SKIPPED = {"_site", "_templates", "docs", "node_modules", "bulletin", ".venv", ".quarto"}


def _print_blocks(scss: str) -> list[str]:
    """The body of every `@media print { … }` block."""
    blocks = []
    for start in re.finditer(r"@media print\s*\{", scss):
        depth, i = 1, start.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(scss[i], 0)
            i += 1
        blocks.append(scss[start.end() : i - 1])
    return blocks


def _without_print(scss: str) -> str:
    for block in _print_blocks(scss):
        scss = scss.replace(block, "")
    return scss


PRINT = "\n".join(_print_blocks(THEME))
SCREEN = _without_print(THEME)


def _front_matter(page: Path) -> dict:
    text = page.read_text(encoding="utf-8")
    return yaml.safe_load(text.split("---")[1]) if text.startswith("---") else {}


def _pages() -> list[Path]:
    return [
        page
        for page in ROOT.rglob("*.qmd")
        if not SKIPPED & set(page.relative_to(ROOT).parts)
    ]


def _asks_for_the_button(page: Path) -> bool:
    """imprimer: of the page, else of the nearest _metadata.yml of its folders."""
    if "imprimer" in (front := _front_matter(page)):
        return front["imprimer"] is True
    folder = page.parent
    while folder != ROOT:
        meta = folder / "_metadata.yml"
        if meta.exists():
            data = yaml.safe_load(meta.read_text(encoding="utf-8")) or {}
            if "imprimer" in data:
                return data["imprimer"] is True
        folder = folder.parent
    return False


def _constats(valeur: str) -> list[tuple[str, str]]:
    texte = f"---\ntitle: T\ndescription: D\ntype: navigation\nimprimer: {valeur}\n---\n\nTexte.\n"
    trouves = cc.check_text(texte, ROOT / "bon-usage" / "page.qmd", jargon={})
    return [(f.level, f.rule) for f in trouves if f.rule == "FM-IMPRIMER"]


@pytest.mark.parametrize("valeur", ["true", "false", "true  # le bouton"])
def test_the_print_key_is_written_true_or_false(valeur):
    assert _constats(valeur) == []


# One way of writing the key: PyYAML and Pandoc do not read `yes` or a quoted "true" alike,
# and `true#x`, with no space before the #, is a word and not a commented `true`.
@pytest.mark.parametrize("valeur", ["oui", "yes", '"true"', "1", "True", "[true]", "", "true#x"])
def test_any_other_value_of_the_print_key_is_an_error(valeur):
    assert _constats(valeur) == [("error", "FM-IMPRIMER")]


def test_a_page_without_the_print_key_is_not_concerned():
    texte = "---\ntitle: T\ndescription: D\ntype: navigation\n---\n\nimprimer: oui dans le texte.\n"
    trouves = cc.check_text(texte, ROOT / "bon-usage" / "page.qmd", jargon={})
    assert "FM-IMPRIMER" not in [f.rule for f in trouves]


def test_the_print_key_of_a_section_is_written_true_or_false():
    for fichier in ROOT.rglob("_metadata.yml"):
        if SKIPPED & set(fichier.relative_to(ROOT).parts):
            continue
        texte = fichier.read_text(encoding="utf-8")
        assert cc.imprimer_rules(texte) == [], fichier.relative_to(ROOT).as_posix()


def test_the_qr_code_shows_on_paper_only():
    assert re.search(r"\.qr-impression\s*\{\s*display:\s*none;\s*\}", SCREEN)
    bloc = re.search(r"\.qr-impression\s*\{([^}]*)\}", PRINT).group(1)
    assert re.search(r"display:\s*block;", bloc) and re.search(r"float:\s*right;", bloc)
    # A size on paper, in millimetres: a code too small is not read by a phone.
    largeur = float(re.search(r"width:\s*([\d.]+)mm;", bloc).group(1))
    assert 20 <= largeur <= 35
    # The block of the code and its line holds the float (flow-root): the code stays above
    # the block's rule and never runs over the heading that follows. On screen the block
    # has no rule of its own: its two children are hidden, it takes no room.
    ensemble = re.search(r"\.bloc-impression\s*\{([^}]*)\}", PRINT).group(1)
    assert re.search(r"display:\s*flow-root;", ensemble) and "border-bottom" in ensemble
    assert not re.search(r"\.bloc-impression[^{;]*\{", SCREEN)


def test_the_printed_line_shows_on_paper_only():
    assert re.search(r"\.ligne-impression\s*\{\s*display:\s*none;\s*\}", SCREEN)
    assert re.search(r"\.ligne-impression\s*\{[^}]*display:\s*block;", PRINT)
    # Its text is the attribute the filter writes: nothing in the page to read on screen.
    assert re.search(
        r"\.ligne-impression::before\s*\{\s*content:\s*attr\(data-texte\);\s*\}", PRINT
    )


def test_a_table_row_is_never_cut_by_a_page_break():
    rule = re.search(r"(?m)^\s*tr\s*\{([^}]*)\}", PRINT)
    assert rule, "no rule for tr in @media print"
    assert "break-inside: avoid" in rule.group(1)


def test_the_print_button_stays_off_the_paper():
    assert re.search(r"\.imprimer[^{]*\{\s*display:\s*none !important;", PRINT)


def test_no_page_writes_the_print_button_by_hand():
    by_hand = [
        page.relative_to(ROOT).as_posix()
        for page in _pages()
        if "window.print" in page.read_text(encoding="utf-8")
    ]
    assert by_hand == [], "use imprimer: true in the front matter"


def test_the_sheets_have_the_button_and_the_lists_do_not():
    asking = {page.relative_to(ROOT).as_posix() for page in _pages() if _asks_for_the_button(page)}
    for sheet in (
        "bon-usage/ecraser-fiche.qmd",
        "bon-usage/quand-prendre.qmd",
        "medicaments/classes/anticoagulants-oraux.qmd",
        "medicaments/situations/sujet-age.qmd",
        "medicaments/maux-courants/fievre-douleur-enfant.qmd",
        "que-faire-effet-indesirable.qmd",
    ):
        assert sheet in asking, sheet
    # A list of pages or a search field is not a sheet to post on a wall.
    for other in (
        "index.qmd",
        "bon-usage/index.qmd",
        "medicaments/index.qmd",
        "medicaments/chercher.qmd",
    ):
        assert other not in asking, other
