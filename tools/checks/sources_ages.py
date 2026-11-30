"""Ages of the sources and of the data files, for tools/checks/check_sources.py.

The limits are in sources_limites.yml, and nowhere else.
"""

from __future__ import annotations

import calendar
import datetime as dt
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml
from sources_pages import Lien

LIMITES = Path(__file__).with_name("sources_limites.yml")
CLES_DONNEE = {"nom", "fichier", "champ", "mois", "commande", "pages"}


@dataclass(frozen=True)
class Ancienne:
    """A source to consult again."""

    lien: Lien
    constat: str


@dataclass(frozen=True)
class Donnee:
    """A data file past its rhythm, or whose date is in the future or cannot be read."""

    nom: str
    fichier: str
    date: dt.date | None
    mois: int
    commande: str
    pages: str


def _entier(valeur: object) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool) and valeur >= 1


def lire_limites(fichier: Path = LIMITES) -> dict:
    """The limits, or ValueError when the file is not whole."""
    try:
        limites = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"{fichier.name} illisible : {exc}") from exc
    if not isinstance(limites, dict) or not _entier(limites.get("sources_mois")):
        raise ValueError(f"{fichier.name} : sources_mois doit être un nombre de mois")
    donnees, sans_date = limites.get("donnees"), limites.get("pages_sans_date")
    if not isinstance(donnees, list) or not isinstance(sans_date, dict):
        raise ValueError(
            f"{fichier.name} : donnees (liste) et pages_sans_date attendus"
        )
    for entree in donnees:
        if not isinstance(entree, dict) or set(entree) != CLES_DONNEE:
            raise ValueError(
                f"{fichier.name} : chaque entrée de donnees a les clés {', '.join(sorted(CLES_DONNEE))}"
            )
        if not _entier(entree["mois"]):
            raise ValueError(f"{fichier.name} : mois de « {entree['nom']} » à corriger")
    return limites


def ajouter_mois(jour: dt.date, mois: int) -> dt.date:
    """The same day, so many months later, or the last day of a shorter month."""
    rang = jour.year * 12 + jour.month - 1 + mois
    annee, numero = rang // 12, rang % 12 + 1
    dernier = calendar.monthrange(annee, numero)[1]
    return dt.date(annee, numero, min(jour.day, dernier))


def jour_fr(jour: dt.date) -> str:
    return jour.strftime("%d/%m/%Y")


def sources_anciennes(
    liens: Iterable[Lien],
    aujourdhui: dt.date,
    mois: int,
    pages_sans_date: Mapping[str, str],
) -> list[Ancienne]:
    """Sources consulted more than `mois` months ago, or whose date is missing or wrong.
    Further reading carries no date."""
    anciennes = []
    for lien in liens:
        if lien.champ != "sources":
            continue
        constat = _constat(lien, aujourdhui, mois, pages_sans_date)
        if constat:
            anciennes.append(Ancienne(lien, constat))
    return anciennes


def _constat(
    lien: Lien, aujourdhui: dt.date, mois: int, pages_sans_date: Mapping[str, str]
) -> str | None:
    date = lien.consulte_le
    if date is None:
        return None if lien.page in pages_sans_date else "Sans date de consultation."
    if not isinstance(date, dt.date):
        return f"Date de consultation illisible : « {date} »."
    if date > aujourdhui:
        return f"Date de consultation dans le futur : {jour_fr(date)}."
    if ajouter_mois(date, mois) < aujourdhui:
        return f"Consultée le {jour_fr(date)}, il y a plus de {mois} mois."
    return None


def _date_des_donnees(fichier: Path, champ: str) -> dt.date | None:
    """The date of a data file: a day, or the last day of its year."""
    try:
        valeur = json.loads(fichier.read_text(encoding="utf-8")).get(champ)
        return (
            dt.date(valeur, 12, 31)
            if _entier(valeur)
            else dt.date.fromisoformat(valeur)
        )
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def donnees_anciennes(
    entrees: Iterable[Mapping], aujourdhui: dt.date, racine: Path
) -> list[Donnee]:
    """Data files past their rhythm."""
    vieilles = []
    for e in entrees:
        date = _date_des_donnees(racine / e["fichier"], e["champ"])
        futur = date and date > aujourdhui and date != dt.date(aujourdhui.year, 12, 31)
        if date is None or futur or ajouter_mois(date, e["mois"]) < aujourdhui:
            vieilles.append(
                Donnee(
                    e["nom"], e["fichier"], date, e["mois"], e["commande"], e["pages"]
                )
            )
    return vieilles
