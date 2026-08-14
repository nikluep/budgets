"""ReviewSession — the review app's state machine.

No tkinter import anywhere in this file, deliberately. This is the part of
the old budget_review_app.py God Object that's actually worth unit-testing
(see CODE_REVIEW.md §3) — pulled out on its own so it can be tested without
a display.

__init__ is implemented here (trivial attribute storage, nothing to design
or get wrong) so that each method below can be tested independently rather
than every test failing identically on construction.
"""

from budget_core import Category, Transaction, CategoryMap
from budget_core.geometry import transform_bbox


class ReviewSession:
    def __init__(self, transactions: list[Transaction], categories: CategoryMap) -> None:
        self.transactions = transactions
        self.categories = categories
        self._corrections: dict[int, str] = {}  # txn index -> latest manually chosen category

    def apply_category(self, index: int, new_category: str) -> bool:
        """Assign `new_category` to transactions[index]. Returns whether
        anything actually changed (False if it's already that category).

        Reassigning back to the transaction's auto_category removes any
        pending correction for it. Reassigning to a different category
        twice overwrites the pending correction rather than accumulating
        two — corrections() always reflects the current, final state, not
        a history of changes.
        """
        txn = self.transactions[index]
        if new_category == txn.category:
            return False

        txn.category = new_category
        if new_category == txn.auto_category:
            self._corrections.pop(index, None)
        else:
            self._corrections[index] = new_category
        return True

    def corrections(self) -> bool:
        """Return (description, chosen_category) for every transaction
        that currently differs from its auto_category — suitable as input
        to categorization.refine_categories()."""
        return len(self._corrections) > 0

    def reset_corrections(self) -> None:
        """Clear all pending corrections without touching transactions.

        For use after re-running automatic categorization from scratch
        (categorization.categorize_all sets .category == .auto_category
        for everyone again, so no correction should remain pending) —
        callers should not reach into `_corrections` directly to do this.
        """
        self._corrections.clear()

    def transaction_at(self, page_number: int, x: float, y: float, scale: float) -> int | None:
        """Return the index of the transaction on `page_number` whose
        (scaled) bounding box contains point (x, y), or None if none does.

        Pure function of (transactions, page, point, scale) — no tk.Event,
        so it's testable without a canvas.
        """
        for index, txn in enumerate(self.transactions):
            if txn.page_number != page_number or txn.bbox is None:
                continue
            x0, y0, x1, y1 = transform_bbox(txn.bbox, scale)
            if x0 <= x <= x1 and y0 <= y <= y1:
                return index
        return None
