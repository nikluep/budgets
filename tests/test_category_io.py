import json
from pathlib import Path

import pytest

from budget_core import CategoryMap
from budget_core.categorization import DEFAULT_CATEGORIES
from budget_core.category_io import (
    categories_from_csv,
    categories_from_json,
    categories_to_csv,
    categories_to_json,
    load_categories,
    save_categories,
)


def test_json_round_trip(categories: CategoryMap) -> None:
    text = categories_to_json(categories)
    result = categories_from_json(text)
    assert result == categories


def test_csv_round_trip(categories: CategoryMap) -> None:
    text = categories_to_csv(categories)
    result = categories_from_csv(text)
    assert result == categories


def test_categories_from_json_invalid_raises() -> None:
    with pytest.raises(json.JSONDecodeError):
        categories_from_json("not json")


def test_categories_from_json_missing_name_raises() -> None:
    with pytest.raises(KeyError):
        categories_from_json('[{"keywords": ["rewe"]}]')


def test_categories_from_json_duplicate_name_raises() -> None:
    with pytest.raises(ValueError):
        categories_from_json('[{"name": "A", "keywords": []}, {"name": "A", "keywords": ["x"]}]')


def test_categories_from_csv_missing_name_column_raises() -> None:
    with pytest.raises(KeyError):
        categories_from_csv("keywords\nrewe;edeka\n")


def test_categories_from_csv_duplicate_name_raises() -> None:
    with pytest.raises(ValueError):
        categories_from_csv("name,keywords\nA,\nA,x\n")


def test_load_categories_none_returns_defaults() -> None:
    result = load_categories(None)
    assert list(result) == list(DEFAULT_CATEGORIES)


def test_load_categories_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_categories(tmp_path / "does_not_exist.json")


def test_load_categories_unsupported_extension_raises(tmp_path: Path) -> None:
    bad_file = tmp_path / "categories.txt"
    bad_file.write_text("irrelevant", encoding="utf-8")
    with pytest.raises(ValueError):
        load_categories(bad_file)


def test_save_categories_unsupported_extension_raises(tmp_path: Path, categories: CategoryMap) -> None:
    with pytest.raises(ValueError):
        save_categories(categories, tmp_path / "categories.txt")


def test_save_then_load_json_round_trip(tmp_path: Path, categories: CategoryMap) -> None:
    path = tmp_path / "categories.json"
    save_categories(categories, path)
    assert load_categories(path) == categories


def test_save_then_load_csv_round_trip(tmp_path: Path, categories: CategoryMap) -> None:
    path = tmp_path / "categories.csv"
    save_categories(categories, path)
    assert load_categories(path) == categories
