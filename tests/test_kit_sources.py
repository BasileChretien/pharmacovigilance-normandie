"""The kit reads its sentences from the pages (tools/build/kit_sources.py)."""

import pytest
from kit_sources import (
    NBSP,
    SourceKit,
    en_clair,
    lire,
    puces,
    puces_de_la_section,
    puces_du_bloc,
    typographie,
)

PAGE = """---
title: "Fiche d'essai"
statut: brouillon
---

::: {.texte-patient}

::: {.a-retenir}
- Premier point, sur une ligne.
- Deuxième point,
  qui continue à la ligne.
:::

### Repérer {#reperer}

Une phrase avant la liste.

- **Réflexe** : y penser.
- Lire [la fiche](autre.qmd) en entier.

Une phrase après.

- Une autre liste, qui n'est pas lue.

### Que faire

- En EHPAD : prévenir.
- En ville : appeler le 02 31 06 46 72.

::: {.quand-consulter}
- Durée à préciser [à compléter : source].
:::

:::
"""


@pytest.fixture
def racine(tmp_path):
    (tmp_path / "fiche.qmd").write_text(PAGE, encoding="utf-8")
    return tmp_path


def test_front_matter_and_body_are_read(racine):
    en_tete, corps = lire(racine / "fiche.qmd")
    assert en_tete == {"title": "Fiche d'essai", "statut": "brouillon"}
    assert corps.lstrip().startswith("::: {.texte-patient}")


def test_a_page_without_front_matter_is_refused(tmp_path):
    (tmp_path / "x.qmd").write_text("Texte.\n", encoding="utf-8")
    with pytest.raises(SourceKit, match="en-tête"):
        lire(tmp_path / "x.qmd")


def test_the_items_of_a_box_are_read_with_their_continuation_lines():
    assert puces_du_bloc(PAGE, "a-retenir") == [
        "Premier point, sur une ligne.",
        "Deuxième point, qui continue à la ligne.",
    ]
    assert puces_du_bloc(PAGE, "absent") == []


def test_only_the_first_list_under_a_heading_is_read():
    assert puces_de_la_section(PAGE, "Repérer") == ["**Réflexe** : y penser.", "Lire [la fiche](autre.qmd) en entier."]
    assert puces_de_la_section(PAGE, "Titre absent") == []


def test_bold_is_kept_and_links_keep_their_words():
    assert en_clair("**Réflexe** : y penser.") == [
        {"texte": "Réflexe", "gras": True},
        {"texte": f"{NBSP}: y penser.", "gras": False},
    ]
    assert en_clair("Lire [la fiche](autre.qmd) en entier.") == [{"texte": "Lire la fiche en entier.", "gras": False}]


def test_brackets_kept_on_purpose_are_printed():
    assert en_clair("Le code [[ATC]]{.crochets} du médicament.")[0]["texte"] == "Le code [ATC] du médicament."


@pytest.mark.parametrize("phrase", ["Durée [à compléter : source].", "Un `code`.", "Un *mot* penché."])
def test_an_unfinished_or_unsupported_sentence_is_refused(phrase):
    with pytest.raises(SourceKit):
        en_clair(phrase)


@pytest.mark.parametrize("phrase", ["Suivez la règle donnée plus bas.", "Voir le tableau ci-dessous."])
def test_a_sentence_that_points_elsewhere_on_the_page_is_refused(phrase):
    with pytest.raises(SourceKit, match="renvoi à la page"):
        en_clair(phrase)


def test_no_line_breaks_before_a_sign_or_inside_a_number():
    assert typographie("Un doute ? Appelez le 02 31 06 46 72 : « vite ».") == (
        f"Un doute{NBSP}? Appelez le 02{NBSP}31{NBSP}06{NBSP}46{NBSP}72{NBSP}: «{NBSP}vite{NBSP}»."
    )


def test_a_block_names_its_page_and_filters_its_items(racine):
    page, lues = puces(racine, {"section": "Que faire", "commence_par": "En EHPAD"}, "fiche.qmd")
    assert page == "fiche.qmd"
    assert lues == [[{"texte": f"En EHPAD{NBSP}: prévenir.", "gras": False}]]


def test_a_block_that_finds_nothing_says_where(racine):
    with pytest.raises(SourceKit, match=r"fiche\.qmd : aucune puce sous encadré \.absent"):
        puces(racine, {"bloc": "absent"}, "fiche.qmd")
    with pytest.raises(SourceKit, match="commence par « Ailleurs »"):
        puces(racine, {"section": "Que faire", "commence_par": "Ailleurs"}, "fiche.qmd")
    with pytest.raises(SourceKit, match="ni `bloc` ni `section`"):
        puces(racine, {}, "fiche.qmd")


def test_a_mark_to_complete_in_a_box_stops_the_kit(racine):
    with pytest.raises(SourceKit, match=r"fiche\.qmd, encadré \.quand-consulter : phrase à compléter"):
        puces(racine, {"bloc": "quand-consulter"}, "fiche.qmd")
