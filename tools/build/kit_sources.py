"""Read from a page of the site the sentences a document of the kit prints.

The kit (data/kit.yml, tools/build/make_kit.py) never types a sentence about a medicine:
it takes the items of a box of the page (`::: {.a-retenir}`) or of the list under one of
its headings. A page that changes changes its document at the next build; a page that
loses the box, or gains a mark "[à compléter…]" in it, stops the build.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

NBSP = " "
_EN_TETE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_PUCE = re.compile(r"^[-*] +(.*)$")
# An indented line that opens a list of its own, whatever its sign: a sub-item.
_SOUS_PUCE = re.compile(r"^(?:[-*+]|\d+[.)]) +")
_TITRE = re.compile(r"^#{2,6} +(.*?)(?: *\{[^}]*\})? *$")
_LIEN = re.compile(r"\[([^\]\[]+)\]\([^)]*\)")
_CROCHETS = re.compile(r"\[\[([^\]]+)\]\]\{\.crochets\}")
_GRAS = re.compile(r"\*\*(.+?)\*\*")
_EXPOSANT = re.compile(r"\^([^\s^]+)\^")
# What is left of Markdown once links, bold and superscripts are read: a sign of markup, an
# HTML tag, an entity, or words between underscores (one for italics, two for bold). "< 30",
# "A & B" and "mon_nom" are prose.
_BALISAGE = re.compile(r"[*`^~\\{}]|<[A-Za-z/!]|&#?\w+;|__|(?<!\w)_[^_\s](?:[^_]*[^_\s])?_(?!\w)")
# French spacing: the sign stays on the line of its word, a number in one piece.
_AVANT_SIGNE = re.compile(r" ([?!;:»%])")
_DANS_NOMBRE = re.compile(r"(?<=\d) (?=\d)")
# Words that point elsewhere on the web page: on paper they point nowhere.
_RENVOI = re.compile(r"\b(plus bas|plus haut|ci-dessous|ci-dessus|ci-après|ci-contre)\b", re.IGNORECASE)


class SourceKit(ValueError):
    """A page does not give what the kit asks of it."""


def lire(page: Path) -> tuple[dict, str]:
    """The front matter and the body of a page."""
    texte = page.read_text(encoding="utf-8").replace("\r\n", "\n")
    en_tete = _EN_TETE.match(texte)
    if not en_tete:
        raise SourceKit(f"{page.name} : en-tête introuvable")
    return yaml.safe_load(en_tete.group(1)) or {}, texte[en_tete.end() :]


def _puces(lignes: list[str], entier: bool) -> list[str]:
    """The items of the first list in these lines, spaced out or not.

    A line that follows an item continues it; after a blank line it must be indented to do
    so. The list ends at the first other paragraph. With `entier` the lines are a box,
    which must hold that list and nothing else: a sentence before or after it would be
    lost on paper without a word, so it is refused. A sub-item is refused everywhere: the
    printed documents have one level of items.
    """
    puces: list[str] = []
    apres_vide = False
    for ligne in lignes:
        nu = ligne.strip()
        if not nu:
            apres_vide = True
            continue
        indente = ligne[0] in " \t"
        puce = _PUCE.match(nu)
        if indente and puces and _SOUS_PUCE.match(nu):
            raise SourceKit(f"sous-puce, que le document imprimé ne sait pas rendre : {nu!r}")
        if puce:
            puces.append(puce.group(1).strip())
        elif puces and (indente or not apres_vide) and not nu.startswith(":::"):
            puces[-1] += " " + nu
        elif entier:
            raise SourceKit(f"texte hors de sa liste, que le document imprimé perdrait : {nu!r}")
        elif puces:
            break
        apres_vide = False
    return puces


def puces_du_bloc(corps: str, classe: str) -> list[str]:
    """The items of the box `::: {.classe}` of the page."""
    lignes = corps.split("\n")
    ouverture = re.compile(r"^:::+ *\{[^}]*\." + re.escape(classe) + r"[ }]")
    for numero, ligne in enumerate(lignes):
        if ouverture.match(ligne):
            fin = next(
                (i for i in range(numero + 1, len(lignes)) if lignes[i].startswith(":::")),
                len(lignes),
            )
            return _puces(lignes[numero + 1 : fin], entier=True)
    return []


def puces_de_la_section(corps: str, titre: str) -> list[str]:
    """The items of the first list under the heading `titre`, before the next heading."""
    lignes = corps.split("\n")
    for numero, ligne in enumerate(lignes):
        trouve = _TITRE.match(ligne)
        if trouve and trouve.group(1).strip() == titre:
            fin = next(
                (i for i in range(numero + 1, len(lignes)) if _TITRE.match(lignes[i])),
                len(lignes),
            )
            return _puces(lignes[numero + 1 : fin], entier=False)
    return []


def typographie(texte: str) -> str:
    """No line break before ? ! ; : » or after «, nor inside a number (a phone, 39 89)."""
    texte = _AVANT_SIGNE.sub(NBSP + r"\1", texte).replace("« ", "«" + NBSP)
    return _DANS_NOMBRE.sub(NBSP, texte)


def _exposants(texte: str, gras: bool) -> list[dict]:
    """A run of text as pieces, those written `^so^` marked as superscripts."""
    morceaux: list[dict] = []
    position = 0
    for exposant in _EXPOSANT.finditer(texte):
        morceaux.append({"texte": texte[position : exposant.start()], "gras": gras})
        morceaux.append({"texte": exposant.group(1), "gras": gras, "exposant": True})
        position = exposant.end()
    morceaux.append({"texte": texte[position:], "gras": gras})
    return morceaux


def en_clair(markdown: str) -> list[dict]:
    """A sentence of a page as pieces of plain text, each bold or not, superscript or not.

    Links keep their words. A mark "[à compléter…]", or any other bracket, is refused:
    an unfinished sentence is not printed. So is a sentence that sends the reader "plus
    bas" or "ci-dessous": the page must say it in words that also hold on paper. So is
    any other markup (italics, code, an entity, an escape, an attribute, HTML): it would
    be printed as its signs.
    """
    renvoi = _RENVOI.search(markdown)
    if renvoi:
        raise SourceKit(f"renvoi à la page (« {renvoi.group(0)} ») dans une phrase imprimée : {markdown!r}")
    texte = _CROCHETS.sub(lambda m: "⟦" + m.group(1) + "⟧", markdown)
    texte = _LIEN.sub(r"\1", texte)
    if "[" in texte or "]" in texte:
        raise SourceKit(f"phrase à compléter ou crochet inattendu : {markdown!r}")
    texte = texte.replace("⟦", "[").replace("⟧", "]")
    morceaux: list[dict] = []
    position = 0
    for gras in _GRAS.finditer(texte):
        morceaux += _exposants(texte[position : gras.start()], gras=False)
        morceaux += _exposants(gras.group(1), gras=True)
        position = gras.end()
    morceaux += _exposants(texte[position:], gras=False)
    if any(_BALISAGE.search(m["texte"]) for m in morceaux):
        raise SourceKit(f"mise en forme non prise en charge : {markdown!r}")
    return [{**m, "texte": typographie(m["texte"])} for m in morceaux if m["texte"]]


def puces(racine: Path, demande: dict, page_par_defaut: str) -> tuple[str, list[list[dict]]]:
    """The page a block of data/kit.yml reads, and its items as pieces of text."""
    page = demande.get("page", page_par_defaut)
    _, corps = lire(racine / page)
    if "bloc" in demande:
        ou, lire_puces, nom = f"encadré .{demande['bloc']}", puces_du_bloc, demande["bloc"]
    elif "section" in demande:
        ou, lire_puces, nom = f"titre « {demande['section']} »", puces_de_la_section, demande["section"]
    else:
        raise SourceKit(f"{page} : ni `bloc` ni `section` dans data/kit.yml")
    debut = demande.get("commence_par")
    try:
        brutes = lire_puces(corps, nom)
        if debut:
            brutes = [p for p in brutes if p.lstrip("*").startswith(debut)]
        if not brutes:
            raise SourceKit(f"{page} : aucune puce sous {ou}" + (f" qui commence par « {debut} »" if debut else ""))
        return page, [en_clair(p) for p in brutes]
    except SourceKit as erreur:
        if str(erreur).startswith(f"{page} : "):
            raise
        raise SourceKit(f"{page}, {ou} : {erreur}") from erreur
