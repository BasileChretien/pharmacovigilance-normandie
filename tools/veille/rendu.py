"""The reading list, as an HTML page to open and as Markdown to paste.

Titles and journal names come from PubMed: they are escaped in both, and the only links are
to pubmed.ncbi.nlm.nih.gov with a PMID (digits) and to doi.org with a validated DOI.
"""

from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING

from classement import Retenu
from revues_commun import lien_doi

if TYPE_CHECKING:
    from veille import Liste, Section

PAR_PAGE = 8  # shown first; the rest is folded away
AVERTISSEMENT = (
    "Liste automatique et privée, à trier par un pharmacologue. Un titre ne suffit pas pour "
    "changer une page : lire l'article. Ne pas publier cette liste."
)
_MD = re.compile(r"([\\`*_{}\[\]()#+!|~$^@-])")


def _titre(liste: Liste) -> str:
    periode = f"du {_jour(liste.debut.isoformat())} au {_jour(liste.fin.isoformat())}"
    seulement = (
        f" (seulement les pages : {', '.join(liste.choix)})" if liste.choix else ""
    )
    return f"Veille {periode}{seulement}"


def lien_pubmed(pmid: str) -> str:
    if not re.fullmatch(r"[0-9]{1,9}", pmid):
        raise ValueError(f"PMID refusé : {pmid!r}")
    return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"


def _jour(iso: str) -> str:
    return "/".join(reversed(iso.split("-"))) if iso else "date inconnue"


def _e(texte: str) -> str:
    return html.escape(texte, quote=True)


def _m(texte: str) -> str:
    """Escaped for Markdown and for the HTML a Markdown file may hold, on one line."""
    return _MD.sub(r"\\\1", html.escape(" ".join(texte.split()), quote=False))


def _details(r: Retenu) -> str:
    a = r.article
    parution = f", {a.parution}" if a.parution else ""
    return f"{a.revue}{parution} (dans PubMed le {_jour(a.ajoute_le)})"


def _raison(r: Retenu) -> str:
    motif = " ; ".join(r.raisons) or "trouvé par la requête de la page (+0)"
    return f"{r.points} points : {motif}"


# --- HTML --------------------------------------------------------------------


def _li(r: Retenu, avant: str = "") -> str:
    a = r.article
    doi = f' · <a href="{_e(lien_doi(a.doi))}">DOI</a>' if a.doi else ""
    return (
        f'<li>{avant}<a href="{lien_pubmed(a.pmid)}">{_e(a.titre)}</a><br>'
        f"<small>{_e(_details(r))}{doi}<br>{_e(_raison(r))}</small></li>"
    )


def _section_html(s: Section) -> str:
    corps = [
        f"<h2>{_e(s.page.titre)}</h2>",
        f"<p><small>{_e(s.page.chemin)}</small></p>",
    ]
    if s.erreur:
        corps.append(f"<p><strong>PubMed n'a pas répondu : {_e(s.erreur)}</strong></p>")
    if not s.retenus and not s.erreur:
        corps.append("<p>Aucun article propre à cette page.</p>")
    if s.retenus:
        premiers, suite = s.retenus[:PAR_PAGE], s.retenus[PAR_PAGE:]
        corps.append("<ol>" + "".join(map(_li, premiers)) + "</ol>")
        if suite:
            corps.append(
                f"<details><summary>{len(suite)} articles moins bien classés</summary>"
                "<ol>" + "".join(map(_li, suite)) + "</ol></details>"
            )
    if s.ailleurs:
        items = "".join(
            f"<li>{_e(t)} <em>(voir : {_e(p)})</em></li>" for t, p in s.ailleurs
        )
        corps.append(
            f"<details><summary>{len(s.ailleurs)} articles classés sous une autre page"
            f"</summary><ul>{items}</ul></details>"
        )
    lus = len(s.retenus) + len(s.ailleurs)
    if s.total > lus:
        corps.append(
            f"<p><small>{s.total} articles trouvés par la requête (alertes et doublons "
            "compris ; 100 lus au plus).</small></p>"
        )
    return "\n".join(corps)


def html_page(liste: Liste) -> str:
    titre = _titre(liste)
    alertes = "".join(
        _li(r, f"<strong>{_e(texte)}</strong> ({_e(' ; '.join(pages))})<br>")
        for texte, r, pages in liste.alertes
    )
    tete = (
        f"<h2>À voir d'abord : rétractations et mises en garde</h2><ul>{alertes}</ul>"
        if alertes
        else "<p>Aucune rétractation ni mise en garde repérée sur la période.</p>"
    )
    sections = "\n".join(_section_html(s) for s in liste.sections)
    return (
        '<!DOCTYPE html>\n<html lang="fr"><head><meta charset="utf-8">'
        '<meta name="robots" content="noindex, nofollow">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_e(titre)}</title>"
        "<style>body{font-family:sans-serif;max-width:50rem;margin:1rem auto;padding:0 1rem;"
        "line-height:1.5}li{margin-bottom:.8rem}</style></head><body>\n"
        f"<h1>{_e(titre)}</h1>\n<p><strong>{_e(AVERTISSEMENT)}</strong></p>\n"
        f"{tete}\n{sections}\n</body></html>\n"
    )


# --- Markdown ----------------------------------------------------------------


def _ligne_md(r: Retenu, avant: str = "") -> str:
    a = r.article
    doi = (
        f" [DOI]({lien_doi(a.doi).replace('(', '%28').replace(')', '%29')})"
        if a.doi
        else ""
    )
    return (
        f"- {avant}[{_m(a.titre)}]({lien_pubmed(a.pmid)})  \n"
        f"  {_m(_details(r))}{doi}  \n  {_m(_raison(r))}"
    )


def _section_md(s: Section) -> str:
    lignes = [f"## {_m(s.page.titre)}", "", f"`{s.page.chemin}`", ""]
    if s.erreur:
        lignes += [f"**PubMed n'a pas répondu : {_m(s.erreur)}**", ""]
    lignes += [_ligne_md(r) for r in s.retenus[:PAR_PAGE]]
    if len(s.retenus) > PAR_PAGE:
        lignes += ["", f"{len(s.retenus) - PAR_PAGE} autres dans la liste HTML."]
    if not s.retenus and not s.erreur:
        lignes.append("Aucun article propre à cette page.")
    return "\n".join(lignes) + "\n"


def markdown(liste: Liste) -> str:
    titre = _titre(liste)
    alertes = [
        _ligne_md(r, f"**{_m(texte)}** ({_m(' ; '.join(pages))}) ")
        for texte, r, pages in liste.alertes
    ]
    tete = ["## À voir d'abord : rétractations et mises en garde", "", *alertes]
    if not alertes:
        tete = ["Aucune rétractation ni mise en garde repérée sur la période."]
    sections = [_section_md(s) for s in liste.sections]
    return "\n".join(
        [f"# {_m(titre)}", "", f"**{AVERTISSEMENT}**", "", *tete, "", *sections]
    )
