"""Tests for tools/build/liens_postprocess.py (phone numbers, emails, outside links)."""

import re

import liens_postprocess as lp
import pytest

SITE = "https://example.org/site/"
DESCRIPTION = (
    '<span id="lien-nouvel-onglet" hidden>s’ouvre dans un nouvel onglet</span>'
)


def page(body: str, lang: str = "fr") -> str:
    return f'<!DOCTYPE html>\n<html lang="{lang}">\n<head><title>T</title></head>\n<body>\n{body}\n</body>\n</html>\n'


def patched(body: str, lang: str = "fr") -> str:
    """The body as the step leaves it, without the description it adds."""
    out = lp.patch(page(body, lang), SITE)
    inside = out[out.index("<body>\n") + 7 : out.index("</body>")]
    return inside[: inside.index('<span id="lien-nouvel-onglet"')].strip()


# ---------- Phone numbers ----------


@pytest.mark.parametrize(
    "text, href",
    [
        ("02 41 48 21 21", "tel:+33241482121"),
        ("02\u00a041\u00a048\u00a021\u00a021", "tel:+33241482121"),
        ("02\u202f41\u202f48\u202f21\u202f21", "tel:+33241482121"),
        ("02&nbsp;41&nbsp;48&nbsp;21&nbsp;21", "tel:+33241482121"),
        ("02.41.48.21.21", "tel:+33241482121"),
        ("0 800 23 13 13", "tel:+33800231313"),
        ("0 980 980 930", "tel:+33980980930"),
        ("+33 2 41 48 21 21", "tel:+33241482121"),
        ("+33 (0)2 41 48 21 21", "tel:+33241482121"),
        # Overseas departments have their own country codes.
        ("02 62 90 50 50", "tel:+262262905050"),
        ("06 39 12 34 56", "tel:+262639123456"),
        ("05 90 89 10 10", "tel:+590590891010"),
        ("05 94 39 50 50", "tel:+594594395050"),
        ("06 96 12 34 56", "tel:+596696123456"),
    ],
)
def test_a_full_number_becomes_a_phone_link(text, href):
    shown = re.sub(
        "[ \\u00a0\\u202f]", "&nbsp;", text
    )  # it does not break over two lines
    assert patched(f"<p>Angers : {text}, à toute heure.</p>") == (
        f'<p>Angers : <a href="{href}">{shown}</a>, à toute heure.</p>'
    )


def test_a_number_before_a_full_stop_or_in_bold():
    link = '<a href="tel:+33241482121">02&nbsp;41&nbsp;48&nbsp;21&nbsp;21</a>'
    assert (
        patched("<p>Au <strong>02 41 48 21 21</strong>.</p>")
        == f"<p>Au <strong>{link}</strong>.</p>"
    )
    assert patched("<p>Au 02 41 48 21 21.</p>") == f"<p>Au {link}.</p>"
    assert (
        patched("<p>Téléphone :&nbsp;02 41 48 21 21</p>")
        == f"<p>Téléphone :&nbsp;{link}</p>"
    )


@pytest.mark.parametrize(
    "text",
    [
        "10.1016/02 41 48 21 21",
        "102 41 48 21 21",
        "02 41 48 21 21 45",
        "02 41 48 21",
        "CIP 34009 300 123 4 5",
        "0241482121",
        "+44 0800 123 456",
        "+32 (0)2 41 48 21 21",
        # Left to the writer: the check reports them.
        "02-41-48-21-21",
        "02 41 48 21 21 24 h/24",
        "02 41 48 21 21 123",
        "+33 02 41 48 21 21",
        "+33241482121",
    ],
)
def test_other_figures_are_left_alone(text):
    assert patched(f"<p>{text}</p>") == f"<p>{text}</p>"


@pytest.mark.parametrize(
    "before, number, after",
    [
        ("Difficulté à respirer : appelez le ", "15", "."),
        ("Appelez le ", "15", " si vous avez du mal à respirer."),
        ("Appelez le&nbsp;", "15", " (SAMU)."),
        ("Idées de suicide : appelez le ", "3114", " (gratuit, jour et nuit)."),
        ("Fainting: call ", "15", "."),
        ("Pour arrêter de fumer, appelez le ", "39 89", "."),
    ],
)
def test_a_short_number_to_call_becomes_a_phone_link(before, number, after):
    digits = number.replace(" ", "")
    assert patched(f"<p>{before}{number}{after}</p>") == (
        f'<p>{before}<a href="tel:{digits}">{number.replace(" ", "&nbsp;")}</a>{after}</p>'
    )


def test_every_short_number_of_a_sentence():
    assert patched(
        "<p>Méthadone : appeler le 15, le 18 ou le 112, administrer.</p>"
    ) == (
        '<p>Méthadone : appeler le <a href="tel:15">15</a>, le <a href="tel:18">18</a>'
        ' ou le <a href="tel:112">112</a>, administrer.</p>'
    )
    assert patched(
        "<p><strong>Emergency: call 15</strong> (SAMU) <strong>or 112</strong> (Europe)</p>",
        "en",
    ) == (
        '<p><strong>Emergency: call <a href="tel:15">15</a></strong> (SAMU)'
        ' <strong>or <a href="tel:112">112</a></strong> (Europe)</p>'
    )


@pytest.mark.parametrize(
    "text",
    [
        "Depuis le 15 janvier 2020, les AINS ne sont plus en libre accès.",
        "Appelez-nous avant le 15 mars.",
        "Appelez avant le 15/03/2026.",
        "Mis à jour le 15.",
        "Les cas graves dans les 15 jours.",
        "Appelez si la dose dépasse 15 mg ou 18 mg.",
        "Appelez si les 15 ans ne sont pas atteints.",
        "Appelez si la température dépasse le 39,5.",
        "Appelez le médecin. Le traitement finit le 15.",
        "Voir les pages 112 et 113.",
        "Appelez votre médecin le 15 du mois.",
        "Appelez le 15 du mois.",
        "Appelez-nous le 15 ou le 18 décembre.",
        "Appelez le 15 ou le 18 décembre.",
        "Appelez le CRPV le 15 sept. 2026.",
        "Appelez le 15 sept.",
        "Le médicament appelé X a été retiré le 17.",
        "Appelez le cabinet, au 18 rue de Caen.",
        "Appelez le <strong>15</strong> mars.",
        "Appelez le 15/03.",
        "Nous avons dû appeler 15 patients.",
        "We call 15 patients.",
        "Les prises de sang faites le 15, puis le 18, étaient normales.",
        "Prise de sang à faire le 15.",
        "SAMU (15, rue de Caen)",
        "Appelez le 15 ou le lundi suivant.",
        # Left to the writer: the check reports them.
        "Contactez le 15.",
        "SAMU : 15",
        "L'appel au 3237 est payant.",
        "Appelez le 15 maintenant.",
        "Appelez le 15, 24 h/24.",
    ],
)
def test_a_date_a_dose_or_a_page_is_not_a_number_to_call(text):
    assert patched(f"<p>{text}</p>") == f"<p>{text}</p>"


def test_a_number_next_to_one_already_linked():
    linked = '<a href="tel:15">15</a>'
    assert patched(f"<p>Appelez le {linked} ou le 112.</p>") == (
        f'<p>Appelez le {linked} ou le <a href="tel:112">112</a>.</p>'
    )


def test_the_calling_word_does_not_reach_the_next_block():
    text = (
        "<ul><li>Appelez votre médecin</li><li>ou le 15 du mois</li><li>le 18</li></ul>"
    )
    assert patched(text) == text


# ---------- Emails ----------


def test_an_email_becomes_a_mail_link():
    link = '<a href="mailto:pharmacovigilance@chu-caen.fr">pharmacovigilance@chu-caen.fr</a>'
    assert (
        patched("<td>CRPV : pharmacovigilance@chu-caen.fr.</td>")
        == f"<td>CRPV : {link}.</td>"
    )


def test_a_number_and_an_email_in_the_same_text():
    assert patched("<td>Caen : 02 31 06 46 72, a.b@chu-caen.fr</td>") == (
        '<td>Caen : <a href="tel:+33231064672">02&nbsp;31&nbsp;06&nbsp;46&nbsp;72</a>,'
        ' <a href="mailto:a.b@chu-caen.fr">a.b@chu-caen.fr</a></td>'
    )


@pytest.mark.parametrize("before", ["", "Courriel : ", "&nbsp;", "(", "« "])
def test_an_email_that_stands_alone(before):
    link = '<a href="mailto:x@chu-caen.fr">x@chu-caen.fr</a>'
    assert patched(f"<p>{before}x@chu-caen.fr</p>") == f"<p>{before}{link}</p>"


@pytest.mark.parametrize(
    "text",
    [
        "R&amp;D@chu-caen.fr",
        "o'brien@chu-caen.fr",
        "https://user@chu-caen.fr",
        "https://user:pass@chu-caen.fr",
        "https://a.fr/x@chu-caen.fr",
        "x@chu-caen.fr/page",
        "Courriel:x@chu-caen.fr",
    ],
)
def test_a_part_of_an_address_is_never_linked(text):
    assert patched(f"<p>{text}</p>") == f"<p>{text}</p>"


def test_a_line_break_or_a_note_ends_a_number():
    number = '<a href="tel:+33231064672">02&nbsp;31&nbsp;06&nbsp;46&nbsp;72</a>'
    mail = '<a href="mailto:x@chu-caen.fr">x@chu-caen.fr</a>'
    note = '<a href="#fn1"><sup>1</sup></a>'
    assert (
        patched("<p>02 31 06 46 72<br>02 31 06 46 72</p>")
        == f"<p>{number}<br>{number}</p>"
    )
    assert (
        patched("<p>x@chu-caen.fr<br>x@chu-caen.fr<br>Caen</p>")
        == f"<p>{mail}<br>{mail}<br>Caen</p>"
    )
    assert patched(f"<p>02 31 06 46 72{note}</p>") == f"<p>{number}{note}</p>"
    assert (
        patched(f"<p>Appelez le 15{note}.</p>")
        == f'<p>Appelez le <a href="tel:15">15</a>{note}.</p>'
    )


# ---------- Where nothing is linked ----------


@pytest.mark.parametrize(
    "body",
    [
        '<a href="tel:+33241482121">02 41 48 21 21</a>',
        '<a href="page.html">Appelez le <strong>15</strong>, x@chu-caen.fr</a>',
        "<script>var t = '02 41 48 21 21 x@chu-caen.fr';</script>",
        "<style>a::after { content: '02 41 48 21 21'; }</style>",
        "<svg><text>appelez le 15</text></svg>",
        "<code>02 41 48 21 21</code>",
        "<button>Appelez le 15</button>",
        "<details><summary>Appelez le 15</summary></details>",
        "<textarea>x@chu-caen.fr</textarea>",
        "<!-- 02 41 48 21 21 -->",
        '<img alt="appelez le 15, 02 41 48 21 21">',
        '<p aria-hidden="true">02 41 48 21 21</p>',
        "<p hidden>02 41 48 21 21</p>",
    ],
)
def test_links_code_drawings_and_hidden_text_are_left_alone(body):
    assert patched(body) == body


def test_the_text_after_a_skipped_element_is_read_again():
    assert patched('<p><a href="x.html">A</a> 02 41 48 21 21</p>') == (
        '<p><a href="x.html">A</a> <a href="tel:+33241482121">02&nbsp;41&nbsp;48&nbsp;21&nbsp;21</a></p>'
    )


def test_the_head_is_left_alone():
    head = '<title>02 41 48 21 21</title><meta name="d" content="x@chu-caen.fr">'
    out = lp.patch(page("").replace("<title>T</title>", head), SITE)
    assert "<a " not in out


# ---------- Links to other sites ----------


def test_an_outside_link_opens_a_new_tab_and_says_so():
    assert patched('<a href="https://ansm.sante.fr/x">ANSM</a>') == (
        '<a href="https://ansm.sante.fr/x" target="_blank" rel="noopener"'
        ' aria-describedby="lien-nouvel-onglet">ANSM</a>'
    )
    assert DESCRIPTION in lp.patch(page("<p>x</p>"), SITE)
    assert "opens in a new tab" in lp.patch(page("<p>x</p>", "en"), SITE)


def test_http_and_protocol_relative_links_are_outside_links():
    for href in ("http://example.com/", "//example.com/", "HTTPS://EXAMPLE.COM/"):
        assert 'target="_blank"' in patched(f'<a href="{href}">x</a>')


@pytest.mark.parametrize(
    "href",
    [
        "page.html",
        "../index.html#haut",
        "#haut",
        "/site/page.html",
        "https://example.org/site/",
        "https://example.org/site",
        "https://example.org/site/page.html",
        "mailto:x@chu-caen.fr",
        "tel:15",
    ],
)
def test_the_sites_own_pages_mails_and_phones_stay_in_the_same_tab(href):
    body = f'<a href="{href}">x</a>'
    assert patched(body) == body


def test_a_neighbour_on_the_same_host_is_another_site():
    assert 'target="_blank"' in patched(
        '<a href="https://example.org/site-autre/">x</a>'
    )
    assert 'target="_blank"' in patched('<a href="https://example.org/">x</a>')


def test_the_attributes_already_there_are_kept():
    tag = '<a class="c" rel="{rel}" target="{target}" aria-describedby="{by}" href="https://a.fr/?a=1&amp;b=2">x</a>'
    before = tag.format(rel="license", target="_self", by="d")
    assert patched(before) == tag.format(
        rel="license noopener", target="_blank", by="d lien-nouvel-onglet"
    )


def test_a_tag_over_several_lines_and_a_greater_than_in_an_attribute():
    out = patched('<a title="a > b"\n   href="https://a.fr/">x</a> 02 41 48 21 21')
    assert out.startswith('<a title="a > b"\n   href="https://a.fr/" target="_blank"')
    assert out.endswith(
        '<a href="tel:+33241482121">02&nbsp;41&nbsp;48&nbsp;21&nbsp;21</a>'
    )


# ---------- The step as a whole ----------


def test_a_second_run_changes_nothing():
    html = page(
        '<p>Appelez le 15, 02 41 48 21 21, x@chu-caen.fr, <a href="https://a.fr/">a</a></p>'
    )
    once = lp.patch(html, SITE)
    assert lp.patch(once, SITE) == once


def test_the_rest_of_the_page_is_kept_as_it_is():
    html = page(
        "<p>Été &amp; &eacute;té &lt;b&gt; à 5 %<br>\r\n<em>x</em></p>\n<!-- c -->"
        "<script>if (a < b) { x('</p>'); }</script>"
    )
    assert lp.patch(html, SITE).replace(DESCRIPTION + "\n", "") == html


def test_a_page_without_body_stops_the_build():
    with pytest.raises(ValueError, match="body"):
        lp.patch("<html><p>x</p></html>", SITE)


def test_the_site_address_comes_from_the_configuration(tmp_path):
    config = tmp_path / "_quarto.yml"
    config.write_text(
        'website:\n  site-url: "https://example.org/site/"  # x\n', encoding="utf-8"
    )
    assert lp.site_url(config) == "https://example.org/site/"
    config.write_text("website:\n  title: x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="site-url"):
        lp.site_url(config)


def test_the_project_declares_its_address_and_the_step():
    assert lp.site_url().startswith("https://")
    config = (lp.ROOT / "_quarto.yml").read_text(encoding="utf-8")
    assert "- tools/build/liens_postprocess.py" in config


def test_main_patches_the_files_and_keeps_their_line_endings(tmp_path, capsys):
    file = tmp_path / "p.html"
    file.write_bytes(page("<p>02 41 48 21 21</p>").replace("\n", "\r\n").encode())
    assert lp.main([str(file), str(tmp_path / "absent.html")]) == 0
    raw = file.read_bytes()
    assert b'<a href="tel:+33241482121">' in raw
    assert b"\r\r\n" not in raw
    assert raw.count(b"\n") == raw.count(b"\r\n") + 1  # the description's own line
    assert "1 page" in capsys.readouterr().out
