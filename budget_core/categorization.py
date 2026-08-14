"""Categorization: assigning, learning, and color-mapping budget categories.

Pure module — no filesystem or PDF access. Everything here is a function of
its arguments; category_io.py is the only place category *files* get read.
"""

import re

from .models import Category, CategoryMap, Transaction
from .compat import normalize_text

DEFAULT_CATEGORIES: CategoryMap = {
    c.name: c
    for c in [
        Category("Lebensmittel", ["rewe", "edeka", "aldi", "lidl", "kaufland", "netto", "supermarkt"]),
        Category("Restaurants", ["restaurant", "cafe", "café", "bäckerei", "lieferando", "uber eats"]),
        Category(
            "Transport",
            ["deutsche bahn", "db vertrieb", "tankstelle", "shell", "aral", "esso", "bvg", "mvv", "parken"],
        ),
        Category("Wohnen", ["miete", "hausverwaltung", "nebenkosten"]),
        Category(
            "Nebenkosten",
            ["stadtwerke", "stromanbieter", "vodafone", "telekom", "o2", "internet", "gasanbieter"],
        ),
        Category("Abonnements", ["netflix", "spotify", "amazon prime", "disney+", "abo"]),
        Category("Einkaufen", ["amazon", "media markt", "saturn", "zalando", "ebay"]),
        Category("Gesundheit", ["apotheke", "arztpraxis", "zahnarzt", "krankenkasse"]),
        Category("Unterhaltung", ["kino", "konzert", "eventim", "steam"]),
        Category("Einkommen", ["gehalt", "lohn", "gutschrift"]),
        Category("Sonstiges", []),  # Auffangkategorie -- nur Konvention, siehe categorize()'s `fallback`
        Category("Ausgeschlossen", [], True),  # manuell only, siehe summarize()'s `excluded_category`
    ]
}

# Gut unterscheidbare, aber dezente Pastelltöne (Text bleibt darüber lesbar).
COLOR_PALETTE: list[str] = [
    "#FFB6CB", "#92CA7D", "#BFCBFF", "#F4A16C", "#83E1DB",
    "#E19BDF", "#D6D28C", "#6DC0FE", "#FFB9B8", "#6FCF99",
    "#D1C4FF", "#E6AB5A",
]

_KEYWORD_TOKEN_PATTERN = re.compile(r"[A-Za-zÄÖÜäöüß]{4,}")


def categorize(description: str, categories: CategoryMap, *, fallback: str = "Sonstiges") -> str:
    """Return the name of the first category (in `categories`' insertion
    order) whose keyword matches `description`.

    `fallback` is returned if nothing matches — an explicit parameter
    rather than a hardcoded literal, so a category catalog that doesn't
    define a "Sonstiges"-equivalent still behaves predictably.
    """
    text = normalize_text(description).lower()
    for category in categories.values():
        if any(keyword in text for keyword in category.keywords):
            return category.name
    return fallback


def categorize_all(transactions: list[Transaction], categories: CategoryMap) -> None:
    """Categorize every transaction in place, setting BOTH `.category` and
    `.auto_category` to the same value.

    This is the single place that sync happens — callers never need to
    remember to set `.auto_category` themselves after calling `categorize()`
    in a loop.
    """
    for txn in transactions:
        txn.category = categorize(txn.description, categories)
        txn.auto_category = txn.category


def suggest_keyword(description: str) -> str | None:
    """Suggest a single keyword to represent `description` (the longest
    alphabetic token), or None if no reasonable candidate exists."""
    tokens = _KEYWORD_TOKEN_PATTERN.findall(normalize_text(description).lower())
    if not tokens:
        return None
    return max(tokens, key=len).lower()


def build_color_map(categories: CategoryMap) -> dict[str, str]:
    """Assign each category a color from COLOR_PALETTE.

    Colors are assigned by position over category NAMES sorted
    alphabetically, not by `categories`' insertion order — so two calls
    with the same set of category names produce the same colors
    regardless of ordering (fixes colors shifting if a category file gets
    reordered), while still guaranteeing distinct categories get distinct
    colors whenever len(categories) <= len(COLOR_PALETTE) (a hash-based
    assignment cannot guarantee this — collisions are common with only 12
    palette slots).
    """
    return {name: COLOR_PALETTE[i % len(COLOR_PALETTE)] for i, name in enumerate(sorted(categories))}
