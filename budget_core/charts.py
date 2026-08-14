"""Pie chart export.

matplotlib is imported at the top of this file and nowhere else in
budget_core. budget_core/__init__.py deliberately does not re-export
anything from here, so `import budget_core` alone stays light — a
consumer that wants charts imports from budget_core.charts explicitly.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only, no display needed

from matplotlib import pyplot as plt  # noqa: E402 — must follow matplotlib.use()

from .summary import BudgetSummary


def write_pie_chart(summary: BudgetSummary, output_path: Path) -> None:
    """Render side-by-side pie charts -- expenses by category, income by
    category -- and save them as one image to `output_path`.

    A single pie can't show "expenses vs income" (a pie shows parts of
    ONE whole, not a comparison between two different wholes), so this is
    two panels, not one chart with everything summed together. Writes
    nothing if there's neither expense nor income data at all.
    """
    if not summary.expenses_by_category and not summary.income_by_category:
        return

    fig, (ax_expenses, ax_income) = plt.subplots(1, 2, figsize=(14, 7))
    _draw_pie(ax_expenses, summary.expenses_by_category, "Ausgaben nach Kategorie")
    _draw_pie(ax_income, summary.income_by_category, "Einnahmen nach Kategorie")
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def _draw_pie(ax: plt.Axes, totals: dict[str, float], title: str) -> None:
    ax.set_title(title)

    if not totals:
        ax.text(
            0.5, 0.5, "Keine Daten",
            ha="center", va="center",
            transform=ax.transAxes,
        )
        ax.axis("off")
        return

    values = list(totals.values())

    def format_label(pct: float) -> str:
        absolute = pct / 100 * sum(values)
        return f"{absolute:,.2f} €\n({pct:.1f}%)"

    ax.pie(
        values,
        labels=list(totals.keys()),
        autopct=format_label,
        startangle=90,
    )
    ax.axis("equal")