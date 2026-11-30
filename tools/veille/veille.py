"""Reading list of recent articles for each page of the site (docs/veille.md).

For each page: a PubMed query built from the site (requetes.py, requetes.yml), the articles
that entered PubMed in the last days, ranked by explained rules (classement.py). Writes one
dated list, in HTML (to open) and Markdown (to paste), for a pharmacologist to read: it
never edits a page.

The list is private and the repository is public: the output folder must be ignored by git,
and the script refuses any other folder of the repository.

Usage: uv run python tools/veille/veille.py [--jours 9] [--pages ipp statines]
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "tools" / "build")]

import classement
import pubmed
import rendu
import requetes

SORTIE = ROOT / "_veille"
REVUES = ROOT / "data" / "revues.json"
# A week, and two days that the previous weekly run saw incomplete: PubMed goes on adding
# articles on the day of the run, and its days end at midnight in America.
JOURS = 9
JOURS_MAX = 92


@dataclass(frozen=True)
class Section:
    page: requetes.Page
    total: int  # articles PubMed found for this page
    retenus: tuple[
        classement.Retenu, ...
    ]  # best first, each article under one page only
    ailleurs: tuple[tuple[str, str], ...]  # (title, page) listed under another page
    ignores: tuple[str, ...]  # words of the query PubMed did not know
    erreur: str | None = None


@dataclass(frozen=True)
class Liste:
    debut: dt.date
    fin: dt.date
    alertes: tuple[tuple[str, classement.Retenu, tuple[str, ...]], ...]
    sections: tuple[Section, ...]
    choix: tuple[str, ...] = ()  # pages asked for, when not all of them


def fichiers(
    fin: dt.date, jours: int, choix: tuple[str, ...], dossier: Path
) -> list[Path]:
    """The HTML and Markdown files of a list: its last day, its length and, for a partial
    run, the pages asked for (readable, and a digest that tells two selections apart), so
    that it does not replace another list of the day."""
    nom = f"veille-{fin.isoformat()}-{jours}j"
    if choix:
        pages = sorted(set(choix))
        mots = [re.sub(r"[^a-z0-9]+", "-", requetes.plier(m)).strip("-") for m in pages]
        lisible = "-".join(filter(None, mots))[:60].strip("-")
        empreinte = hashlib.sha256(json.dumps(pages).encode()).hexdigest()[:8]
        nom = "-".join(filter(None, [nom, lisible, empreinte]))
    return [dossier / f"{nom}{ext}" for ext in (".html", ".md")]


def dossier_prive(dossier: Path, chemins: list[Path] | None = None) -> None:
    """ValueError unless git ignores every file to be written, or the folder is in no git
    repository (this one, another checkout of it, any other). When git cannot tell, the
    folder is refused."""
    dossier = dossier.resolve()
    existant = next((p for p in (dossier, *dossier.parents) if p.is_dir()), None)
    if existant is None:
        raise ValueError(f"{dossier} : dossier introuvable")
    for chemin in chemins or fichiers(dt.date.today(), JOURS, (), dossier):
        # A file git already follows is not ignored, even in an ignored folder.
        vu = subprocess.run(
            ["git", "-C", str(existant), "check-ignore", "-q", str(chemin.resolve())],
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "LC_ALL": "C", "LANGUAGE": "C"},
        )
        hors_depot = vu.returncode == 128 and "not a git repository" in vu.stderr
        if vu.returncode != 0 and not hors_depot:
            raise ValueError(
                f"{chemin} n'est pas ignoré par git (ou git ne peut pas le dire) : la liste "
                f"est privée, le dépôt est public {vu.stderr.strip()}"
            )


def revues_suivies(fichier: Path = REVUES) -> set[str]:
    """ISSN of the journals of the site's feed (PubMed abbreviates their names)."""
    data = json.loads(fichier.read_text(encoding="utf-8"))
    return {r["issn"] for r in data["revues"]}


def _cle(article: pubmed.Article) -> set[str]:
    return {article.pmid} | ({article.doi} if article.doi else set())


def _trier(retenus: list[classement.Retenu]) -> list[classement.Retenu]:
    """Best first, then the latest in PubMed; by PMID so that a run is repeatable."""
    tries = sorted(retenus, key=lambda r: r.article.pmid)
    tries.sort(key=lambda r: r.article.ajoute_le, reverse=True)
    return sorted(tries, key=lambda r: r.points, reverse=True)


def relever(
    pages: list[requetes.Page],
    conf: dict,
    revues: set[str],
    debut: dt.date,
    fin: dt.date,
    appel: Callable[[str, dict[str, str]], dict] = pubmed.appeler,
) -> Liste:
    """Search every page, read each record once, rank, and keep each article once."""
    trouves: list[tuple[requetes.Page, list[str], int, list[str], str | None]] = []
    for page in pages:
        try:
            pmids, total, ignores = pubmed.chercher(page.requete, debut, fin, appel)
            trouves.append((page, pmids, total, ignores, None))
        except pubmed.ErreurPubMed as exc:
            trouves.append((page, [], 0, [], str(exc)))
    if trouves and all(erreur for *_, erreur in trouves):
        raise pubmed.ErreurPubMed(trouves[0][4] or "PubMed n'a pas répondu")
    notices = pubmed.notices([p for _, pmids, *_ in trouves for p in pmids], appel)
    return _assembler(
        trouves, notices, tuple(conf["securite"]["titre"]), revues, debut, fin
    )


def _assembler(trouves, notices, securite, revues, debut, fin) -> Liste:
    # Where each article is ranked best: it is listed there, and named elsewhere.
    meilleurs: dict[str, tuple[int, int]] = {}
    classes: list[list[classement.Retenu]] = []
    identite: dict[str, str] = {}
    for i, (page, pmids, *_reste) in enumerate(trouves):
        retenus = [
            classement.classer(notices[p], page, securite, revues)
            for p in pmids
            if p in notices
        ]
        classes.append(retenus)
        for r in retenus:
            if classement.alerte(r.article):
                continue
            ident = next(
                (identite[c] for c in _cle(r.article) if c in identite), r.article.pmid
            )
            identite.update(dict.fromkeys(_cle(r.article), ident))
            if ident not in meilleurs or r.points > meilleurs[ident][0]:
                meilleurs[ident] = (r.points, i)
    alertes: dict[str, tuple[str, classement.Retenu, list[str]]] = {}
    sections = []
    for i, (page, _pmids, total, ignores, erreur) in enumerate(trouves):
        ici, ailleurs, vus = [], [], set()
        for r in _trier(classes[i]):
            # A notice may share its article's DOI: an alert is never a duplicate.
            texte = classement.alerte(r.article)
            if texte:
                alertes.setdefault(r.article.pmid, (texte, r, []))[2].append(page.titre)
                continue
            ident = identite[r.article.pmid]
            if ident in vus:
                continue
            vus.add(ident)
            if meilleurs[ident][1] == i:
                ici.append(r)
            else:
                ailleurs.append(
                    (r.article.titre, trouves[meilleurs[ident][1]][0].titre)
                )
        sections.append(
            Section(page, total, tuple(ici), tuple(ailleurs), tuple(ignores), erreur)
        )
    return Liste(
        debut,
        fin,
        tuple((t, r, tuple(p)) for t, r, p in alertes.values()),
        tuple(sections),
    )


def ecrire(liste: Liste, chemins: list[Path]) -> list[Path]:
    """The list in HTML and in Markdown, if git ignores both files."""
    dossier_prive(chemins[0].parent, chemins)
    chemins[0].parent.mkdir(parents=True, exist_ok=True)
    for chemin, texte in zip(
        chemins, (rendu.html_page(liste), rendu.markdown(liste)), strict=True
    ):
        chemin.write_text(texte, encoding="utf-8")
    return chemins


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Liste de lecture par page (docs/veille.md)"
    )
    parser.add_argument("--jours", type=int, default=JOURS, help="jours couverts (9)")
    parser.add_argument(
        "--fin", type=dt.date.fromisoformat, help="dernier jour (aujourd'hui)"
    )
    parser.add_argument(
        "--pages", nargs="*", help="pages dont le chemin contient ce mot"
    )
    parser.add_argument(
        "--sortie", type=Path, default=SORTIE, help="dossier ignoré par git"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    if not 1 <= args.jours <= JOURS_MAX:
        print(f"--jours : de 1 à {JOURS_MAX}", file=sys.stderr)
        return 2
    fin = args.fin or dt.date.today()
    choix = tuple(args.pages or ())
    chemins = fichiers(fin, args.jours, choix, args.sortie)
    try:
        dossier_prive(args.sortie, chemins)
        conf = requetes.lire()
        revues = revues_suivies()
    except (OSError, ValueError, KeyError) as exc:
        print(f"veille : {exc}", file=sys.stderr)
        return 2
    pages = requetes.pages(conf)
    if choix:
        pages = [p for p in pages if any(mot in p.chemin for mot in choix)]
    if not pages:
        print("veille : aucune page ne correspond", file=sys.stderr)
        return 2
    debut = fin - dt.timedelta(days=args.jours - 1)  # both ends included
    try:
        liste = relever(pages, conf, revues, debut, fin)
    except pubmed.ErreurPubMed as exc:
        print(f"veille : {exc}", file=sys.stderr)
        return 1
    for chemin in ecrire(dataclasses.replace(liste, choix=choix), chemins):
        print(chemin)
    articles = sum(len(s.retenus) for s in liste.sections)
    erreurs = [s for s in liste.sections if s.erreur]
    print(
        f"{articles} articles pour {len(pages)} pages, {len(liste.alertes)} alertes, "
        f"{len(erreurs)} pages en erreur."
    )
    for s in liste.sections:
        if s.erreur or s.ignores or s.page.sans_traduction:
            print(
                f"  {s.page.chemin} : {s.erreur or ''} {' '.join(s.ignores)} "
                f"{' '.join(s.page.sans_traduction)}",
                file=sys.stderr,
            )
    return 1 if erreurs else 0


if __name__ == "__main__":
    raise SystemExit(main())
