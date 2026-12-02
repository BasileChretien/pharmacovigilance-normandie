"""The address of a page of the site, and its QR code.

The address is never typed: it is `site-url` of _quarto.yml (read by
liens_postprocess.site_url) and the path of the page. The day the site moves, that one
line changes and every QR code follows at the next build (tests/test_kit_qr.py reads the
codes back with a decoder).
"""

from __future__ import annotations

import io
from urllib.parse import urlsplit

import segno

# The address of the prototype: what is printed with it is a proof, not a document to hand out.
HOTES_PROVISOIRES = (".github.io",)


def adresse_page(site: str, page: str) -> str:
    """Where the page `page` (a .qmd path from the site's root) is published."""
    ailleurs = page.startswith("/") or ".." in page.split("/") or ":" in page or "\\" in page
    if not page.endswith(".qmd") or ailleurs:
        raise ValueError(f"page du site attendue (chemin .qmd depuis la racine) : {page!r}")
    return site.rstrip("/") + "/" + page[: -len(".qmd")] + ".html"


def adresse_lisible(adresse: str) -> str:
    """The address as a reader types it: without https://."""
    parties = urlsplit(adresse)
    return parties.netloc + parties.path


def est_provisoire(site: str) -> bool:
    """True while the site lives at the prototype's address."""
    hote = urlsplit(site).hostname or ""
    return hote.endswith(HOTES_PROVISOIRES)


def code_qr(adresse: str, encre: str, papier: str) -> str:
    """The QR code of an address, as SVG: ink on paper, with its quiet zone.

    Error correction Q (a quarter of the code may be damaged): a sheet pinned to a wall
    gets creased and marked.
    """
    code = segno.make(adresse, error="q", micro=False)
    sortie = io.BytesIO()
    code.save(sortie, kind="svg", border=4, dark=encre, light=papier, xmldecl=False, svgns=True, nl=False)
    return sortie.getvalue().decode("utf-8")
