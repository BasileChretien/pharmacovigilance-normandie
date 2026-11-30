"""Phone numbers and email addresses written in a text.

Shared by liens_postprocess.py, which links them, and tools/checks/check_liens.py, which
reports those left without a link. The two do not read a text the same way:

- to link (`long_numbers`, `called_numbers`, `emails`), only the usual wordings count, so that
  a date or a dose never dials the emergency services: a full number in its usual form, an
  address that stands alone, a short number right after "appelez le", "appeler le" or "call";
- to report (`doubtful_numbers`, `doubtful_emails`), anything that looks like one counts. A
  false alarm costs the writer a change of words, or a link made by hand.

The text of a block is read as a whole. BREAK stands for a line break or the edge of a note
mark, so that "02 41 48 21 21" and its note "1" are not one number.
"""

from __future__ import annotations

import re

Span = tuple[int, int]
BREAK = "\0"

SPACE = r"(?:[ \t\r\n\u00a0\u202f]|&nbsp;|&#160;|&#xa0;)"
_S, _S0 = rf"{SPACE}+", rf"{SPACE}*"

# ---------- To link ----------

_PAIRS = rf"(?:{SPACE}\d\d){{4}}|(?:\.\d\d){{4}}"
_LONG = re.compile(
    rf"(?<![\w/.,+=@-])(?:0[1-9](?:{_PAIRS})"
    rf"|0{SPACE}?[89]\d\d{SPACE}(?:\d{{3}}{SPACE}\d{{3}}|\d\d{SPACE}\d\d{SPACE}\d\d)"
    rf"|\+33{SPACE}(?:\(0\){SPACE}?)?[1-9](?:{_PAIRS}))(?!\w)(?!(?:{SPACE}|[.,/-])\d)"
)
_SHORT = rf"(?:15|17|18|112|114|115|119|116{SPACE}?117|3\d{{3}}|3\d{SPACE}\d\d)(?!\w)"
_NUMBER = re.compile(_SHORT)
_LEAD = re.compile(rf"(?<!\w)(?:appele[rz]{_S}le|call){_S}", re.IGNORECASE)
# From one number to the next: "(SAMU) ou le", ", le".
_AND = re.compile(
    rf"(?:{_S0}\([^()]*\))?(?:{_S0},|{_S}(?:ou|et|or|and)){_S}(?:le{_S})?",
    re.IGNORECASE,
)
# After the last one: the end, a mark, or "si". Anything else (a month, a unit, "du mois",
# "patients", "ou lundi"…) may make it a date, a dose, a count.
_AFTER = re.compile(
    rf"(?!{_S0}[.,/:-]?{_S0}\d)(?={_S0}(?:$|{BREAK}|[.,;:!?)(»”\"…]|(?:si|if)\b))",
    re.IGNORECASE,
)
_EMAIL = re.compile(
    rf"(?:(?<![^\s\u00a0\u202f(«{BREAK}])|(?<=&nbsp;))[A-Za-z0-9._+-]{{1,64}}@(?:[A-Za-z0-9-]{{1,63}}\.)+[A-Za-z]{{2,}}"
    r"(?![\w@/-])(?!\.\w)"
)
# A country code before the number: it is not a French number as written.
_COUNTRY = re.compile(rf"(?:\+|00)\d{{1,3}}{_S0}(?:\(\d\){_S0})?$")
# Overseas departments and collectivities: their own country codes.
_OVERSEAS = {
    "0262": "262", "0263": "262", "0269": "262", "0639": "262", "0692": "262", "0693": "262",
    "0590": "590", "0690": "590", "0691": "590", "0594": "594", "0694": "594",
    "0596": "596", "0696": "596", "0697": "596", "0508": "508",
}  # fmt: skip

# ---------- To report ----------

_ANY_LONG = re.compile(
    rf"(?<![\w/.,=-])(?:(?:\+|00)33{SPACE}?(?:\(0\))?{SPACE}?0?[1-9]|0{SPACE}?[1-9])(?:(?:{SPACE}|[.-])?\d){{8}}(?!\d)"
)
_FOREIGN = re.compile(rf"(?:\+|00)(?!33)\d{{1,3}}{_S0}(?:\(\d\){_S0})?$")
_ISBN = re.compile(rf"ISBN{_S0}:?{_S0}$", re.IGNORECASE)
_ANY_EMAIL = re.compile(
    rf"[^\s\u00a0\u202f<>()«»\"',;:/&{BREAK}]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{{2,}}"
)
# 112, 3114, 3237, 39 89 are reported anywhere; the other short numbers in a text, or a table
# row, about calling or an emergency.
_ANYWHERE = re.compile(rf"(?<!\w)(?:112|3114|3237|39{SPACE}89)(?!\w)")
_ABOUT_CALLING = re.compile(
    r"\b(?:appel\w*|téléphon\w*|compos(?:ez|er)|contact(?:ez|er)|joindre|joignable\w*|faites|samu|pompiers?|police"
    r"|secours|urgen\w+|numéros?|call\w*|dial|phone|ring|emergency|number)\b",
    re.IGNORECASE,
)
# A date, a dose, a count, a page: what comes before or after the figure says so.
_NOT_BEFORE = re.compile(
    r"(?:[\d][.,/;:–-]|\d[\s\u00a0\u202f]|\bp\.\s?|\bpages?\s|\bpages?\s[\d\s,et]+|[;–-])$",
    re.IGNORECASE,
)
_NOT_AFTER = re.compile(
    r"[.,/:–-]\d|-\w|\.\w|[\s\u00a0\u202f]*(?:%|°|€|à\s\d|et\s\d+\b(?=[^,]*pages)"
    r"|(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre"
    r"|janv|févr|avr|juil|sept|oct|nov|déc"
    r"|january|february|march|april|may|june|july|august|september|october|november|december)\b"
    r"|(?:du|de\schaque)\smois\b"
    r"|(?:mg|µg|g|kg|ml|cl|l|mmol|kcal|unités?|gouttes?|comprimés?|gélules?|doses?|prises?|ans?|mois|semaines?|jours?(?!\set\snuit)"
    r"|heures?|h|min|minutes?|secondes?|cas|fois|pages?|patients?|personnes?|enfants?|adultes?|femmes?|hommes?"
    r"|essais?|études?|articles?|médicaments?|substances?|pays|centres?|fiches?|départements?|communes?"
    r"|years?|days?|months?|weeks?|hours?|rue|avenue|boulevard|place|quai|e|er)\b)",
    re.IGNORECASE,
)


def phone_href(number: str) -> str:
    """tel: address of a number: international form for a full one, digits for a short one."""
    digits = re.sub(r"\D", "", re.sub(SPACE, "", number).replace("(0)", ""))
    if len(digits) <= 6:
        return f"tel:{digits}"
    national = "0" + re.sub(r"^(?:0033|33|0)", "", digits)
    return f"tel:+{_OVERSEAS.get(national[:4], '33')}{national[1:]}"


def emails(text: str) -> list[Span]:
    """Where `text` has an email address that stands alone."""
    return [m.span() for m in _EMAIL.finditer(text)]


def long_numbers(text: str) -> list[Span]:
    """Where `text` has a full French phone number in its usual form."""
    return [
        m.span()
        for m in _LONG.finditer(text)
        if not _COUNTRY.search(text, 0, m.start())
    ]


def called_numbers(text: str) -> list[Span]:
    """Where `text` says to call a short number: all the numbers of the phrase, or none."""
    found: list[Span] = []
    for lead in _LEAD.finditer(text):
        spans: list[Span] = []
        at = lead.end()
        while number := _NUMBER.match(text, at):
            spans.append(number.span())
            at = number.end()
            link = _AND.match(text, at)
            if not link or not text[link.end() : link.end() + 1].isdigit():
                break
            at = link.end()
        else:
            spans = []  # "le 15 ou le 2 mars": no call at all
        if spans and _AFTER.match(text, spans[-1][1]):
            found += spans
    return found


def doubtful_emails(text: str) -> list[Span]:
    return [m.span() for m in _ANY_EMAIL.finditer(text)]


def _any_long(text: str) -> list[Span]:
    return [
        m.span()
        for m in _ANY_LONG.finditer(text)
        if not _ISBN.search(text, 0, m.start())
        and not _FOREIGN.search(text, 0, m.start())
    ]


def doubtful_numbers(text: str, row: str = "") -> list[Span]:
    """Where `text` (a block of a rendered page, in the table row `row`) may name a number to call."""
    spans = set(long_numbers(text)) | set(_any_long(text)) | set(called_numbers(text))
    about_calling = _ABOUT_CALLING.search(f"{row} {text}")
    for pattern in (_ANYWHERE, *([_NUMBER] if about_calling else [])):
        spans |= {
            m.span()
            for m in re.finditer(rf"(?<!\w){pattern.pattern}", text)
            if not _NOT_BEFORE.search(text, 0, m.start())
            and not _NOT_AFTER.match(text, m.end())
        }
    # A short number inside a longer one is not a number.
    return sorted(
        (a, b)
        for a, b in spans
        if not any(c <= a and b <= d and (c, d) != (a, b) for c, d in spans)
    )


def numbers_shown(text: str) -> list[str]:
    """Every phone number, full or short, in the text of a phone link."""
    longs = sorted(set(long_numbers(text)) | set(_any_long(text)))
    found = [text[a:b] for a, b in longs]
    rest = "".join(
        " " if any(a <= i < b for a, b in longs) else char
        for i, char in enumerate(text)
    )
    return found + re.findall(rf"(?<!\w){_SHORT}", rest)
