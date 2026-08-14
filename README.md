# Budget Analyzer

Import bank statements (PDF), automatically classify transactions by category,
and summarize the results as text, CSV, a pie chart, or a color-highlighted PDF.
Also includes an interactive app for manually reviewing/correcting
classifications, allowing the system to learn from these corrections.

## Structure

```
budget_core/             Reusable components (no tkinter dependency)
models.py               Category, Transaction — pure data models
categorization.py         Classification, learning from corrections, color assignment
geometry.py                 Coordinate transformation (PDF -> Canvas/PDF overlay)
parsing.py                   PDF import: transaction line -> Transaction
category_io.py                 Load/save categories (JSON/CSV)
summary.py                       Summary: text/CSV, pure calculation + file I/O
charts.py                          Pie chart (matplotlib; the only file with this import)
highlighting.py                     Generate color-highlighted PDF + color legend
compat.py                             Windows compatibility (console, DPI)
cli.py                                  budget-cli entry point

budget_review/            Interactive review app (tkinter)
model.py                 ReviewSession — state/logic, no tkinter dependency
view.py                    Widgets + drawing, no business logic
app.py                       Controller: connects Tk events to ReviewSession; budget-review entry point

tests/                     pytest suite for everything above the tkinter boundary
pyproject.toml
CODE_REVIEW.md             Historical review of the original implementation
REFACTOR_PLAN.md           The plan used to build this structure
```

`budget_core` and `budget_review/model.py` are fully tested and
free of tkinter imports. `budget_review/view.py` and `app.py` are the
only files where Tk events interact with business logic—this is
where automated test coverage ends; both are verified by actually
running the app. ## Installation

Prerequisite: Python 3.11 or newer.

```bash
pip install -e ".[dev]"
```

This installs `budget-cli` and `budget-review` as command-line commands
(see `[project.scripts]` in `pyproject.toml`) as well as `pytest`/`ruff` for
development.

The interactive app also requires `tkinter`. It is already included in the
official Python installers for **Windows and macOS**. On **Linux (Ubuntu/Debian)**,
you may need to install it separately:

```bash
sudo apt install python3-tk
```

### Notes for Windows

- It is most reliable to run the commands in PowerShell or the Command Prompt
(`budget-cli ...` or `budget-review ...`) rather than by double-clicking a file.
- `budget-review` can also be launched **without specifying a path**:
`budget-review` will then immediately open a file selection dialog to
choose a PDF—convenient for a desktop shortcut.
- The app is optimized for high-resolution/scaled displays (125%, 150%, etc.)
to ensure the window does not appear tiny or blurry.
- CSV files (summaries and categories) are written with a BOM (`utf-8-sig`)
so that Excel on Windows correctly displays umlauts and the euro symbol. ## Command-line tool (`budget-cli`)

For quick batch processing without manual review:

```bash
budget-cli kontoauszug.pdf --format text csv chart pdf
budget-cli kontoauszug.pdf --categories meine_kategorien.json --output-dir ./out
budget-cli kontoauszug.pdf --debug   # shows every line in the PDF that wasn't recognized
```

`--format` accepts one or more of the following output formats:
`text` (console), `csv`, `chart` (pie chart as PNG), `pdf` (copy of the
bank statement with color-coded transaction lines + color legend).

## Interactive review app (`budget-review`)

For a truly convenient workflow—view the PDF, check categorizations,
correct individual transactions with a click, and refine categories based on them:

```bash
budget-review kontoauszug.pdf
budget-review kontoauszug.pdf --categories meine_kategorien.json
budget-review                        # opens a file selection dialog (no path needed)
```

Usage:

- **PDF view (left):** Each recognized transaction is highlighted in color
according to its category. Clicking selects it.
- **Transaction list (right):** Alternative selection via a table; synchronized
with the PDF view. Manually adjusted lines are marked in yellow.
- **Selected transaction:** Shows details of the selection; the category
can be manually changed using the dropdown + "Apply".
- **Before/After toggle:** Switches between showing the original
automatic categorization and the current (potentially corrected) state.
Transactions that differ from the automatic assignment are also marked with a thicker border.
- **"File" menu:**
- *Load categories…* — import a different JSON/CSV category file.
- *Automatically reassign* — applies the current category