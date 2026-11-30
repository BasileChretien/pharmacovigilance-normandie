"""Tests for tools/checks/check_liens.py (clickable phones and emails, new tab for other sites)."""

import check_liens as cl
import liens_postprocess as lp
import pytest

SITE = "https://example.org/site/"


def problems(body: str) -> list[str]:
    return cl.problems(
        f"<html><head><title>t</title></head><body>{body}</body></html>", SITE
    )


@pytest.mark.parametrize(
    "body, found",
    [
        ("<p>Au 02 41 48 21 21</p>", "02 41 48 21 21"),
        ("<p>Au 02&nbsp;41&nbsp;48&nbsp;21&nbsp;21</p>", "02 41 48 21 21"),
        ('<a href="https://a.fr/">Centre : 02 41 48 21 21</a>', "02 41 48 21 21"),
        ("<summary>Au 02 41 48 21 21</summary>", "02 41 48 21 21"),
        ("<p>Appelez le 15.</p>", "15"),
        ("<td>15, ou 112</td>", "112"),
        ('<a href="https://3114.fr/">3114, numéro national</a>', "3114"),
        ("<p>Tabac Info Service, le 39 89</p>", "39 89"),
    ],
)
def test_a_number_that_cannot_be_called_is_reported(body, found):
    assert any("téléphone" in p and found in p for p in problems(body))


@pytest.mark.parametrize(
    "body",
    [
        '<p>Au <a href="tel:+33241482121">02 41 48 21 21</a></p>',
        '<p>Appelez le <a href="tel:15">15</a> ou le <a href="tel:112"><strong>112</strong></a>.</p>',
        "<p>Depuis le 15 janvier 2020, voir les pages 112 et 113, 112 mg, 3 114 cas, 3114,5.</p>",
        '<p><a href="#x">3114.fr</a></p>',
        "<script>'02 41 48 21 21 x@a.fr'</script><svg><text>appelez le 15</text></svg>",
        "<code>02 41 48 21 21</code><p hidden>02 41 48 21 21</p>",
    ],
)
def test_links_and_other_figures_are_not_reported(body):
    assert problems(body) == []


def test_an_email_outside_a_mail_link_is_reported():
    assert problems("<td>x@chu-caen.fr</td>") == [
        "courriel non cliquable : x@chu-caen.fr"
    ]
    assert problems('<a href="mailto:x@chu-caen.fr">x@chu-caen.fr</a>') == []
    assert problems('<a href="https://a.fr/">x@chu-caen.fr</a>') != []


def test_an_outside_link_without_its_new_tab_is_reported():
    assert any("https://a.fr/" in p for p in problems('<a href="https://a.fr/">a</a>'))
    assert any(
        "https://a.fr/" in p
        for p in problems('<a href="https://a.fr/" target="_blank">a</a>')
    )
    assert (
        problems(
            '<a href="page.html">a</a><a href="https://example.org/site/x.html">b</a>'
        )
        == []
    )


def test_a_page_of_the_site_in_a_new_tab_is_reported():
    assert any(
        "même onglet" in p
        for p in problems('<a href="page.html" target="_blank">a</a>')
    )


def test_a_page_made_by_the_step_has_no_problem():
    html = (
        '<html lang="fr"><head><title>t</title></head><body><p>Appelez le 15, 02 41 48 21 21,'
        ' x@chu-caen.fr, <a href="https://a.fr/">a</a>.</p></body></html>'
    )
    assert cl.problems(html, SITE) != []
    assert cl.problems(lp.patch(html, SITE), SITE) == []


def test_main_reads_every_page_of_the_site(tmp_path, capsys):
    (tmp_path / "site_libs").mkdir()
    (tmp_path / "site_libs" / "x.html").write_text(
        "<p>x@chu-caen.fr</p>", encoding="utf-8"
    )
    page = tmp_path / "p.html"
    page.write_text("<html><body><p>x@chu-caen.fr</p></body></html>", encoding="utf-8")
    assert cl.main(["check_liens", str(tmp_path)]) == 1
    assert "p.html : courriel non cliquable : x@chu-caen.fr" in capsys.readouterr().out
    page.write_text("<html><body></body></html>", encoding="utf-8")
    assert cl.main(["check_liens", str(tmp_path)]) == 0
    assert cl.main(["check_liens", str(tmp_path / "absent")]) == 1
    (tmp_path / "vide").mkdir()
    assert cl.main(["check_liens", str(tmp_path / "vide")]) == 1
