"""Tell when the sources of the site go stale (docs/controle-sources.md).

Opens once, politely, every address of the pages' front matter (`sources:` and
`pour_aller_plus_loin:`), and says which are dead, moved, or to check by hand. Lists the
sources consulted too long ago and the data files past their rhythm (limits:
sources_limites.yml). Writes a report in French, by page, in _controle-sources/ (ignored by
git). Never edits a page, never gets round a refusal.

Usage:
    uv run python tools/checks/check_sources.py                  # about 40 minutes
    uv run python tools/checks/check_sources.py --dates          # without the network
    uv run python tools/checks/check_sources.py --pages statines ipp
    uv run python tools/checks/check_sources.py --sites ema.europa.eu
Exit code 1 when something must be corrected or refreshed, 2 when the run cannot be done.
Links to check by hand, and sites that do not answer, do not change the exit code.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

import sources_ages
import sources_liens
import sources_rapport
from sources_liens import Etat
from sources_pages import Lien, liens_de_page, liens_du_site  # noqa: F401
from sources_reseau import Client, site

ROOT = Path(__file__).resolve().parents[2]
SORTIE = ROOT / "_controle-sources"


def _aujourdhui() -> dt.date:
    return dt.date.today()


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dates", action="store_true", help="lire les dates, sans ouvrir les liens"
    )
    parser.add_argument(
        "--pages", nargs="+", default=[], help="pages dont le chemin contient ce mot"
    )
    parser.add_argument(
        "--sites", nargs="+", default=[], help="liens de ces sites (ema.europa.eu)"
    )
    return parser.parse_args(argv)


def _fichiers(jour: dt.date, dates: bool, choix: tuple[str, ...]) -> list[Path]:
    """The files of a report; a partial one does not replace the whole one of the day."""
    mots = [re.sub(r"[^\w]+", "-", mot).strip("-") for mot in choix]
    suffixes = [*(["dates"] if dates else []), *sorted(filter(None, mots))]
    nom = "-".join(["sources", jour.isoformat(), *suffixes])[:120]
    return [SORTIE / f"{nom}{ext}" for ext in sources_rapport.RENDUS]


def _ecrire(bilan: sources_rapport.Bilan, fichiers: list[Path]) -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    for fichier in fichiers:
        rendre = sources_rapport.RENDUS[fichier.suffix]
        fichier.write_text(rendre(bilan), encoding="utf-8")


def _dire(message: str) -> None:
    print(message, flush=True)


def _bilan(
    liens: list[Lien], limites: dict, dates: bool, choix: tuple[str, ...]
) -> sources_rapport.Bilan:
    jour = _aujourdhui()
    resultats = {}
    if not dates:
        adresses = [lien.url for lien in liens]
        resultats = sources_liens.verifier_tout(
            dict.fromkeys(adresses), Client(), _dire
        )
    anciennes = sources_ages.sources_anciennes(
        liens, jour, limites["sources_mois"], limites["pages_sans_date"]
    )
    donnees = sources_ages.donnees_anciennes(limites["donnees"], jour, ROOT)
    return sources_rapport.Bilan(
        jour, tuple(liens), resultats, tuple(anciennes), tuple(donnees), choix
    )


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8")
    sites = {nom.lower().removeprefix("www.") for nom in args.sites}
    choix = (*args.pages, *sorted(sites))
    try:
        limites = sources_ages.lire_limites()
        tous = liens_du_site()
    except ValueError as exc:
        print(f"check_sources : {exc}", file=sys.stderr)
        return 2
    liens = [
        lien
        for lien in tous
        if (not args.pages or any(mot in lien.page for mot in args.pages))
        and (not sites or site(lien.url) in sites)
    ]
    if not liens:
        print("check_sources : aucun lien ne correspond", file=sys.stderr)
        return 2
    bilan = _bilan(liens, limites, args.dates, choix)
    if bilan.resultats and all(
        r.genre in ("silence", "dns") for r in bilan.resultats.values()
    ):
        print(
            "check_sources : aucun site n'a répondu ; vérifier la connexion de ce "
            "poste, ou réessayer plus tard",
            file=sys.stderr,
        )
        return 2
    fichiers = _fichiers(bilan.jour, args.dates, choix)
    _ecrire(bilan, fichiers)
    if bilan.resultats:
        _dire(", ".join(f"{bilan.compte(e)[0]} {e.value}" for e in Etat) + ".")
    _dire(
        f"{len(bilan.anciennes)} sources à consulter de nouveau, "
        f"{len(bilan.donnees)} fichiers de données à rafraîchir."
    )
    for fichier in fichiers:
        _dire(str(fichier))
    return 1 if bilan.a_faire() else 0


if __name__ == "__main__":
    sys.exit(main())
