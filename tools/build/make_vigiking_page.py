"""Write the archive table of vigiking/archives.qmd from data/vigiking-archives.json
(written by tools/build/fetch_vigiking.py) and data/vigiking-complements.json (kept by
hand: the fetch never writes it): one row per issue, its topics, a link to its page and to
its PDF. The topics are the network's; an issue for which it lists none takes the ones
read in its PDF. The issues that only the CHU de Caen publishes are added at their date.
The page wraps the table in the site's filter (assets/js/table-filter.js), so readers find
issues by topic.

Usage: python tools/build/make_vigiking_page.py
"""

from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "vigiking-archives.json"
COMPLEMENTS = ROOT / "data" / "vigiking-complements.json"
INCLUDES = ROOT / "_includes"
MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def _de(titre: str) -> str:
    """'Avril 2025' -> 'd’avril 2025'; 'Mai 2024' -> 'de mai 2024'. No elision before "h"
    (h aspiré: 'de hors-série')."""
    t = titre.lower()
    return ("d’" if t[:1] in "aeiouéèêàâîïôû" else "de ") + t


def _mois(iso: str | None) -> str:
    if not iso:
        return "?"
    annee, mois = iso.split("-")
    return f"{MOIS[int(mois) - 1]} {annee}"


def charger() -> tuple[dict, dict]:
    """The network's list, and what is kept by hand."""
    return (
        json.loads(DATA.read_text(encoding="utf-8")),
        json.loads(COMPLEMENTS.read_text(encoding="utf-8")),
    )


def _ajouts(data: dict, complements: dict) -> list[dict]:
    """The CHU's issues whose month the network does not list."""
    lus = {n["mois"] for n in data["numeros"]}
    return [n for n in complements["numeros"] if n["mois"] not in lus]


def completer(data: dict, complements: dict) -> list[dict]:
    """Every issue, latest first: the network's, with the topics read in the PDF where it
    lists none, and the CHU's own."""
    sommaires = complements["sommaires"]
    du_reseau = [
        {**n, "sujets": n["sujets"] or sommaires.get(n["pdf"], [])} for n in data["numeros"]
    ]
    numeros = du_reseau + _ajouts(data, complements)
    # Stable: issues of the same month keep the network's order; one without a date is last.
    return sorted(numeros, key=lambda n: n["mois"] or "", reverse=True)


def table(data: dict) -> str:
    rows = [
        '<tr><th scope="col">Numéro</th><th scope="col">Sujets</th><th scope="col">PDF</th></tr>'
    ]
    for n in data["numeros"]:
        titre = html.escape(n["titre"])
        if n["sujets"]:
            sujets = (
                "<ul>"
                + "".join(f"<li>{html.escape(s)}</li>" for s in n["sujets"])
                + "</ul>"
            )
        else:
            sujets = '<span class="vigiking-sans-sommaire">Sommaire non indiqué sur le site du réseau</span>'
        rows.append(
            f'<tr><td><a href="{html.escape(n["page"])}">{titre}</a></td><td>{sujets}</td>'
            f'<td><a href="{html.escape(n["pdf"])}">PDF<span class="visually-hidden"> '
            f"{html.escape(_de(n['titre']))}</span></a></td></tr>"
        )
    head, body = rows[0], rows[1:]
    # Without widths Quarto shares the columns out evenly; the topics need most of the room.
    # On a phone each issue is a card instead (assets/filters/tableaux.lua, docs/tableaux.md).
    return (
        '<table class="table vigiking-table">\n'
        '<colgroup><col style="width: 20%"><col style="width: 68%"><col style="width: 12%"></colgroup>\n'
        "<thead>"
        + head
        + "</thead>\n<tbody>\n"
        + "\n".join(body)
        + "\n</tbody>\n</table>"
    )


def _jour(iso: str) -> str:
    annee, mois, jour = iso.split("-")
    return f"{jour}/{mois}/{annee}"


def _phrase_ajouts(data: dict, complements: dict) -> str:
    ajouts = _ajouts(data, complements)
    if not ajouts:
        return ""
    noms = " et ".join(html.escape(_de(n["titre"])) for n in ajouts)
    debut = "S’y ajoute le numéro" if len(ajouts) == 1 else "S’y ajoutent les numéros"
    lu = "lu" if len(ajouts) == 1 else "lus"
    return (
        f" {debut} {noms}, {lu} le {_jour(complements['consulte_le'])} sur "
        f'<a href="{html.escape(complements["source"])}">le site du CHU de Caen</a>.'
    )


def releve(data: dict, complements: dict | None = None) -> str:
    """When and where the list was read, with the number of issues and their span, then
    the issues added from the CHU's site."""
    mois_lus = sorted(n["mois"] for n in data["numeros"] if n["mois"])
    etendue = f", de {_mois(mois_lus[0])} à {_mois(mois_lus[-1])}" if mois_lus else ""
    return (
        f'<p class="vigiking-releve">Liste relevée le {_jour(data["consulte_le"])} sur '
        f'<a href="{html.escape(data["source"])}">le site du réseau des CRPV</a> : '
        f"{len(data['numeros'])} numéros{etendue}."
        + (_phrase_ajouts(data, complements) if complements else "")
        + "</p>"
    )


def _include(nom: str, contenu: str) -> None:
    (INCLUDES / f"vigiking-{nom}.md").write_text(
        "<!-- Generated by tools/build/make_vigiking_page.py from data/vigiking-archives.json "
        "and data/vigiking-complements.json: edit the data or the script, not this file. -->\n```{=html}\n" + contenu + "\n```\n",
        encoding="utf-8",
    )


def main() -> None:
    data, complements = charger()
    numeros = completer(data, complements)
    _include("releve", releve(data, complements))
    _include("archives", table({**data, "numeros": numeros}))
    print(f"_includes/vigiking-archives.md : {len(numeros)} numéros.")


if __name__ == "__main__":
    main()
