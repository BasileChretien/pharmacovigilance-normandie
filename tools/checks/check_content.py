"""Check the structure and the plain-language rules of the site's pages.

Rules come from docs/regles-redaction.md (HAS guides on written patient
information, 2008 and 2012, and FALC principles). Patient rules only read the
text inside ::: {.texte-patient} blocks.

Severity follows the page's status: on a draft (statut: brouillon) the writing
findings are warnings; on a reviewed or published page (relu, publie) the
blocking rules become errors. Front-matter problems are always errors.

Usage:
    python tools/checks/check_content.py            # every page
    python tools/checks/check_content.py page.qmd   # some pages
    python tools/checks/check_content.py --strict   # treat drafts as published
Exit code 1 if there is at least one error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

import crochets

ROOT = Path(__file__).resolve().parents[2]
JARGON_FILE = ROOT / "data" / "jargon.yml"
BDPM_FILE = ROOT / "data" / "bdpm-liens.json"  # tools/build/make_bdpm_liens.py
# bulletin/: the Vigiking bulletin, its own Quarto project (bulletin/README.md).
EXCLUDED_DIRS = {"_site", "_templates", "bulletin", "docs", "node_modules", ".quarto", ".venv", "tests", "tools"}

STATUTS = {"brouillon", "relu", "publie"}
STRICT_STATUTS = {"relu", "publie"}
DIT_DEMONSTRATION = ("démonstration", "maquette", "demonstration")
PAGES_QUAND_CONSULTER = ("medicaments/classes/", "medicaments/maux-courants/")
NE_PAS_ARRETER = "ne modifiez pas votre traitement"
FORMULES_CREUSES = (
    "il est important de noter",
    "il convient de noter",
    "il est essentiel de",
    "joue un rôle clé",
    "jouer un rôle clé",
    "dans un monde où",
    "n'hésitez pas à",
    "en effet,",
)
MAX_WORDS = 25
AVG_WORDS = 15
WORDS_PER_HEADING = 150
MAX_A_RETENIR = 3

_OPEN = re.compile(r"^(:{3,})\s*(\{[^}]*\}|[\w-]+)\s*$")
_CLOSE = re.compile(r"^:{3,}\s*$")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_FENCED_CODE = re.compile(r"^\s*(```|~~~).*?^\s*\1\s*$", re.DOTALL | re.MULTILINE)
_SHORTCODE = re.compile(r"\{\{<\s*([\w-]+)(.*?)>\}\}", re.DOTALL)
_KWARG = re.compile(r'([\w-]+)="([^"]*)"')
_BULLET = re.compile(r"^([-*+]|\d+[.)])\s+(.*)$")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[«\"(A-ZÀ-ÖØ-Ý0-9])")
_WORD = re.compile(r"[\wÀ-ÿœŒ'’-]+")
_ACRONYM = re.compile(r"\b[A-ZÀ-Ý]{2,}[0-9]*\b")
_PASSIVE = re.compile(
    r"\b(est|sont|été|était|étaient|sera|seront|soit|soient)\s+(\w+(?:é|ée|és|ées))\b",
    re.IGNORECASE,
)
_PERCENT = re.compile(r"\d\s?%|\bpour\s?cent\b", re.IGNORECASE)
_VOWELS = re.compile(r"[aeiouyàâäéèêëîïôöùûüÿœæ]+", re.IGNORECASE)
_BDPM_CIS = re.compile(r"base-donnees-publique\.medicaments\.gouv\.fr/medicament/(\d{8})")


@dataclass(frozen=True)
class Finding:
    level: str  # "error", "warning" or "info"
    rule: str
    message: str


# --- parsing -----------------------------------------------------------------

def parse_front_matter(text: str) -> tuple[dict, str]:
    """Split a .qmd file into its YAML front matter and its body."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            meta = yaml.safe_load("".join(lines[1:i])) or {}
            return meta, "".join(lines[i + 1 :])
    return {}, text


def extract_divs(body: str, cls: str) -> list[str]:
    """Return the inner text of each outermost fenced div carrying class `cls`."""
    lines = body.splitlines()
    found: list[str] = []
    stack: list[tuple[set[str], int]] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        opening = _OPEN.match(stripped)
        if opening:
            attrs = opening.group(2)
            classes = set(re.findall(r"\.([\w-]+)", attrs)) if attrs.startswith("{") else {attrs}
            stack.append((classes, i))
            continue
        if _CLOSE.match(stripped) and stack:
            classes, start = stack.pop()
            if cls in classes and not any(cls in outer for outer, _ in stack):
                found.append("\n".join(lines[start + 1 : i]))
    return found


def clean_inline(text: str) -> str:
    """Strip inline Markdown: images, links, emphasis, code marks, spans."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\{[^}]*\}", r"\1", text)
    text = re.sub(r"[*_`]", "", text)
    return text.strip()


def _shortcode_text(match: re.Match, keys: tuple[str, ...] = ("alt", "legende")) -> str:
    """A figure is read as its alternative text and its caption (both reach the patient);
    any other shortcode is not prose."""
    if match.group(1) != "figure-svg":
        return ""
    kwargs = dict(_KWARG.findall(match.group(2)))
    return "\n\n".join(kwargs[k] for k in keys if kwargs.get(k))


def strip_markup(text: str, visible_only: bool = False) -> str:
    """Remove comments and code blocks, and replace shortcodes by the text they carry.
    With visible_only, a figure keeps only its caption: its alternative text is read by
    screen readers but takes no room on the page."""
    keys = ("legende",) if visible_only else ("alt", "legende")
    text = _FENCED_CODE.sub("", _COMMENT.sub("", text))
    return _SHORTCODE.sub(lambda m: _shortcode_text(m, keys), text)


def split_sentences(text: str) -> list[str]:
    """Sentences of the prose: headings, tables, comments and div fences are skipped;
    each list item counts as one sentence or more."""
    text = strip_markup(text)
    sentences: list[str] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            sentences.extend(_split_paragraph(" ".join(paragraph)))
            paragraph.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((":::", "#", "|")):
            flush()
            continue
        item = _BULLET.match(line)
        if item:
            flush()
            sentences.extend(_split_paragraph(clean_inline(item.group(2))))
            continue
        paragraph.append(clean_inline(line))
    flush()
    return [s for s in sentences if s]


def _split_paragraph(paragraph: str) -> list[str]:
    return [p.strip() for p in _SENTENCE_END.split(paragraph.strip()) if p.strip()]


def count_words(sentence: str) -> int:
    return sum(1 for token in _WORD.findall(sentence) if re.search(r"[\wÀ-ÿ]", token))


def _syllables(word: str) -> int:
    groups = len(_VOWELS.findall(word))
    if groups > 1 and word.lower().endswith(("e", "es", "ent")) and not word.lower().endswith(("é", "ée", "ées")):
        groups -= 1
    return max(groups, 1)


def kandel_moles(text: str) -> float:
    """Flesch reading ease adapted to French by Kandel and Moles (1958)."""
    sentences = split_sentences(text) or [text]
    words = [w for s in sentences for w in _WORD.findall(s) if re.search(r"[A-Za-zÀ-ÿ]", w)]
    if not words:
        return 0.0
    syllables = sum(_syllables(w) for w in words)
    return 207 - 1.015 * (len(words) / len(sentences)) - 73.6 * (syllables / len(words))


# --- rules -------------------------------------------------------------------

def _is_date(value) -> bool:
    if isinstance(value, (dt.date, dt.datetime)):
        return True
    return isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None


def _present(value) -> bool:
    return value not in (None, "", "null")


def front_matter_rules(meta: dict, path: Path) -> list[Finding]:
    findings: list[Finding] = []
    # Landing pages and institutional pages (legal notice, team…) need no medical source.
    navigation = path.name == "index.qmd" or meta.get("type") in ("navigation", "institutionnel")
    for key in ("title", "description"):
        if not _present(meta.get(key)):
            findings.append(Finding("error", "FM-CHAMP", f"champ « {key} » manquant"))
    # Checked on every page, navigation pages included (crpv/index.qmd has links and no statut).
    liens = meta.get("pour_aller_plus_loin") or []
    for lien in liens if isinstance(liens, list) else [liens]:
        url = str(lien.get("url") or "") if isinstance(lien, dict) else ""
        if not (isinstance(lien, dict) and _present(lien.get("titre")) and url.startswith("https://")):
            findings.append(Finding("error", "FM-LIENS", f"lien « pour aller plus loin » sans titre ou sans URL https : {lien}"))
    findings.extend(maquette_rules(meta))
    if navigation and "statut" not in meta:
        return findings
    statut = str(meta.get("statut", "")).strip()
    if statut not in STATUTS:
        findings.append(Finding("error", "FM-STATUT", f"statut « {statut} » : attendu brouillon, relu ou publie"))
    sources = meta.get("sources") or []
    valid = [s for s in sources if isinstance(s, dict) and _present(s.get("titre")) and _present(s.get("url"))]
    if not navigation and not valid:
        findings.append(Finding("error", "FM-SOURCES", "aucune source avec titre et URL"))
    for s in sources if isinstance(sources, list) else []:
        if isinstance(s, dict) and _present(s.get("consulte_le")) and not _is_date(s.get("consulte_le")):
            findings.append(Finding("error", "FM-DATE", f"date de consultation invalide : {s.get('consulte_le')}"))
    if statut in STRICT_STATUTS and not (_present(meta.get("relu_par")) and _present(meta.get("relu_le"))):
        findings.append(Finding("error", "FM-RELECTURE", "page relue ou publiée sans relu_par et relu_le"))
    for key in ("relu_le", "prochaine_relecture", "mise_a_jour"):
        if _present(meta.get(key)) and not _is_date(meta.get(key)):
            findings.append(Finding("error", "FM-DATE", f"{key} doit être une date AAAA-MM-JJ"))
    return findings


def maquette_rules(meta: dict) -> list[Finding]:
    """maquette: true, for a page that is mostly an example (docs/regles-redaction.md §6)."""
    if meta.get("maquette") is None:
        return []
    if not isinstance(meta["maquette"], bool):
        return [Finding("error", "FM-MAQUETTE", f"maquette : true ou false attendu, pas « {meta['maquette']} »")]
    if not meta["maquette"]:
        return []
    if str(meta.get("statut", "")).strip() in STRICT_STATUTS:
        return [Finding("error", "FM-MAQUETTE", "une page de démonstration ne peut pas être relue ou publiée")]
    vitrine = f"{meta.get('title')} {meta.get('description')}".lower()
    if not any(mot in vitrine for mot in DIT_DEMONSTRATION):
        return [Finding("warning", "FM-MAQUETTE", "le titre ou la description doit dire « démonstration » : les listes ne montrent qu'eux")]
    return []


# A YAML comment needs a space before its #: `true#x` is the word « true#x ».
_IMPRIMER = re.compile(r"^imprimer:[ \t]*(.*?)(?:[ \t]+#.*)?[ \t]*$", re.MULTILINE)


def imprimer_rules(en_tete: str) -> list[Finding]:
    """imprimer: written `true` or `false`, in a front matter or a _metadata.yml.

    One way of writing it, read as written and not as parsed: PyYAML, which the tests
    use, and Pandoc, which the filter uses, do not read every value alike. `yes` is a
    boolean for the first and a word for the second, which then shows no button;
    a quoted "true" is the reverse (docs/regles-redaction.md §1).
    """
    return [
        Finding("error", "FM-IMPRIMER", f"imprimer : true ou false attendu, pas « {valeur} »")
        for valeur in _IMPRIMER.findall(en_tete)
        if valeur not in ("true", "false")
    ]


def placeholder_rules(meta: dict, body: str, level: str) -> list[Finding]:
    """Bracketed placeholders that readers would see without their badge."""
    findings: list[Finding] = []
    for key in ("title", "subtitle", "description"):
        for crochet in crochets.trouver(str(meta.get(key) or "")):
            if crochets.est_a_completer(crochet):
                findings.append(Finding(level, "CROCHETS", f"{key} : « {crochet.texte} » s'affiche sans étiquette dans l'onglet et la recherche"))
    sources = meta.get("sources") or []
    for source in sources if isinstance(sources, list) else []:
        if isinstance(source, dict) and str(source.get("url") or "").startswith("["):
            findings.append(Finding(level, "CROCHETS", f"source du gabarit à remplacer : « {source.get('titre')} »"))
    for texte in crochets.sans_badge(body, maquette=meta.get("maquette") is True):
        findings.append(Finding(level, "CROCHETS", f"« {texte} » n'aura pas d'étiquette « à compléter » (HTML brut, tableau ou raccourci)"))
    return findings


def bdpm_rules(meta: dict, text: str, bdpm: dict) -> list[Finding]:
    """Cited BDPM products must still be marketed; listed substances need an official link."""
    findings: list[Finding] = []
    cites = bdpm.get("cites") or {}
    for cis in dict.fromkeys(_BDPM_CIS.findall(text)):
        statut = cites.get(cis)
        if statut is None:
            findings.append(Finding("warning", "FM-BDPM", f"médicament {cis} pas encore vérifié : lancer tools/build/make_bdpm_liens.py"))
        elif statut.get("etat") != "Commercialisée":
            nom = statut.get("nom") or "?"
            findings.append(Finding("error", "FM-BDPM", f"médicament {cis} ({nom}) : {statut.get('etat')} dans la BDPM du {bdpm.get('mis_a_jour')}"))
    known = bdpm.get("substances") or {}
    listed = meta.get("substances") or []
    for substance in listed if isinstance(listed, list) else [listed]:
        if str(substance) not in known:
            findings.append(Finding("warning", "FM-BDPM", f"substance « {substance} » sans notice officielle : vérifier son nom ou lancer tools/build/make_bdpm_liens.py"))
    return findings


def _first_unexplained(pattern: str, text: str) -> bool:
    """True when the first occurrence of `pattern` is neither followed by ' (' nor inside '( )'."""
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return False
    after = text[match.end() : match.end() + 2]
    before = text[max(0, match.start() - 1) : match.start()]
    return not (after.lstrip().startswith("(") or before == "(")


def patient_rules(patient: str, posix: str, level: str, jargon: dict[str, str]) -> list[Finding]:
    findings: list[Finding] = []
    lower = patient.lower()
    needs_boxes = any(prefix in posix for prefix in PAGES_QUAND_CONSULTER)

    boxes = extract_divs(patient, "a-retenir")
    if not boxes:
        findings.append(Finding(level, "PAT-A-RETENIR", "encadré « À retenir » manquant"))
    for box in boxes:
        points = sum(1 for line in box.splitlines() if _BULLET.match(line.strip()))
        if points > MAX_A_RETENIR:
            findings.append(Finding(level, "PAT-A-RETENIR", f"« À retenir » a {points} points (3 au plus)"))

    if needs_boxes and not extract_divs(patient, "quand-consulter"):
        findings.append(Finding(level, "PAT-QUAND-CONSULTER", "encadré « Quand consulter » manquant"))
    if needs_boxes and NE_PAS_ARRETER not in lower:
        findings.append(Finding(level, "PAT-NE-PAS-ARRETER", "phrase « Ne modifiez pas votre traitement… » absente"))

    sentences = split_sentences(patient)
    counts = [count_words(s) for s in sentences]
    for sentence, n in zip(sentences, counts):
        if n > MAX_WORDS:
            findings.append(Finding(level, "PAT-PHRASE-LONGUE", f"{n} mots : « {sentence[:90]}… »"))
    if counts and sum(counts) / len(counts) > AVG_WORDS:
        findings.append(Finding("warning", "PAT-PHRASE-MOYENNE", f"{sum(counts) / len(counts):.1f} mots par phrase en moyenne (15 visés)"))

    prose = " ".join(sentences)
    if _PERCENT.search(prose):
        findings.append(Finding("warning", "PAT-POURCENTAGE", "pourcentage dans le texte patient : écrire « 1 personne sur 100 »"))

    for term, plain in jargon.items():
        if _first_unexplained(rf"\b{re.escape(term)}s?\b", prose):
            findings.append(Finding(level, "PAT-JARGON", f"« {term} » non expliqué à sa première apparition (proposition : {plain})"))

    for acronym in dict.fromkeys(_ACRONYM.findall(prose)):
        if _first_unexplained(rf"\b{re.escape(acronym)}\b", prose):
            findings.append(Finding(level, "PAT-SIGLE", f"sigle « {acronym} » non développé à sa première apparition"))

    words_since_heading = 0
    for line in strip_markup(patient, visible_only=True).splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            words_since_heading = 0
        elif stripped and not stripped.startswith((":::", "|")):
            words_since_heading += count_words(clean_inline(stripped))
            if words_since_heading > WORDS_PER_HEADING:
                findings.append(Finding("warning", "PAT-INTERTITRES", "plus de 150 mots sans intertitre"))
                break

    passives = _PASSIVE.findall(prose)
    if len(passives) > 2:
        findings.append(Finding("warning", "PAT-PASSIF", f"{len(passives)} tournures passives probables (voix active visée)"))

    for formule in FORMULES_CREUSES:
        if formule in lower:
            findings.append(Finding("warning", "PAT-FORMULE", f"formule à éviter : « {formule} »"))

    if sentences:
        findings.append(Finding("info", "PAT-LISIBILITE", f"indice de lisibilité (Kandel-Moles) : {kandel_moles(prose):.0f}"))
    return findings


def check_text(
    text: str, path: Path, jargon: dict[str, str], strict: bool = False, bdpm: dict | None = None
) -> list[Finding]:
    meta, body = parse_front_matter(text)
    findings = front_matter_rules(meta, path)
    findings.extend(imprimer_rules(text[: len(text) - len(body)]))
    if bdpm is not None:
        findings.extend(bdpm_rules(meta, text, bdpm))
    statut = str(meta.get("statut", "")).strip()
    level = "error" if (strict or statut in STRICT_STATUTS) else "warning"
    findings.extend(placeholder_rules(meta, body, level))
    blocks = extract_divs(body, "texte-patient")
    if blocks:
        findings.extend(patient_rules("\n\n".join(blocks), path.as_posix(), level, jargon))
    return findings


# --- command line ------------------------------------------------------------

def load_jargon() -> dict[str, str]:
    if not JARGON_FILE.exists():
        return {}
    data = yaml.safe_load(JARGON_FILE.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in data.items()}


def load_bdpm() -> dict | None:
    if not BDPM_FILE.exists():
        return None
    return json.loads(BDPM_FILE.read_text(encoding="utf-8"))


def site_pages() -> list[Path]:
    return sorted(
        p for p in ROOT.rglob("*.qmd")
        if not any(part in EXCLUDED_DIRS for part in p.relative_to(ROOT).parts)
    )


def _display(path: Path) -> str:
    """Path relative to the project when the file is inside it, else as given."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--strict", action="store_true", help="appliquer aux brouillons les règles des pages publiées")
    parser.add_argument("--quiet", action="store_true", help="n'afficher que les erreurs")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    jargon = load_jargon()
    bdpm = load_bdpm()
    pages = [p.resolve() for p in args.paths] or site_pages()
    totals = {"error": 0, "warning": 0}
    for page in pages:
        findings = check_text(page.read_text(encoding="utf-8"), page, jargon, strict=args.strict, bdpm=bdpm)
        shown = [f for f in findings if f.level == "error" or (not args.quiet and f.level != "info")]
        for f in findings:
            if f.level in totals:
                totals[f.level] += 1
        if shown:
            print(f"\n{_display(page)}")
            for f in shown:
                print(f"  [{f.level.upper():7}] {f.rule}: {f.message}")
    print(f"\n{len(pages)} pages, {totals['error']} erreurs, {totals['warning']} avertissements.")
    return 1 if totals["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
