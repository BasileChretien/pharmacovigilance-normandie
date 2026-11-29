"""Tests for tools/build/revues_commun.py: what is done to text read from outside (titles,
DOIs) before the site shows it."""

import pytest
import revues_commun as rc

# --- titles ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("brut", "propre"),
    [
        # Titles as Crossref gave them on 29/11/2026: face markup on its own lines.
        (
            "Validation of\n                    <scp>ICD</scp>\n                    ‐10‐\n"
            "                    <scp>CM</scp>\n                    Codes for Bleeding",
            "Validation of ICD‐10‐CM Codes for Bleeding",
        ),
        (
            "Selective Prescribing of First‐Line\n <scp>SGLT2</scp>\n Inhibitor and\n"
            " <scp>GLP</scp>\n ‐1\n <scp>RA</scp>\n in Adults",
            "Selective Prescribing of First‐Line SGLT2 Inhibitor and GLP‐1 RA in Adults",
        ),
        (
            "The\n <scp>ATT</scp>\n ,\n <scp>ATE</scp>\n , or\n <scp>ATO</scp>\n ?",
            "The ATT, ATE, or ATO?",
        ),
        (
            "Network (\n <scp>HERON</scp>\n ‐\n <scp>UK</scp>\n ), A Network",
            "Network (HERON‐UK), A Network",
        ),
        (
            "Trends in Janus Kinase Inhibitor (\n <scp>JAKi</scp>\n ) Use",
            "Trends in Janus Kinase Inhibitor (JAKi) Use",
        ),
        (
            "Risk of\n <i>Clostridioides difficile</i>\n infection",
            "Risk of Clostridioides difficile infection",
        ),
        ("HbA\n <sub>1c</sub>\n and weight", "HbA1c and weight"),
        ("VigiBase\n <sup>®</sup>\n , 2010–2024", "VigiBase®, 2010–2024"),
        (
            'Dose of <mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML">'
            "<mml:mi>α</mml:mi></mml:math>-blockers",
            "Dose of α-blockers",
        ),
        # Entities, once or twice escaped, and escaped markup.
        ("Drugs &amp; Aging", "Drugs & Aging"),
        ("Drugs &amp;amp; Aging", "Drugs & Aging"),
        ("&lt;i&gt;Listeria&lt;/i&gt; in pregnancy", "Listeria in pregnancy"),
        # A literal "<" is not markup.
        ("Infants aged &lt; 3 months and p<0.05", "Infants aged < 3 months and p<0.05"),
        # French spaces are kept: no line may start with the colon.
        ("Méthadone\xa0: état des lieux", "Méthadone\xa0: état des lieux"),
        ("  Two\tspaces \r\n here ", "Two spaces here"),
    ],
)
def test_crossref_markup_becomes_plain_text(brut, propre):
    assert rc.titre_propre(brut) == propre


def test_characters_that_hide_or_reorder_text_are_removed():
    # Bidirectional override, zero-width space, soft hyphen, control character.
    assert (
        rc.titre_propre("Safe\u202e eruc\u202c\u200b dr\xadug\x07") == "Safe eruc drug"
    )
    assert rc.titre_propre("One\u2028two") == "One two"


@pytest.mark.parametrize("brut", [None, 3, "", "  ", "<i></i>", "…", ["x"]])
def test_a_title_without_words_is_refused(brut):
    assert rc.titre_propre(brut) is None


def test_an_endless_title_is_cut_at_a_word():
    titre = rc.titre_propre("word " * 400)
    assert len(titre) <= rc.TITRE_MAX + 2 and titre.endswith("word …")


# --- DOIs --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("brut", "doi"),
    [
        ("10.1007/s40264-026-01756-5", "10.1007/s40264-026-01756-5"),
        ("10.1016/S0040-5957(26)00153-8", "10.1016/s0040-5957(26)00153-8"),
        ("https://doi.org/10.1002/PDS.70536", "10.1002/pds.70536"),
        ("doi:10.1177/20420986251414591", "10.1177/20420986251414591"),
    ],
)
def test_a_valid_doi_is_kept_without_its_prefix(brut, doi):
    assert rc.doi_valide(brut) == doi


@pytest.mark.parametrize(
    "brut",
    [
        None,
        7,
        "",
        "javascript:alert(1)",
        "https://evil.example/10.1002/pds.70536",
        "10.1002/pds.70536?af=R",
        "10.1002/pds.70536#x",
        '10.1002/pds"onmouseover=alert(1)',
        "10.1002/pds<script>",
        "10.1002/pds 70536",
        "10.1002/../../evil",
        "10.1002//evil.example",
        "10.1002/",
        "10.12/x",
        "10.１００２/pds.1",  # full-width digits
        "10.1002/pds.1\n",
        "10.1002/" + "x" * 300,
    ],
)
def test_anything_else_is_refused(brut):
    assert rc.doi_valide(brut) is None


def test_links_only_go_to_doi_org():
    assert rc.lien_doi("10.1002/pds.70536") == "https://doi.org/10.1002/pds.70536"
    assert (
        rc.lien_doi("10.1016/s0040-5957(26)00153-8")
        == "https://doi.org/10.1016/s0040-5957(26)00153-8"
    )
    with pytest.raises(ValueError):
        rc.lien_doi("javascript:alert(1)")


def test_a_doi_is_found_in_a_feed_link_or_identifier():
    assert (
        rc.doi_dans("https://onlinelibrary.wiley.com/doi/10.1002/pds.70536?af=R")
        == "10.1002/pds.70536"
    )
    assert (
        rc.doi_dans(
            "https://www.tandfonline.com/doi/full/10.1080/14740338.2026.2758532"
        )
        == "10.1080/14740338.2026.2758532"
    )
    assert rc.doi_dans("doi:10.1177/20420986251414591") == "10.1177/20420986251414591"
    assert (
        rc.doi_dans(
            "https://www.sciencedirect.com/science/article/pii/S0040595726001691"
        )
        is None
    )


# --- retractions, corrections ------------------------------------------------


@pytest.mark.parametrize(
    ("types", "titre", "nature"),
    [
        (["retraction"], "Retraction Note: Hydroxyethylstarch", "retractation"),
        (["withdrawal"], "Any title", "retractation"),
        (["removal"], "Any title", "retractation"),
        (["partial_retraction"], "Any title", "retractation-partielle"),
        (["partial_retraction", "retraction"], "Any title", "retractation"),
        (["correction"], "Correction: Medications and G6PD", "correction"),
        (["erratum"], "Any title", "correction"),
        (["corrigendum"], "Any title", "correction"),
        (["addendum"], "Any title", "correction"),
        (["expression_of_concern"], "Any title", "mise-en-garde"),
        (["Expression of Concern"], "Any title", "mise-en-garde"),
        (["correction", "retraction"], "Any title", "retractation"),
        # A type this script does not know is still a notice, never a plain article.
        (["something_new"], "Any title", "correction"),
        # No metadata (RSS): the title alone.
        ([], "Statement of retraction: clinical adverse events", "retractation"),
        ([], "Retraction: Some study", "retractation"),
        ([], "Retraction notice to “Some study”", "retractation"),
        ([], "Notice of Retraction: Some study", "retractation"),
        ([], "Expression of Concern: Some study", "mise-en-garde"),
        ([], "Correction to “Risk of Heart Failure”", "correction"),
        ([], "Corrigendum to “Thrombotic events”", "correction"),
        ([], "Erratum: Some study", "correction"),
        ([], "Publisher Correction: Some study", "correction"),
        # In French (Therapies).
        ([], "Erratum à « Thrombotic events after vaccine »", "correction"),
        ([], "Corrigendum de l’article « X »", "correction"),
        ([], "Rectificatif : X", "correction"),
        ([], "Rétractation : X", "retractation"),
        ([], "Avis de rétractation de l'article « X »", "retractation"),
        ([], "Rétractation de l’article paru en 2020", "retractation"),
        ([], "Rétractation à « X »", "retractation"),
        ([], "Rétractation à la demande des auteurs : X", "a-verifier"),
        ([], "Rétractation à propos de l’article « X »", "a-verifier"),
        ([], "Rétractation de l’article", "retractation"),
        ([], "Retraction de l'article « X »", "retractation"),
        ([], "Correction à : X", "correction"),
        ([], "Correction à\xa0« X »", "correction"),
        ([], "Correction à ‘X’", "correction"),
        ([], "Correction de l’article « X »", "correction"),
        ([], "Correction à l’article “X”", "correction"),
        ([], "Correction de l'article paru dans Thérapies", "correction"),
        ([], "Publisher’s Erratum to: Some study", "correction"),
        ([], "Publisher's Erratum: Some study", "correction"),
        ([], "Author’s Corrigendum: Some study", "correction"),
        ([], "Author Correction: Some study", "correction"),
        ([], "Publisher Erratum: Some study", "correction"),
        # Perhaps a notice, perhaps a subject: the mark is neutral.
        ([], "Rétractation à distance des cicatrices sous corticoïdes", "a-verifier"),
        ([], "Rétractation de « X »", "a-verifier"),
        ([], "Avis de rétractation des auteurs", "a-verifier"),
        (["correction"], "Rétractation à distance", "correction"),
        # Titles that only look like notices.
        ([], "Correction à domicile de l'hypokaliémie : étude de cohorte", None),
        ([], "Correction de l'article dentaire", None),
        ([], "Correction-dose insulin: a trial", None),
        ([], "Erratum Records in pharmacy", None),
        ([], "Correction of hyponatraemia with tolvaptan: a cohort study", None),
        ([], "Retraction of the gingiva under epinephrine", None),
        ([], "Drug Brand Switching: A Regulatory Perspective", None),
    ],
)
def test_notices_are_recognised(types, titre, nature):
    assert rc.nature(types, titre) == nature


@pytest.mark.parametrize(
    ("types", "titre", "etat"),
    [
        (["retraction"], "Some study", "retracte"),
        (["correction", "retraction"], "Some study", "retracte"),
        (["withdrawal"], "Some study", "retracte"),
        (["expression_of_concern"], "Some study", "mise-en-garde"),
        (["correction"], "Some study", "corrige"),
        (["new_version"], "Some study", None),
        (["partial_retraction"], "Some study", "retracte-en-partie"),
        # Retracted and reinstated, in whatever order: the mark sends to the journal.
        (["retraction", "reinstatement"], "Some study", "a-verifier"),
        (["retraction", "reinstatement", "retraction"], "Some study", "a-verifier"),
        (["reinstatement"], "RETRACTED: Some study", "a-verifier"),
        (["partial_retraction", "reinstatement"], "Some study", "a-verifier"),
        # A reinstatement alone says nothing of a retraction, and hides nothing.
        (["correction", "reinstatement"], "Some study", "corrige"),
        (["expression_of_concern", "reinstatement"], "Some study", "mise-en-garde"),
        (["reinstatement"], "Some study", None),
        ([], "RETRACTED: Some study", "retracte"),
        ([], "RETRACTED ARTICLE: Some study", "retracte"),
        ([], "[Retracted] Some study", "retracte"),
        ([], "WITHDRAWN: Some study", "retracte"),
        ([], "Withdrawn medicines in Europe: a review", None),
        ([], "Some study", None),
    ],
)
def test_updated_articles_are_recognised(types, titre, etat):
    assert rc.etat(types, titre) == etat


# --- language ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("titre", "langue"),
    [
        # Two French titles of Therapies that Crossref says are in English.
        (
            "QuizzOpio : une intervention éducative innovante pour réduire les risques",
            "fr",
        ),
        ("Évolution des impacts des informations institutionnelles", "fr"),
        (
            "Fentanyl transdermique : bilan national d’addictovigilance 2023–2025",
            "fr",
        ),
        (
            "Secondary cancer after CAR-T cell therapy: A French pharmacovigilance analysis",
            "en",
        ),
        ("Physiopathology of severe drug-induced skin reactions", "en"),
        # No function word: the accents, or a no-break space before a colon.
        ("Hépatites médicamenteuses", "fr"),
        ("Vaccins : actualités", "fr"),
        ("Vaccins\xa0: aspects cliniques", "fr"),
        ("Organoïdes, organes sur puce, complex in vitro model : définitions", "fr"),
        # No function word: an English word.
        ("Drug-induced glomerular diseases", "en"),
        ("Clozapine, a case\xa0report", "en"),
        ("Platform trials", "en"),
        ("Ipomoea: A case-series", "en"),
        ("Iatrogenic Cushing's disease", "en"),
        # Single letters are not words of French; elisions are.
        ("Vitamin D and L-dopa", "en"),
        ("Vitamin K's effects", "en"),
        ("L’S-warfarine in vitro", "fr"),
        ("D'autres effets", "fr"),
        # A sign of French, whatever the English words: never English.
        ("L’“Health Data Hub” : premier bilan", None),
        ("L’ health literacy : bilan", None),
        ("Bulletin n° 12 - Drug Safety Update", None),
        ("Bulletin N° 12 - Drug Safety Update", None),
        ("Bilan du programme Drugs for Neglected Diseases", None),
        ("Commentaire sur “The safety of drugs in pregnancy”", None),
        ("Cannabinoïdes (drug checking)", None),
        ("Traitement opioïdes - drug checking", None),
        ("Évaluation Hospital at Home", None),
        ("2ème rencontre drug checking", None),
        ("1ère rencontre Drug Safety", None),
        ("1er bilan drug safety", None),
        ("Opioïdes² - drug checking", None),
        ("LE DRUG CHECKING : bilan", None),
        ("BULLETIN DES VIGILANCES - Drug Safety Update", None),
        ("SÉCURITÉ - Drug Safety Update", None),
        ("ÉTUDE: drug checking", None),
        ("Vaccins et SÉCURITÉ: the drugs", None),
        ("Insulines de Novo Nordisk - Drug Safety Update", None),
        ("Drug checking: jusqu’ici", None),
        ("Drug checking: aujourd’hui", None),
        ("DRUG CHECKING : QU’EST-CE ?", None),
        ("Vaccins\u202f: Drug Safety Update", None),
        ("Vaccins : Drug Safety Update", None),
        ("«Drug Safety Update»", None),
        ("1ER BILAN DRUG SAFETY", None),
        ("2E RENCONTRE DRUG SAFETY", None),
        ("DRUG CHECKING: AUJOURD’HUI", None),
        ("COVID-19 - Évaluation Hospital at Home", None),
        ("AT1 - Évaluation Hospital at Home", None),
        # Words that only look English.
        ("Criblage In Vitro", None),
        ("CRIBLAGE IN CELLULO", None),
        ("In Memoriam Professeur Dupont", None),
        ("In memoriam Professeur Dupont", None),
        ("Suivi 1 an sous lithium", "fr"),
        ("Suivi 1 an, lithium", None),
        ("Criblage in cellulo", None),
        ("Toxicité in-vitro", None),
        ("Antagonistes AT1 : hypotension", "fr"),
        ("Antagonistes AT1", None),
        # Words that only look French: names, acronyms, Latin.
        ("Drug interactions studied in vitro: a review of the data", "en"),
        ("Is it carcinogenic in utero?", "en"),
        ("COVID-19: Guillain-Barré syndrome after vaccination", "en"),
        ("De novo psoriasis induced by a vaccine", "en"),
        ("Uterine malformation in third-generation DES daughters", None),
        ("Treatment-naïve patients with hepatitis", "en"),
        ("Naïve patients with hepatitis", "en"),
        ("ÉTUDE DRUG SAFETY", None),
        ("Vaccins: Étude drug safety", None),
        ("Pharmacovigilance in Île-de-France", None),
        # Nothing tells: not guessed.
        ("Clozapine", None),
        ("Vitamin D deficiency", None),
        ("CUSHING’S SYNDROME", None),
        ("Études in vitro", None),
        ("Suivi 1 an après traitement", "fr"),
        ("Café-au-lait spots in children", None),
        # An accent in a word with a capital: a name, or the first word of the title.
        ("Éditorial", None),
        ("Éditorial: drug safety", None),
        ("Médicaments cardiovasculaires", None),
        ("RÉACTIONS CUTANÉES MÉDICAMENTEUSES", None),
        ("Ménière disease", None),
        ("Sézary (CTCL) syndrome", None),
        ("Clozapine vs. Québec", None),
        ("Comment on B. Bégaud", None),
        ("Drug-induced Guillain-Barré syndrome: pharmacovigilance study", None),
        ("Guillain-Barré syndrome after vaccination", "en"),
        ("Le syndrome de Guillain-Barré", "fr"),
        ("Naïve Sjögren", None),
    ],
)
def test_the_language_is_read_from_the_title(titre, langue):
    assert rc.langue_titre(titre) == langue
