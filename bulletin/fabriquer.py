"""Make a Vigiking issue in one step: from the Word file to the PDF, the web page and the
list of what to check.

Drop the Word file on « Fabriquer le Vigiking.bat » (or run this script with its path);
for an issue written by several authors, drop the folder holding their Word files, or the
files themselves: they are assembled in the order of their names (assembler.py), the cover
file giving the title, the month and the editorial.


1. the month is read from the document's subtitle (« Octobre 2025 », « oct. 2025 »…);
2. the Word file is checked (verifier.py), imported (importer.py), and the references typed
   as a DOI or a PMID are found and numbered (references.py);
3. Quarto makes the PDF and the web page;
4. the checks list what to fix, in the window and in a text file;
5. the PDF, the web page and that list are copied next to the Word file; the PDF opens,
   and a last line says whether the issue can be sent.

Written for people who are not at ease with computers: every failure ends in a plain
French message saying what to do (the technical detail goes to a log next to the Word
file), and a failed build renames the previous PDF so that nobody sends it as new.

A Markdown issue (numeros/AAAA-MM/vigiking-AAAA-MM.qmd) can be given instead: it is
rendered and checked as it is.

Usage: python bulletin/fabriquer.py numero.docx [--mois AAAA-MM] [--sans-liens] [--sans-ouvrir]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

BULLETIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BULLETIN / "word"))

import assembler
import importer
import references
import verifier
from verifier import Alerte

POLICES = BULLETIN / "_extensions" / "vigiking" / "fonts"
CACHE_REFERENCES = BULLETIN / ".cache" / "references.json"
JOURNAL = "Vigiking - journal technique.txt"
# Month names, full and shortened, without accents (« oct. 2025 », « juil. 2025 »).
NOMS_MOIS = {
    "janvier": 1, "janv": 1, "jan": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3,
    "avril": 4, "avr": 4, "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8,
    "septembre": 9, "sept": 9, "sep": 9, "octobre": 10, "oct": 10, "novembre": 11,
    "nov": 11, "decembre": 12, "dec": 12,
}  # fmt: skip
_NOM = "|".join(sorted(NOMS_MOIS, key=len, reverse=True))
# « Juillet-août 2018 »: the first month.
MOIS_EN_LETTRES = re.compile(
    rf"\b({_NOM})\.?(?:\s*[-–/]\s*(?:{_NOM})\.?)?\s+(20\d{{2}})\b"
)
MOIS_ISO = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])\b")
MOIS_EN_CHIFFRES = re.compile(r"\b(0?[1-9]|1[0-2])\s*[/.-]\s*(20\d{2})\b")
# Reference warnings that leave the bulletin wrong (raw text, "non trouvée"): to fix.
A_CORRIGER = ("introuvable", "connexion", "non comprise", "entre crochets")


class Echec(Exception):
    """A step failed: the message says what to do, in plain French."""


@dataclass(frozen=True)
class Resultat:
    rapport: str
    verdict: str
    dossier: Path
    fichiers: list[Path]


def sans_accents(texte: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c)
    )


def lire_mois(texte: str) -> str | None:
    """« Octobre 2025 », « oct. 2025 », « 10/2025 » or « 2025-10 » → "2025-10"."""
    t = sans_accents(texte).lower()
    if trouve := MOIS_ISO.search(t):
        return f"{trouve[1]}-{trouve[2]}"
    if trouve := MOIS_EN_LETTRES.search(t):
        return f"{trouve[2]}-{NOMS_MOIS[trouve[1]]:02d}"
    if trouve := MOIS_EN_CHIFFRES.search(t):
        return f"{trouve[2]}-{int(trouve[1]):02d}"
    return None


def sous_titre(docx: Path) -> str:
    """The Word document's subtitle (style « Sous-titre »), read by pandoc."""
    sortie = subprocess.run(
        [*importer.commande_pandoc(), str(docx), "--from=docx", "--to=markdown", "--standalone"],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    trouve = re.search(r"^subtitle:\s*(.+)$", sortie.stdout, flags=re.MULTILINE)
    return trouve[1].strip().strip("'\"") if trouve else ""


def mois_du_numero(docx: Path, impose: str | None) -> str:
    """The month: given, else from the subtitle, else (no subtitle) from the file name."""
    if impose:
        return impose
    texte = sous_titre(docx)
    if mois := lire_mois(texte):
        return mois
    if texte:
        raise Echec(
            f"Le sous-titre du document dit « {texte} » : le mois n'y est pas reconnu. "
            "Écrivez-le en toutes lettres avec l'année, par exemple « Octobre 2025 », "
            "puis déposez à nouveau le fichier."
        )
    if mois := lire_mois(docx.stem.replace("_", " ")):
        return mois
    raise Echec(
        "Le document n'a pas de sous-titre donnant le mois du numéro. Dans Word, écrivez "
        "le mois sous le titre, au style « Sous-titre » (par exemple « Octobre 2025 »), "
        "puis déposez à nouveau le fichier."
    )


def verifier_entree(source: Path) -> None:
    """The dropped file is a Word document that can be read, or say what to do."""
    nom, extension = source.name, source.suffix.lower()
    if not source.is_file():
        raise Echec(f"Le fichier « {nom} » est introuvable : déposez-le à nouveau.")
    if nom.startswith("~$"):
        raise Echec(
            "C'est un fichier temporaire de Word (son nom commence par ~$) : déposez le "
            "vrai document, celui dont le nom ne commence pas par ~$."
        )
    resave = (
        "Ouvrez-le dans Word, faites Fichier › Enregistrer sous › Document Word (*.docx), "
        "puis déposez ce nouveau fichier."
    )
    if extension == ".doc":
        raise Echec(f"Ce fichier est à l'ancien format de Word (.doc). {resave}")
    if extension == ".pdf":
        raise Echec(
            "C'est un PDF : déposez le fichier Word du numéro (.docx), pas le PDF."
        )
    if extension not in (".docx", ".qmd"):
        raise Echec("Déposez le fichier Word du numéro (.docx).")
    if extension == ".docx" and not zipfile.is_zipfile(source):
        raise Echec(
            f"Ce fichier n'est pas un document Word lisible, ou il est abîmé. {resave}"
        )


def ouvert_dans_word(docx: Path) -> bool:
    """Word keeps a lock file (« ~$ » and the name, its first letters cut) while it is open."""
    nom = docx.name
    return any((docx.parent / f"~${n}").exists() for n in {nom, nom[1:], nom[2:]})


def trouver_references(qmd: Path) -> list[Alerte]:
    """Number the [PMID …] / [DOI …] citations and write the list (references.py)."""
    texte = qmd.read_text(encoding="utf-8")
    nouveau, avertissements = references.resoudre(texte, CACHE_REFERENCES)
    if nouveau != texte:
        qmd.write_text(nouveau, encoding="utf-8")
    return [
        Alerte("corriger" if any(m in a.lower() for m in A_CORRIGER) else "verifier", a)
        for a in avertissements
    ]


OUVERT = (
    "le document est encore ouvert dans Word : si vous l'avez modifié sans l'enregistrer, "
    "ces modifications ne sont pas dans le PDF. Enregistrez-le, puis déposez à nouveau."
)
SANS_ARTICLE = (
    "aucun article (aucun titre au style « Titre 1 ») : est-ce bien le bulletin ? Chaque "
    "article commence par un titre au style « Titre 1 »."
)


def a_des_articles(qmd: Path) -> bool:
    return re.search(r"(?m)^## ", qmd.read_text(encoding="utf-8")) is not None


def preparer_word(docx: Path, mois: str | None) -> tuple[Path, list[Alerte]]:
    """Steps 1-2: check and import the Word file, find its references."""
    print("1/4  Lecture du document Word…")
    alertes = verifier.verifier_docx(docx)
    if ouvert_dans_word(docx):
        alertes.append(Alerte("verifier", OUVERT[0].upper() + OUVERT[1:]))
    qmd = importer.importer(docx, mois_du_numero(docx, mois), remplacer=True)
    if not a_des_articles(qmd):
        raise Echec(f"Ce document ne contient {SANS_ARTICLE}")
    print("2/4  Références (DOI, PMID)…")
    return qmd, alertes + trouver_references(qmd)


def mois_des_fichiers(docxs: list[Path], dossier: Path, impose: str | None) -> str:
    """The month of an issue in several files: the first subtitle filled in (the cover
    file's), else the folder's name (« Vigiking octobre 2025 »), else a file's name."""
    if impose:
        return impose
    for docx in docxs:
        texte = sous_titre(docx)
        if not texte or sans_accents(texte).casefold() == "mois annee":
            continue
        if mois := lire_mois(texte):
            return mois
        raise Echec(
            f"Le sous-titre de « {docx.name} » dit « {texte} » : le mois n'y est pas "
            "reconnu. Écrivez-le en toutes lettres avec l'année (« Octobre 2025 »), puis "
            "déposez à nouveau le dossier."
        )
    for nom in (dossier.name, *(d.stem for d in docxs)):
        if mois := lire_mois(nom.replace("_", " ")):
            return mois
    raise Echec(
        "Aucun fichier ne donne le mois du numéro. Écrivez-le en sous-titre dans le fichier "
        "de couverture (« Octobre 2025 »), ou nommez le dossier « Vigiking octobre 2025 », "
        "puis déposez-le à nouveau."
    )


# Documents an author may send that are not .docx (a dropped folder's PDFs are the
# issue's own output).
AUTRES_FORMATS = {".doc", ".docm", ".odt", ".rtf", ".pages"}
AUTRE_FORMAT = (
    "« {nom} » n'est pas dans le numéro : seuls les fichiers .docx le sont. Ouvrez-le dans "
    "Word, faites Fichier › Enregistrer sous › Document Word (*.docx), retirez l'ancien du "
    "dossier, puis déposez le dossier à nouveau."
)
EDITORIAL_ECARTE = (
    "« {nom} » : son paragraphe au style « Éditorial » n'est pas dans le numéro : "
    "l'éditorial est celui de « {couverture} ». S'il doit paraître, copiez-le dans ce "
    "fichier de couverture."
)
SANS_TITRE = (
    "« {nom} » : du texte est placé avant son premier titre d'article, ou ce titre n'est pas "
    "au style « Titre 1 ». Il paraît pour l'instant sous un titre « [à compléter…] » : "
    "donnez au titre le style « Titre 1 », et placez-le au début."
)
DOUBLE = (
    "{noms} contiennent le même article (« {titre} ») : est-ce deux versions du même "
    "fichier ? Gardez seulement la dernière dans le dossier, puis déposez-le à nouveau."
)
# What an alert about the assembled issue names: an article, or a link or reference.
LIEU_ARTICLE = re.compile(r"^Article « (.+?) »(?: \(page \d+\))? :")
GUILLEMETS = re.compile(r"« ([^«»]+?) »")
CITE = re.compile(r"https?://[^\s»()]+|\b10\.\d{4,9}/[^\s»\]]+|\b\d{5,9}\b")


def _plat(texte: str) -> str:
    """A title as the alerts quote it: no emphasis marks, one line, cut with « … »."""
    return " ".join(re.sub(r"[\\*_]", "", texte).split()).casefold().rstrip("…").strip()


def fichiers_concernes(message: str, numero: assembler.Numero) -> list[str]:
    """The authors' files an alert about the assembled issue is about: the one that holds
    the article it names, the cover file, or those that hold the address or reference it
    quotes."""
    if lieu := LIEU_ARTICLE.match(message):
        cherche, coupe = _plat(lieu.group(1)), lieu.group(1).rstrip().endswith("…")
        titres = [
            (nom, _plat(t.group(1)))
            for nom, texte in numero.origines.items()
            for t in verifier.ARTICLE.finditer(texte)
        ]
        titres += [(n, _plat(assembler.titre_provisoire(n))) for n in numero.sans_titre]
        exacts = [nom for nom, titre in titres if titre == cherche]
        debuts = [nom for nom, titre in titres if coupe and titre.startswith(cherche)]
        return (exacts or debuts)[:1]
    if message.startswith(("Couverture", "Éditorial")) and numero.couverture:
        return [numero.couverture.name]
    if message == references.MELANGE:
        return [
            nom
            for nom, texte in numero.origines.items()
            if references.APPEL_MAIN.search(texte) or references.BLOC_REFS.search(texte)
        ]
    # What it quotes as typed (« PMID:123 »), else the identifiers in it (PMID 123).
    for cites in (
        GUILLEMETS.findall(message),
        [c.rstrip(".,;:") for c in CITE.findall(message)],
    ):
        noms = [
            nom
            for nom, texte in numero.origines.items()
            if any(c in texte for c in cites)
        ]
        if noms:
            return noms
    return []


def nommer_les_fichiers(
    alertes: list[Alerte], numero: assembler.Numero
) -> list[Alerte]:
    """Each alert about the assembled issue starts with the name of the file it is about,
    so that the list can go to the right author."""
    sortie = []
    for a in alertes:
        noms = " ; ".join(f"« {n} »" for n in fichiers_concernes(a.message, numero))
        sortie.append(Alerte(a.niveau, f"{noms} : {a.message}") if noms else a)
    return sortie


def articles_en_double(numero: assembler.Numero) -> list[Alerte]:
    """The same article in two files: most often an author's corrected version put in the
    folder next to the first one, and both would be in the issue."""
    fichiers: dict[str, list[str]] = {}
    titres: dict[str, str] = {}  # as written, for the message
    for nom, texte in numero.origines.items():
        vus = {_plat(t.group(1)): t.group(1) for t in verifier.ARTICLE.finditer(texte)}
        for plat, titre in vus.items():
            fichiers.setdefault(plat, []).append(nom)
            titres.setdefault(plat, re.sub(r"[\\*_]", "", titre))
    doubles = {titres[p]: noms for p, noms in fichiers.items() if len(noms) > 1}
    return [
        Alerte(
            "corriger",
            DOUBLE.format(
                noms=" et ".join(f"« {n} »" for n in noms),
                titre=verifier._extrait(titre, 60),
            ),
        )
        for titre, noms in doubles.items()
    ]


def autres_formats(dossier: Path) -> list[Alerte]:
    """Word files of a dropped folder that are not .docx: they are not in the issue."""
    return [
        Alerte("corriger", AUTRE_FORMAT.format(nom=f.name))
        for f in sorted(dossier.iterdir(), key=assembler.ordre_naturel)
        if f.suffix.lower() in AUTRES_FORMATS and not f.name.startswith("~$")
    ]


def preparer_plusieurs(
    docxs: list[Path], dossier: Path, mois: str | None
) -> tuple[assembler.Numero, list[Alerte]]:
    """Steps 1-2 for an issue in several Word files (one per author, and the cover file):
    each checked under its own name, then assembled in the order of their names."""
    combien = f"des {len(docxs)} documents" if len(docxs) > 1 else "du document"
    print(f"1/4  Lecture {combien} Word…")
    alertes = []
    for docx in docxs:
        verifier_entree(docx)
        for a in verifier.verifier_docx(docx):
            if not a.message.startswith(
                "Le sous-titre manque"
            ):  # one cover file has it
                alertes.append(Alerte(a.niveau, f"« {docx.name} » : {a.message}"))
        if ouvert_dans_word(docx):
            alertes.append(Alerte("verifier", f"« {docx.name} » : {OUVERT}"))
    numero = assembler.assembler(docxs, mois_des_fichiers(docxs, dossier, mois))
    if not any(verifier.ARTICLE.search(t) for t in numero.origines.values()):
        raise Echec(f"Ces fichiers ne contiennent {SANS_ARTICLE}")
    noms = " ; ".join(f"« {d.name} »" for d in docxs)
    alertes.append(Alerte("info", (
        f"Fichiers assemblés, dans cet ordre : {noms}. Pour changer l'ordre des articles, "
        "renommez les fichiers (00, 01, 02…)."
    )))  # fmt: skip
    alertes += articles_en_double(numero)
    alertes += [
        Alerte("corriger", SANS_TITRE.format(nom=nom)) for nom in numero.sans_titre
    ]
    alertes += [
        Alerte(
            "verifier",
            EDITORIAL_ECARTE.format(nom=nom, couverture=numero.couverture.name),
        )
        for nom in numero.editoriaux_ecartes
    ]
    if numero.couverture is None:
        alertes.append(Alerte("corriger", (
            "Aucun fichier ne donne le titre du numéro : ajoutez un fichier de couverture, "
            "fait sur le modèle de couverture, nommé « 00 Couverture », avec le titre du "
            "numéro et son mois en sous-titre."
        )))  # fmt: skip
    print("2/4  Références (DOI, PMID)…")
    return numero, alertes + nommer_les_fichiers(trouver_references(numero.qmd), numero)


def entrees(sources: list[Path]) -> tuple[list[Path], Path]:
    """The files to build and the folder the results go to: a dropped folder (its Word
    files, in the order of their names), several Word files (same order), or one file."""
    if len(sources) == 1 and sources[0].is_dir():
        dossier = sources[0]
        docxs = assembler.fichiers_du_dossier(dossier)
        if not docxs:
            raise Echec(
                f"Le dossier « {dossier.name} » ne contient aucun fichier Word (.docx) : "
                "mettez-y les fichiers des auteurs, puis déposez-le à nouveau."
            )
        return docxs, dossier
    if len(sources) > 1 and any(s.suffix.lower() != ".docx" for s in sources):
        raise Echec(
            "Déposez seulement des fichiers Word (.docx), ou le dossier qui les contient."
        )
    for source in sources:
        verifier_entree(source)
    return sorted(sources, key=assembler.ordre_naturel), sources[0].parent


def rendre(qmd: Path, dossier: Path) -> None:
    """Quarto makes the PDF and the web page; its log goes next to the Word file if it fails."""
    if shutil.which("quarto") is None:
        raise Echec(
            "L'installation n'est pas faite sur cet ordinateur : double-cliquez sur le "
            "fichier Installer, dans le dossier du bulletin, puis recommencez."
        )
    cible = qmd.relative_to(BULLETIN).as_posix()
    sortie = subprocess.run(
        ["quarto", "render", cible], cwd=BULLETIN, capture_output=True,
        text=True, encoding="utf-8", errors="replace", check=False,
    )  # fmt: skip
    if sortie.returncode != 0:
        (dossier / JOURNAL).write_text(
            sortie.stdout + "\n" + sortie.stderr, encoding="utf-8"
        )
        raise Echec(
            f"La mise en page a échoué. Le détail technique est dans « {JOURNAL} », à côté "
            "du fichier Word : envoyez ce fichier à la personne qui gère le bulletin."
        )


def mesures(qmd: Path) -> list[dict]:
    """Each article's text size and overflow, left in the PDF by the template."""
    return requete(qmd, "vigiking-mesure")


def figures(qmd: Path) -> list[dict]:
    """Each figure's printed width and its column's, left in the PDF by the template."""
    return requete(qmd, "vigiking-figure")


def requete(qmd: Path, etiquette: str) -> list[dict]:
    """The values the template left under a label (metadata), read back from the PDF."""
    typ = qmd.with_suffix(".typ")
    if not typ.is_file():
        return []
    sortie = subprocess.run(
        ["quarto", "typst", "eval", f"query(<{etiquette}>).map(it => it.value)",
         "--in", typ.name, "--font-path", str(POLICES)],
        cwd=typ.parent, capture_output=True, check=False,
    )  # fmt: skip
    # Quarto passes Typst's answer on, on stdout or stderr depending on the version.
    for flux in (sortie.stdout, sortie.stderr):
        texte = flux.decode("utf-8", errors="replace").strip()
        if texte.startswith("["):
            try:
                return json.loads(texte.splitlines()[0])
            except json.JSONDecodeError:
                pass
    return []


def sans_doublons(alertes: list[Alerte]) -> list[Alerte]:
    """The Word file and the issue are both checked: one line per finding."""
    return list(dict.fromkeys(alertes))


def verifier_numero(qmd: Path, avec_liens: bool, depuis_word: bool) -> list[Alerte]:
    alertes = verifier.verifier_numero(qmd, textes_alternatifs=not depuis_word)
    mesurees = mesures(qmd)
    if mesurees:
        alertes += verifier.verifier_mesures(mesurees)
        alertes += verifier.verifier_figures(figures(qmd), mesurees, qmd)
    else:
        alertes.append(Alerte("verifier", (
            "La taille du texte des articles n'a pas pu être relue : regardez dans le PDF "
            "que chaque article tient sur sa page."
        )))  # fmt: skip
    if avec_liens:
        alertes += verifier.verifier_liens(
            verifier.liens(qmd.read_text(encoding="utf-8"))
        )
    return alertes


def produits(dossier: Path, stem: str) -> list[Path]:
    """The PDF, the web page and the list, next to the Word file."""
    return [
        dossier / f"{stem}.pdf",
        dossier / f"{stem}.html",
        dossier / f"{stem} - à vérifier.txt",
    ]


def ecarter_anciens(dossier: Path, stem: str) -> str:
    """After a failed build, the previous one's files renamed « … (ancienne version) », so
    that nobody sends them as new; the sentence that says so."""
    restes, renommes = [], 0
    for f in produits(dossier, stem):
        if f.exists():
            try:
                os.replace(f, f.with_name(f"{f.stem} (ancienne version){f.suffix}"))
                renommes += 1
            except OSError:
                restes.append(f.name)
    if restes:
        return f"\n  Attention : « {restes[0]} », encore ouvert, n'est pas à jour : ne l'envoyez pas."
    if renommes:
        return "\n  Les fichiers de la fabrication précédente sont renommés « (ancienne version) » : ne les envoyez pas."
    return ""


def copier_a_cote(qmd: Path, dossier: Path, rapport: str) -> list[Path]:
    """The PDF, the web page (it links the PDF by name) and the list, next to the Word file."""
    sortie = BULLETIN / "_output" / qmd.parent.relative_to(BULLETIN)
    copies = []
    for extension in (".pdf", ".html"):
        source = sortie / qmd.with_suffix(extension).name
        if source.is_file():
            copies.append(Path(shutil.copy2(source, dossier / source.name)))
    liste = dossier / f"{qmd.stem} - à vérifier.txt"
    liste.write_text(rapport + "\n", encoding="utf-8")
    (dossier / JOURNAL).unlink(missing_ok=True)  # the log of an earlier failure
    return [*copies, liste]


def verdict(
    alertes: list[Alerte], pdf: str, liste: str, plusieurs: bool = False
) -> str:
    """The last line: can the issue be sent, and what to do (PLUSIEURS: the issue came
    from several authors' files)."""
    corriger = sum(a.niveau == "corriger" for a in alertes)
    verifier_ = sum(a.niveau == "verifier" for a in alertes)
    if corriger:
        s = "s" * (corriger > 1)
        quoi = (
            f"dans les fichiers Word. Envoyez « {liste} » aux auteurs concernés (chaque "
            "ligne commence par le nom de leur fichier), remplacez leurs fichiers par les "
            "versions corrigées, puis déposez à nouveau le dossier."
            if plusieurs
            else f"dans le fichier Word. Envoyez « {liste} » à l'auteur, puis déposez ici "
            "sa version corrigée."
        )
        return f"✖ À ne pas envoyer encore : {corriger} point{s} à corriger {quoi}"
    if verifier_:
        s = "s" * (verifier_ > 1)
        return (
            f"⚠ Presque prêt : regardez le{s} {verifier_} point{s} à vérifier ; s'il{s} "
            f"vous convien{'nent' if s else 't'}, joignez « {pdf} » au courriel."
        )
    return f"✔ Prêt à envoyer : joignez « {pdf} » au courriel."


def ecarter_apres_echec(
    erreur: BaseException, dossier: Path, stem: str | None
) -> BaseException:
    """The error to raise after a failed build, once the previous build's files are set
    aside; its message says so."""
    note = ecarter_anciens(dossier, stem) if stem else ""
    if isinstance(erreur, (Echec, SystemExit)):
        return type(erreur)(str(erreur) + note)
    if note:  # add_note, which Python 3.10 doesn't have
        erreur.__notes__ = [*getattr(erreur, "__notes__", []), note]
    return erreur


def stem_prevu(
    fichiers: list[Path], dossier: Path, mois: str | None, en_dossier: bool
) -> str | None:
    """The name of the files a build would have made, when its month can be read."""
    try:
        if en_dossier:
            mois = mois_des_fichiers(fichiers, dossier, mois)
        else:
            mois = mois_du_numero(fichiers[0], mois)
    except (Exception, SystemExit):  # noqa: BLE001 — the first error is the one to report
        return None
    return f"vigiking-{mois}"


def _fichier_abime(
    erreur: Echec, source: Path, mois: str | None
) -> tuple[Echec, Path, str | None]:
    """What ecarter_apres_echec needs when the dropped Word file can't be read: the month
    is then only in its name or its folder's. (A PDF or a web page dropped by mistake may
    be the good one: nothing is set aside.)"""
    if not (source.is_file() and source.suffix.lower() == ".docx"):
        return erreur, source.parent, None
    noms = (source.stem.replace("_", " "), source.parent.name.replace("_", " "))
    trouve = mois or next((m for m in map(lire_mois, noms) if m), None)
    return erreur, source.parent, f"vigiking-{trouve}" if trouve else None


def preparer(
    fichiers: list[Path], dossier: Path, mois: str | None, en_dossier: bool
) -> tuple[Path, assembler.Numero | None, list[Alerte]]:
    """Steps 1-2 for Word files; a failure sets the previous build's files aside."""
    try:
        if en_dossier:
            numero, alertes = preparer_plusieurs(fichiers, dossier, mois)
            return numero.qmd, numero, alertes
        qmd, alertes = preparer_word(fichiers[0], mois)
        return qmd, None, alertes
    except (Exception, SystemExit) as erreur:  # noqa: BLE001 — raised again
        stem = stem_prevu(fichiers, dossier, mois, en_dossier)
        raise ecarter_apres_echec(erreur, dossier, stem) from erreur.__cause__


def fabriquer(
    sources: Path | list[Path], mois: str | None, avec_liens: bool
) -> Resultat:
    """Run every step; return the report, the verdict and the files made."""
    sources = [sources] if isinstance(sources, Path) else list(sources)
    try:
        fichiers, dossier = entrees(sources)
    except Echec as erreur:
        raise ecarter_apres_echec(*_fichier_abime(erreur, sources[0], mois)) from None
    depuis_word = fichiers[0].suffix.lower() == ".docx"
    depose = len(sources) == 1 and sources[0].is_dir()
    en_dossier = depose or len(fichiers) > 1
    if depuis_word:
        qmd, numero, alertes = preparer(fichiers, dossier, mois, en_dossier)
        s = "s" * (len(fichiers) > 1)
        origine = (
            f"dossier « {dossier.name} », {len(fichiers)} fichier{s}"
            if en_dossier
            else f"fichier « {fichiers[0].name} »"
        )
    else:
        qmd, numero, alertes = fichiers[0].resolve(), None, []
        dossier, origine = qmd.parent, f"fichier « {qmd.name} »"
    if depose:
        alertes += autres_formats(sources[0])
    try:
        print("3/4  Mise en page du PDF et de la page web (une à deux minutes)…")
        rendre(qmd, dossier)
        print("4/4  Vérifications…")
        nouvelles = verifier_numero(qmd, avec_liens, depuis_word)
        if numero:
            nouvelles = nommer_les_fichiers(nouvelles, numero)
        alertes = sans_doublons(alertes + nouvelles)
    except Exception as erreur:  # noqa: BLE001 — raised again
        stem = qmd.stem if depuis_word else None
        raise ecarter_apres_echec(erreur, dossier, stem) from erreur.__cause__
    quand = dt.datetime.now().strftime("le %d/%m/%Y à %H:%M")
    titre = (
        f"Vigiking {qmd.stem.removeprefix('vigiking-')} : points à vérifier "
        f"({origine}, fabriqué {quand})"
    )
    rapport = verifier.rapport(alertes, titre)
    pdf, _, liste = produits(dossier, qmd.stem)
    fin = verdict(alertes, pdf.name, liste.name, plusieurs=en_dossier)
    return Resultat(rapport, fin, dossier, copier_a_cote(qmd, dossier, rapport))


def message_d_erreur(erreur: BaseException, dossier: Path) -> str:
    """Any failure, in plain French; an unexpected one leaves its detail in a log."""
    if isinstance(erreur, Echec):
        return str(erreur)
    if isinstance(erreur, SystemExit):  # importer.py, verifier.py: « module : message »
        return re.sub(r"^\w+ : ", "", str(erreur))
    notes = "".join(getattr(erreur, "__notes__", []))
    if isinstance(erreur, PermissionError):
        nom = Path(erreur.filename).name if erreur.filename else "un des fichiers"
        return (
            f"Le fichier « {nom} » est ouvert dans un autre programme (lecteur de PDF, "
            f"navigateur, Word). Fermez-le, puis recommencez le dépôt sur l'icône.{notes}"
        )
    journal = dossier / JOURNAL
    try:
        journal.write_text(
            "".join(traceback.format_exception(erreur)), encoding="utf-8"
        )
    except OSError:
        journal = None
    detail = (
        f"Le détail technique est dans « {JOURNAL} », à côté du fichier Word : "
        if journal
        else ""
    )
    return (
        f"Un problème inattendu est survenu ; rien n'est abîmé. {detail}envoyez-le à la "
        f"personne qui gère le bulletin.{notes}"
    )


def afficher(resultat: Resultat, ouvert: bool) -> None:
    print("\n" + resultat.rapport + "\n")
    print(resultat.verdict)
    print(f"\nLes fichiers sont à côté des fichiers Word, dans {resultat.dossier} :")
    roles = {
        ".pdf": "à joindre au courriel",
        ".html": "la page web, à garder",
        ".txt": "la liste à vérifier",
    }
    for f in resultat.fichiers:
        print(f"  • {f.name} ({roles.get(f.suffix, '')})")
    if ouvert:
        print("\nLe PDF vient de s'ouvrir.")
    print("Vous pouvez fermer cette fenêtre.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "source", type=Path, nargs="+",
        help="le numéro : un fichier Word (.docx), plusieurs, le dossier qui les contient, ou un .qmd",
    )  # fmt: skip
    parser.add_argument(
        "--mois", help="le mois AAAA-MM, s'il n'est pas dans le sous-titre"
    )
    parser.add_argument(
        "--sans-liens", action="store_true", help="ne pas vérifier les liens"
    )
    parser.add_argument(
        "--sans-ouvrir", action="store_true", help="ne pas ouvrir le PDF"
    )
    args = parser.parse_args()
    try:
        resultat = fabriquer(args.source, args.mois, not args.sans_liens)
    # Deliberately everything: whoever drops the file gets a French sentence, never a
    # traceback; an unexpected error's detail goes to the log (message_d_erreur).
    except (Exception, SystemExit) as erreur:  # noqa: BLE001
        premier = args.source[0]
        dossier = premier if premier.is_dir() else premier.parent
        print(f"\n✖ {message_d_erreur(erreur, dossier)}")
        print("\nVous pouvez fermer cette fenêtre.")
        return 1
    pdf = next((f for f in resultat.fichiers if f.suffix == ".pdf"), None)
    ouvrir = bool(pdf) and not args.sans_ouvrir and hasattr(os, "startfile")
    if ouvrir:
        os.startfile(pdf)  # Windows: the PDF in the default viewer
    afficher(resultat, ouvrir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
