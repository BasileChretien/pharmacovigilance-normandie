"""Check that phone numbers and emails are clickable and that other sites open a new tab.

tools/build/liens_postprocess.py makes these links after each render. This reads the rendered
pages in _site/ and reports what it could not make (docs/regles-redaction.md, section 7):

- a phone number outside a tel: link, for example inside a link to a website, in a <summary>,
  or a short number (15, 112, 3114, 3237, 39 89) in a text that does not say to call it;
- an email address outside a mailto: link;
- a link to another site that does not open a new tab, or does not say so to screen readers;
- a link to a page of this site that opens a new tab.

Usage: python tools/checks/check_liens.py [path/to/_site]   (after quarto render)
"""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "build"))

import liens_postprocess as lp

# Text that is not read as a sentence of the page.
_UNREAD = {
    "code", "head", "math", "noscript", "option", "pre", "script", "style", "svg", "template", "textarea",
}  # fmt: skip
# These are only ever numbers to call, unless part of a list of pages, a dose, a site's name…
_ALWAYS_CALLED = re.compile(
    r"(?<![\w.,/-])(?<!pages )(?<!page )(?<!\d )(?:112|3114|3237|39[ \u00a0\u202f]89)"
    r"(?![\w-])(?![.,/]\w)(?!\s*(?:mg|g|ml|cas|patients|personnes|fois|ans|jours|et\s+\d|%|€))"
)


class _Page(HTMLParser):
    """The links of a page, and its blocks of text with the link each piece is in."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self.blocks: list[list[tuple[str, str | None]]] = [[]]
        self._stack: list[
            tuple[str, bool, str | None]
        ] = []  # tag, unread, address of the link

    def handle_starttag(
        self, tag: str, attrs_list: list[tuple[str, str | None]]
    ) -> None:
        attrs = {name: value or "" for name, value in attrs_list}
        if tag not in lp.PHRASE:
            self.blocks.append([])
        unread, href = self._stack[-1][1:] if self._stack else (False, None)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs)
            href = attrs["href"]
        hidden = "hidden" in attrs or attrs.get("aria-hidden") == "true"
        if tag not in lp.VOID:
            self._stack.append((tag, unread or hidden or tag in _UNREAD, href))

    def handle_endtag(self, tag: str) -> None:
        if tag not in lp.PHRASE:
            self.blocks.append([])
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                return

    def handle_data(self, data: str) -> None:
        unread, href = self._stack[-1][1:] if self._stack else (False, None)
        if not unread:
            self.blocks[-1].append((data, href))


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


def _text_problems(block: list[tuple[str, str | None]]) -> list[str]:
    found, before = [], ""
    for text, href in block:
        address = href or ""
        if not address.startswith("mailto:"):
            found += [
                f"courriel non cliquable : {m.group()}" for m in lp.EMAIL.finditer(text)
            ]
        if not address.startswith("tel:"):
            spans = {m.span() for m in lp.LONG_NUMBER.finditer(text)}
            spans |= {m.span() for m in _ALWAYS_CALLED.finditer(text)}
            spans |= set(lp.short_numbers(text, before))
            found += [
                f"téléphone non cliquable : {re.sub(chr(0xA0), ' ', text[a:b])} ({' '.join(text.split())[:80]})"
                for a, b in sorted(spans)
            ]
        before += text
    return found


def problems(html: str, site: str) -> list[str]:
    """What is wrong with the links, phone numbers and emails of a page."""
    page = _Page()
    page.feed(html)
    page.close()
    links = [p for p in (_link_problem(link, site) for link in page.links) if p]
    return links + [p for block in page.blocks for p in _text_problems(block)]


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
