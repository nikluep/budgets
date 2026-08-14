"""Reading and writing category catalogs as JSON or CSV.

The pure codec functions (categories_from_*/categories_to_*) take and
return plain strings — no Path, no filesystem — so a malformed-input test
is just a string literal, no tempfile needed. load_categories()/
save_categories() are the thin I/O wrappers that actually touch disk.

Neither wrapper calls sys.exit() — both raise ordinary exceptions
(ValueError for an unsupported extension, FileNotFoundError for a missing
path) and leave the decision of how to present that to the caller. See
CODE_REVIEW.md §1.1 — the old load_categories() calling sys.exit() directly
could kill a running GUI session with unsaved corrections.
"""

import csv
import io
import json
from pathlib import Path

from .categorization import DEFAULT_CATEGORIES
from .compat import normalize_text
from .models import Category, CategoryMap


def _add_unique(categories: CategoryMap, category: Category) -> None:
    if category.name in categories:
        raise ValueError(f"Doppelte Kategorie in Kategoriendatei: {category.name!r}")
    categories[category.name] = category

def category_to_dict(category: Category) -> dict[str, str | list[str]]:
    d = {"name": category.name, "keywords": category.keywords}
    if category.excluded:
        d["excluded"] = "true"

    return d

def categories_from_json(text: str) -> CategoryMap:
    """Parse a JSON category catalog. Raises json.JSONDecodeError for
    invalid JSON, KeyError if an entry is missing "name", ValueError if a
    name appears more than once."""
    data = json.loads(text)
    categories: CategoryMap = {}
    for entry in data:
        category = Category(
            name=entry["name"],
            keywords=[normalize_text(k).lower() for k in entry.get("keywords", [])],
            excluded=entry.get("excluded", "").lower() == "true"
        )
        _add_unique(categories, category)
    return categories

def categories_to_json(categories: CategoryMap) -> str:
    """Serialize a category catalog to JSON text."""

    data = [category_to_dict(c) for c in categories.values()]
    return json.dumps(data, ensure_ascii=False, indent=2)


def categories_from_csv(text: str) -> CategoryMap:
    """Parse a CSV category catalog (header 'name,keywords', keywords
    ';'-separated). Raises KeyError if the 'name' column is missing,
    ValueError if a name appears more than once."""
    categories: CategoryMap = {}
    for row in csv.DictReader(io.StringIO(text)):
        if "name" not in row:
            raise KeyError("name")
        keywords = [normalize_text(k.strip()).lower() for k in (row.get("keywords") or "").split(";") if k.strip()]
        category = Category(
            name=row["name"],
            keywords=keywords,
            excluded=row.get("excluded", "").lower() == "true"
        )
        _add_unique(categories, category)
    return categories


def categories_to_csv(categories: CategoryMap) -> str:
    """Serialize a category catalog to CSV text."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["name", "keywords", "excluded"])
    for c in categories.values():
        writer.writerow([c.name, ";".join(c.keywords), c.excluded])
    return buffer.getvalue()


def load_categories(path: Path | None) -> CategoryMap:
    """Load categories from `path` (.json or .csv), or return a copy of
    DEFAULT_CATEGORIES if `path` is None.

    Raises FileNotFoundError if `path` is given but doesn't exist,
    ValueError for an unsupported extension or a duplicate category name.
    Never calls sys.exit().
    """
    if path is None:
        return {name: Category(c.name, list(c.keywords), c.excluded) for name, c in DEFAULT_CATEGORIES.items()}

    if not path.exists():
        raise FileNotFoundError(f"Could not find category-file: {path}")

    suffix = path.suffix.lower()
    if suffix not in (".json", ".csv"):
        raise ValueError(
            f"Unsupported category-file format: {suffix} (expecting .json or .csv)"
        )

    # utf-8-sig: tolerates a BOM (e.g. from a file Excel re-saved) as well
    # as plain utf-8, transparently.
    text = path.read_text(encoding="utf-8-sig")
    return categories_from_json(text) if suffix == ".json" else categories_from_csv(text)


def save_categories(categories: CategoryMap, path: Path) -> None:
    """Save `categories` to `path` (.json or .csv, chosen by extension).

    Raises ValueError for an unsupported extension. Never calls sys.exit().
    """
    suffix = path.suffix.lower()
    if suffix == ".json":
        path.write_text(categories_to_json(categories), encoding="utf-8")
        return
    if suffix == ".csv":
        # utf-8-sig (BOM): Excel unter Windows erkennt Umlaute sonst nicht zuverlässig.
        path.write_text(categories_to_csv(categories), encoding="utf-8-sig", newline="")
        return
    raise ValueError(f"Unsupported category-file format: {suffix} (expecting .json or .csv)")
