import numpy as np

from scripts.add_font_match_families import match_families


def style(family, name, source=None):
    row = {"family_name": family, "style_name": name, "slug": family.lower().replace(" ", "-"), "foundry": ""}
    return {**row, "source": source} if source else row


def names(styles, vectors):
    return {i: m["match_family"]["family_name"] for i, m in match_families(styles, vectors).items() if "match_family" in m}


def test_shared_style_is_ranked_once_and_keeps_both_listings():
    styles = [style("Acumin", "Acumin Pro Bold", "adobe"), style("Acumin", "Acumin Pro Thin", "adobe"),
              style("Acumin Variable", "Bold", "adobe"), style("Acumin Variable", "Condensed Bold", "adobe")]
    matches = match_families(styles, [[1, 0]] * 4)
    plain, variable = {"family_name": "Acumin", "slug": "acumin"}, {"family_name": "Acumin Variable", "slug": "acumin-variable"}
    both = [plain, {**variable, "twin": True}]
    # Thin and Condensed Bold exist in one listing only, so each stays where it is.
    assert matches == {0: {"adobe_listings": both}, 2: {"match_family": plain, "adobe_listings": both}}


def test_plain_font_file_family_is_not_given_an_adobe_page():
    styles = [style("Space Grotesk", "Space Grotesk Bold"), style("Space Grotesk Variable", "Space Grotesk Variable Bold", "adobe"),
              style("Lonely Variable", "Lonely Variable Regular", "adobe")]
    matches = match_families(styles, [[1, 0], [1, .1], [1, 0]])
    assert set(matches) == {0, 1}
    assert [x["family_name"] for x in matches[1]["adobe_listings"]] == ["Space Grotesk Variable"]


def test_style_filed_under_parent_matches_its_own_family():
    styles = [style("Montserrat", "Montserrat Light"), style("Montserrat Alternates", "Montserrat Alternates Light"),
              style("Montserrat", "Montserrat Alternates Light", "adobe"),      # same full name
              style("Montserrat", "Montserrat Alternates Thin", "adobe"),       # name starts with the family
              style("Montserrat", "Montserrat Thin", "adobe")]
    assert names(styles, [[1, 0]] * 5) == {2: "Montserrat Alternates", 3: "Montserrat Alternates"}


def test_names_alone_are_not_enough():
    styles = [style("Monni", "Monni Regular"), style("Monni Variable", "Monni Variable Regular", "adobe"),
              style("Other Sans", "Other Sans Bold"), style("Other", "Other Sans Bold", "adobe")]
    assert names(styles, np.array([[1, 0], [0, 1], [1, 0], [0, 1]])) == {}


def test_font_files_are_never_refiled_by_style_name():
    styles = [style("Arial", "Arial Narrow Bold"), style("Arial Narrow", "Arial Narrow Bold")]
    assert names(styles, [[1, 0], [1, 0]]) == {}
