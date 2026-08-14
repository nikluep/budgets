"""Turning categorized transactions into an expenses-vs-income summary.

Same pure/thin-I/O split as category_io.py: the render_* functions return
plain strings and are what should be tested; the write_* functions are
thin wrappers that add the Windows-friendly file encoding on top.
"""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .models import Transaction, CategoryMap


@dataclass
class BudgetSummary:
    """Categorized transactions split into expenses and income.

    Both dicts hold POSITIVE amounts (an expense's negative sign is
    already flipped), sorted descending, one entry per category that
    actually has transactions of that kind. Transactions that were
    excluded (see summarize()) or not yet categorized aren't reflected
    here at all — they're neither an expense nor income for this
    summary's purposes.
    """

    expenses_by_category: dict[str, float]
    income_by_category: dict[str, float]

    @property
    def total_expenses(self) -> float:
        return sum(self.expenses_by_category.values())

    @property
    def total_income(self) -> float:
        return sum(self.income_by_category.values())

    @property
    def net(self) -> float:
        """Income minus expenses. Positive = surplus, negative = deficit."""
        return self.total_income - self.total_expenses


def summarize(transactions: list[Transaction], categories: CategoryMap) -> BudgetSummary:
    """Split categorized transactions into expense and income totals per
    category.

    A transaction contributes to neither side if:
    - `.category is None` (not yet categorized), or
    - `.category == excluded_category` — the explicit "ignore this
      transaction" bucket (e.g. internal transfers, corrections). An
      explicit parameter rather than a hardcoded literal, same pattern as
      categorize()'s `fallback`.
    - `.amount == 0` (neither an expense nor income by definition).
    """
    expenses: dict[str, float] = defaultdict(float)
    income: dict[str, float] = defaultdict(float)
    for txn in transactions:
        if txn.category is None or categories[txn.category].excluded:
            continue
        if txn.amount < 0:
            expenses[txn.category] += -txn.amount
        elif txn.amount > 0:
            income[txn.category] += txn.amount
    return BudgetSummary(
        expenses_by_category=_sorted_desc(expenses),
        income_by_category=_sorted_desc(income),
    )


def _sorted_desc(totals: dict[str, float]) -> dict[str, float]:
    return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))


def format_euro(amount: float) -> str:
    """Format an amount in German style with a thousands-separator and the
    € symbol, e.g. 1234.5 -> '1.234,50 €'."""
    formatted = f"{amount:,.2f}"  # e.g. "1,234.50" (English grouping)
    formatted = formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} €"


def render_text_summary(summary: BudgetSummary) -> str:
    """Render a plain-text Ausgaben/Einnahmen breakdown plus a net line.
    Pure — no printing, no file I/O."""
    lines = [
        _render_section("Ausgaben nach Kategorie", summary.expenses_by_category, summary.total_expenses),
        "",
        _render_section("Einnahmen nach Kategorie", summary.income_by_category, summary.total_income),
        "",
        "-" * 38, f"{'Netto (Einnahmen - Ausgaben)':<23} {format_euro(summary.net):>14}"
    ]
    return "\n".join(lines)


def _render_section(title: str, totals: dict[str, float], section_total: float) -> str:
    lines = [title, "-" * 38]
    if not totals:
        lines.append("(keine Buchungen)")
    for category, amount in totals.items():
        pct = (amount / section_total * 100) if section_total else 0
        lines.append(f"{category:<18} {format_euro(amount):>14}  ({pct:5.1f} %)")
    lines.append("-" * 38)
    lines.append(f"{'Gesamt':<18} {format_euro(section_total):>14}")
    return "\n".join(lines)


def render_csv_summary(summary: BudgetSummary) -> str:
    """Render `summary` as CSV text: one row per category, a 'Typ' column
    distinguishing Ausgabe/Einnahme so both sides fit in one importable
    file. Deliberately NOT using format_euro() for amounts here — a CSV
    numeric cell needs a plain decimal-comma number with no thousands
    separator or € symbol, or spreadsheet software won't parse it as a
    number."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Typ", "Kategorie", "Betrag (EUR)"])
    for category, amount in summary.expenses_by_category.items():
        writer.writerow(["Ausgabe", category, f"{amount:.2f}".replace(".", ",")])
    for category, amount in summary.income_by_category.items():
        writer.writerow(["Einnahme", category, f"{amount:.2f}".replace(".", ",")])
    return buffer.getvalue()


def write_text_summary(summary: BudgetSummary, path: Path) -> None:
    """Write render_text_summary()'s output to `path` (utf-8-sig, so it
    displays correctly in older Windows text editors)."""
    path.write_text(render_text_summary(summary) + "\n", encoding="utf-8-sig")


def write_csv_summary(summary: BudgetSummary, path: Path) -> None:
    """Write render_csv_summary()'s output to `path` (utf-8-sig, so Excel
    on Windows displays umlauts/€ correctly)."""
    path.write_text(render_csv_summary(summary), encoding="utf-8-sig", newline="")

def parse_csv_summary(text: str) -> BudgetSummary:
    """Parse CSV summary text (Typ/Kategorie/Betrag rows) into a
    BudgetSummary. Pure — no file I/O. Sniffs the delimiter so it reads
    both this module's own output (';', plain decimal comma) and the
    more common ',' + quoted-field style. Duplicate category rows within
    a single file are summed rather than overwritten."""
    dialect = csv.excel
    dialect.delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;")
    except csv.Error:
        pass  # short/ambiguous sample — fall back to ','

    rows = list(csv.reader(io.StringIO(text), dialect))
    expenses: dict[str, float] = defaultdict(float)
    income: dict[str, float] = defaultdict(float)
    for typ, kategorie, betrag in rows[1:]:  # skip header
        amount = _parse_amount(betrag)
        if typ == "Ausgabe":
            expenses[kategorie] += amount
        elif typ == "Einnahme":
            income[kategorie] += amount
    return BudgetSummary(
        expenses_by_category=_sorted_desc(expenses),
        income_by_category=_sorted_desc(income),
    )


def _parse_amount(s: str) -> float:
    """'5142,97' -> 5142.97; '1.234,56' -> 1234.56 (German decimal comma,
    optional thousands dot). Falls back to plain float() if there's no
    comma (e.g. an English-formatted file)."""
    s = s.strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s)


def merge_summaries(summaries: list[BudgetSummary]) -> BudgetSummary:
    """Union multiple summaries into one, summing amounts for categories
    that appear in more than one. Pure."""
    expenses: dict[str, float] = defaultdict(float)
    income: dict[str, float] = defaultdict(float)
    for summary in summaries:
        for category, amount in summary.expenses_by_category.items():
            expenses[category] += amount
        for category, amount in summary.income_by_category.items():
            income[category] += amount
    return BudgetSummary(
        expenses_by_category=_sorted_desc(expenses),
        income_by_category=_sorted_desc(income),
    )


def read_csv_summary(path: Path) -> BudgetSummary:
    """Thin I/O wrapper: read `path` (utf-8-sig, matching write_csv_summary's
    BOM) and parse it."""
    return parse_csv_summary(path.read_text(encoding="utf-8-sig"))
