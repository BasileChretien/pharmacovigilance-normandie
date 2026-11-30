"""Make phone numbers and emails clickable, and open other sites in a new tab.

After each render, this script changes three things in every page (rules:
docs/regles-redaction.md, section on links):

- a phone number written in a text becomes a tel: link: a full one always, a short one (15,
  112, 3114, 39 89…) when the text says to call it ("appelez le 15"; rule: contacts_texte.py).
  A date, a dose or a page number is left alone;
- an email address written in a text becomes a mailto: link;
- a link to another site opens a new tab (target="_blank"), so that this site stays open.
  The link is described as such to screen readers (aria-describedby: the text of the link
  does not change, nor what a reader copies); Quarto's icon shows it to the others.

Text inside a link, code, a drawing or a hidden element is left alone. Numbers that stay
unlinked are found by tools/checks/check_liens.py. Links made in the browser are in
assets/js/ (trouver-crpv.js, chercher-medicament.js).

Run by Quarto as a post-render script (see _quarto.yml), or by hand:
    python tools/build/liens_postprocess.py [file.html ...]
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

import contacts_texte as ct

ROOT = Path(__file__).resolve().parents[2]
DESCRIPTION_ID = "lien-nouvel-onglet"
DESCRIPTIONS = {"fr": "s’ouvre dans un nouvel onglet", "en": "opens in a new tab"}

# Never a link inside these.
_SKIPPED = {
    "a", "button", "code", "head", "label", "math", "noscript", "option", "pre", "script", "select",
    "style", "summary", "svg", "template", "textarea", "title",
}  # fmt: skip
VOID = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr",
}  # fmt: skip
# The sentence goes on through these; any other tag begins another block.
PHRASE = {
    "a", "abbr", "b", "br", "cite", "dfn", "em", "i", "img", "mark", "q", "s", "small", "span", "strong",
    "sub", "sup", "time", "u", "wbr",
}  # fmt: skip
# A number or an address ends at these.
BREAKS = {"br", "img", "sub", "sup"}
_OUTSIDE = re.compile(r"(?:https?:)?//", re.IGNORECASE)
Edit = tuple[int, int, str]  # from, to, new text


@dataclass(frozen=True)
class Event:
    """A piece of the page: a start tag, an end tag, a run of text, or anything else."""

    kind: str
    start: int
    tag: str = ""
    raw: str = ""
    attrs: tuple[tuple[str, str | None], ...] = ()


@dataclass(frozen=True)
class Run:
    """A piece of the text of a block, and whether a link may go there."""

    start: int
    text: str
    linkable: bool = False


class _Reader(HTMLParser):
    """The pieces of a page, each with its place in the source."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=False)
        self.events: list[Event] = []
        self._lines = [0, *(m.end() for m in re.finditer("\n", html))]
        self.feed(html)
        self.close()

    def _add(self, kind: str, tag: str = "", raw: str = "", attrs: tuple = ()) -> None:
        # A run of text comes in pieces, around each entity: one event.
        if kind == "text" and self.events and self.events[-1].kind == "text":
            return
        line, column = self.getpos()
        self.events.append(Event(kind, self._lines[line - 1] + column, tag, raw, attrs))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._add("start", tag, self.get_starttag_text() or "", tuple(attrs))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._add("start", tag, self.get_starttag_text() or "", tuple(attrs))
        if tag not in VOID:
            self._add("end", tag)

    def handle_endtag(self, tag: str) -> None:
        self._add("end", tag)

    def handle_data(self, data: str) -> None:
        self._add("text")

    def handle_entityref(self, name: str) -> None:
        self._add("text")

    def handle_charref(self, name: str) -> None:
        self._add("text")

    def handle_comment(self, data: str) -> None:
        self._add("other")

    def handle_decl(self, decl: str) -> None:
        self._add("other")

    def handle_pi(self, data: str) -> None:
        self._add("other")

    def unknown_decl(self, data: str) -> None:
        self._add("other")


def _links(text: str) -> list[tuple[int, int, str]]:
    """The numbers and addresses of a block of text, with the address of each link."""
    links = [(a, b, "mailto:" + text[a:b]) for a, b in ct.emails(text)]
    for a, b in ct.long_numbers(text) + ct.called_numbers(text):
        links.append((a, b, ct.phone_href(text[a:b])))
    return sorted(links)


def _block_edits(runs: list[Run]) -> list[Edit]:
    """The links of a block, read as a whole, so that a tag in the middle ("le <strong>15</strong>
    mars") does not hide what follows; a link stays inside one piece."""
    links = _links("".join(run.text for run in runs))
    edits: list[Edit] = []
    offset = 0
    for run in runs:
        last = offset
        for a, b, href in links:
            if not run.linkable or a < last or b > offset + len(run.text):
                continue
            shown = run.text[a - offset : b - offset]
            at = run.start + a - offset
            edits.append(
                (at, at + b - a, f'<a href="{href}">{_unbroken(shown, href)}</a>')
            )
            last = b
        offset += len(run.text)
    return edits


def _unbroken(shown: str, href: str) -> str:
    """A number does not break over two lines."""
    return re.sub(ct.SPACE, "&nbsp;", shown) if href.startswith("tel:") else shown


def is_outside(href: str, site: str) -> bool:
    """Whether the address leads to another site than `site`."""
    href = href.strip()
    if not _OUTSIDE.match(href):
        return False
    own = site.rstrip("/")
    return href != own and not href.startswith((own + "/", own + "#", own + "?"))


def _with_attribute(tag: str, name: str, value: str) -> str:
    pattern = re.compile(
        rf"""(\s{name}\s*=\s*)("[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE
    )
    if pattern.search(tag):
        return pattern.sub(lambda m: f'{m.group(1)}"{value}"', tag, count=1)
    end = len(tag) - (2 if tag.endswith("/>") else 1)
    return f'{tag[:end].rstrip()} {name}="{value}"{tag[end:]}'


def _with_token(tag: str, name: str, token: str, current: str | None) -> str:
    tokens = (current or "").split()
    if token in tokens:
        return tag
    return _with_attribute(tag, name, " ".join([*tokens, token]))


def outside_tag(tag: str, attrs: dict[str, str | None]) -> str:
    """The start tag of a link to another site: new tab, cut off from this page, described."""
    if attrs.get("target") != "_blank":
        tag = _with_attribute(tag, "target", "_blank")
    tag = _with_token(tag, "rel", "noopener", attrs.get("rel"))
    return _with_token(
        tag, "aria-describedby", DESCRIPTION_ID, attrs.get("aria-describedby")
    )


def _is_skipped(event: Event) -> bool:
    attrs = dict(event.attrs)
    return (
        event.tag in _SKIPPED or "hidden" in attrs or attrs.get("aria-hidden") == "true"
    )


def _edits(html: str, site: str) -> list[Edit]:
    events = _Reader(html).events
    edits: list[Edit] = []
    open_tags: list[tuple[str, bool]] = []  # the open elements: is their text skipped?
    runs: list[Run] = []  # the pieces of text of the current block
    for i, event in enumerate(events):
        if event.kind in ("start", "end") and event.tag not in PHRASE:
            edits += _block_edits(runs)
            runs = []
        if event.tag in BREAKS:
            runs.append(Run(event.start, ct.BREAK))
        if event.kind == "start":
            attrs = dict(event.attrs)
            if event.tag == "a" and is_outside(attrs.get("href") or "", site):
                end = event.start + len(event.raw)
                edits.append((event.start, end, outside_tag(event.raw, attrs)))
            if event.tag not in VOID:
                skipped = bool(open_tags) and open_tags[-1][1]
                open_tags.append((event.tag, skipped or _is_skipped(event)))
        elif event.kind == "end":
            names = [name for name, _ in open_tags]
            if event.tag in names:
                del open_tags[len(names) - 1 - names[::-1].index(event.tag) :]
        elif event.kind == "text":
            end = events[i + 1].start if i + 1 < len(events) else len(html)
            linkable = not (open_tags and open_tags[-1][1])
            runs.append(Run(event.start, html[event.start : end], linkable))
    return sorted(edits + _block_edits(runs))


def patch(html: str, site: str) -> str:
    """The page with its phone numbers, emails and links to other sites made as described above."""
    out, position = [], 0
    for start, end, new in _edits(html, site):
        out += [html[position:start], new]
        position = end
    page = "".join([*out, html[position:]])
    if f'id="{DESCRIPTION_ID}"' in page:
        return page
    close = page.rfind("</body>")
    if close < 0:
        raise ValueError("fin de page (</body>) introuvable")
    lang = re.search(r'<html[^>]*\slang="([a-z]{2})', page)
    text = DESCRIPTIONS.get(lang.group(1) if lang else "fr", DESCRIPTIONS["fr"])
    return f'{page[:close]}<span id="{DESCRIPTION_ID}" hidden>{text}</span>\n{page[close:]}'


def site_url(config: Path = ROOT / "_quarto.yml") -> str:
    """The site's own address (website.site-url): links to it are not links to another site."""
    match = re.search(
        r"^\s+site-url:\s*[\"']?(https?://[^\s\"'#]+)",
        config.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    if not match:
        raise ValueError(f"site-url introuvable dans {config.name}")
    return match.group(1)


def output_files(argv: list[str]) -> list[Path]:
    if argv:
        return [Path(a) for a in argv]
    listed = os.environ.get("QUARTO_PROJECT_OUTPUT_FILES", "")
    if listed.strip():
        return [Path(f) for f in listed.splitlines() if f.strip().endswith(".html")]
    return sorted(
        Path(os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_site")).rglob("*.html")
    )


def main(argv: list[str]) -> int:
    changed = 0
    site = site_url()
    for path in output_files(argv):
        if not path.exists():
            continue
        text = path.read_bytes().decode("utf-8")
        try:
            new = patch(text, site)
        except ValueError as error:
            print(f"liens_postprocess : {path} : {error}", file=sys.stderr)
            return 1
        if new != text:
            path.write_bytes(new.encode("utf-8"))
            changed += 1
    print(
        f"liens_postprocess : {changed} page(s) corrigée(s) (téléphones, courriels, autres sites)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
