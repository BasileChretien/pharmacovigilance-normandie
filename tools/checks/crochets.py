"""Bracketed placeholders in the pages' sources, read with the rule of the page-meta filter.

The filter (assets/filters/page-meta.lua) gives a badge to each placeholder such as
"[à compléter : source]" or "[Prénom Nom]" (docs/regles-redaction.md section 6). This module
finds the placeholders the filter cannot reach, which readers could take for real content:
raw HTML, words in a table cell, text given to a shortcode. tests/test_crochets.py runs the
same cases through both.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

# The two lists of the filter, in the same order.
MOTS_A_COMPLETER = (
    "compléter",
    "vérifier",
    "to confirm",
    "à construire",
    "à publier",
    "à préciser",
    "à demander",
    "à valider",
    "draft",
    "à confirmer",
    "mettre en place",
    "à fournir",
    "à remplacer",
    "à rédiger",
    "to be completed",
)
ETIQUETTES_REELLES = (
    "pdf",
    "sic",
    "ndlr",
    "en ligne",
    "en anglais",
    "consulté le",
    "cité le",
)

_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_HTML_BRUT = re.compile(r"^```\s*\{=html\}\s*$(.*?)^```\s*$", re.DOTALL | re.MULTILINE)
_CODE = re.compile(r"^[ \t]*(```+|~~~+).*?^[ \t]*\1[ \t]*$", re.DOTALL | re.MULTILINE)
_CODE_EN_LIGNE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)", re.DOTALL)
_RACCOURCI = re.compile(r"\{\{<.*?>\}\}", re.DOTALL)
_BOITE = re.compile(r"^:{3,}\s*\{[^}]*\}", re.MULTILINE)
_ARGUMENT = re.compile(r'\b(alt|legende|description)="([^"]*)"')
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.DOTALL | re.IGNORECASE)
# Raw HTML: the tag of a block ends a text, a line break is a space, any other tag is a
# joint, neither text (no word goes on past it) nor space.
_BALISE_DE_BLOC = re.compile(
    r"</?(?:address|article|aside|blockquote|caption|dd|details|div|dl|dt|figcaption"
    r"|figure|footer|form|h[1-6]|header|hr|li|main|nav|ol|p|section|summary|table|tbody"
    r"|td|tfoot|th|thead|tr|ul)\b[^>]*>",
    re.IGNORECASE,
)
_SAUT_DE_LIGNE = re.compile(r"<br\b[^>]*>", re.IGNORECASE)
_BALISE = re.compile(r"<[^>]+>")
_JOINT = ""
_MOT = re.compile(r"[^\W_]+")
_DECIMALE = re.compile(r"\d[,.]\d")
_EMPHASE = re.compile(r"\*+")


@dataclass(frozen=True)
class Crochet:
    texte: str  # with its two brackets, without emphasis marks
    avant: str
    apres: str


def a_un_mot_a_completer(texte: str) -> bool:
    bas = texte.lower()
    return any(mot in bas for mot in MOTS_A_COMPLETER)


def _a_un_mot(texte: str) -> bool:
    """Three letters or more and no digit: "ligne", not "IC", "mg" or "CYP2D6"."""
    return any(
        len(mot) >= 3 and not any(c.isdigit() for c in mot)
        for mot in _MOT.findall(texte)
    )


def _est_etiquette_reelle(texte: str) -> bool:
    bas = texte.lower()
    return any(
        bas.startswith(debut) and not bas[len(debut) : len(debut) + 1].isalnum()
        for debut in ETIQUETTES_REELLES
    )


def _est_dans_un_mot(avant: str, apres: str) -> bool:
    """Part of a word or of a chemical name: REMEDI[e]S, 2-[4-(…)phényl]propanoïque."""
    if avant[-1:].isalnum() or apres[:1].isalnum():
        return True
    tiret_avant = avant.endswith("-") and (
        avant[-2:-1].isalnum() or avant[-2:-1] == ")"
    )
    return tiret_avant or (apres.startswith("-") and apres[1:2].isalnum())


def est_a_completer(crochet: Crochet) -> bool:
    """True for a placeholder in the prose of an ordinary page."""
    dedans = crochet.texte[1:-1]
    if a_un_mot_a_completer(dedans):
        return True
    if _est_dans_un_mot(crochet.avant, crochet.apres):
        return False
    if re.fullmatch(r"[Xx]{2,}", dedans):
        return True
    return (
        _a_un_mot(dedans)
        and not _est_etiquette_reelle(dedans)
        and not _DECIMALE.search(dedans)
    )


def _paires(texte: str) -> Iterator[tuple[int, int]]:
    """Start and end of each outermost [ … ]; an unmatched bracket is skipped."""
    debut, fin = 0, len(texte)
    while (p := texte.find("[", debut)) != -1:
        profondeur = 0
        for k in range(p, fin):
            profondeur += {"[": 1, "]": -1}.get(texte[k], 0)
            if profondeur == 0:
                yield p, k + 1
                debut = k + 1
                break
        else:
            debut = p + 1


def trouver(texte: str) -> list[Crochet]:
    """The brackets readers see: not those of links, spans, notes, citations or code."""
    texte = _COMMENT.sub("", texte)
    texte = _CODE_EN_LIGNE.sub("", _CODE.sub("", texte))
    texte = _BOITE.sub("", _RACCOURCI.sub("", texte))
    texte = texte.replace(r"\[", "[").replace(r"\]", "]")
    trouves: list[Crochet] = []
    for bloc in re.split(r"\n\s*\n", texte):
        for debut, fin in _paires(bloc):
            if bloc[debut + 1] in "@^" or bloc[fin : fin + 1] in ("(", "{", "["):
                continue
            texte_lu = " ".join(_EMPHASE.sub("", bloc[debut:fin]).split())
            trouves.append(Crochet(texte_lu, bloc[:debut], bloc[fin:]))
    return trouves


def _trouver_html(corps: str) -> list[Crochet]:
    """The brackets of the raw HTML blocks, where the filter reads nothing."""
    trouves: list[Crochet] = []
    for bloc in _HTML_BRUT.findall(_COMMENT.sub("", corps)):
        for texte in _BALISE_DE_BLOC.split(_SCRIPT.sub("", bloc)):
            texte = _BALISE.sub(_JOINT, _SAUT_DE_LIGNE.sub(" ", texte))
            for debut, fin in _paires(texte):
                texte_lu = " ".join(texte[debut:fin].replace(_JOINT, "").split())
                trouves.append(Crochet(texte_lu, texte[:debut], texte[fin:]))
    return trouves


def _arguments(corps: str) -> str:
    """The text given to shortcodes, which write it into the page themselves."""
    raccourcis = _RACCOURCI.findall(_CODE.sub("", _COMMENT.sub("", corps)))
    return "\n\n".join(v for r in raccourcis for _, v in _ARGUMENT.findall(r))


def sans_badge(corps: str, maquette: bool) -> list[str]:
    """The placeholders of a page's body that would render without their badge."""
    hors_filtre = _trouver_html(corps) + trouver(_arguments(corps))
    trouves = [c.texte for c in hors_filtre if est_a_completer(c)]
    if maquette:
        return trouves
    for crochet in trouver(corps):
        ligne = crochet.avant.rsplit("\n", 1)[-1].lstrip()
        if (
            ligne.startswith("|")
            and est_a_completer(crochet)
            and not a_un_mot_a_completer(crochet.texte)
        ):
            trouves.append(crochet.texte)
    return trouves
