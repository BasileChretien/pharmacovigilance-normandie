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
        ("<tr><td>SAMU</td><td>15, ou 112</td></tr>", "112"),
        ('<a href="https://3114.fr/">3114, numéro national</a>', "3114"),
        ("<p>Tabac Info Service, le 39 89</p>", "39 89"),
        ("<p>Appelez votre médecin ou le 15.</p>", "15"),
        ("<p>Faites le 15 tranquillement.</p>", "15"),
        ("<p>En cas d'urgence : 15</p>", "15"),
        ("<tr><td>SAMU</td><td>15</td></tr>", "15"),
        ("<p>Pompiers : 18, police : 17</p>", "18"),
        ("<p>Contactez le 15.</p>", "15"),
        ("<p>Téléphonez au 15.</p>", "15"),
        ("<p>Appelez le SAMU (15).</p>", "15"),
        ("<p>Appelez le 15 maintenant.</p>", "15"),
        ("<p>Appelez le 15, 24 h/24.</p>", "15"),
        ("<p>Appelez le 15, 7 jours sur 7.</p>", "15"),
        ("<p>Appelez le 15 jour et nuit.</p>", "15"),
        ("<p>SAMU : 15 / 112</p>", "112"),
        ("<p>Le 112 est joignable partout en Europe.</p>", "112"),
        ("<p>Call the emergency number 112.</p>", "112"),
        ("<p>L'appel au 3237 est payant.</p>", "3237"),
        ("<p>3114<a href='#fn1'><sup>1</sup></a></p>", "3114"),
        ("<tr><td>15</td><td>SAMU</td></tr>", "15"),
        ("<tr><td>Police</td><td>17</td></tr>", "17"),
        ("<p>02 41 48 21 21<a href='#fn1'><sup>1</sup></a></p>", "02 41 48 21 21"),
        ("<p>02-41-48-21-21</p>", "02-41-48-21-21"),
        ("<p>+33 02 41 48 21 21</p>", "02 41 48 21 21"),
        ("<p>+33241482121</p>", "+33241482121"),
        ("<p>Au 0241482121.</p>", "0241482121"),
        ("<p>02 41 48 21 21 24 h/24</p>", "02 41 48 21 21"),
        ("<p>Réunion : 02 62 90 50 50</p>", "02 62 90 50 50"),
        ('<a href="tel:15">15&nbsp;ou&nbsp;112</a>', "112"),
        ('<a href="tel:+33231064673">02 31 06 46 72</a>', "02 31 06 46 72"),
    ],
)
def test_a_number_that_cannot_be_called_is_reported(body, found):
    assert any("téléphone" in p and found in p for p in problems(body))


@pytest.mark.parametrize(
    "body",
    [
        '<p>Au <a href="tel:+33241482121">02 41 48 21 21</a></p>',
        '<a href="tel:+33215171822">02 15 17 18 22</a><a href="tel:+33800231313">0 800 23 13 13</a>',
        '<a href="tel:15">Appeler le 15</a><a href="tel:15">Appeler le SAMU</a>',
        "<p>Appelez votre médecin avant le 15 mars, ou le 18 du mois, au 17 rue de Caen.</p>",
        "<p>ISBN 0123456789</p>",
        "<p>En urgence : 15 mg, 15,5 ml, 15 %, 10 à 15 jours, 15 ans, le 15/03/2026, pages 15 et 112, p. 112.</p>",
        "<p>Une étude de 112 enfants, Lancet 2020;112:45. Le 15 mai 2026, le 18 déc. 2026.</p>",
        "<p>+44 0800 123 456</p>",
        "<tr><td>Comprimés</td><td>15</td></tr>",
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
    assert problems('<a href="mailto:y@chu-caen.fr">x@chu-caen.fr</a>') != []
    assert problems('<a href="mailto:x@chu-caen.fr?subject=a">x@chu-caen.fr</a>') == []
    for text in (
        "Courriel:x@chu-caen.fr",
        "o'brien@chu-caen.fr",
        "R&amp;D@chu-caen.fr",
        "a@b.fr,c@d.fr",
    ):
        assert problems(f"<p>{text}</p>") != []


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
        '<html lang="fr"><head><title>t</title></head><body><p>Appelez le 15. Angers : 02 41 48 21 21,'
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
