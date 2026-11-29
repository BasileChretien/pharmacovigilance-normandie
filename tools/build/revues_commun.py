"""What is done to text read from outside before the site shows it.

Shared by tools/build/fetch_revues.py and make_revues_page.py. A title from Crossref or a
feed is untrusted: titre_propre makes it plain text (the page escapes it as well),
doi_valide accepts a strict form of DOI only, lien_doi builds the only kind of link used,
and nature / etat say whether a record is a retraction or correction notice, or an article
retracted since. Standard library only: the build runs it with the runner's python3.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Iterable
from urllib.parse import quote

TITRE_MAX = 400

# A well-formed tag, namespaced or not: <i>, </scp>, <mml:math xmlns="…">. "p<0.05" and
# "x <y and z>" are not tags; whatever is left is escaped by the page.
_TAG = re.compile(
    r"""</?[A-Za-z][\w:.-]*(?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'))*\s*/?>"""
)
# Crossref puts face markup on lines of its own, so the spaces around it are lost: a gap is
# first written as one line break, then dropped or turned into a space.
_RETOUR = re.compile(r"[ \t]*[\r\n]+[ \t\r\n]*")
_AVANT_COLLE = re.compile(r"\n+(?=<sub\b|<sup>\s*[®™©])")
# A hyphen alone between two pieces of markup ("HERON ‐ UK").
_TRAIT_SEUL = re.compile(r"\n+([‐-])\n+")
# No space before closing punctuation or a hyphen that starts a suffix ("COVID ‐19")…
_AVANT_PONCTUATION = re.compile(r"\n+(?=[,.;:!?)\]”’»]|[‐-]\S)")
# …nor after an opening bracket or quote, or a hyphen that ends a prefix ("10‐ CM").
_APRES_OUVRANT = re.compile(r"(?<=[(\[“‘«])\n+|(?<=\S[‐-])\n+")
# Ordinary white space only: the no-break and thin spaces of a title are kept.
_ESPACES = re.compile(r"[ \t\r\n\f\v]+")
_PREFIXE_DOI = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
# The characters of Crossref's own recommended pattern, ASCII only, no "//" nor "..".
_DOI = re.compile(r"10\.[0-9]{4,9}/(?!/)(?:(?!//|\.\.)[a-z0-9._;()/:-]){1,200}")
_DOI_DANS = re.compile(r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]+")


def _sans_markup(texte: str) -> str:
    texte = _AVANT_COLLE.sub("", _RETOUR.sub("\n", texte))
    return _TAG.sub("", texte)


def _sans_invisibles(texte: str) -> str:
    """Control characters and line separators become spaces; format characters
    (bidirectional overrides, zero-width spaces, soft hyphens) go."""
    garde = []
    for c in texte:
        categorie = unicodedata.category(c)
        if categorie in ("Cc", "Zl", "Zp"):
            garde.append("\n" if c == "\n" else " ")
        elif categorie not in ("Cf", "Cs", "Co", "Cn"):
            garde.append(c)
    return "".join(garde)


def titre_propre(brut: object) -> str | None:
    """Plain text of a title, or None when no word is left."""
    if not isinstance(brut, str):
        return None
    texte = _sans_markup(brut)
    # "&amp;amp;" happens; markup may itself be escaped ("&lt;i&gt;").
    for _ in range(3):
        suivant = _TAG.sub("", html.unescape(texte))
        if suivant == texte:
            break
        texte = suivant
    texte = _sans_invisibles(texte)
    texte = _TRAIT_SEUL.sub(r"\1", texte)
    texte = _APRES_OUVRANT.sub("", _AVANT_PONCTUATION.sub("", texte))
    texte = unicodedata.normalize("NFC", _ESPACES.sub(" ", texte)).strip()
    if not any(c.isalpha() for c in texte):
        return None
    if len(texte) > TITRE_MAX:
        texte = texte[:TITRE_MAX].rsplit(" ", 1)[0] + " …"
    return texte


def doi_valide(brut: object) -> str | None:
    """A DOI in lower case without its prefix, or None for anything but a plain DOI."""
    if not isinstance(brut, str):
        return None
    doi = _PREFIXE_DOI.sub("", brut, count=1) if _PREFIXE_DOI.match(brut) else brut
    doi = doi.lower()
    return doi if _DOI.fullmatch(doi) else None


def doi_dans(texte: object) -> str | None:
    """The DOI found in a feed's link, identifier or guid, or None."""
    if not isinstance(texte, str):
        return None
    trouve = _DOI_DANS.search(texte.split("?", 1)[0].split("#", 1)[0])
    return doi_valide(trouve.group(0)) if trouve else None


def lien_doi(doi: str) -> str:
    """The address of a DOI: the only kind of link made from data read outside."""
    if doi_valide(doi) != doi:
        raise ValueError(f"DOI refusé : {doi!r}")
    return "https://doi.org/" + quote(doi, safe="/:;().-_")


_RETRACTATIONS = {"retraction", "withdrawal", "removal"}
_PARTIELLES = {"partial_retraction"}
_RESERVES = {"expression_of_concern"}
# Not a notice about an article's errors: the article itself, in a later state.
_VERSIONS = {"new_version", "new_edition"}
_RETABLI = {"reinstatement"}
# What follows the word in a notice: punctuation or "to". A hyphen joined to the next
# word is not a dash ("Correction-dose insulin").
_PONCTUATION = r"[:.—–]|-(?=\s)|to\b|$"
# In French, "à" and "de l'article" are enough only after a word that always names a
# notice. "Correction à domicile", "Rétractation à distance" are subjects: after these
# words, the title of the article must follow.
_ARTICLE = r"(?:à|de) l['’]article"
_FIN = (
    rf"\s*(?:{_PONCTUATION}|(?:à|{_ARTICLE})\s*[:«“‘\"']"
    rf"|{_ARTICLE}\s+(?:paru|publié|intitulé))"
)
_FIN_RETRACTATION = rf"\s*(?:{_PONCTUATION}|à\s*[:«“‘\"']|{_ARTICLE}\b)"
_FIN_AVIS = rf"\s*(?:{_PONCTUATION}|à\b|de l['’]article\b)"
_TITRE_RETRACTATION = re.compile(
    r"(?:statement of retraction|notice of retraction"
    rf"|retraction(?: note| notice| statement)?){_FIN}"
    rf"|rétractation{_FIN_RETRACTATION}"
    rf"|avis de rétractation{_FIN_AVIS}",
    re.IGNORECASE,
)
_TITRE_RESERVE = re.compile(r"(?:editorial )?expression of concern\b", re.IGNORECASE)
_TITRE_CORRECTION = re.compile(
    r"(?:(?:publisher|author)(?:'s|’s)? )?"
    rf"(?:correction{_FIN}"
    rf"|(?:corrigendum|erratum|errata|addendum|rectificatif){_FIN_AVIS})",
    re.IGNORECASE,
)
_TITRE_RETRACTE = re.compile(
    r"(?:retracted|withdrawn|removed)(?: article| paper)?\s*:"
    r"|[\[(](?:retracted|withdrawn)[\])]",
    re.IGNORECASE,
)


def _types(types: Iterable[object]) -> set[str]:
    return {re.sub(r"[\s-]+", "_", str(t).strip().lower()) for t in types}


def nature(types: Iterable[object], titre: str) -> str | None:
    """What a record is when it is not an article: "retractation",
    "retractation-partielle", "mise-en-garde" (expression of concern) or "correction".
    types: its Crossref "update-to" types; the title decides when there are none (feeds)."""
    vus = _types(types) - _VERSIONS - _RETABLI
    if vus & _RETRACTATIONS:
        return "retractation"
    if vus & _PARTIELLES:
        return "retractation-partielle"
    if _TITRE_RETRACTATION.match(titre):
        return "retractation"
    if vus & _RESERVES or _TITRE_RESERVE.match(titre):
        return "mise-en-garde"
    if vus or _TITRE_CORRECTION.match(titre):
        return "correction"
    return None


def etat(types: Iterable[object], titre: str) -> str | None:
    """What has happened to an article since: "retracte", "retracte-en-partie",
    "a-verifier" (retracted and reinstated, in an order these types do not give),
    "mise-en-garde" or "corrige". types: its Crossref "updated-by" types; some publishers
    only change the title."""
    tous = _types(types)
    vus = tous - _VERSIONS - _RETABLI
    retire = vus & (_RETRACTATIONS | _PARTIELLES) or _TITRE_RETRACTE.match(titre)
    if retire and tous & _RETABLI:
        return "a-verifier"
    if vus & _RETRACTATIONS:
        return "retracte"
    if vus & _PARTIELLES:
        return "retracte-en-partie"
    if retire:
        return "retracte"
    if vus & _RESERVES:
        return "mise-en-garde"
    return "corrige" if vus else None


# Function words that only one of the two languages has.
_MOTS = {
    "fr": set(
        "de du des la le les et une un à au aux chez par pour dans sur en où que quel "
        "quelle est sont avec leur leurs d l qu n s dits".split()
    ),
    "en": set(
        "the of and in with for an to from among by is are using at as after during "
        "between what its their".split()
    ),
}
_MOT = re.compile(r"[^\W\d_]+")


# Signs of French when no function word tells: a no-break space before a colon, or an
# accent. In a word with a capital, the accent may be that of a name (Guillain-Barré,
# Behçet): it counts where the capital says nothing (first word of a sentence, title in
# capitals), if no word of the title is English.
_ACCENT = re.compile(r"[éèêàâçùûîôœ]")
_ESPACE_FR = re.compile(r"\xa0[:?!;»]")
_PREMIER_MOT = re.compile(r"(?:^|[.?!]\s)\W*([^\W\d_]+)")
_ANGLAIS = re.compile(
    r"\b(?:analysis|associated|case (?:report|series)|diseases?|disorders?|drugs?|effects"
    r"|events?|failure|health|induced|injury|outcomes?|related|reviews?|risks?|safety"
    r"|study|studies|surveys?|therapy|treatments?|trials?)\b"
    r"|\w syndromes?\b",
    re.IGNORECASE,
)
_POSSESSIF = re.compile(r"(?<=\w)['’]s\b", re.IGNORECASE)


def langue_titre(titre: str) -> str:
    """ "fr" or "en", from the words of the title: the language Crossref gives is wrong for
    about half the titles of Therapies, and its API does not let one select it."""
    titre = _POSSESSIF.sub("", titre)  # "Cushing's" is not the French "s'"
    mots = _MOT.findall(titre)
    compte = {lg: sum(m.lower() in vus for m in mots) for lg, vus in _MOTS.items()}
    if compte["fr"] != compte["en"]:
        return max(compte, key=lambda lg: compte[lg])
    if _ESPACE_FR.search(titre) or any(_ACCENT.search(m) for m in mots if m.islower()):
        return "fr"
    premiers = mots if titre.isupper() else _PREMIER_MOT.findall(titre)
    accent = any(_ACCENT.search(m.lower()) for m in premiers)
    return "fr" if accent and not _ANGLAIS.search(titre) else "en"
