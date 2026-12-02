"""Build the communication kit: the documents to print of crpv/kit-communication.qmd.

data/kit.yml lists the documents (a poster, a memo, counter cards). For each, this script
gathers what it prints and nothing is typed twice:
- its sentences, read from the pages of the site (kit_sources.py);
- its QR code, made from `site-url` of _quarto.yml and the page it leads to (kit_qr.py);
- the contacts of data/contacts.yml and the colours of assets/theme.scss;
then compiles the Typst template of kit/ into assets/kit/ (gitignored, published with the
site). A document is a proof ("épreuve"), and says so across the page, while the site is
at its prototype address or while a page it reads is not reviewed: the mark goes by
itself at the build that follows. Each document ends with its date, the day it was built,
and a reference computed on what it is built from, its data and its templates: a reader
compares the reference of a printed copy with the one on line, since the date moves at
every build.

Usage: uv run python tools/build/make_kit.py [--sortie DOSSIER] [--format pdf|png] [id ...]
Needs Quarto (its Typst). Run by the Pages build and by the checks before `quarto render`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))

import kit_qr
import kit_sources
from check_contrast import parse_scss_tokens
from liens_postprocess import site_url

ROOT = Path(__file__).resolve().parents[2]
GABARITS = "kit"
SORTIE = Path("assets") / "kit"
POLICES = Path("bulletin") / "_extensions" / "vigiking" / "fonts"
# The site's own drawings, copied beside the templates: its mark on a dark band, its mascot.
IMAGES = (Path("assets") / "img" / "logo-mark-sombre.svg", Path("assets") / "img" / "mascotte.svg")
STATUTS_RELUS = ("relu", "publie")
MOTIF_ADRESSE = "adresse provisoire du site"
MOTIF_PAGE = "page en cours de relecture"


class ErreurKit(RuntimeError):
    """The kit cannot be built; the message says which document and why."""


def documents(racine: Path) -> list[dict]:
    """The documents of data/kit.yml."""
    return yaml.safe_load((racine / "data" / "kit.yml").read_text(encoding="utf-8"))["documents"]


def contacts(racine: Path) -> dict:
    """data/contacts.yml, each number kept in one piece on its line."""
    brut = yaml.safe_load((racine / "data" / "contacts.yml").read_text(encoding="utf-8"))
    centres = [
        {**c, "departements": ", ".join(c["departements"]), "telephone": kit_sources.typographie(c["telephone"])}
        for c in brut["crpv"]
    ]
    urgences = [{**u, "numeros": [kit_sources.typographie(n) for n in u["numeros"]]} for u in brut["urgences"]]
    return {"centres": centres, "urgences": urgences}


def motifs_epreuve(site: str, statuts: dict[str, str]) -> list[str]:
    """Why a document is still a proof; empty when it may be handed out."""
    motifs = [MOTIF_ADRESSE] if kit_qr.est_provisoire(site) else []
    if any(statut not in STATUTS_RELUS for statut in statuts.values()):
        motifs.append(MOTIF_PAGE)
    return motifs


def reference(contenu: dict, gabarits: list[Path]) -> str:
    """Six signs for what a document is built from: all its data but the day, and its templates.

    A change in what is printed always changes them. So may a change that does not show
    (a field of data/contacts.yml no template prints): a needless reprint, never a copy
    wrongly taken for the current one. The files are read as text, so that a checkout
    with other line endings gives the same reference.
    """
    donnees_du_jour = {cle: valeur for cle, valeur in contenu.items() if cle != "edition"}
    empreinte = hashlib.sha256(json.dumps(donnees_du_jour, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for gabarit in gabarits:
        empreinte.update(gabarit.read_text(encoding="utf-8").encode("utf-8"))
    return empreinte.hexdigest()[:6].upper()


def _blocs(racine: Path, document: dict) -> tuple[list[dict], set[str]]:
    """The blocks of a document with their sentences, and the pages they were read from."""
    blocs, pages = [], {document["cible"]}
    for demande in document["blocs"]:
        page, puces = kit_sources.puces(racine, demande, document["cible"])
        pages.add(page)
        blocs.append({"titre": demande.get("titre", ""), "ton": demande.get("ton", ""), "puces": puces})
    return blocs, pages


def donnees(racine: Path, document: dict, config: Path, jour: date) -> dict:
    """Everything the template of a document prints."""
    site = site_url(config)
    couleurs = parse_scss_tokens((racine / "assets" / "theme.scss").read_text(encoding="utf-8"))
    blocs, pages = _blocs(racine, document)
    en_tetes = {page: kit_sources.lire(racine / page)[0] for page in sorted(pages)}
    adresse = kit_qr.adresse_page(site, document["cible"])
    titre_site = yaml.safe_load(config.read_text(encoding="utf-8"))["website"]["title"]
    contenu = {
        "id": document["id"],
        "site": titre_site,
        "titre": kit_sources.typographie(document.get("titre") or en_tetes[document["cible"]]["title"]),
        "invite": document["invite"],
        "adresse": adresse,
        "adresse_lisible": kit_qr.adresse_lisible(adresse),
        "qr": kit_qr.code_qr(adresse, couleurs["pv-ink"], couleurs["pv-paper"]),
        "blocs": blocs,
        **contacts(racine),
        "epreuve": motifs_epreuve(site, {page: e.get("statut", "") for page, e in en_tetes.items()}),
        "edition": jour.strftime("%d/%m/%Y"),
        "couleurs": couleurs,
    }
    gabarits = [racine / GABARITS / "commun.typ", racine / GABARITS / f"{document['gabarit']}.typ"]
    return {**contenu, "reference": reference(contenu, [*gabarits, *(racine / image for image in IMAGES)])}


def _quarto() -> str:
    quarto = shutil.which("quarto")
    if not quarto:
        raise ErreurKit("Quarto est introuvable : il fournit Typst, qui compile les documents du kit.")
    return quarto


def compiler(racine: Path, document: dict, contenu: dict, cible: Path) -> None:
    """Compile one document in a folder of its own, which holds all that Typst may read."""
    with tempfile.TemporaryDirectory(prefix="kit-") as dossier:
        travail = Path(dossier)
        for fichier in [*(racine / GABARITS).glob("*.typ"), *(racine / image for image in IMAGES)]:
            shutil.copy(fichier, travail / fichier.name)
        (travail / "qr.svg").write_text(contenu["qr"], encoding="utf-8")
        sans_qr = {cle: valeur for cle, valeur in contenu.items() if cle != "qr"}
        (travail / "donnees.json").write_text(json.dumps(sans_qr, ensure_ascii=False), encoding="utf-8")
        commande = [
            _quarto(), "typst", "compile", "--root", str(travail), "--font-path", str(racine / POLICES),
            "--ignore-system-fonts", str(travail / f"{document['gabarit']}.typ"), str(cible),
        ]  # fmt: skip
        resultat = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8")
    if resultat.returncode != 0:
        raise ErreurKit(f"{document['id']} : Typst a refusé le document.\n{resultat.stderr.strip()}")


def fabriquer(
    racine: Path = ROOT,
    config: Path | None = None,
    sortie: Path | None = None,
    extension: str = "pdf",
    seulement: tuple[str, ...] = (),
    jour: date | None = None,
) -> dict[str, Path]:
    """Build the documents (all, or those named) and return the file of each.

    As PNG, a file per page: `<name>-{p}.png`, which is how the tests count the pages and
    read the QR code back.
    """
    config = config or racine / "_quarto.yml"
    sortie = sortie or racine / SORTIE
    sortie.mkdir(parents=True, exist_ok=True)
    faits: dict[str, Path] = {}
    for document in documents(racine):
        if seulement and document["id"] not in seulement:
            continue
        try:
            contenu = donnees(racine, document, config, jour or date.today())
        except (kit_sources.SourceKit, KeyError, ValueError) as erreur:
            raise ErreurKit(f"{document['id']} : {erreur}") from erreur
        nom = Path(document["fichier"]).stem
        cible = sortie / (f"{nom}.pdf" if extension == "pdf" else f"{nom}-{{p}}.png")
        compiler(racine, document, contenu, cible)
        faits[document["id"]] = cible
    inconnus = set(seulement) - set(faits)
    if inconnus:
        raise ErreurKit(f"document inconnu de data/kit.yml : {', '.join(sorted(inconnus))}")
    return faits


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(description="Fabrique les documents à imprimer du kit de communication.")
    analyseur.add_argument("documents", nargs="*", help="identifiants de data/kit.yml (tous par défaut)")
    analyseur.add_argument("--sortie", type=Path, help="dossier des fichiers (assets/kit par défaut)")
    analyseur.add_argument("--format", choices=("pdf", "png"), default="pdf")
    options = analyseur.parse_args(argv)
    try:
        faits = fabriquer(sortie=options.sortie, extension=options.format, seulement=tuple(options.documents))
    except ErreurKit as erreur:
        print(f"Kit de communication : {erreur}", file=sys.stderr)
        return 1
    for identifiant, fichier in faits.items():
        print(f"{identifiant} : {fichier}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
