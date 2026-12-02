"""Check the communication kit in the rendered site (after make_kit.py and `quarto render`).

Every document of data/kit.yml must be published as a PDF (assets/kit/), and the kit's
page must link to each of them and to nothing else in that folder: a document added to
the data without its link, or a link to a file that was not built, fails here.

Usage: python tools/checks/check_kit.py [dossier du site, _site par défaut]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PAGE = Path("crpv") / "kit-communication.html"
DOSSIER = Path("assets") / "kit"
_LIEN = re.compile(r'href="\.\./assets/kit/([^"#?]+)"')


def problemes(site: Path, racine: Path = ROOT) -> list[str]:
    """What is wrong with the kit in the rendered site; empty when all is in place."""
    documents = yaml.safe_load((racine / "data" / "kit.yml").read_text(encoding="utf-8"))["documents"]
    attendus = {document["fichier"] for document in documents}
    trouves: list[str] = []
    for fichier in sorted(attendus):
        pdf = site / DOSSIER / fichier
        if not pdf.is_file():
            trouves.append(f"{fichier} : absent de {DOSSIER.as_posix()} (lancer tools/build/make_kit.py avant le rendu)")
        elif not pdf.read_bytes().startswith(b"%PDF-"):
            trouves.append(f"{fichier} : n'est pas un PDF")
    page = site / PAGE
    if not page.is_file():
        return [*trouves, f"{PAGE.as_posix()} : page du kit absente du site"]
    lies = set(_LIEN.findall(page.read_text(encoding="utf-8")))
    trouves += [f"{fichier} : pas de lien sur la page du kit" for fichier in sorted(attendus - lies)]
    trouves += [f"{fichier} : lien de la page du kit vers un document inconnu de data/kit.yml" for fichier in sorted(lies - attendus)]
    return trouves


def main(argv: list[str]) -> int:
    site = Path(argv[1]) if len(argv) > 1 else ROOT / "_site"
    trouves = problemes(site)
    for probleme in trouves:
        print(f"KIT  {probleme}")
    if not trouves:
        print("Kit de communication : chaque document est publié et lié.")
    return 1 if trouves else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
