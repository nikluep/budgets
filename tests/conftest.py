"""Shared fixtures. Deliberately small — a handful of categories and
transactions, not a realistic full statement. An automated end-to-end
pipeline test (real PDF in, files out) is intentionally not part of this
suite -- see REFACTOR_PLAN.md §7/§8; the modules here are exercised
end-to-end manually instead.
"""

from datetime import datetime

import pytest

from budget_core import Category, CategoryMap, Transaction


@pytest.fixture
def categories() -> CategoryMap:
    return {
        c.name: c
        for c in [
            Category("Lebensmittel", ["rewe", "edeka"]),
            Category("Transport", ["bahn", "tankstelle"]),
            Category("Sonstiges", []),
        ]
    }


@pytest.fixture
def transactions() -> list[Transaction]:
    return [
        Transaction(date=datetime(2026, 3, 14), description="REWE SAGT DANKE", amount=-42.19),
        Transaction(date=datetime(2026, 3, 15), description="DB BAHN TICKET", amount=-19.90),
        Transaction(date=datetime(2026, 3, 16), description="GEHALT", amount=1500.00),
    ]
