"""Check that phone numbers and emails are clickable and that other sites open a new tab.

tools/build/liens_postprocess.py makes these links after each render. This reads the rendered
pages in _site/ and reports what it could not make (docs/regles-redaction.md, section 7):

- a phone number outside a tel: link: for example inside a link to a website, in another form
  than "02 41 48 21 21", or a short number (15, 112, 3114…) in a text about calling that does
  not say "appelez le 15". Change the words, or make the link by hand: `[15](tel:15)` (rules:
  tools/build/contacts_texte.py);
- a phone or mail link that shows another number or address than its own;
- an email address outside a mailto: link;
- a link to another site that does not open a new tab, or does not say so to screen readers;
- a link to a page of this site that opens a new tab.

Usage: python tools/checks/check_liens.py [path/to/_site]   (after quarto render)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "build"))

import contacts_texte as ct
import liens_postprocess as lp

# Text that is not read as a sentence of the page.
_UNREAD = {
    "code", "head", "math", "noscript", "option", "pre", "script", "style", "svg", "template", "textarea",
}  # fmt: skip
Piece = tuple[str, str | None]  # a text, and the address of the link it is in


@dataclass
class Block:
    """A block of text, and the texts of its table row."""

    row: list[str]
    pieces: list[Piece] = field(default_factory=list)


class _Page(HTMLParser):
    """The links of a page, and its blocks of text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self.blocks: list[Block] = [Block([])]
        self._row: list[str] = []
        # Each open element: its tag, whether its text is unread, the link it is in.
        self._stack: list[tuple[str, bool, str | None]] = []

    def _new_block(self, tag: str) -> None:
        if tag in lp.BREAKS:
            self.blocks[-1].pieces.append((ct.BREAK, None))
        if tag in lp.PHRASE:
            return
        if tag == "tr":
            self._row = []
        self.blocks.append(Block(self._row))

    def handle_starttag(
        self, tag: str, attrs_list: list[tuple[str, str | None]]
    ) -> None:
        attrs = {name: value or "" for name, value in attrs_list}
        self._new_block(tag)
        unread, href = self._stack[-1][1:] if self._stack else (False, None)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs)
            href = attrs["href"]
        hidden = "hidden" in attrs or attrs.get("aria-hidden") == "true"
        if tag not in lp.VOID:
            self._stack.append((tag, unread or hidden or tag in _UNREAD, href))

    def handle_endtag(self, tag: str) -> None:
        self._new_block(tag)
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                return

    def handle_data(self, data: str) -> None:
        unread, href = self._stack[-1][1:] if self._stack else (False, None)
        if not unread:
            self.blocks[-1].pieces.append((data, href))
            if any(tag == "tr" for tag, _, _ in self._stack):
                self._row.append(data)


def _link_problem(link: dict[str, str], site: str) -> str | None:
    href, new_tab = link["href"], link.get("target") == "_blank"
    if not lp.is_outside(href, site):
        return (
            f"page du site à ouvrir dans le même onglet : {href}" if new_tab else None
        )
    cut_off = "noopener" in link.get("rel", "").split()
    described = lp.DESCRIPTION_ID in link.get("aria-describedby", "").split()
    return (
        None
        if new_tab and cut_off and described
        else f"autre site sans nouvel onglet : {href}"
    )


def _plain(text: str) -> str:
    return " ".join(text.replace(ct.BREAK, " ").split())


def _phone_problems(block: Block) -> list[str]:
    """Numbers outside a phone link, or inside a link that calls another number."""
    text = "".join(piece for piece, _ in block.pieces)
    where = f"({_plain(text)[:80]})"
    found, offset = [], 0
    doubtful = ct.doubtful_numbers(text, " ".join(block.row))
    for piece, href in block.pieces:
        end = offset + len(piece)
        if href and href.startswith("tel:"):
            found += [
                f"téléphone : le lien {href} n'appelle pas le {_plain(number)} {where}"
                for number in ct.numbers_shown(piece)
                if ct.phone_href(number) != href
            ]
        else:
            # A number cut by a tag counts where it begins.
            found += [
                f"téléphone non cliquable : {_plain(text[a:b])} {where}"
                for a, b in doubtful
                if offset <= a < end
            ]
        offset = end
    return found


def _email_problems(block: Block) -> list[str]:
    found = []
    for piece, href in block.pieces:
        address = unquote((href or "").removeprefix("mailto:").split("?")[0])
        found += [
            f"courriel non cliquable : {piece[a:b]}"
            for a, b in ct.doubtful_emails(piece)
            if not (href or "").startswith("mailto:") or address != piece[a:b]
        ]
    return found


def problems(html: str, site: str) -> list[str]:
    """What is wrong with the links, phone numbers and emails of a page."""
    page = _Page()
    page.feed(html)
    page.close()
    links = [p for p in (_link_problem(link, site) for link in page.links) if p]
    for block in page.blocks:
        links += _email_problems(block) + _phone_problems(block)
    return links


def main(argv: list[str]) -> int:
    folder = Path(argv[1]) if len(argv) > 1 else ROOT / "_site"
    pages = [p for p in sorted(folder.rglob("*.html")) if "site_libs" not in p.parts]
    if not pages:
        print(
            f"check_liens : aucune page dans {folder} ; lancez d'abord quarto render."
        )
        return 1
    site, count = lp.site_url(), 0
    for page in pages:
        for problem in problems(page.read_text(encoding="utf-8"), site):
            count += 1
            print(f"{page.relative_to(folder).as_posix()} : {problem}")
    print(f"check_liens : {len(pages)} pages, {count} problème(s).")
    return 1 if count else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
