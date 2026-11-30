"""The links that the pages of the site give in their front matter (`sources:` and
`pour_aller_plus_loin:`), for tools/checks/check_sources.py."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import check_content as cc
import yaml

CHAMPS = ("sources", "pour_aller_plus_loin")


@dataclass(frozen=True)
class Lien:
    page: str  # path of the .qmd file in the project
    titre_page: str
    champ: str  # "sources" or "pour_aller_plus_loin"
    titre: str
    url: str
    consulte_le: dt.date | str | None  # as written when it is not a date


def _date(valeur: object) -> dt.date | str | None:
    if isinstance(valeur, dt.datetime):
        return valeur.date()
    if valeur is None or isinstance(valeur, dt.date):
        return valeur
    try:
        return dt.date.fromisoformat(str(valeur).strip())
    except ValueError:
        return str(valeur)


def liens_de_page(texte: str, page: str) -> list[Lien]:
    """The web links of a page's front matter; a template's "[URL de la source]" is none.
    ValueError, naming the page, when the front matter cannot be read."""
    try:
        meta, _corps = cc.parse_front_matter(texte)
        if not isinstance(meta, dict):
            raise ValueError("pas de clés")
    except (yaml.YAMLError, ValueError) as exc:  # "2026-02-30" is a ValueError
        raise ValueError(f"{page} : en-tête illisible ({exc})") from exc
    liens = []
    for champ in CHAMPS:
        entrees = meta.get(champ)
        for entree in entrees if isinstance(entrees, list) else []:
            url = (
                str(entree.get("url") or "").strip() if isinstance(entree, dict) else ""
            )
            if not url.startswith(("https://", "http://")):
                continue  # check_content.py says so (FM-SOURCES, FM-LIENS, CROCHETS)
            liens.append(
                Lien(
                    page=page,
                    titre_page=str(meta.get("title") or page),
                    champ=champ,
                    titre=str(entree.get("titre") or url),
                    url=url,
                    consulte_le=_date(entree.get("consulte_le")),
                )
            )
    return liens


def liens_du_site() -> list[Lien]:
    """Every link, in the order of the pages. Not those of the other copies of the site that
    .claude/worktrees/ holds in the main checkout."""
    pages = [(f, f.relative_to(cc.ROOT)) for f in cc.site_pages()]
    return [
        lien
        for fichier, chemin in pages
        if ".claude" not in chemin.parts
        for lien in liens_de_page(
            fichier.read_text(encoding="utf-8"), chemin.as_posix()
        )
    ]
