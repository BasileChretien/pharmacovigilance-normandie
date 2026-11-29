"""Write the lists of the journal feed (actualites/revues.qmd).

Reads data/revues-articles.json (written by tools/build/fetch_revues.py) and writes
_includes/revues.md: one section per journal, each article's date and title, linked to its
DOI, with retraction and correction notices and retracted articles marked before the title.
No author, no abstract. Titles come from Crossref or a feed: they are escaped for HTML and
for Markdown, and an article without a valid DOI is left out. A damaged file leaves the
published list in place (exit 1). Standard library only: the build runs it with the
runner's python3.

Usage: python tools/build/make_revues_page.py
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

from revues_commun import doi_valide, lien_doi

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "revues-articles.json"
OUT = ROOT / "_includes" / "revues.md"

NATURES = {
    "retractation": "Avis de rétractation d'un article déjà publié",
    "retractation-partielle": "Avis de rétractation partielle d'un article déjà publié",
    "a-verifier": "Avis de rétractation possible\xa0: voir la page de la revue",
    "mise-en-garde": "Mise en garde de la revue sur un article déjà publié",
    "correction": "Correction d'un article déjà publié",
}
ETATS = {
    "retracte": "Article rétracté par la revue",
    "retracte-en-partie": "Article rétracté en partie par la revue",
    "a-verifier": "Rétractation et rétablissement signalés\xa0: voir la page de la revue",
    "mise-en-garde": "Article sous mise en garde de la revue",
    "corrige": "Article corrigé depuis sa parution",
}
# Ordinary spaces and every kind of line break; no-break and thin spaces are kept.
_LIGNES = re.compile(r"[ \t\r\n\f\v\x1c-\x1e\x85\u2028\u2029]+")
# A heading of this length does not fit a 320 px screen: where its longest word may break
# (docs/mobile.md).
_COUPURE = re.compile(r"\b(Pharmaco)(?=epidemio)", re.IGNORECASE)
JAMAIS_LUE = "Cette liste n'a pas encore pu être relevée."


def _texte(valeur: object) -> str:
    """Escaped for HTML, and so that neither Pandoc (a fence of backticks) nor Quarto (a
    shortcode's braces) sees anything of its own in a raw HTML block; on one line."""
    propre = html.escape(_LIGNES.sub(" ", str(valeur)).strip(), quote=True)
    for c in "`{}":
        propre = propre.replace(c, f"&#{ord(c)};")
    return propre


def _p(cls: str, content: str, lang: str | None = None) -> str:
    attr = f' lang="{lang}"' if lang else ""
    return f'<p class="{cls}"{attr}>{content}</p>'


def _date(iso: str) -> str:
    year, month, day = iso.split("-")
    return f'<time datetime="{_texte(iso)}">{_texte(f"{day}/{month}/{year}")}</time>'


def _item(a: dict) -> str:
    marques = [NATURES.get(str(a.get("nature"))), ETATS.get(str(a.get("etat")))]
    meta = [_date(a["date"])] + [f"<strong>{m}</strong>" for m in marques if m]
    lien = f'<a href="{html.escape(lien_doi(a["doi"]))}">{_texte(a["titre"])}</a>'
    langue = "en" if a.get("langue") == "en" else None
    return (
        '<li class="fil-alerte">'
        + _p("fil-meta", " · ".join(meta))
        + _p("fil-titre", lien, langue)
        + "</li>"
    )


def _pluriel(n: int) -> str:
    return f"{n} article" if n < 2 else f"{n} articles"


def _releve(b: dict, montres: int) -> str:
    """Where and when the list was read, how many articles, and what failed."""
    ou = "le flux RSS de l'éditeur" if b.get("origine") == "rss" else "Crossref"
    total = max(b.get("total") or 0, montres)
    combien = _pluriel(total) if total else "aucun article"
    phrase = (
        f"Relevé le {_date(b['releve_le'])} sur {ou}\xa0: {combien} depuis le "
        f"{_date(b['depuis'])}"
    )
    if montres < total:
        phrase += f" (seuls les {montres} plus récents sont affichés)"
    phrases = [phrase + "."]
    if b.get("origine") == "rss":
        if b.get("repris"):
            repris = "repris" if b["repris"] < 2 else "sont repris"
            phrases.append(
                f"Dont {_pluriel(b['repris'])} {repris} de la liste précédente."
            )
        phrases.append("Ce flux ne signale pas toutes les rétractations.")
    if b.get("echec_le"):
        garde = b.get("origine") != "rss" or b["echec_le"] != b["releve_le"]
        suite = "\xa0: la liste précédente est gardée" if garde else ""
        phrases.append(
            f"La lecture de Crossref a échoué le {_date(b['echec_le'])}{suite}."
        )
    return _p("fil-releve", " ".join(phrases))


def section(b: dict) -> str:
    """One journal: a Markdown heading (so it is in the table of contents), then raw HTML."""
    if not b.get("releve_le"):
        corps = _p("fil-releve", JAMAIS_LUE)
    else:
        articles = [
            a for a in b["articles"] if a["doi"] and doi_valide(a["doi"]) == a["doi"]
        ]
        corps = _releve(b, len(articles))
        if articles:
            items = "\n".join(_item(a) for a in articles)
            corps += '\n<ul class="fil-alertes">\n' + items + "\n</ul>"
    nom = _COUPURE.sub(r"\1&shy;", b["nom"])
    return f"## {nom} {{#revue-{b['id']}}}\n\n```{{=html}}\n{corps}\n```\n"


def _choix(data: dict) -> str:
    """Who chose the journals, and the journals left out (names checked by fetch_revues)."""
    noms = [f"{b['nom']} ({b['editeur']})" for b in data["revues"]]
    phrases = ["Revues suivies\xa0: " + ", ".join(noms) + "."]
    if data.get("non_suivies"):
        phrases.append(
            "Ne sont pas suivies, car elles couvrent toute la pharmacologie\xa0: "
            + ", ".join(data["non_suivies"])
            + "."
        )
    if data.get("approuvee_par") and data.get("approuvee_le"):
        an, mois, jour = data["approuvee_le"].split("-")
        phrases.append(
            f"Liste approuvée par {data['approuvee_par']} le {jour}/{mois}/{an}."
        )
    else:
        phrases.append("[Liste des revues à valider par les deux CRPV]")
    return " ".join(phrases) + "\n"


def _blocs(data: object) -> list[dict]:
    revues = data.get("revues") if isinstance(data, dict) else None
    if not isinstance(revues, list):
        return []
    return [b for b in revues if isinstance(b, dict) and b.get("nom") and b.get("id")]


def contenu(data: dict | None) -> str:
    """Markdown of the lists, journal by journal."""
    blocs = _blocs(data)
    if not data or not blocs:
        vide = _p("fil-releve", "Les listes n'ont pas encore pu être relevées.")
        return f"```{{=html}}\n{vide}\n```\n"
    parties = [_choix({**data, "revues": blocs})] + [section(b) for b in blocs]
    return "\n".join(parties)


def fichier(data: dict | None) -> str:
    return (
        "<!-- Generated by tools/build/make_revues_page.py from data/revues-articles.json: "
        "edit the script, not this file. -->\n\n" + contenu(data)
    )


def main() -> int:
    try:
        texte = fichier(json.loads(DATA.read_text(encoding="utf-8")))
    # A file this script cannot read, or whose lists have another shape.
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(
            f"make_revues_page : {type(exc).__name__} {exc} ; page inchangée.",
            file=sys.stderr,
        )
        return 1
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(texte, encoding="utf-8")
    print(f"{OUT.name} : {texte.count('<li ')} articles.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
