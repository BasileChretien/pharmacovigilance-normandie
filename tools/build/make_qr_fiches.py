"""The QR code a page of the site prints beside its address.

On paper, each page that has a `statut` starts with a line: its address, its review state
(assets/filters/page-meta.lua). This script makes, for each of those pages, the QR code of
that same address, so that a sheet pinned to a wall leads back to the page:

    data/qr/<page>.svg      (gitignored: built before each render)

The filter places the code in the page, hidden on screen and shown on paper. The address
is never typed: it is `site-url` of _quarto.yml and the path of the page, as the printed
line writes it (an index page is the address of its folder). The day the site moves, that
one line changes and every code follows at the next build (tests/test_make_qr_fiches.py);
tools/checks/check_qr_fiches.py then holds each printed code to the address printed
beside it.

Usage: uv run python tools/build/make_qr_fiches.py
Run by the Pages build and by the checks before `quarto render`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))

import kit_qr
from check_contrast import parse_scss_tokens
from liens_postprocess import site_url

ROOT = Path(__file__).resolve().parents[2]
SORTIE = Path("data") / "qr"
# Never pages, whatever _quarto.yml says: the packages of the JavaScript tooling.
HORS_SITE = {"node_modules"}
# The front matter, closed by --- or by ... as Pandoc allows.
_EN_TETE = re.compile(r"\A---\r?\n(.*?)\r?\n(?:---|\.\.\.)\r?\n", re.DOTALL)
SANS_STATUT = (None, "", "null", "~")


def adresse_imprimee(site: str, page: str) -> str:
    """The address the printed line gives for `page` (a path from the site's root).

    The same rule as adresse_page() of assets/filters/page-meta.lua: a file named index is
    the address of its folder; « glossaire-index » is a page like any other.
    """
    chemin = re.sub(r"\.[^./]+$", ".html", "/" + page)
    chemin = re.sub(r"/index\.html$", "/", chemin)
    return site.rstrip("/") + chemin


def a_un_statut(page: Path) -> bool:
    """True for a page that prints its line: one whose front matter has a `statut`."""
    # utf-8-sig: a byte order mark left by an editor is not part of the front matter.
    en_tete = _EN_TETE.match(page.read_text(encoding="utf-8-sig"))
    if not en_tete:
        return False
    donnees = yaml.safe_load(en_tete.group(1))
    return isinstance(donnees, dict) and donnees.get("statut") not in SANS_STATUT


def dossiers_exclus(config: Path) -> set[str]:
    """The folders `render:` of _quarto.yml leaves out, written « !docs/ ».

    Quarto reads these patterns as a .gitignore does: a folder of that name is left out at
    any depth (seen with `quarto inspect`, Quarto 1.10; tests/test_make_qr_fiches.py asks
    Quarto again for the real site).

    Two forms are read: a folder by its name (« !docs/ ») and a Markdown file (« !README.md »),
    which is not a page here and changes nothing. Any other exclusion (a path to a folder, a
    page, a name without its slash, a glob) stops the build: ignored, it would give a code
    to a page Quarto does not render.
    """
    projet = (yaml.safe_load(config.read_text(encoding="utf-8")) or {}).get("project") or {}
    exclus: set[str] = set()
    for motif in projet.get("render") or []:
        if not isinstance(motif, str) or not motif.startswith("!"):
            continue
        nom = motif[1:]
        if nom.endswith("/") and nom[:-1] and not set(nom[:-1]) & set("/*?["):
            exclus.add(nom[:-1])
        elif not nom.lower().endswith(".md") or set(nom) & set("*?["):
            raise ValueError(
                f"{config.name} : l'exclusion « {motif} » de `render:` n'est pas comprise par make_qr_fiches.py "
                "(il lit « !dossier/ » et « !fichier.md »)"
            )
    return exclus


def dans_le_site(page: str, exclus: set[str]) -> bool:
    """True for a path Quarto renders: not in a folder the render list leaves out, and no
    name that begins with _ or a dot, which Quarto always skips."""
    return not any(p in exclus or p in HORS_SITE or p.startswith(("_", ".")) for p in page.split("/"))


def pages(racine: Path, config: Path | None = None) -> list[str]:
    """The pages that print their address, as paths from the site's root."""
    exclus = dossiers_exclus(config or racine / "_quarto.yml")
    chemins = (page.relative_to(racine).as_posix() for page in sorted(racine.rglob("*.qmd")))
    return [page for page in chemins if dans_le_site(page, exclus) and a_un_statut(racine / page)]


def fabriquer(racine: Path = ROOT, config: Path | None = None, sortie: Path | None = None) -> dict[str, Path]:
    """Write the QR code of every page that prints its address; return the file of each.

    A code left by a page that is gone, or that no longer has a statut, is removed: the
    folder holds the codes of this build and nothing else.
    """
    config = config or racine / "_quarto.yml"
    sortie = sortie or racine / SORTIE
    site = site_url(config)
    couleurs = parse_scss_tokens((racine / "assets" / "theme.scss").read_text(encoding="utf-8"))
    faits: dict[str, Path] = {}
    for page in pages(racine, config):
        fichier = (sortie / page).with_suffix(".svg")
        fichier.parent.mkdir(parents=True, exist_ok=True)
        code = kit_qr.code_qr(adresse_imprimee(site, page), couleurs["pv-ink"], couleurs["pv-paper"], sans_taille=True)
        fichier.write_text(code, encoding="utf-8", newline="\n")
        faits[page] = fichier
    gardes = set(faits.values())
    for ancien in sortie.rglob("*.svg") if sortie.is_dir() else []:
        if ancien not in gardes:
            ancien.unlink()
    return faits


def main() -> int:
    faits = fabriquer()
    print(f"make_qr_fiches : {len(faits)} code(s) QR dans {SORTIE.as_posix()}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
