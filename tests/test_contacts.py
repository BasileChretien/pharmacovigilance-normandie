"""data/contacts.yml agrees with the ANSM list and with what the site shows.

This file is where the contacts of the two centres are written: the kit prints them, and
the pages show them through the shortcode `contact` (tests/test_contact_shortcode.py). It
is held here to the list of the CRPV read on the ANSM site (data/crpv-france.json,
refreshed by tools/build/fetch_crpv.py) and to the three places that show the contacts
without the shortcode: the footer and the notice of _quarto.yml, where a shortcode does
not pass, and the list of all the French centres the site shows, made from the ANSM's
(_includes/crpv-france.md, tools/build/make_crpv_page.py).
"""

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTACTS = yaml.safe_load((ROOT / "data" / "contacts.yml").read_text(encoding="utf-8"))
ANSM = json.loads((ROOT / "data" / "crpv-france.json").read_text(encoding="utf-8"))["centres"]
TELEPHONE = re.compile(r"0\d( \d\d){4}")


def _texte(page: str) -> str:
    """A page with its numbers as a reader sees them: plain spaces."""
    return (ROOT / page).read_text(encoding="utf-8").replace("&nbsp;", " ").replace(" ", " ")


@pytest.mark.parametrize("centre", CONTACTS["crpv"], ids=lambda c: c["id"])
def test_a_crpv_is_as_on_the_ansm_list(centre):
    ville = centre["nom"].removeprefix("CRPV de ")
    (officiel,) = [c for c in ANSM if c["nom"] == f"Centre de {ville}"]
    assert centre["telephone"] == officiel["telephone"]
    assert centre["courriel"] == officiel["courriel"]
    assert centre["departements"] == [d["nom"] for d in officiel["departements"]]


@pytest.mark.parametrize("centre", CONTACTS["crpv"], ids=lambda c: c["id"])
def test_a_crpv_is_as_in_the_list_of_the_french_centres_the_site_shows(centre):
    # _includes/crpv-france.md types the contacts of every centre, with no shortcode: it is
    # made from data/crpv-france.json. A list left as it was after the data changed, or
    # edited by hand, is found here: its row, and the data its search reads.
    liste = _texte("_includes/crpv-france.md")
    nom = centre["nom"].replace("CRPV", "Centre")
    (ligne,) = re.findall(rf"<tr><td>{re.escape(nom)}</td>.*?</tr>", liste)
    international = "+33" + centre["telephone"].replace(" ", "")[1:]
    assert re.findall(r'href="tel:([^"]+)">([^<]+)</a>', ligne) == [(international, centre["telephone"])]
    assert re.findall(r'href="mailto:([^"]+)">([^<]+)</a>', ligne) == [(centre["courriel"], centre["courriel"])]
    donnees = re.search(r'<script type="application/json" id="crpv-donnees">(.*?)</script>', liste, re.DOTALL)
    (cherche,) = [c for c in json.loads(donnees.group(1))["centres"] if c["nom"] == nom]
    assert (cherche["telephone"], cherche["courriel"]) == (centre["telephone"], centre["courriel"])


@pytest.mark.parametrize("centre", CONTACTS["crpv"], ids=lambda c: c["id"])
def test_a_crpv_number_is_the_one_the_footer_shows(centre):
    # The pages take the number from this file through the shortcode `contact`
    # (tests/test_contact_shortcode.py). The footer, in _quarto.yml, cannot: it is held here.
    pied = _texte("_quarto.yml")
    assert centre["telephone"] in pied
    # Its link dials the same number: +33 and the nine digits after the 0.
    lien = "tel:+33" + centre["telephone"].replace(" ", "")[1:]
    assert f"[{centre['telephone']}]({lien})" in pied


def test_the_address_of_the_notice_is_one_of_the_centres():
    # « Signaler une correction », in the notice of _quarto.yml, writes to a centre.
    config = _texte("_quarto.yml")
    adresses = set(re.findall(r"mailto:([\w.-]+@[\w.-]+)", config))
    assert adresses and adresses <= {c["courriel"] for c in CONTACTS["crpv"]}


@pytest.mark.parametrize("page", ["_quarto.yml", "index.qmd", "normandie/qui-contacter.qmd"])
def test_emergency_numbers_are_the_ones_the_pages_show(page):
    texte = _texte(page)
    for urgence in CONTACTS["urgences"]:
        for numero in urgence["numeros"]:
            assert re.search(rf"(?<!\d){re.escape(numero)}(?!\d)", texte), (urgence["id"], numero)


def test_phone_numbers_are_written_in_pairs():
    numeros = [c["telephone"] for c in CONTACTS["crpv"]]
    numeros += [n for u in CONTACTS["urgences"] for n in u["numeros"] if len(n) > 4]
    assert numeros and all(TELEPHONE.fullmatch(n) for n in numeros)
