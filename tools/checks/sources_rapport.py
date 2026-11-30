"""The report of tools/checks/check_sources.py, in French, as an HTML page to open and as
Markdown to paste.

By page: what is wrong, what to do. Titles and addresses may come from other sites: they are
escaped in both, and only web addresses become links.
"""

from __future__ import annotations

import datetime as dt
import html
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from sources_ages import Ancienne, Donnee, jour_fr
from sources_liens import Etat, Resultat
from sources_pages import Lien
from sources_reseau import adresse, site

A_CORRIGER = (Etat.MORT, Etat.DEPLACE, Etat.SUSPECT)
QUE_FAIRE = {
    Etat.MORT: (
        "ouvrir le lien dans un navigateur ; s'il ne donne rien, chercher le document sur le "
        "site de l'organisme, remplacer l'adresse dans l'en-tête de la page, et relire ce que "
        "la page tire de cette source si le document a été retiré ou remplacé."
    ),
    Etat.DEPLACE: (
        "ouvrir le lien ; si la nouvelle adresse donne le même document, la mettre à la place "
        "de l'ancienne dans l'en-tête de la page ; sinon, chercher le document."
    ),
    Etat.SUSPECT: (
        "ouvrir le lien : si c'est bien le document attendu, ne rien changer ; sinon, le chercher "
        "ailleurs, et retirer sans attendre le lien d'un site qui a changé de main."
    ),
    Etat.MAIN: "ouvrir le lien dans un navigateur ; s'il donne le bon document, ne rien changer.",
    Etat.MUET: (
        "relancer le contrôle un autre jour ; si le site ne répond toujours pas, ouvrir le "
        "lien dans un navigateur avant de changer quoi que ce soit."
    ),
    Etat.BON: "facultatif : ouvrir le lien, et mettre la nouvelle adresse si c'est le même document.",
}
NOMS_CHAMPS = {"sources": "Source", "pour_aller_plus_loin": "Pour aller plus loin"}
ANCIENNE_A_FAIRE = (
    "ouvrir la source, vérifier que la page dit toujours la même chose qu'elle, puis mettre "
    "consulte_le à la date du jour."
)
AVERTISSEMENT = (
    "Contrôle automatique : il dit si un lien répond, pas si la source dit toujours la même "
    "chose. Il n'a modifié aucune page."
)
_MD = re.compile(r"([\\`*_{}\[\]()#+!|~$^@-])")


@dataclass(frozen=True)
class Bilan:
    jour: dt.date
    liens: tuple[Lien, ...]
    resultats: Mapping[str, Resultat]  # empty: the links were not opened
    anciennes: tuple[Ancienne, ...]
    donnees: tuple[Donnee, ...]
    choix: tuple[str, ...] = ()  # pages and sites asked for, when not all of them

    def de(self, *etats: Etat) -> list[tuple[Lien, Resultat]]:
        """Links in one of these states, in the order of the pages."""
        trouves = [
            (lien, self.resultats[lien.url])
            for lien in self.liens
            if lien.url in self.resultats and self.resultats[lien.url].etat in etats
        ]
        return sorted(trouves, key=lambda t: t[0].page)

    def compte(self, etat: Etat) -> tuple[int, int]:
        """Addresses, and links of the pages, in this state."""
        trouves = self.de(etat)
        return len({adresse(lien.url) for lien, _ in trouves}), len(trouves)

    def a_faire(self) -> bool:
        return bool(self.de(*A_CORRIGER) or self.anciennes or self.donnees)


# --- what the report says, whatever its form -----------------------------------


@dataclass(frozen=True)
class Point:
    titre: str  # of the link
    url: str
    constat: str
    que_faire: str
    arrivee: str | None = None


@dataclass(frozen=True)
class Partie:
    titre: str
    intro: str
    # (title of the page, its path, what is wrong there)
    pages: tuple[tuple[str, str, tuple[Point, ...]], ...]
    autres: tuple[str, ...] = ()  # lines that are not about a page


def _par_page(
    points: Iterable[tuple[Lien, Point]],
) -> tuple[tuple[str, str, tuple[Point, ...]], ...]:
    pages: dict[str, tuple[str, list[Point]]] = {}
    for lien, point in points:
        pages.setdefault(lien.page, (lien.titre_page, []))[1].append(point)
    return tuple(
        (titre, page, tuple(liste)) for page, (titre, liste) in sorted(pages.items())
    )


def _point(lien: Lien, resultat: Resultat) -> Point:
    return Point(
        f"{NOMS_CHAMPS[lien.champ]} : {lien.titre}",
        lien.url,
        resultat.constat,
        QUE_FAIRE[resultat.etat],
        resultat.arrivee,
    )


def _liens(bilan: Bilan, titre: str, intro: str, *etats: Etat, autres=()) -> Partie:
    pages = _par_page((lien, _point(lien, r)) for lien, r in bilan.de(*etats))
    return Partie(titre, intro, pages, tuple(autres))


def _nombre(n: int, nom: str) -> str:
    return f"{n} {nom}{'s' if n > 1 else ''}"


def _sites(bilan: Bilan, etat: Etat) -> list[str]:
    """ "Par site : legifrance.gouv.fr : 27 liens…": refusals come site by site."""
    compte = Counter(site(lien.url) for lien, _ in bilan.de(etat))
    if not compte:
        return []
    ordre = sorted(compte.items(), key=lambda c: (-c[1], c[0]))
    noms = (f"{nom} : {_nombre(n, 'lien')}" for nom, n in ordre)
    return [f"Par site. {' ; '.join(noms)}."]


def _donnee(d: Donnee, jour: dt.date) -> str:
    if d.date is None:
        date = "date absente ou illisible dans le fichier"
    elif d.date > jour:
        date = f"date dans le futur ({jour_fr(d.date)}), à corriger dans le fichier"
    else:
        date = f"données du {jour_fr(d.date)}, rythme de {d.mois} mois"
    return (
        f"{d.nom} ({d.fichier}) : {date}. Pages : {d.pages}. Que faire : {d.commande}."
    )


def _resume(bilan: Bilan) -> list[str]:
    liens = _nombre(len(bilan.liens), "lien")
    pages = _nombre(len({lien.page for lien in bilan.liens}), "page")
    lignes = [f"{liens} (sources et lectures complémentaires) sur {pages}."]
    if bilan.choix:
        lignes.append(f"Seulement : {', '.join(bilan.choix)}.")
    if not bilan.resultats:
        lignes.append("Les liens n'ont pas été ouverts (contrôle des dates seulement).")
    for etat in Etat if bilan.resultats else ():
        adresses, cites = bilan.compte(etat)
        lignes.append(
            f"{etat.value} : {_nombre(adresses, 'adresse')} ({_nombre(cites, 'lien')})."
        )
    lignes.append(f"Sources à consulter de nouveau : {len(bilan.anciennes)}.")
    lignes.append(f"Fichiers de données à rafraîchir : {len(bilan.donnees)}.")
    return lignes


def parties(bilan: Bilan) -> list[Partie]:
    """The sections of the report that have something to say, what must be done first."""
    corriger = _liens(
        bilan,
        "À corriger",
        "Liens morts ou déplacés, et pages dont le titre ou l'adresse est à regarder.",
        *A_CORRIGER,
    )
    anciennes = _par_page(
        (
            a.lien,
            Point(f"Source : {a.lien.titre}", a.lien.url, a.constat, ANCIENNE_A_FAIRE),
        )
        for a in bilan.anciennes
    )
    suivies = [(lien, r) for lien, r in bilan.de(Etat.BON) if r.arrivee]
    toutes = [
        corriger,
        Partie("Sources à consulter de nouveau", "", anciennes),
        Partie(
            "Données à rafraîchir",
            "",
            (),
            tuple(_donnee(d, bilan.jour) for d in bilan.donnees),
        ),
        _liens(
            bilan,
            "À vérifier à la main",
            "Ces sites refusent les vérifications automatiques : le lien est peut-être bon. "
            "Rien n'a été contourné.",
            Etat.MAIN,
            autres=_sites(bilan, Etat.MAIN),
        ),
        _liens(
            bilan,
            "Sans réponse",
            "Ces sites n'ont pas répondu, à deux essais. Cela ne veut pas dire que le lien "
            "est mort.",
            Etat.MUET,
            autres=_sites(bilan, Etat.MUET),
        ),
        Partie(
            "Adresses qui ont changé sur le même site",
            "Ces liens marchent : le site renvoie vers une nouvelle adresse.",
            _par_page((lien, _point(lien, r)) for lien, r in suivies),
        ),
    ]
    dites = [p for p in toutes if p.pages or p.autres]
    if bilan.resultats and not corriger.pages:
        dites.insert(
            0, Partie("Rien à corriger", "Aucun lien mort, déplacé ou suspect.", ())
        )
    return dites


def _titre(bilan: Bilan) -> str:
    return f"Contrôle des sources du {jour_fr(bilan.jour)}"


def _web(url: str | None) -> str | None:
    """The address if it may become a link."""
    return adresse(url) if url and url.startswith(("https://", "http://")) else None


# --- HTML ----------------------------------------------------------------------


def _e(texte: str) -> str:
    return html.escape(texte, quote=True)


def _a(texte: str, url: str) -> str:
    cible = _web(url)
    return f'<a href="{_e(cible)}">{_e(texte)}</a>' if cible else _e(texte)


def _li(p: Point) -> str:
    arrivee = f"<br>Arrive à : {_a(p.arrivee, p.arrivee)}" if p.arrivee else ""
    return (
        f"<li>{_a(p.titre, p.url)}<br><strong>{_e(p.constat)}</strong>{arrivee}"
        f"<br>Que faire : {_e(p.que_faire)}</li>"
    )


def _partie_html(partie: Partie) -> str:
    corps = [f"<h2>{_e(partie.titre)}</h2>"]
    if partie.intro:
        corps.append(f"<p>{_e(partie.intro)}</p>")
    if partie.autres:
        corps.append(
            "<ul>" + "".join(f"<li>{_e(a)}</li>" for a in partie.autres) + "</ul>"
        )
    for titre, page, points in partie.pages:
        corps.append(f"<h3>{_e(titre)} <small>({_e(page)})</small></h3>")
        corps.append("<ul>" + "".join(map(_li, points)) + "</ul>")
    return "\n".join(corps)


def html_page(bilan: Bilan) -> str:
    titre = _e(_titre(bilan))
    resume = "".join(f"<li>{_e(ligne)}</li>" for ligne in _resume(bilan))
    sections = "\n".join(map(_partie_html, parties(bilan)))
    return (
        '<!DOCTYPE html>\n<html lang="fr"><head><meta charset="utf-8">'
        '<meta name="robots" content="noindex, nofollow">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{titre}</title>"
        "<style>body{font-family:sans-serif;max-width:50rem;margin:1rem auto;"
        "padding:0 1rem;line-height:1.5;overflow-wrap:anywhere}li{margin-bottom:.8rem}"
        "</style></head><body>\n"
        f"<h1>{titre}</h1>\n<p><strong>{_e(AVERTISSEMENT)}</strong></p>\n"
        f"<h2>Résumé</h2><ul>{resume}</ul>\n{sections}\n</body></html>\n"
    )


# --- Markdown ------------------------------------------------------------------


def _m(texte: str) -> str:
    """Escaped for Markdown and for the HTML a Markdown file may hold, on one line."""
    return _MD.sub(r"\\\1", html.escape(" ".join(texte.split()), quote=False))


def _lien_md(texte: str, url: str) -> str:
    cible = _web(url)
    return f"[{_m(texte)}](<{cible}>)" if cible else _m(texte)


def _puce(p: Point) -> list[str]:
    arrivee = [f"  Arrive à : {_lien_md(p.arrivee, p.arrivee)}  "] if p.arrivee else []
    return [
        f"- {_lien_md(p.titre, p.url)}  ",
        f"  **{_m(p.constat)}**  ",
        *arrivee,
        f"  Que faire : {_m(p.que_faire)}",
    ]


def _partie_md(partie: Partie) -> list[str]:
    lignes = [f"## {_m(partie.titre)}", ""]
    if partie.intro:
        lignes += [_m(partie.intro), ""]
    if partie.autres:
        lignes += [*(f"- {_m(a)}" for a in partie.autres), ""]
    for titre, page, points in partie.pages:
        lignes += [f"### {_m(titre)}", "", f"`{page}`", ""]
        for point in points:
            lignes += _puce(point)
        lignes.append("")
    return lignes


def markdown(bilan: Bilan) -> str:
    lignes = [f"# {_titre(bilan)}", "", f"**{_m(AVERTISSEMENT)}**", ""]
    lignes += ["## Résumé", "", *(f"- {_m(r)}" for r in _resume(bilan)), ""]
    for partie in parties(bilan):
        lignes += _partie_md(partie)
    return "\n".join(lignes).rstrip() + "\n"


RENDUS: dict[str, Callable[[Bilan], str]] = {".html": html_page, ".md": markdown}
