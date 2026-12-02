"""Check, in the rendered site, the QR code each page prints beside its address.

A page that prints its address (the line « Page imprimée depuis … », written by
assets/filters/page-meta.lua) must hold the QR code of that same address, as
tools/build/make_qr_fiches.py draws it. The address is read in the page's own line, and
the code is drawn again from it: a page without its code (the codes were not built before
the render), or with the code of another address (the site moved and the codes were kept),
fails here.

Usage: python tools/checks/check_qr_fiches.py [dossier du site, _site par défaut]
(after tools/build/make_qr_fiches.py and `quarto render`)
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "build"))

import kit_qr
from check_contrast import parse_scss_tokens

ROOT = Path(__file__).resolve().parents[2]
_LIGNE = re.compile(r'<div class="ligne-impression" data-texte="([^"]*)"')
# « Page imprimée depuis <adresse>. » / « Printed from <adresse>. »: the address ends at the
# full stop that a space or the end of the sentence follows.
_ADRESSE = re.compile(r"^(?:Page imprimée depuis|Printed from) (\S+?)\.(?: |$)")
_BLOC = re.compile(r'<div class="qr-impression" aria-hidden="true">(.*?)</div>', re.DOTALL)
_DESSIN = re.compile(r'<path class="qrline"[^>]* d="([^"]+)"')


def adresse_de_la_page(page_html: str) -> str | None:
    """The address a rendered page prints, or None if it prints none."""
    ligne = _LIGNE.search(page_html)
    if not ligne:
        return None
    adresse = _ADRESSE.match(html.unescape(ligne.group(1)))
    return adresse.group(1) if adresse else None


def probleme(page_html: str, encre: str, papier: str) -> str | None:
    """What is wrong with the code of a rendered page; None when it is the right one."""
    adresse = adresse_de_la_page(page_html)
    if adresse is None:
        return None
    bloc = _BLOC.search(page_html)
    if not bloc:
        return "pas de code QR à côté de l'adresse imprimée (lancer tools/build/make_qr_fiches.py avant le rendu)"
    attendu = _DESSIN.search(kit_qr.code_qr(adresse, encre, papier, sans_taille=True)).group(1)
    trouve = _DESSIN.search(bloc.group(1))
    if not trouve or trouve.group(1) != attendu:
        return f"le code QR n'est pas celui de l'adresse imprimée ({adresse})"
    return None


def problemes(site: Path, racine: Path = ROOT) -> tuple[list[str], int]:
    """The pages whose code is missing or wrong, and how many pages print their address."""
    couleurs = parse_scss_tokens((racine / "assets" / "theme.scss").read_text(encoding="utf-8"))
    trouves: list[str] = []
    imprimees = 0
    for page in sorted(site.rglob("*.html")):
        texte = page.read_text(encoding="utf-8")
        if adresse_de_la_page(texte) is None:
            continue
        imprimees += 1
        quoi = probleme(texte, couleurs["pv-ink"], couleurs["pv-paper"])
        if quoi:
            trouves.append(f"{page.relative_to(site).as_posix()} : {quoi}")
    return trouves, imprimees


def main(argv: list[str]) -> int:
    site = Path(argv[1]) if len(argv) > 1 else ROOT / "_site"
    trouves, imprimees = problemes(site)
    for quoi in trouves:
        print(f"QR  {quoi}")
    if imprimees == 0:
        print("QR  aucune page du site n'imprime son adresse : le site a-t-il été rendu ?")
        return 1
    print(f"check_qr_fiches : {imprimees} pages impriment leur adresse, {len(trouves)} problème(s).")
    return 1 if trouves else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
