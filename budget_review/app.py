"""budget-review entry point: wires Tk events to ReviewSession, via BudgetReviewView.

The only file in the project where tkinter events and domain logic meet.
Not unit-tested, same reasoning as view.py.
"""

import argparse
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from budget_core import Category
from budget_core.categorization import categorize_all, build_color_map
from budget_core.category_io import load_categories, save_categories
from budget_core.charts import write_pie_chart
from budget_core.compat import ensure_utf8_console, enable_windows_dpi_awareness, normalize_text
from budget_core.highlighting import create_highlighted_pdf
from budget_core.parsing import read_transactions
from budget_core.summary import summarize, write_csv_summary, write_text_summary
from budget_review.model import ReviewSession
from budget_review.view import BudgetReviewView, SCREEN_SCALE_MIN, SCREEN_SCALE_MAX


class BudgetReviewApp:
    def __init__(self, pdf_path: Path, categories_path: Path | None) -> None:
        """Load categories + transactions, build a ReviewSession, build a
        BudgetReviewView, wire Tk callbacks to session methods."""
        self.pdf_path = pdf_path

        categories = load_categories(categories_path)
        transactions = read_transactions(pdf_path)
        categorize_all(transactions, categories)

        self.session = ReviewSession(transactions, categories)

        self.root = tk.Tk()
        self.root.title(f"Budget-Review – {pdf_path.name}")
        # self.root.geometry(f"{self.root.winfo_screenwidth()}x{self.root.winfo_screenheight()}+0+0")
        self.root.state('zoomed')

        self.view = BudgetReviewView(self.root, self.session, pdf_path)
        self.view.on_transaction_clicked = self._select_transaction
        self.view.on_category_chosen = self._apply_category
        self.view._on_ctrl_mouse_wheel = self._zoom_page
        self.view.on_prev_page = self._prev_page
        self.view.on_next_page = self._next_page
        self.view.on_toggle_before_after = self._toggle_before_after
        self.view.on_legend_apply = self._legend_apply
        self.view.on_add_category = self._add_category
        self.view.on_delete_category = self._delete_category

        self._build_menu()
        self.view.draw_page(0)
        self.view.refresh_transaction_list()

    def _build_menu(self) -> None:
        menu_bar = tk.Menu(self.root)
        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(label="Kategorien laden...", command=self._load_categories_dialog)
        file_menu.add_command(label="Automatisch neu zuordnen", command=self._reauto_categorize)
        file_menu.add_separator()
        file_menu.add_command(
            label="Kategorien speichern...", command=self._save_categories_dialog
        )
        file_menu.add_command(label="Zusammenfassung & PDF exportieren...", command=self._export_dialog)
        menu_bar.add_cascade(label="Datei", menu=file_menu)
        self.root.config(menu=menu_bar)

    # -- callbacks from the view --

    def _select_transaction(self, index: int) -> None:
        txn = self.session.transactions[index]
        if txn.page_number is not None and txn.page_number - 1 != self.view.current_page:
            self.view.draw_page(txn.page_number - 1)
        self.view.show_detail(index)

        # O(1) lookup -- self.session.categories is a dict keyed by name,
        # so no need to scan for the matching category anymore.
        category = self.session.categories.get(txn.category)
        if category is not None:
            self.view.legend_select(category)
            for i in range(self.view.keyword_listbox.size()):
                if self.view.keyword_listbox.get(i) in normalize_text(txn.description).lower():
                    self.view.keyword_listbox.selection_clear(0, tk.END)
                    self.view.keyword_listbox.selection_set(i)
                    self.view.keyword_listbox.see(i)
                    break

    def _apply_category(self, new_category: str) -> None:
        index = self.view.selected_index
        if index is None:
            return
        changed = self.session.apply_category(index, new_category)
        if changed:
            self.view.draw_page(self.view.current_page)
            self.view.show_detail(index)
            self.view.refresh_transaction_list(keep_selection=index)

    def _zoom_page(self, invert: bool) -> None:
        change = 0.25 if invert > 0 else -0.25
        self.view.screen_scale = min(SCREEN_SCALE_MAX, max(SCREEN_SCALE_MIN, self.view.screen_scale + change))
        self.view.draw_page(self.view.current_page)

    def _prev_page(self) -> None:
        if self.view.current_page > 0:
            self.view.draw_page(self.view.current_page - 1)

    def _next_page(self) -> None:
        if self.view.current_page < len(self.view.page_images) - 1:
            self.view.draw_page(self.view.current_page + 1)

    def _toggle_before_after(self) -> None:
        self.view.set_before_after(not self.view.show_before)

    def _legend_apply(self, category: Category) -> None:
        new_name = self.view.legend_label_var.get().strip()
        raw_keywords = [self.view.keyword_listbox.get(i) for i in range(self.view.keyword_listbox.size())]
        keywords = [line.strip().lower() for line in raw_keywords if line.strip()]
        keywords = [normalize_text(keyword) for keyword in keywords]

        old_name = category.name

        # self.session.categories is keyed by name -- renaming the object
        # in place without re-keying the dict would desync the key from
        # category.name, and any later lookup by the new name (e.g. in
        # _select_transaction) would silently fail to find it.
        if new_name != old_name and new_name in self.session.categories:
            messagebox.showerror(
                "Fehler", f"Eine Kategorie mit dem Namen '{new_name}' existiert bereits."
            )
            return

        category.name = new_name
        category.keywords = keywords

        if new_name != old_name:
            del self.session.categories[old_name]
            self.session.categories[new_name] = category

        self._reauto_categorize()

    def _add_category(self) -> None:
        if len(self.session.categories) >= 12:
            return

        # Names are dict keys now -- must be unique, unlike the old list
        # where a duplicate f"Category{n}" would just be a second entry.
        i = len(self.session.categories)
        name = f"Category{i}"
        while name in self.session.categories:
            i += 1
            name = f"Category{i}"

        self.session.categories[name] = Category(name, [])
        self.view.rebuild_legend()

    def _delete_category(self, active: Category) -> None:
        del self.session.categories[active.name]
        self.view.rebuild_legend()

    def _reauto_categorize(self) -> None:
        if self.session.corrections() and not messagebox.askyesno(
                "Automatisch neu zuordnen",
                "Dadurch gehen bisherige manuelle Korrekturen in dieser Sitzung verloren. Fortfahren?",
        ):
            return
        categorize_all(self.session.transactions, self.session.categories)
        self.session.reset_corrections()
        self.view.draw_page(self.view.current_page)
        self.view.refresh_transaction_list()
        self.view.show_detail(None)

    def _load_categories_dialog(self) -> None:
        path_str = filedialog.askopenfilename(filetypes=[("JSON/CSV", "*.json *.csv")])
        if not path_str:
            return
        try:
            categories = load_categories(Path(path_str))
        except (FileNotFoundError, ValueError) as e:
            messagebox.showerror("Fehler beim Laden", str(e))
            return
        self.view.set_categories(categories)
        self._reauto_categorize()

    def _save_categories_dialog(self) -> None:
        path_str = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON", "*.json"), ("CSV", "*.csv")],
            initialfile="categories.json",
        )
        if not path_str:
            return
        try:
            save_categories(self.session.categories, Path(path_str))
        except ValueError as e:
            messagebox.showerror("Fehler beim Speichern", str(e))
            return
        self.view.set_categories(self.session.categories)
        messagebox.showinfo(
            "Kategorien gespeichert",
            f"Kategorien gespeichert nach:\n{path_str}\n\n"
        )

    def _export_dialog(self) -> None:
        dir_str = filedialog.askdirectory(title="Ausgabeverzeichnis wählen")
        if not dir_str:
            return
        output_dir = Path(dir_str)
        summary = summarize(self.session.transactions, self.session.categories)
        write_text_summary(summary, output_dir / f"budget-summary-{self.pdf_path.name}.txt")
        write_csv_summary(summary, output_dir / f"budget-summary-{self.pdf_path.name}.csv")
        write_pie_chart(summary, output_dir / f"budget-summary-{self.pdf_path.name}.png")
        color_map = self.view.color_map
        create_highlighted_pdf(
            self.pdf_path, self.session.transactions, color_map, output_dir / f"budget-summary-{self.pdf_path.name}.pdf"
        )
        messagebox.showinfo("Export abgeschlossen", f"Alle Dateien wurden geschrieben nach:\n{output_dir}")

    def run(self) -> None:
        """Start the Tk mainloop."""
        self.root.mainloop()


def main() -> None:
    """Parse args (PDF path optional -> file-picker dialog fallback),
    call compat.ensure_utf8_console()/enable_windows_dpi_awareness(),
    build and run a BudgetReviewApp."""
    ensure_utf8_console()
    enable_windows_dpi_awareness()

    parser = argparse.ArgumentParser(description="Interactive review/correction of budget categorization.")
    parser.add_argument(
        "pdf_path", type=Path, nargs="?", default=None,
        help="Path to the bank statement PDF (if not specified, a file selection dialog opens)",
    )
    parser.add_argument(
        "--categories", type=Path, default=None, help="Optional JSON or CSV category file"
    )
    args = parser.parse_args()

    pdf_path = args.pdf_path
    if pdf_path is None:
        picker_root = tk.Tk()
        picker_root.withdraw()
        selected = filedialog.askopenfilename(title="Select bank statement PDF", filetypes=[("PDF", "*.pdf")])
        picker_root.destroy()
        if not selected:
            sys.exit("No PDF selected; program exiting.")
        pdf_path = Path(selected)

    if not pdf_path.exists():
        sys.exit(f"Error: File not found: {pdf_path}")

    try:
        app = BudgetReviewApp(pdf_path, args.categories)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"Error: {e}")

    app.run()


if __name__ == "__main__":
    main()
