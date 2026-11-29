"""Assemble one Vigiking issue from several Word files: each author writes their own
article(s) in a copy of the template, and the person who builds the issue puts the files
in one folder, numbered in the order of the contents (« 00 Couverture », « 01 Dupont »,
« 02 Martin »…).

The cover file (made from modele-couverture.docx) gives the issue's title, its month
(subtitle), the editorial and the cover picture; it is the first file whose title is filled
in, whatever its number. Each file is converted on its own (its pictures in images/<n>/,
so that two "image1.png" don't collide); the articles follow one another in the files'
order, and the standard back cover comes once, at the end. The references typed as
[PMID …] are numbered afterwards over the whole issue (references.py).

Usage (normally through fabriquer.py): python bulletin/word/assembler.py DOSSIER AAAA-MM
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import NamedTuple

import yaml
from importer import BULLETIN, DOS, convertir, libelle_mois, preparer
from references import echapper
from verifier import ARTICLE, EDITORIAL, editorial_du_modele

# The templates' placeholders: an author's file that keeps them gives no title or month.
TITRES_MODELE = {"titre du dossier du numéro", "titre du numéro"}
MOIS_MODELE = {"mois année", "vigiking normand, mois année"}
ENTETE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


class Numero(NamedTuple):
    """An assembled issue: its .qmd, the file that gave its title (None when none did),
    each file's converted text, by file name (to tell which author an alert is for), the
    files whose own editorial was left out (the issue's is the cover file's), and the
    files with text before their first article's title."""

    qmd: Path
    couverture: Path | None
    origines: dict[str, str]
    editoriaux_ecartes: tuple[str, ...] = ()
    sans_titre: tuple[str, ...] = ()


def ordre_naturel(chemin: Path) -> list:
    """Sort key: « 2 Martin » before « 10 Durand »."""
    return [
        int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", chemin.name)
    ]


def fichiers_du_dossier(dossier: Path) -> list[Path]:
    """The Word files of a folder, in the order of their names (Word's « ~$ » lock files
    and what is not a .docx left aside)."""
    return sorted(
        (f for f in dossier.glob("*.docx") if not f.name.startswith("~$")),
        key=ordre_naturel,
    )


def _vrai(valeur: object, modeles: set[str]) -> bool:
    return bool(valeur) and str(valeur).strip().casefold() not in modeles


def _decouper(texte: str) -> tuple[dict, str]:
    """(front matter, body) of a converted file."""
    trouve = ENTETE.match(texte)
    if not trouve:
        return {}, texte
    return yaml.safe_load(trouve.group(1)) or {}, texte[trouve.end() :]


def _image_d_auteur(entete: dict) -> str:
    """A picture an author put before their first article: the conversion takes it for a
    cover; in the assembled issue it goes in that article (_texte_d_auteur)."""
    if not entete.get("couverture"):
        return ""
    alt = str(entete.get("couverture-alt", "")).replace('"', "'")
    return f'![]({entete["couverture"]}){{fig-alt="{alt}"}}\n\n'


def _sans_editorial(texte: str) -> tuple[str, bool]:
    """An author's text without its editorial, and whether that editorial was the
    author's own (a template's left in goes without a word)."""
    propre = any(not editorial_du_modele(m.group(1)) for m in EDITORIAL.finditer(texte))
    return EDITORIAL.sub("", texte).strip(), propre


def _avant_les_articles(texte: str) -> tuple[str, str]:
    """(what comes before the first article's title, the articles)."""
    premier = ARTICLE.search(texte)
    if not premier:
        return texte.strip(), ""
    return texte[: premier.start()].strip(), texte[premier.start() :].strip()


def titre_provisoire(nom: str) -> str:
    """The title of what an author put before their first one, with their file's name."""
    return f"[à compléter : titre de l'article du fichier {echapper(Path(nom).stem)}]"


def _texte_d_auteur(nom: str, image: str, avant: str, articles: str) -> str:
    """An author's text, which starts with a title: what they put before their first one
    would otherwise be printed in the previous author's article."""
    if avant or (image and not articles):
        titre = f"## {titre_provisoire(nom)}"
        return "\n\n".join(m.strip() for m in (titre, image, avant, articles) if m)
    if not image:
        return articles
    titre, _, suite = articles.partition("\n")
    return f"{titre}\n\n{image}{suite.lstrip()}"


def _entete_du_numero(entete: dict, mois: str) -> dict:
    """The issue's front matter: the cover file's, without the templates' placeholders."""
    entete = dict(entete)
    if not _vrai(entete.get("title"), TITRES_MODELE):
        entete.pop("title", None)
    if not _vrai(entete.get("numero"), MOIS_MODELE):
        entete["numero"] = libelle_mois(mois)
        entete["subtitle"] = f"Vigiking Normand, {libelle_mois(mois)}"
    return entete


def assembler(docxs: list[Path], mois: str, bulletin: Path = BULLETIN) -> Numero:
    """Write the issue of month AAAA-MM from several Word files, in the given order."""
    dossier, sortie, meta = preparer(mois, bulletin, remplacer=True)
    morceaux = [
        (docx, *_decouper(convertir(docx, dossier, f"images/{k:02d}", meta)))
        for k, docx in enumerate(docxs, start=1)
    ]
    couverture = next(
        (m for m in morceaux if _vrai(m[1].get("title"), TITRES_MODELE)), None
    )
    if couverture:
        entete = couverture[1]
    else:  # no cover file: an author's picture is not the issue's cover
        entete = {
            k: v
            for k, v in morceaux[0][1].items()
            if k not in ("couverture", "couverture-alt")
        }
    # What opens the issue (the editorial), then the articles, in the files' order.
    ouverture, corps, ecartes, sans_titre = [], [], [], []
    for m in morceaux:
        nom, texte = m[0].name, m[2].strip()
        if couverture and m is not couverture:
            texte, propre = _sans_editorial(texte)
            ecartes += [nom] * propre
        avant, articles = _avant_les_articles(texte)
        if m is couverture:
            ouverture.append(avant)
            corps.append(articles)
            continue
        ouverture += [e.group(0).strip() for e in EDITORIAL.finditer(avant)]
        avant = EDITORIAL.sub("", avant).strip()
        image = _image_d_auteur(m[1])
        sans_titre += [nom] * bool(avant or (image and not articles))
        corps.append(_texte_d_auteur(nom, image, avant, articles))
    texte = (
        "---\n"
        + yaml.safe_dump(
            _entete_du_numero(entete, mois), allow_unicode=True, sort_keys=False
        )
        + "---\n\n"
        + "\n\n".join(c for c in (*ouverture, *corps) if c)
        + "\n"
    )
    if (bulletin / "commun" / "dos.md").is_file():
        texte += f"\n{{{{< include {DOS} >}}}}\n"
    sortie.write_text(texte, encoding="utf-8")
    return Numero(
        sortie,
        couverture[0] if couverture else None,
        {m[0].name: m[2] for m in morceaux},
        tuple(ecartes),
        tuple(sans_titre),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "dossier", type=Path, help="le dossier des fichiers Word du numéro"
    )
    parser.add_argument("mois", help="le mois du numéro, AAAA-MM")
    args = parser.parse_args()
    numero = assembler(fichiers_du_dossier(args.dossier), args.mois)
    titre = numero.couverture.name if numero.couverture else "aucun fichier"
    print(f"{numero.qmd} écrit (titre : {titre}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
