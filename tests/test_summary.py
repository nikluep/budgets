import pytest

from budget_core import Transaction, Category
from budget_core.summary import format_euro, render_csv_summary, render_text_summary, summarize


def test_summarize_splits_expenses_and_income(transactions: list[Transaction]) -> None:
    # fixture: REWE -42.19 (expense), DB BAHN -19.90 (expense), GEHALT +1500 (income)
    categories = {name: Category(name, []) for name in ["Lebensmittel", "Transport", "Einkommen"]}

    for txn, category in zip(transactions, categories.values()):
        txn.category = category.name

    summary = summarize(transactions, categories)

    assert summary.expenses_by_category == {
        "Lebensmittel": pytest.approx(42.19),
        "Transport": pytest.approx(19.90),
    }
    assert summary.income_by_category == {"Einkommen": pytest.approx(1500.00)}
    assert "Einkommen" not in summary.expenses_by_category
    assert "Lebensmittel" not in summary.income_by_category


def test_summarize_totals_and_net(transactions: list[Transaction]) -> None:
    categories = {name: Category(name, []) for name in ["Lebensmittel", "Transport", "Einkommen"]}

    for txn, category in zip(transactions, categories.values()):
        txn.category = category.name

    summary = summarize(transactions, categories)

    assert summary.total_expenses == pytest.approx(62.09)
    assert summary.total_income == pytest.approx(1500.00)
    assert summary.net == pytest.approx(1500.00 - 62.09)


def test_summarize_excludes_excluded_category(transactions: list[Transaction]) -> None:
    categories = {name: Category(name, []) for name in ["Lebensmittel", "Transport", "Einkommen"]}
    categories["Transport"].excluded = True

    for txn, category in zip(transactions, categories.values()):
        txn.category = category.name

    summary = summarize(transactions, categories)

    assert summary.expenses_by_category == {"Lebensmittel": pytest.approx(42.19)}
    assert summary.income_by_category == {}
    assert summary.total_income == 0.0


def test_summarize_excluded_category_is_overridable(transactions: list[Transaction]) -> None:
    categories = {name: Category(name, []) for name in ["Lebensmittel", "Transport", "Einkommen"]}

    for txn, category in zip(transactions, categories.values()):
        txn.category = category.name

    summary = summarize(transactions, categories)

    assert "Transport" not in summary.expenses_by_category  # DB BAHN is now "Privat", excluded
    assert summary.expenses_by_category == {"Lebensmittel": pytest.approx(42.19)}


def test_summarize_skips_uncategorized_transactions(transactions: list[Transaction]) -> None:
    # .category defaults to None -- none of the fixture transactions were categorized here.
    summary = summarize(transactions)
    assert summary.expenses_by_category == {}
    assert summary.income_by_category == {}


def test_summarize_sorted_descending(transactions: list[Transaction]) -> None:
    for txn, category in zip(transactions, ["Lebensmittel", "Transport", "Einkommen"]):
        txn.category = category
    summary = summarize(transactions)
    assert list(summary.expenses_by_category.keys()) == ["Lebensmittel", "Transport"]


def test_summarize_empty_input() -> None:
    summary = summarize([], {})
    assert summary.expenses_by_category == {}
    assert summary.income_by_category == {}
    assert summary.net == 0.0


@pytest.mark.parametrize(
    "amount, expected",
    [
        (1234.5, "1.234,50 €"),
        (0.0, "0,00 €"),
        (-42.19, "-42,19 €"),
        (1_000_000.0, "1.000.000,00 €"),
    ],
)
def test_format_euro(amount: float, expected: str) -> None:
    assert format_euro(amount) == expected


def test_render_text_summary_includes_both_sections_and_net(transactions: list[Transaction]) -> None:
    for txn, category in zip(transactions, ["Lebensmittel", "Transport", "Einkommen"]):
        txn.category = category
    summary = summarize(transactions)

    text = render_text_summary(summary)

    assert "Ausgaben nach Kategorie" in text
    assert "Einnahmen nach Kategorie" in text
    assert "Lebensmittel" in text
    assert "Einkommen" in text
    assert format_euro(summary.net) in text


def test_render_csv_summary_has_typ_column_and_plain_numbers(transactions: list[Transaction]) -> None:
    for txn, category in zip(transactions, ["Lebensmittel", "Transport", "Einkommen"]):
        txn.category = category
    summary = summarize(transactions)

    csv_text = render_csv_summary(summary)
    rows = [line for line in csv_text.splitlines() if line]

    assert rows[0] == "Typ;Kategorie;Betrag (EUR)"
    assert any(row.startswith("Ausgabe;Lebensmittel;") for row in rows)
    assert any(row.startswith("Einnahme;Einkommen;") for row in rows)
    assert "€" not in csv_text
