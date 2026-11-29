"""Reading list of recent articles for each page of the site (docs/veille.md).

For each page: a PubMed query built from the site (requetes.py, requetes.yml), the articles
that entered PubMed in the last days, ranked by explained rules (classement.py). Writes one
dated list, in HTML (to open) and Markdown (to paste), for a pharmacologist to read: it
never edits a page.

The list is private and the repository is public: the output folder must be ignored by git,
and the script refuses any other folder of the repository.

Usage: uv run python tools/veille/veille.py [--jours 7] [--pages ipp statines]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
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
JOURS = 7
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


def dossier_prive(dossier: Path) -> None:
    """ValueError if this folder is in a git repository (this one, another checkout of it,
    any other) that does not ignore it."""
    dossier = dossier.resolve()
    existant = next(p for p in (dossier, *dossier.parents) if p.is_dir())
    vu = subprocess.run(
        ["git", "-C", str(existant), "check-ignore", "-q", str(dossier / "liste.html")],
        check=False,
        capture_output=True,
    )
    # 0: ignored; 1: not ignored; 128: not in a git repository.
    if vu.returncode == 1:
        raise ValueError(
            f"{dossier} n'est pas ignoré par git : la liste est privée, le dépôt est public"
        )


def revues_suivies(fichier: Path = REVUES) -> set[str]:
    """Names of the journals of the site's feed."""
    data = json.loads(fichier.read_text(encoding="utf-8"))
    return {requetes.plier(r["nom"]) for r in data["revues"]}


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
            ident = identite[r.article.pmid]
            if ident in vus:
                continue
            vus.add(ident)
            texte = classement.alerte(r.article)
            if texte:
                alertes.setdefault(ident, (texte, r, []))[2].append(page.titre)
            elif meilleurs[ident][1] == i:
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


def ecrire(liste: Liste, dossier: Path) -> list[Path]:
    """The list in HTML and in Markdown, named by the day it ends."""
    dossier.mkdir(parents=True, exist_ok=True)
    base = dossier / f"veille-{liste.fin.isoformat()}-{(liste.fin - liste.debut).days}j"
    sorties = []
    for extension, texte in (
        (".html", rendu.html_page(liste)),
        (".md", rendu.markdown(liste)),
    ):
        chemin = base.with_suffix(extension)
        chemin.write_text(texte, encoding="utf-8")
        sorties.append(chemin)
    return sorties


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Liste de lecture par page (docs/veille.md)"
    )
    parser.add_argument("--jours", type=int, default=JOURS, help="jours couverts (7)")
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
    try:
        dossier_prive(args.sortie)
        conf = requetes.lire()
        revues = revues_suivies()
    except (OSError, ValueError, KeyError) as exc:
        print(f"veille : {exc}", file=sys.stderr)
        return 2
    pages = requetes.pages(conf)
    if args.pages:
        pages = [p for p in pages if any(mot in p.chemin for mot in args.pages)]
    if not pages:
        print("veille : aucune page ne correspond", file=sys.stderr)
        return 2
    fin = args.fin or dt.date.today()
    debut = fin - dt.timedelta(days=args.jours)
    try:
        liste = relever(pages, conf, revues, debut, fin)
    except pubmed.ErreurPubMed as exc:
        print(f"veille : {exc}", file=sys.stderr)
        return 1
    for chemin in ecrire(liste, args.sortie):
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
