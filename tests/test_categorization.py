from budget_core import CategoryMap, Transaction
from budget_core.categorization import (
    build_color_map,
    categorize,
    categorize_all,
    refine_categories,
    suggest_keyword,
)


def test_categorize_matches_keyword(categories: CategoryMap) -> None:
    assert categorize("REWE SAGT DANKE", categories) == "Lebensmittel"


def test_categorize_is_case_insensitive(categories: CategoryMap) -> None:
    assert categorize("rewe sagt danke", categories) == "Lebensmittel"


def test_categorize_uses_explicit_fallback(categories: CategoryMap) -> None:
    # Uses the given category catalog only -- fallback isn't derived from
    # some hidden "last item" convention, it's this parameter.
    assert categorize("UNBEKANNTE BUCHUNG", categories, fallback="Andere") == "Andere"


def test_categorize_default_fallback_is_sonstiges(categories: CategoryMap) -> None:
    assert categorize("UNBEKANNTE BUCHUNG", categories) == "Sonstiges"


def test_categorize_all_sets_both_category_and_auto_category(
    transactions: list[Transaction], categories: CategoryMap
) -> None:
    categorize_all(transactions, categories)
    rewe = transactions[0]
    assert rewe.category == "Lebensmittel"
    assert rewe.auto_category == "Lebensmittel"
    assert rewe.category == rewe.auto_category


def test_suggest_keyword_picks_longest_token() -> None:
    assert suggest_keyword("FRESSNAPF TIERBEDARF MUENCHEN") == "tierbedarf"


def test_suggest_keyword_returns_none_for_no_candidate() -> None:
    assert suggest_keyword("12 34") is None


def test_refine_categories_does_not_mutate_input(categories: CategoryMap) -> None:
    original_keywords = list(categories["Sonstiges"].keywords)
    refine_categories(categories, [("FRESSNAPF TIERBEDARF", "Sonstiges")])
    assert categories["Sonstiges"].keywords == original_keywords


def test_refine_categories_adds_learned_keyword(categories: CategoryMap) -> None:
    refined = refine_categories(categories, [("FRESSNAPF TIERBEDARF", "Sonstiges")])
    assert "tierbedarf" in refined["Sonstiges"].keywords


def test_refine_categories_skips_keyword_already_used_elsewhere(categories: CategoryMap) -> None:
    # "rewe" already belongs to Lebensmittel -- a correction that would
    # suggest it for a different category must not create a conflict.
    refined = refine_categories(categories, [("REWE SONDERANGEBOT", "Sonstiges")])
    assert "rewe" not in refined["Sonstiges"].keywords


def test_refine_categories_ignores_unknown_target_category(categories: CategoryMap) -> None:
    # A correction naming a category that isn't in the catalog is a no-op,
    # not a crash -- there's simply nowhere to attach the learned keyword.
    refined = refine_categories(categories, [("FRESSNAPF TIERBEDARF", "Nichtvorhanden")])
    assert refined == categories


def test_build_color_map_is_stable_across_reordering(categories: CategoryMap) -> None:
    # Colors are assigned over category names sorted alphabetically, not
    # by insertion order -- reordering the catalog must not change
    # anyone's color.
    forward = build_color_map(categories)
    reordered = dict(reversed(categories.items()))
    assert forward == build_color_map(reordered)


def test_build_color_map_covers_every_category(categories: CategoryMap) -> None:
    color_map = build_color_map(categories)
    assert set(color_map) == set(categories)


def test_build_color_map_no_collisions_within_palette_size(categories: CategoryMap) -> None:
    # Found via integration testing during implementation: an earlier
    # hash-based design (crc32(name) % len(palette)) fixed color stability
    # across reordering but didn't guarantee distinctness -- 4 of 11
    # default categories collided into 2 colors. Sorting-then-positional
    # assignment keeps stability AND guarantees no collisions whenever the
    # catalog fits within the palette.
    color_map = build_color_map(categories)
    assert len(set(color_map.values())) == len(categories)
