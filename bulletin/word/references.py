"""Number the bracket citations of a Vigiking issue and build its reference list.

Authors type their sources in the text, in square brackets: `[PMID 12345678]`,
`[DOI 10.1136/postgradmedj-2020-138661]`, `[https://doi.org/10.x/y]`, several in one
bracket (`[PMID 1; DOI 10.x/y]`), or `[Réf : free text]` for a source with no identifier.
Each citation becomes a superscript number (`^1^`, `^1,2^`, `^7–10^`), numbered by order
of first appearance, and the list, in Vancouver (NLM) style, is appended as the issue's
last article (before the back cover). Inside a hand-made `::: references` block, a
numbered line that is only a DOI or a PMID is formatted in place; any other citation
bracket there is left as typed and reported.

Metadata come from Crossref (DOI) and PubMed E-utilities (PMID), and are kept in a JSON
cache so that an issue already built can be rebuilt offline. Runs on the Markdown written
by importer.py (brackets escaped as `\\[...\\]`) as well as on hand-written issues.
"""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

AGENT = "vigiking-bulletin/1.0"
DELAI = 10  # seconds
CROSSREF = "https://api.crossref.org/works/"
PUBMED = (
    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    "?db=pubmed&retmode=json&id="
)
NON_TROUVEE = " (référence non trouvée)"
MAX_AUTEURS = 6
MELANGE = (
    "Le texte a déjà des numéros de référence tapés à la main (¹, ^3^ ou une liste "
    "« Références ») en plus des citations entre crochets : les deux numérotations "
    "vont se mélanger. Gardez une seule façon de faire."
)

# How a citation starts ("doit", "doigt", "doive" and "dois-je" don't: French words; "DOIs",
# in capitals, isn't one).
_DEBUT = (
    r"(?:pmid|(?-i:DOIs)|doi(?![tgv]|s(?!\s*:?\s*(?:\[|10\.|<?https?:)))|10\.\d{4,9}/"
    r"|<?https?://(?:dx\.)?doi\.org/"
    r"|<?https?://pubmed\.ncbi\.nlm\.nih\.gov/|r[ée]f\s*[.:])"
)
# A Markdown link: what pandoc makes of Word's hyperlinks, automatic ones included.
_URL = r"[^()\s<>]*(?:\([^()\s<>]*\)[^()\s<>]*)*"
_SUITE = r'(?:\s+"[^"\n]*")?\)(?:\{[^{}\n]*\})?'
_LIEN = rf"\[[^\[\]\n]*\]\(<?{_URL}>?{_SUITE}"
LIEN = re.compile(rf"\[(?P<texte>[^\[\]\n]*)\]\(<?(?P<url>{_URL})>?{_SUITE}")
# A citation bracket, escaped by pandoc (\[...\]) or not; not a link or a span.
CITATION = re.compile(
    rf"\\?\[\s*(?P<corps>{_DEBUT}(?:{_LIEN}|[^\[\]\n])*?)\s*\\?\](?![({{])",
    re.IGNORECASE,
)
# Any bracket that holds a link ("\[PMID [123](https://…)\]").
CROCHET_LIEN = re.compile(
    rf"(?P<o>\\?\[)(?P<corps>(?:{_LIEN}|\\[^\[\]\n]|[^\\\[\]\n])+)(?P<f>\\?\])(?![({{])"
)
DEBUT = re.compile(rf"\s*{_DEBUT}", re.IGNORECASE)
LIBRE = re.compile(r"\s*r[ée]f\s*[.:]", re.IGNORECASE)
PORTE_IDENTIFIANT = re.compile(r"\d{5,9}|10\.\d{4,9}/")
REF_LIBRE = re.compile(r"r[ée]f\s*[.:]\s*(?P<texte>.+)", re.IGNORECASE | re.DOTALL)
SEPARATEUR = re.compile(r"(?i)\s*[;,]\s*(?=(?:pmid|doi|<?https?://|10\.|\d))")
_DOI = r"(10\.\d{4,9}/[^\s>]+)"
IDENTIFIANTS = [
    ("pmid", re.compile(r"pmids?\s*:?\s*(\d{1,9})", re.IGNORECASE)),
    ("doi", re.compile(rf"dois?\s*:?\s*{_DOI}", re.IGNORECASE)),
    (
        "doi",
        re.compile(
            rf"(?:dois?\s*:?\s*)?<?https?://(?:dx\.)?doi\.org/{_DOI}>?", re.IGNORECASE
        ),
    ),
    (
        "pmid",
        re.compile(
            r"(?:pmids?\s*:?\s*)?<?https?://pubmed\.ncbi\.nlm\.nih\.gov/(\d{1,9})/?>?",
            re.IGNORECASE,
        ),
    ),
    ("doi", re.compile(_DOI)),
]
# A bare number after "PMID 123,": a PMID only if it can't be a year or a page.
PMID_NU = re.compile(r"(\d{5,9})")
# "(PMID 123)" or "(PMID 1; PMID 2)", as authors type them: read as a citation bracket.
# (Not DOIs: a DOI may itself hold parentheses.)
PARENTHESES_PMID = re.compile(
    r"\((\s*pmids?\s*:?\s*\d{1,9}(?:\s*[;,]\s*(?:pmids?\s*:?\s*\d{1,9}|\d{5,9}))*\s*)\)",
    re.IGNORECASE,
)
# An identifier typed outside any bracket ("PMID:123", "doi: 10.x/y"): left unnumbered.
NU_PMID = re.compile(r"(?i)\bpmids?\s*:?\s*(\d{4,9})")
NU_DOI = re.compile(r"(?i)\bdois?\s*:?\s*(10\.\d{4,9}/[^\s>)\]]+)")
ECHAPPE = re.compile(r"\\([^A-Za-z0-9\s])")
SPECIAUX = re.compile(r"([\\`*_{}\[\]<>^~$@|#])")
BALISE = re.compile(r"<[^>]+>")
FRONT_MATTER = re.compile(r"\A---\n.*?\n(?:---|\.\.\.)\n", re.DOTALL)
BLOC_REFS = re.compile(r"(?m)^:{3,}\s*(?:references|\{[^}]*\.references\b.*\})\s*$")
FIN_BLOC = re.compile(r"^:{3,}\s*$")
ITEM = re.compile(r"^(\s*\d+\\?\.\s+)(\S.*?)\s*$")
DOS = re.compile(
    r"^(?:\{\{<\s*include\s[^>]*dos\.md\s*>\}\}|#{1,2}\s.*\{[^}]*\.dos\b[^}]*\})\s*$",
    re.MULTILINE,
)
# A reference number typed by hand: not a unit (m², cm^3^) nor a power (10⁹, 2⁵, 10⁻⁹). A
# superscript right after a digit is always read as a power, so a hand-typed number there
# ("en 2020¹", "CYP2D6¹") is not detected.
_PAS_UNITE = r"(?<!\bm)(?<!\dm)(?<!\b[cdkmµ]m)(?<!\d[cdkmµ]m)"
APPEL_MAIN = re.compile(
    rf"(?<![\d^]){_PAS_UNITE}\^\d[\d,\s–-]*\^"
    rf"|(?<![\d⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]){_PAS_UNITE}[⁰¹²³⁴⁵⁶⁷⁸⁹]"
)

Chercher = Callable[[str], dict]


def chercher_web(url: str) -> dict:
    """GET a JSON document; a 404 raises LookupError, a network failure OSError."""
    requete = urllib.request.Request(
        url, headers={"User-Agent": AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(requete, timeout=DELAI) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        if erreur.code == 404:
            raise LookupError(url) from erreur
        raise


# --- Reading the citations ---------------------------------------------------


def _desechapper(texte: str) -> str:
    """Undo pandoc's backslash escapes (\\_ \\* \\[ …)."""
    return ECHAPPE.sub(r"\1", texte)


def echapper(texte: str) -> str:
    """Escape Markdown-special characters so that fetched text renders literally."""
    return SPECIAUX.sub(r"\\\1", texte)


def identifiant(texte: str, pmid_nu: bool = False) -> tuple[str, str] | None:
    """Cache key and identifier as typed, for one PMID or DOI; None otherwise."""
    texte = " ".join(_desechapper(texte).split())
    motifs = IDENTIFIANTS + ([("pmid", PMID_NU)] if pmid_nu else [])
    for genre, motif in motifs:
        if trouve := motif.fullmatch(texte):
            valeur = trouve.group(1)
            if genre == "pmid":
                return f"pmid:{int(valeur)}", texte
            doi = urllib.parse.unquote(valeur).rstrip(".,;")
            return f"doi:{doi.lower()}", texte
    return None


def _texte_du_lien(lien: re.Match[str]) -> str:
    """What a link inside a citation bracket cites: its text, or its address when the
    text holds no identifier ("DOI [lien](https://doi.org/…)")."""
    texte = lien.group("texte")
    return texte if PORTE_IDENTIFIANT.search(texte) else lien.group("url")


def _sans_liens(crochet: re.Match[str]) -> str:
    """A citation bracket with its links undone; a free reference keeps its links, and
    any other bracket is left as it is."""
    corps = crochet.group("corps")
    nu = LIEN.sub(_texte_du_lien, corps)
    if nu == corps or LIBRE.match(nu) or not DEBUT.match(nu):
        return crochet.group(0)
    return crochet.group("o") + nu + crochet.group("f")


def _zones_refs(corps: str) -> list[tuple[int, int]]:
    """(start, end) of each hand-made reference list: what it holds is not a citation."""
    zones, position, debut = [], 0, None
    for ligne in corps.splitlines(keepends=True):
        if debut is None and BLOC_REFS.match(ligne):
            debut = position
        elif debut is not None and FIN_BLOC.match(ligne):
            zones.append((debut, position + len(ligne)))
            debut = None
        position += len(ligne)
    return zones + ([(debut, position)] if debut is not None else [])


def _dans(position: int, zones: list[tuple[int, int]]) -> bool:
    return any(debut <= position < fin for debut, fin in zones)


def _hors_zones(
    motif: re.Pattern[str], par: Callable[[re.Match[str]], str], corps: str
) -> str:
    """Replace the pattern everywhere but in the hand-made reference lists."""
    zones = _zones_refs(corps)
    return motif.sub(lambda m: m.group(0) if _dans(m.start(), zones) else par(m), corps)


def _source_de_l_item(texte: str) -> tuple[str, str] | None:
    """The identifier that makes up a whole list item: typed, linked, or in one citation
    bracket; None for anything else."""
    texte = LIEN.sub(_texte_du_lien, texte)
    if not CITATION.search(texte):
        return identifiant(texte)
    crochet = CITATION.fullmatch(texte)
    sources = (lire_crochet(crochet.group("corps")) or []) if crochet else []
    seule = len(sources) == 1 and not sources[0][0].startswith("ref:")
    return sources[0] if seule else None


def lire_crochet(corps: str) -> list[tuple[str, str]] | None:
    """The (key, as typed) of each source in a bracket; None if it is not understood."""
    libre = REF_LIBRE.fullmatch(corps.strip())
    if libre:
        texte = libre.group("texte").strip()
        return [(f"ref:{' '.join(texte.casefold().split())}", texte)]
    sources = []
    for morceau in SEPARATEUR.split(_desechapper(corps)):
        source = identifiant(morceau, pmid_nu=True)
        if source is None:
            return None
        sources.append(source)
    return sources


def listes_manuelles(
    corps: str, zones: list[tuple[int, int]]
) -> tuple[list[tuple[int, int, str, str, str]], list[str]]:
    """The hand-made reference lists: the numbered lines that are one identifier, to format
    in place, as (start, end, item prefix, key, as typed); and one warning per citation
    bracket of the other lines, which stay as typed."""
    items, alertes = [], []
    for debut, fin in zones:
        position, autres = debut, []
        for ligne in corps[debut:fin].split("\n"):
            item = ITEM.match(ligne)
            source = _source_de_l_item(item.group(2)) if item else None
            if source:
                bout = position + len(ligne)
                items.append((position, bout, item.group(1), *source))
            else:
                autres.append(ligne)
            position += len(ligne) + 1
        reste = CROCHET_LIEN.sub(_sans_liens, "\n".join(autres))
        alertes += [
            _alerte_de_liste(c.group("corps")) for c in CITATION.finditer(reste)
        ]
    return items, alertes


def _alerte_de_liste(corps: str) -> str:
    if lire_crochet(corps) is None:
        return _non_comprise(corps)
    return (
        "Dans une liste de références écrite à la main, la citation "
        f"[{_desechapper(corps)}] n'est pas mise en forme : écrivez une seule référence par "
        "ligne numérotée, par exemple « 1. [PMID 12345678] », ou citez-la dans le texte."
    )


def _non_comprise(corps: str) -> str:
    return (
        f"Citation non comprise : [{_desechapper(corps)}] — "
        "écrivez par exemple [PMID 12345678] ou [DOI 10.xxxx/yyyy]."
    )


# --- Vancouver formatting ----------------------------------------------------


def _nettoyer(texte: object) -> str:
    """Plain text from a fetched field: no HTML/JATS tags, no entities, one space."""
    if isinstance(texte, list):
        texte = texte[0] if texte else ""
    sans_balises = html.unescape(BALISE.sub("", str(texte or "")))
    return " ".join(sans_balises.split())


def initiales(prenoms: str) -> str:
    """NLM initials: 'Jean-Pierre' -> 'JP', 'Fatima R. N.' -> 'FRN'."""
    parties = re.split(r"[\s.\-‐]+", prenoms)
    return "".join(p[0].upper() for p in parties if p and p[0].isalpha())


def pages_nlm(pages: str) -> str:
    """NLM page range: 452-458 -> 452-8, 1201-1210 -> 1201-10."""
    trouve = re.fullmatch(r"([A-Za-z]*)(\d+)\s*[-–]\s*([A-Za-z]*)(\d+)", pages)
    if not trouve:
        return pages
    prefixe, debut, prefixe_fin, fin = trouve.groups()
    if (prefixe_fin and prefixe_fin != prefixe) or len(fin) != len(debut):
        return pages
    commun = 0
    while commun < len(fin) - 1 and debut[commun] == fin[commun]:
        commun += 1
    return f"{prefixe}{debut}-{fin[commun:]}"


def _phrase(texte: str) -> str:
    return texte if texte.endswith((".", "?", "!")) else texte + "."


def vancouver(meta: dict) -> str:
    """One reference, from cleaned fields (auteurs, titre, revue, annee, volume,
    numero, pages, doi); missing fields are left out."""
    auteurs = meta.get("auteurs") or []
    parties = []
    if auteurs:
        noms = auteurs[:MAX_AUTEURS] + (["et al"] if len(auteurs) > MAX_AUTEURS else [])
        parties.append(_phrase(echapper(", ".join(noms))))
    for champ in ("titre", "revue"):
        if meta.get(champ):
            parties.append(_phrase(echapper(meta[champ].rstrip("."))))
    date = echapper(meta.get("annee") or "")
    if meta.get("volume"):
        date += (";" if date else "") + echapper(meta["volume"])
    if meta.get("numero"):
        date += f"({echapper(meta['numero'])})"
    if meta.get("pages"):
        date += ":" + echapper(pages_nlm(meta["pages"]))
    if date:
        parties.append(date + ".")
    if meta.get("doi"):
        parties.append("doi:" + echapper(meta["doi"]))
    return " ".join(parties)


def _annee_crossref(oeuvre: dict) -> str:
    """The print year (Vancouver cites the issue), else the first one known."""
    numero = (oeuvre.get("journal-issue") or {}).get("published-print")
    dates = [oeuvre.get("published-print"), numero]
    for date in dates + [oeuvre.get("issued"), oeuvre.get("published-online")]:
        parties = (date or {}).get("date-parts") or [[None]]
        if parties[0] and parties[0][0]:
            return str(parties[0][0])
    return ""


def _auteur_crossref(auteur: dict) -> str:
    if auteur.get("family"):
        nom = _nettoyer(auteur["family"])
        init = initiales(_nettoyer(auteur.get("given", "")))
        return f"{nom} {init}".strip()
    return _nettoyer(auteur.get("name", ""))


def depuis_crossref(oeuvre: dict) -> dict:
    """Vancouver fields from a Crossref work (the 'message' of /works/{doi})."""
    titre = _nettoyer(oeuvre.get("title"))
    sous_titre = _nettoyer(oeuvre.get("subtitle"))
    if titre and sous_titre:
        titre = f"{titre.rstrip(':')}: {sous_titre}"
    abrege = _nettoyer(oeuvre.get("short-container-title")).replace(".", "")
    return {
        "auteurs": [n for n in map(_auteur_crossref, oeuvre.get("author", [])) if n],
        "titre": titre,
        "revue": abrege or _nettoyer(oeuvre.get("container-title")),
        "annee": _annee_crossref(oeuvre),
        "volume": _nettoyer(oeuvre.get("volume")),
        "numero": _nettoyer(oeuvre.get("issue")),
        "pages": _nettoyer(oeuvre.get("page") or oeuvre.get("article-number")),
        "doi": _nettoyer(oeuvre.get("DOI")),
    }


def depuis_pubmed(resume: dict) -> dict:
    """Vancouver fields from one PubMed esummary record."""
    auteurs = [
        _nettoyer(a.get("name"))
        for a in resume.get("authors", [])
        if a.get("authtype", "Author") in ("Author", "CollectiveName")
    ]
    ids = {i.get("idtype"): i.get("value") for i in resume.get("articleids", [])}
    annee = re.search(r"\d{4}", resume.get("pubdate") or "")
    return {
        "auteurs": [a for a in auteurs if a],
        "titre": _nettoyer(resume.get("title")),
        "revue": _nettoyer(resume.get("source")),
        "annee": annee.group(0) if annee else "",
        "volume": _nettoyer(resume.get("volume")),
        "numero": _nettoyer(resume.get("issue")),
        "pages": _nettoyer(resume.get("pages")),
        "doi": _nettoyer(ids.get("doi")),
    }


# --- Fetching, with the cache ------------------------------------------------


def lire_cache(cache: Path) -> tuple[dict, list[str]]:
    if not cache.is_file():
        return {}, []
    try:
        donnees = json.loads(cache.read_text(encoding="utf-8"))
        if isinstance(donnees, dict):
            return donnees, []
    except (OSError, ValueError):
        pass
    return {}, [
        "Le fichier des références déjà trouvées était illisible ; il est refait."
    ]


def ecrire_cache(cache: Path, entrees: dict) -> None:
    cache.parent.mkdir(parents=True, exist_ok=True)
    contenu = json.dumps(entrees, ensure_ascii=False, indent=1, sort_keys=True)
    cache.write_text(contenu + "\n", encoding="utf-8")


def _entree(meta: dict) -> dict:
    return {"reference": vancouver(meta), "doi": meta.get("doi", "").lower() or None}


def _chercher_pubmed(pmids: list[str], chercher: Chercher) -> dict:
    """Cache entries for the PMIDs found, in one batched call."""
    try:
        reponse = chercher(PUBMED + ",".join(pmids))
    except LookupError:
        return {}
    reponse = reponse.get("result", {}) if isinstance(reponse, dict) else {}
    trouves = {}
    for pmid in pmids:
        resume = reponse.get(pmid)
        if isinstance(resume, dict) and not resume.get("error") and resume.get("title"):
            trouves[f"pmid:{pmid}"] = _entree(depuis_pubmed(resume))
    return trouves


def _chercher_doi(doi: str, chercher: Chercher) -> dict | None:
    try:
        reponse = chercher(CROSSREF + urllib.parse.quote(doi, safe="/"))
    except LookupError:
        return None
    oeuvre = reponse.get("message") if isinstance(reponse, dict) else None
    return _entree(depuis_crossref(oeuvre)) if isinstance(oeuvre, dict) else None


def chercher_tout(
    cles: list[str], connues: dict, chercher: Chercher
) -> tuple[dict, list[str]]:
    """Fetch the keys missing from the cache; return (new entries, keys not checked
    because the network is down)."""
    nouvelles, faites = {}, set()
    manque = [c for c in cles if c not in connues]
    pmids = [c[5:] for c in manque if c.startswith("pmid:")]
    dois = [c[4:] for c in manque if c.startswith("doi:")]
    try:
        if pmids:
            nouvelles.update(_chercher_pubmed(pmids, chercher))
            faites.update(f"pmid:{p}" for p in pmids)
        for doi in dois:
            entree = _chercher_doi(doi, chercher)
            faites.add(f"doi:{doi}")
            if entree:
                nouvelles[f"doi:{doi}"] = entree
    except (OSError, ValueError):
        # Network down (or an unreadable answer): stop asking, keep what came back.
        return nouvelles, [c for c in manque if c not in faites]
    return nouvelles, []


# --- Putting it together -----------------------------------------------------


def exposant(numeros: list[int]) -> str:
    """Markdown superscript: [1, 2] -> ^1,2^ ; [7, 8, 9, 10] -> ^7–10^."""
    tries, groupes = sorted(set(numeros)), []
    for n in tries:
        if groupes and n == groupes[-1][-1] + 1:
            groupes[-1].append(n)
        else:
            groupes.append([n])
    morceaux = [
        f"{g[0]}–{g[-1]}" if len(g) >= 3 else ",".join(map(str, g)) for g in groupes
    ]
    return "^" + ",".join(morceaux) + "^"


def _groupes(
    corps: str, zones: list[tuple[int, int]]
) -> tuple[list[tuple[int, int, list]], list[str]]:
    """Citation brackets side by side, merged: (start, end, sources). Those of the
    hand-made lists (ZONES) are not citations: see listes_manuelles."""
    groupes, avertissements = [], []
    for trouve in CITATION.finditer(corps):
        if _dans(trouve.start(), zones):
            continue
        sources = lire_crochet(trouve.group("corps"))
        if sources is None:
            avertissements.append(_non_comprise(trouve.group("corps")))
            continue
        debut = trouve.start()
        if groupes and not corps[groupes[-1][1] : debut].strip(" \t"):
            groupes[-1] = (groupes[-1][0], trouve.end(), groupes[-1][2] + sources)
        else:
            while debut > 0 and corps[debut - 1] in " \t":
                debut -= 1
            groupes.append((debut, trouve.end(), sources))
    return groupes, avertissements


def _texte_entree(cle: str, tape: str, trouvees: dict) -> str:
    if cle.startswith("ref:"):
        return tape
    entree = trouvees.get(cle)
    return entree["reference"] if entree else echapper(tape) + NON_TROUVEE


def _numeroter(groupes: list, trouvees: dict) -> tuple[list[list[int]], list[str]]:
    """Numbers of each group's sources, and the list entries in order."""
    numeros, liste, par_groupe = {}, [], []
    for _, _, sources in groupes:
        appels = []
        for cle, tape in sources:
            doi = (trouvees.get(cle) or {}).get("doi")
            canonique = f"doi:{doi}" if doi else cle
            if canonique not in numeros:
                liste.append(_texte_entree(cle, tape, trouvees))
                numeros[canonique] = len(liste)
            appels.append(numeros[canonique])
        par_groupe.append(appels)
    return par_groupe, liste


def _ajouter_liste(corps: str, liste: list[str]) -> str:
    """The reference list as the issue's last article, before the back cover."""
    lignes = "\n".join(f"{i}. {texte}" for i, texte in enumerate(liste, 1))
    bloc = f"## Références {{.references-page}}\n\n::: {{.references}}\n{lignes}\n:::\n"
    dos = DOS.search(corps)
    if dos:
        avant = corps[: dos.start()].rstrip("\n")
        return f"{avant}\n\n{bloc}\n{corps[dos.start() :]}"
    return f"{corps.rstrip(chr(10))}\n\n{bloc}"


def _avertir_echecs(cles: dict, trouvees: dict, hors_ligne: list[str]) -> list[str]:
    messages = []
    # A DOI not found by Crossref but given by PubMed for a cited PMID is covered.
    dois = {
        f"doi:{trouvees[c]['doi']}" for c in cles if (trouvees.get(c) or {}).get("doi")
    }
    for cle, tape in cles.items():
        if cle.startswith("ref:") or cle in trouvees or cle in {*hors_ligne, *dois}:
            continue
        quoi = "le numéro" if cle.startswith("pmid:") else "le DOI"
        messages.append(f"Référence introuvable : {tape} — vérifiez {quoi}.")
    if hors_ligne:
        noms = ", ".join(cles[c] for c in hors_ligne)
        verbe = (
            "n'a pas pu être vérifiée"
            if len(hors_ligne) == 1
            else "n'ont pas pu être vérifiées"
        )
        messages.append(f"Pas de connexion internet : {noms} {verbe}.")
    return messages


def _remplacer(
    corps: str, groupes: list, appels: list, manuels: list, trouvees: dict
) -> str:
    modifs = [
        (debut, fin, exposant(numeros))
        for (debut, fin, _), numeros in zip(groupes, appels, strict=True)
    ]
    modifs += [
        (debut, fin, prefixe + _texte_entree(cle, tape, trouvees))
        for debut, fin, prefixe, cle, tape in manuels
    ]
    # From the end, so that each position still refers to the text as it was read.
    for debut, fin, nouveau in sorted(modifs, reverse=True):
        corps = corps[:debut] + nouveau + corps[fin:]
    return corps


def _hors_blocs_refs(corps: str) -> str:
    """The text without its reference lists (hand-made or generated), where identifiers
    are expected outside brackets."""
    lignes, dans_bloc = [], False
    for ligne in corps.splitlines():
        if BLOC_REFS.match(ligne):
            dans_bloc = True
        elif dans_bloc and FIN_BLOC.match(ligne):
            dans_bloc = False
        elif not dans_bloc:
            lignes.append(ligne)
    return "\n".join(lignes)


def non_crochetes(corps: str) -> list[str]:
    """One warning per identifier typed outside a bracket: it stays raw text, unnumbered."""
    sans_liens = LIEN.sub(_texte_du_lien, CITATION.sub(" ", corps))
    hors = _desechapper(_hors_blocs_refs(sans_liens))
    trouves = [(m.group(0), f"PMID {m.group(1)}") for m in NU_PMID.finditer(hors)]
    trouves += [
        (m.group(0).rstrip(".,;:"), f"DOI {m.group(1).rstrip('.,;:')}")
        for m in NU_DOI.finditer(hors)
    ]
    alertes = [
        f"« {tape} » n'est pas entre crochets : écrivez [{forme}] pour que la "
        "référence soit numérotée."
        for tape, forme in trouves
    ]
    return list(dict.fromkeys(alertes))


def resoudre(
    texte: str, cache: Path, chercher: Chercher | None = None
) -> tuple[str, list[str]]:
    """Return (new Markdown text, warnings in plain French)."""
    chercher = chercher or chercher_web
    entete = FRONT_MATTER.match(texte)
    tete, corps = (entete.group(0), texte[entete.end() :]) if entete else ("", texte)
    corps = _hors_zones(CROCHET_LIEN, _sans_liens, corps)
    corps = _hors_zones(PARENTHESES_PMID, lambda m: f"[{m.group(1)}]", corps)
    zones = _zones_refs(corps)
    groupes, avertissements = _groupes(corps, zones)
    manuels, alertes_listes = listes_manuelles(corps, zones)
    avertissements += alertes_listes + non_crochetes(corps)
    if not groupes and not manuels:
        return texte, avertissements
    if groupes and (APPEL_MAIN.search(corps) or BLOC_REFS.search(corps)):
        avertissements.append(MELANGE)
    cles = {c: t for _, _, s in groupes for c, t in s}
    cles.update({c: t for *_, c, t in manuels})
    connues, alerte_cache = lire_cache(cache)
    a_chercher = [c for c in cles if not c.startswith("ref:")]
    nouvelles, hors_ligne = chercher_tout(a_chercher, connues, chercher)
    trouvees = {**connues, **nouvelles}
    if nouvelles:
        ecrire_cache(cache, trouvees)
    appels, liste = _numeroter(groupes, trouvees)
    corps = _remplacer(corps, groupes, appels, manuels, trouvees)
    if liste:
        corps = _ajouter_liste(corps, liste)
    avertissements += alerte_cache + _avertir_echecs(cles, trouvees, hors_ligne)
    return tete + corps, avertissements
