"""A QR code of the kit leads to a page of the site, at the site's address of the day.

The codes are read back with a decoder (zxing-cpp), as a phone would: a test that only
compared two generated codes would pass on a code nobody can scan.
"""

import io

import pytest
import segno
import zxingcpp
from kit_qr import adresse_lisible, adresse_page, code_qr, est_provisoire
from PIL import Image

SITE = "https://pharmacovigilance-normandie.example/"


def lire_codes(image: Image.Image) -> list[str]:
    """What a scanner reads in an image: the text of each QR code."""
    return [code.text for code in zxingcpp.read_barcodes(image.convert("RGB")) if code.format.name == "QRCode"]


def test_a_page_has_its_address_under_the_site_url():
    assert adresse_page(SITE, "declarer.qmd") == SITE + "declarer.html"
    assert adresse_page(SITE.rstrip("/"), "medicaments/classes/ains.qmd") == SITE + "medicaments/classes/ains.html"


@pytest.mark.parametrize("page", ["declarer.html", "/declarer.qmd", "../ailleurs.qmd", "https://ailleurs.example/x.qmd"])
def test_only_a_page_of_the_site_gets_an_address(page):
    with pytest.raises(ValueError, match="page du site"):
        adresse_page(SITE, page)


def test_the_address_is_written_without_its_scheme():
    assert adresse_lisible(SITE + "declarer.html") == "pharmacovigilance-normandie.example/declarer.html"


@pytest.mark.parametrize(
    ("site", "provisoire"),
    [
        ("https://quelquun.github.io/pharmacovigilance-normandie/", True),
        ("https://pharmacovigilance-normandie.example/", False),
        ("https://github.io.example/", False),
    ],
)
def test_the_prototype_address_is_known_as_such(site, provisoire):
    assert est_provisoire(site) is provisoire


def test_the_code_is_an_svg_in_the_colours_it_is_given():
    svg = code_qr(SITE + "declarer.html", "#10283a", "#ffffff")
    assert svg.startswith("<svg") and "#10283a" in svg and "#fff" in svg.lower()


def test_a_scanner_reads_the_address_back():
    adresse = adresse_page(SITE, "medicaments/classes/anticoagulants-oraux.qmd")
    # The same code as code_qr(), drawn as pixels: ink on paper, with its quiet zone.
    pixels = io.BytesIO()
    segno.make(adresse, error="q", micro=False).save(pixels, kind="png", border=4, scale=4, dark="#10283a", light="#ffffff")
    assert lire_codes(Image.open(pixels)) == [adresse]
