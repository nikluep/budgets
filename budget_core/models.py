"""Shared data model: Category and Transaction.

Pure data — no behavior lives here. categorization.py, parsing.py,
summary.py, highlighting.py, and budget_review/model.py all depend on
these two types; nothing in this file depends on any of them.
"""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Category:
    """A budget category, matched against a transaction description by keyword."""

    name: str
    keywords: list[str] = field(default_factory=list)
    excluded: bool = field(default=False)


# Categories keyed by name, in display/precedence order (Python dicts
# preserve insertion order) -- see CODE_REVIEW.md/the "list vs dict"
# discussion: this is what makes "find the Category for this name" an
# O(1) dict.get() everywhere instead of a linear scan.
CategoryMap = dict[str, Category]


@dataclass
class Transaction:
    """A single parsed transaction from a bank statement PDF.

    A transaction spans a PRIMARY line (date, title, amount) plus
    optionally one or more CONTINUATION lines of further description text
    directly below it (common on German bank statements: an address,
    purpose-of-payment reference, etc.). `description` includes all of
    that merged into one string; `bbox` covers only the primary line,
    `description_bbox` covers only the continuation lines (if any) as a
    separate region -- see parsing.py's group_lines_into_blocks().
    """

    date: datetime
    description: str
    amount: float  # negative = expense, positive = income (EUR)
    category: str | None = None
    auto_category: str | None = None  # result of the automatic pass, for before/after comparison
    page_number: int | None = None  # 1-based; set by read_transactions for PDF highlighting
    bbox: tuple[float, float, float, float] | None = None  # primary line only, PDF points
    description_bbox: tuple[float, float, float, float] | None = None  # continuation lines only, if any
