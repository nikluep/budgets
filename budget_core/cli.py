"""budget-cli entry point: non-interactive batch processing."""

import argparse
import csv
import logging
import sys
from pathlib import Path

from budget_core.categorization import build_color_map, categorize_all
from budget_core.category_io import load_categories
from budget_core.charts import write_pie_chart
from budget_core.compat import ensure_utf8_console
from budget_core.highlighting import create_highlighted_pdf
from budget_core.parsing import read_transactions
from budget_core.summary import render_text_summary, summarize, write_csv_summary, read_csv_summary, merge_summaries, \
    BudgetSummary


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read bank statement PDF and generate a budget summary."
    )
    parser.add_argument("pdf_path", type=Path, help="Path to the bank statement PDF")
    parser.add_argument(
        "--format",
        nargs="+",
        choices=["text", "csv", "chart", "pdf"],
        default=["text"],
        help=(
            "One or more output formats (default: text). "
            "'pdf' highlights transactions in color within the original PDF."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("."),
        help="Directory for CSV/chart/PDF output files (default: current directory)",
    )
    parser.add_argument(
        "--categories",
        type=Path,
        default=None,
        help="Optional JSON or CSV file containing custom categories/keywords",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Output detailed diagnostic information, including any lines not recognized in the PDF",
    )
    return parser.parse_args(argv)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read bank statement PDF and generate a budget summary."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    from_pdf = subparsers.add_parser(
        "from-pdf", help="Extract transactions from a bank statement PDF"
    )
    from_pdf.add_argument("pdf_path", type=Path, help="Path to the bank statement PDF")
    from_pdf.add_argument(
        "--format",
        nargs="+",
        choices=["text", "csv", "chart", "pdf"],
        default=["text"],
        help=(
            "One or more output formats (default: text). "
            "'pdf' highlights transactions in color within the original PDF."
        ),
    )
    from_pdf.add_argument(
        "--categories",
        type=Path,
        default=None,
        help="Optional JSON or CSV file containing custom categories/keywords",
    )
    from_pdf.add_argument(
        "--debug",
        action="store_true",
        help="Output detailed diagnostic information, including any lines not recognized in the PDF",
    )

    merge = subparsers.add_parser(
        "merge", help="Merge multiple budget_overview.csv summaries into one"
    )
    merge.add_argument(
        "csv_paths", type=Path, nargs="+", help="Two or more CSV summaries to merge"
    )
    merge.add_argument(
        "--format",
        nargs="+",
        choices=["text", "csv", "chart"],
        default=["text"],
        help="One or more output formats (default: text). No 'pdf' here — there's no source PDF to highlight.",
    )

    for sub in (from_pdf, merge):
        sub.add_argument(
            "--output-dir",
            type=Path,
            default=Path("."),
            help="Directory for CSV/chart/PDF output files (default: current directory)",
        )

    return parser.parse_args(argv)


def _write_outputs(summary: BudgetSummary, formats: list[str], output_dir: Path) -> None:
    """Shared by both commands: emit whichever --format outputs were requested."""
    if "text" in formats:
        print(render_text_summary(summary))
    if "csv" in formats:
        path = output_dir / "budget_overview.csv"
        write_csv_summary(summary, path)
        print(f"CSV-Overview written to {path}")
    if "chart" in formats:
        path = output_dir / "budget_overview.png"
        write_pie_chart(summary, path)
        print(f"Pie-Chart written to {path}")


def _run_from_pdf(args: argparse.Namespace) -> None:
    if not args.pdf_path.exists():
        sys.exit(f"Error: File not found: {args.pdf_path}")

    try:
        categories = load_categories(args.categories)
        transactions = read_transactions(args.pdf_path)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"Fehler: {e}")

    if not transactions:
        sys.exit(
            "No transactions were detected in the PDF. "
            "The account statement layout likely differs from LINE_PATTERN — "
            "use --debug to see which lines were not detected."
        )

    categorize_all(transactions, categories)
    summary = summarize(transactions, categories)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_outputs(summary, args.format, args.output_dir)

    if "pdf" in args.format:
        path = args.output_dir / "bank_statement_categorized.pdf"
        color_map = build_color_map(categories)
        create_highlighted_pdf(args.pdf_path, transactions, color_map, path)
        print(f"Categorized PDF written to {path}")


def _run_merge(args: argparse.Namespace) -> None:
    files = [file for pattern in args.csv_paths for file in Path().glob(str(pattern))]
    missing = [p for p in files if not p.exists()]
    if missing:
        sys.exit(f"Error: File(s) not found: {', '.join(str(p) for p in missing)}")

    try:
        summaries = [read_csv_summary(p) for p in files]
    except (ValueError, csv.Error) as e:
        sys.exit(f"Fehler: {e}")

    summary = merge_summaries(summaries)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_outputs(summary, args.format, args.output_dir)


def main() -> None:
    ensure_utf8_console()
    args = _parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    if getattr(args, "debug", False):
        logging.getLogger("budget_core").setLevel(logging.DEBUG)

    if args.command == "from-pdf":
        _run_from_pdf(args)
    elif args.command == "merge":
        _run_merge(args)


if __name__ == "__main__":
    main()
