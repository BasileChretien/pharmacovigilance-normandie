"""Phone numbers and email addresses written in a text.

Shared by liens_postprocess.py, which links them, and tools/checks/check_liens.py, which
reports those left without a link. Each has its own rule for short numbers (15, 112, 3114…):

- `called_numbers` (to link) wants to be right: the number must be called directly, as in
  "appelez le 15, le 18 ou le 112" or "SAMU (15)". A date or a dose must never dial the
  emergency services, so anything else is left to the writer;
- `doubtful_numbers` (to report) wants to miss nothing: any short number in a text about
  calling. A false alarm costs the writer a change of words.
"""

from __future__ import annotations

import re

Span = tuple[int, int]

# Between the digits: a space (no-break or narrow included, or written as an entity), a dot
# or a hyphen.
SPACE = r"(?:[ \t\r\n\u00a0\u202f]|&nbsp;|&#160;|&#xa0;)"
_S, _S0 = rf"{SPACE}+", rf"{SPACE}*"
_SEP = rf"(?:{SPACE}|[.-])"
_FIVE_PAIRS = rf"0[1-9](?:{_SEP}\d\d){{4}}"
_LONG = re.compile(
    rf"(?<![\w/.,+=-])(?:{_FIVE_PAIRS}"
    rf"|0{_SEP}?[89]\d\d{_SEP}(?:\d{{3}}{_SEP}\d{{3}}|\d\d{_SEP}\d\d{_SEP}\d\d)"
    rf"|(?:\+|00)33{_SEP}?(?:\(0\){_SEP}?)?[1-9](?:{_SEP}\d\d){{4}})(?!\w)"
    # Another pair of digits: a longer number, unless they are opening hours ("24 h/24").
    rf"(?!{_SEP}\d\d(?!\d)(?!{_S0}(?:h\b|heures?\b)|/))"
)
_FOREIGN = re.compile(rf"\+\d{{1,3}}{_S0}(?:\(\d\){_S0})?$")
# The same without spaces, or in any context: for the check only.
_ANY_LONG = re.compile(rf"(?<![\w/.,+=-])0[1-9](?:{_SEP}?\d\d){{4}}(?!\w)")
_ISBN = re.compile(rf"ISBN{_S0}:?{_S0}$", re.IGNORECASE)
# Overseas departments and collectivities: their own country codes.
_OVERSEAS = {
    "0262": "262", "0263": "262", "0269": "262", "0639": "262", "0692": "262", "0693": "262",
    "0590": "590", "0690": "590", "0691": "590", "0594": "594", "0694": "594",
    "0596": "596", "0696": "596", "0697": "596", "0508": "508",
}  # fmt: skip

_SHORT = rf"(?:15|17|18|112|114|115|119|116{SPACE}?117|3\d{{3}}|3\d{SPACE}\d\d)(?!\w)"
_NUMBER = re.compile(_SHORT)
# What is said just before the first number: "appelez le", "l'appel au", "call", "SAMU (".
_LEAD = re.compile(
    rf"(?<!\w)(?:(?:appele[rz]|appelons|compose[rz]|contacte[rz]|fai(?:tes|re)|joigne[rz]|joindre)"
    rf"{_S}(?:le|au){_S}(?:numéro{_S})?"
    rf"|appels?{_S}au{_S}"
    rf"|(?:call|dial|ring){_S}(?:the{_S})?"
    rf"|SAMU{_S0}(?:\({_S0}|:{_S0}|au{_S}))",
    re.IGNORECASE,
)
# From one number to the next: "(SAMU) ou le", ", le".
_AND = re.compile(
    rf"(?:{_S0}\([^()]*\))?(?:{_S0},(?:{_S}(?:ou|et|or|and|puis))?|{_S}(?:ou|et|or|and|puis))"
    rf"{_S}(?:(?:le|au|the){_S})?",
    re.IGNORECASE,
)
# After the last one: the end, a mark, or a word that goes on with the call. Anything else
# (a month, a unit, "du mois", "patients") makes it a date, a dose, a count…
_AFTER = re.compile(
    rf"(?!{_S0}[.,/:-]?\d)(?={_S0}(?:$|[.,;:!?)(»”\"…]"
    rf"|(?:ou|et|puis|si|en|pour|dès|jour{_S}et|sans|tout|or|and|if|for|at|from|in|straight|immediately"
    rf"|immédiatement|aussitôt|rapidement)(?!\w)))",
    re.IGNORECASE,
)

_EMAIL = re.compile(
    r"(?<![\w.+@-])(?<!&amp;)(?<!//)[A-Za-z0-9._+-]{1,64}@(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,}(?![\w-])"
)

# The check's rule: words about calling, and what is before and after a number to call.
_ABOUT_CALLING = re.compile(
    r"\b(?:appele[rz]|appels?|compose[rz]|contacte[rz]|faites|joindre|samu|pompiers|urgences?|numéro|call|dial|emergency)\b",
    re.IGNORECASE,
)
_CALL_BEFORE = re.compile(
    r"(?:^|[(:,]|\b(?:le|au|du|ou|et|numéro|samu|pompiers|police|call|dial|or|and))\s*$",
    re.IGNORECASE,
)
_NOT_A_CALL = re.compile(
    r"\s*(?:[.,/:-]\s?\d|%|°|€|(?:janv|févr|mars|avr|mai|juin|juil|août|sept|oct|nov|déc|jan|feb|apr|may|june|july|aug|dec)"
    r"\w*\b|(?:du|de\schaque)\smois\b|(?:mg|µg|g|kg|ml|cl|l|ans?|mois|semaines?|heures?|h|min|minutes?|cas|fois|pages?"
    r"|patients?|personnes?|enfants?|essais?|études?|comprimés?|jours?(?!\set\snuit)|years?|days?|months?"
    r"|rue|avenue|boulevard|place|quai|e|er)\b)",
    re.IGNORECASE,
)
# These are hardly ever anything but numbers to call.
_RARE = re.compile(r"(?<![\w.,/-])(?:3114|3237|39[ \u00a0\u202f]89)(?![\w-])(?!\.\w)")


def phone_href(number: str) -> str:
    """tel: address of a number: international form for a full one, digits for a short one."""
    digits = re.sub(r"\D", "", re.sub(SPACE, "", number).replace("(0)", ""))
    if len(digits) <= 6:
        return f"tel:{digits}"
    national = "0" + re.sub(r"^(?:0033|33|0)", "", digits)
    return f"tel:+{_OVERSEAS.get(national[:4], '33')}{national[1:]}"


def emails(text: str) -> list[Span]:
    return [m.span() for m in _EMAIL.finditer(text)]


def long_numbers(text: str) -> list[Span]:
    """Where `text` has a full French phone number, written in groups."""
    return [
        m.span()
        for m in _LONG.finditer(text)
        if not _FOREIGN.search(text, 0, m.start())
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


def doubtful_numbers(text: str, row: str = "") -> list[Span]:
    """Where `text` (a block of a rendered page, in the table row `row`) may name a number to call."""
    spans = set(long_numbers(text)) | set(called_numbers(text))
    spans |= {
        m.span()
        for m in _ANY_LONG.finditer(text)
        if not _ISBN.search(text, 0, m.start())
        and not _FOREIGN.search(text, 0, m.start())
    }
    spans |= {
        m.span() for m in _RARE.finditer(text) if not _NOT_A_CALL.match(text, m.end())
    }
    if _ABOUT_CALLING.search(row + " " + text):
        spans |= {
            m.span()
            for m in _NUMBER.finditer(text)
            if _CALL_BEFORE.search(text, 0, m.start())
            and not _NOT_A_CALL.match(text, m.end())
        }
    # A short number inside a longer one is not a number.
    return sorted(
        (a, b)
        for a, b in spans
        if not any(c <= a and b <= d and (c, d) != (a, b) for c, d in spans)
    )


def numbers_shown(text: str) -> list[str]:
    """Every phone number, full or short, in the text of a phone link."""
    longs = sorted(
        set(long_numbers(text)) | {m.span() for m in _ANY_LONG.finditer(text)}
    )
    found = [text[a:b] for a, b in longs]
    rest = "".join(
        " " if any(a <= i < b for a, b in longs) else char
        for i, char in enumerate(text)
    )
    return found + re.findall(rf"(?<!\w){_SHORT}", rest)
