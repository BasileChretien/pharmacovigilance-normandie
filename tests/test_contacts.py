"""data/contacts.yml agrees with the ANSM list and with what the site shows.

The kit prints these contacts on paper. Each one is held here to two other places: the
list of the CRPV read on the ANSM site (data/crpv-france.json, refreshed by
tools/build/fetch_crpv.py) and the pages that give the number with its source.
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
@pytest.mark.parametrize("page", ["_quarto.yml", "index.qmd", "declarer.qmd", "normandie/qui-contacter.qmd"])
def test_a_crpv_number_is_the_one_the_pages_show(centre, page):
    assert centre["telephone"] in _texte(page)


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
