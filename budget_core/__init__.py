"""budget_core — parsing, categorization, and summary/export logic.

No tkinter dependency anywhere in this package. Deliberately does NOT
re-export budget_core.charts (matplotlib) here — `import budget_core` stays
light; get pie-chart export via `from budget_core.charts import write_pie_chart`
explicitly.
"""

from .category_io import (
    categories_from_csv,
    categories_from_json,
    categories_to_csv,
    categories_to_json,
    load_categories,
    save_categories,
)
from .categorization import (
    COLOR_PALETTE,
    DEFAULT_CATEGORIES,
    build_color_map,
    categorize,
    categorize_all,
    suggest_keyword,
)
from .geometry import transform_bbox
from .highlighting import create_highlighted_pdf
from .models import Category, CategoryMap, Transaction
from .parsing import ParsedLine, parse_amount, parse_date, parse_line, read_transactions
from .summary import (
    BudgetSummary,
    format_euro,
    render_csv_summary,
    render_text_summary,
    summarize,
    write_csv_summary,
    write_text_summary,
)

__all__ = [
    "Category",
    "CategoryMap",
    "Transaction",
    "ParsedLine",
    "parse_line",
    "parse_amount",
    "parse_date",
    "read_transactions",
    "DEFAULT_CATEGORIES",
    "COLOR_PALETTE",
    "categorize",
    "categorize_all",
    "suggest_keyword",
    "refine_categories",
    "build_color_map",
    "transform_bbox",
    "categories_from_json",
    "categories_to_json",
    "categories_from_csv",
    "categories_to_csv",
    "load_categories",
    "save_categories",
    "BudgetSummary",
    "summarize",
    "format_euro",
    "render_text_summary",
    "render_csv_summary",
    "write_text_summary",
    "write_csv_summary",
    "create_highlighted_pdf",
]
