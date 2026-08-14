from datetime import datetime

from budget_core import Category, Transaction
from budget_review.model import ReviewSession


def _session(transactions: list[Transaction], categories: list[Category]) -> ReviewSession:
    for txn in transactions:
        txn.category = "Sonstiges"
        txn.auto_category = "Sonstiges"
    return ReviewSession(transactions, categories)


def test_apply_category_changes_category_and_returns_true(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    session = _session(transactions, categories)
    changed = session.apply_category(0, "Lebensmittel")
    assert changed is True
    assert session.transactions[0].category == "Lebensmittel"


def test_apply_category_no_op_returns_false(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    session = _session(transactions, categories)
    changed = session.apply_category(0, "Sonstiges")  # already this category
    assert changed is False


def test_apply_category_records_a_correction(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    session = _session(transactions, categories)
    session.apply_category(0, "Lebensmittel")
    assert (transactions[0].description, "Lebensmittel") in session.corrections()


def test_reverting_to_auto_category_removes_the_correction(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    # Regression test for CODE_REVIEW.md §1.2 bug 1: reassign away from the
    # auto-assigned category, then back -- the correction must not linger.
    session = _session(transactions, categories)
    session.apply_category(0, "Lebensmittel")
    session.apply_category(0, "Sonstiges")  # back to auto_category
    assert session.corrections() == []


def test_recorrecting_reflects_the_final_choice_not_the_first(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    # Regression test for CODE_REVIEW.md §1.2 bug 2: correcting a
    # transaction twice must record the FINAL category, not whichever was
    # assigned first.
    session = _session(transactions, categories)
    session.apply_category(0, "Lebensmittel")
    session.apply_category(0, "Transport")  # changed their mind -- this is the real answer

    corrections = session.corrections()
    matching = [c for c in corrections if c[0] == transactions[0].description]
    assert matching == [(transactions[0].description, "Transport")]


def test_corrections_excludes_untouched_transactions(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    session = _session(transactions, categories)
    session.apply_category(0, "Lebensmittel")
    descriptions_with_corrections = {desc for desc, _ in session.corrections()}
    assert transactions[1].description not in descriptions_with_corrections


def test_reset_corrections_clears_without_touching_transactions(
    transactions: list[Transaction], categories: list[Category]
) -> None:
    session = _session(transactions, categories)
    session.apply_category(0, "Lebensmittel")
    session.reset_corrections()
    assert session.corrections() == []
    assert session.transactions[0].category == "Lebensmittel"  # only pending-correction state is cleared


def _positioned_txn(page_number: int, bbox: tuple[float, float, float, float]) -> Transaction:
    return Transaction(
        date=datetime(2026, 1, 1), description="TEST", amount=-10.0, page_number=page_number, bbox=bbox
    )


def test_transaction_at_finds_transaction_under_point() -> None:
    txn = _positioned_txn(page_number=1, bbox=(10.0, 20.0, 100.0, 40.0))
    session = ReviewSession([txn], categories=[])
    index = session.transaction_at(page_number=1, x=50.0, y=30.0, scale=1.0)
    assert index == 0


def test_transaction_at_returns_none_outside_any_bbox() -> None:
    txn = _positioned_txn(page_number=1, bbox=(10.0, 20.0, 100.0, 40.0))
    session = ReviewSession([txn], categories=[])
    assert session.transaction_at(page_number=1, x=500.0, y=500.0, scale=1.0) is None


def test_transaction_at_ignores_other_pages() -> None:
    txn = _positioned_txn(page_number=2, bbox=(10.0, 20.0, 100.0, 40.0))
    session = ReviewSession([txn], categories=[])
    assert session.transaction_at(page_number=1, x=50.0, y=30.0, scale=1.0) is None
