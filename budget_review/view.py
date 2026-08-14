"""Widget construction and drawing for the review app.

No business logic here — this file only builds widgets and draws what it's
told to draw; it never decides what a click means or what "corrected"
means (that's ReviewSession, in model.py). Not unit-tested: exercising
this requires an actual Tk display, so it's covered by manually running
the app, not pytest.

This module's exact method surface is the most likely of anything in this
plan to shift once app.py's actual event-wiring needs become concrete
during implementation — treat the signatures below as provisional, unlike
the budget_core/ and model.py contracts, which are locked in by the unit
tests written against them.
"""

from pathlib import Path
import tkinter as tk
from tkinter import ttk

import pdfplumber
from PIL import ImageTk, Image, ImageColor, ImageDraw

from budget_core import Category, CategoryMap
from budget_core.categorization import build_color_map
from budget_core.geometry import transform_bbox
from budget_core.summary import format_euro
from budget_review.model import ReviewSession

DEFAULT_DPI = 72.0
RENDER_RESOLUTION = 330
RENDER_SCALE = RENDER_RESOLUTION / DEFAULT_DPI
SCREEN_SCALE_MIN = 0.25
SCREEN_SCALE_MAX = 2.0


class BudgetReviewView:
    def __init__(self, root: tk.Tk, session: ReviewSession, pdf_path: Path) -> None:
        """Build all widgets (toolbar, canvas, sidebar, statusbar)."""
        self.root = root
        self.session = session
        self.color_map = build_color_map(session.categories)
        self.screen_scale = 1.0
        self.page_images: list[Image.Image] = self._render_pages(pdf_path)
        self.tk_page = None
        self.current_page = 0
        self.show_before = False
        self.selected_index: int | None = None
        self.selected_category = None
        self.selected_keyword = None

        # Callbacks the controller (app.py) wires up after construction.
        self.on_transaction_clicked = None  # Callable[[int], None]
        self.on_category_chosen = None  # Callable[[str], None]
        self._on_ctrl_mouse_wheel = None  # Callable[[bool], None]
        self.on_prev_page = None  # Callable[[], None]
        self.on_next_page = None  # Callable[[], None]
        self.on_toggle_before_after = None  # Callable[[], None]
        self.on_legend_apply = None  # Callable[[Category], None]
        self.on_add_category = None  # Callable[[], None]
        self.on_delete_category = None  # Callable[[int], None]

        self._build_layout()

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        if event.delta > 0:
            self.on_prev_page()
        else:
            self.on_next_page()

    def _render_pages(self, pdf_path: Path) -> list[Image.Image]:
        images = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                images.append(
                    page.to_image(resolution=RENDER_RESOLUTION, antialias=True)
                    .original
                    .convert("RGBA")
                )
        return images

    def _build_layout(self) -> None:
        toolbar = ttk.Frame(self.root, padding=6)
        toolbar.pack(side="top", fill="x")

        self.prev_button = ttk.Button(toolbar, text="< Vorherige Seite", command=lambda: self.on_prev_page())
        self.prev_button.pack(side="left")
        self.page_label = ttk.Label(toolbar, text="")
        self.page_label.pack(side="left", padx=8)
        self.next_button = ttk.Button(toolbar, text="Nächste Seite >", command=lambda: self.on_next_page())
        self.next_button.pack(side="left")

        ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=10)
        self.toggle_button = ttk.Button(
            toolbar, text="Zeige: Nachher (aktuell)", command=lambda: self.on_toggle_before_after()
        )
        self.toggle_button.pack(side="left")

        main = ttk.Frame(self.root)
        main.pack(side="top", fill="both", expand=True)

        canvas_frame = ttk.Frame(main)
        canvas_frame.pack(side="left", fill="both", expand=True)
        h_scroll = ttk.Scrollbar(canvas_frame, orient="horizontal")
        v_scroll = ttk.Scrollbar(canvas_frame, orient="vertical")
        self.canvas = tk.Canvas(
            canvas_frame, bg="#808080", xscrollcommand=h_scroll.set, yscrollcommand=v_scroll.set
        )
        h_scroll.config(command=self.canvas.xview)
        v_scroll.config(command=self.canvas.yview)
        h_scroll.pack(side="bottom", fill="x")
        v_scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._handle_canvas_click)
        self.canvas.bind("<MouseWheel>", lambda e: self._on_mouse_wheel(e))
        self.canvas.bind("<Control-MouseWheel>", lambda e: self._on_ctrl_mouse_wheel(e.delta > 0))

        # --- Legend panel: its own space between canvas and sidebar ---
        legend_panel = ttk.Frame(main, width=450, padding=8)
        legend_panel.pack(side="left", fill="y")
        legend_panel.pack_propagate(False)

        ttk.Label(legend_panel, text="Legende", font=("", 11, "bold")).pack(anchor="w")
        self.legend_grid = ttk.Frame(legend_panel)
        self.legend_grid.pack(anchor="w", fill="x", pady=(6, 10))

        ttk.Separator(legend_panel, orient="horizontal").pack(fill="x", pady=6)
        self.legend_detail_frame = ttk.Frame(legend_panel)
        self.legend_detail_frame.pack(fill="both", expand=True)
        self.legend_label_var = None
        self.legend_keywords_text = None

        self.legend_squares: dict[str, tk.Frame] = {}
        self._populate_legend()
        self._show_legend_placeholder()

        # --- Sidebar: table + selected booking details only ---
        sidebar = ttk.Frame(main, width=380, padding=8)
        sidebar.pack(side="right", fill="y")
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="Buchungen", font=("", 11, "bold")).pack(anchor="w")
        columns = ("datum", "beschreibung", "betrag", "kategorie")
        self.tree = ttk.Treeview(sidebar, columns=columns, show="headings", height=18, selectmode="browse")
        for col, width in zip(columns, (75, 130, 75, 90)):
            self.tree.heading(col, text=col.capitalize())
            self.tree.column(col, width=width, stretch=True)
        self.tree.pack(fill="both", expand=True, pady=(4, 10))
        self.tree.tag_configure("manual", background="#FFF6C8")
        self.tree.bind("<<TreeviewSelect>>", self._handle_tree_select)

        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", pady=6)
        ttk.Label(sidebar, text="Ausgewählte Buchung", font=("", 11, "bold")).pack(anchor="w")
        self.detail_label = ttk.Label(sidebar, text="Keine Auswahl", wraplength=340, justify="left")
        self.detail_label.pack(anchor="w", pady=(4, 6))

        combo_row = ttk.Frame(sidebar)
        combo_row.pack(anchor="w", fill="x")
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(
            combo_row, textvariable=self.category_var,
            values=list(self.session.categories), state="readonly", width=24,
        )
        self.category_combo.pack(side="left")
        self.apply_button = ttk.Button(
            combo_row, text="Übernehmen", command=self._handle_apply_clicked, state="disabled"
        )
        self.apply_button.pack(side="left", padx=(6, 0))

        self.status_label = ttk.Label(self.root, text="", padding=6, relief="sunken", anchor="w")
        self.status_label.pack(side="bottom", fill="x")

    def _legend_refresh_category_square(self, category) -> None:
        square = self.legend_squares.get(category.name) if category else None
        if square is None:
            return
        is_selected = self.selected_category and self.selected_category.name == category.name
        square.config(relief="sunken" if is_selected else "raised", borderwidth=4 if is_selected else 2)

    def legend_select(self, category) -> None:
        previous = self.selected_category
        self.selected_category = category

        self._legend_refresh_category_square(previous)
        self._legend_refresh_category_square(category)
        self._show_legend_detail(category)

    def _show_legend_placeholder(self) -> None:
        for widget in self.legend_detail_frame.winfo_children():
            widget.destroy()
        ttk.Label(self.legend_detail_frame, text="Keine Kategorie ausgewählt", foreground="#666666").pack(anchor="w")

    def _populate_legend(self) -> None:
        for widget in self.legend_grid.winfo_children():
            widget.destroy()
        self.legend_squares.clear()

        square_size = 100
        columns = 3
        for idx, category in enumerate(self.session.categories.values()):
            row, col = divmod(idx, columns)
            item = ttk.Frame(self.legend_grid)
            item.grid(row=row, column=col, padx=6, pady=6)

            label = ttk.Label(item, text=category.name, wraplength=square_size + 12, justify="center")
            label.pack()

            color = self.color_map.get(category.name, "#DDDDDD")
            square = tk.Frame(
                item, width=square_size, height=square_size,
                bg=color, relief="raised", borderwidth=2, cursor="hand2",
            )
            square.pack(pady=(4, 0))
            square.pack_propagate(False)

            for widget in (label, square):
                widget.bind("<Button-1>", lambda _, c=category: self.legend_select(c))

            self.legend_squares[category.name] = square
            self._legend_refresh_category_square(category)

        # "Add category" button, same size, continuing the grid
        if len(self.session.categories) >= 12:
            return

        idx = len(self.session.categories)
        row, col = divmod(idx, columns)
        add_item = ttk.Frame(self.legend_grid)
        add_item.grid(row=row, column=col, padx=6, pady=6)

        spacer = ttk.Label(add_item, text=" ")  # same widget type/font as the category labels, keeps height aligned
        spacer.pack()

        add_frame = tk.Frame(add_item, width=square_size, height=square_size)
        add_frame.pack()
        add_frame.pack_propagate(False)

        add_cat_button = tk.Button(
            add_frame, text="Neue Kategorie", wraplength=square_size - 16,
            relief="raised", borderwidth=2, cursor="hand2",
            command=lambda: self.on_add_category()
        )
        add_cat_button.pack(fill="both", expand=True)

    def set_categories(self, categories: CategoryMap) -> None:
        """Called when the category catalog changes (loaded from a
        different file, or refined and saved) -- rebuilds everything that
        depends on it: the color map, the legend, and the dropdown."""
        self.session.categories = categories
        self.color_map = build_color_map(categories)
        self._populate_legend()
        self._show_legend_placeholder()
        self.category_combo.config(values=list(categories))

    def _on_exclusion_toggle(self):
        self.selected_category.excluded = "selected" in self.exclusion_checkbox.state()

    def _show_legend_detail(self, category) -> None:
        for widget in self.legend_detail_frame.winfo_children():
            widget.destroy()

        if category is None:
            self._show_legend_placeholder()
            return

        ttk.Label(self.legend_detail_frame, text="Beschriftung", font=("", 10, "bold")).pack(anchor="w")
        self.legend_label_var = tk.StringVar(value=category.name)
        ttk.Entry(self.legend_detail_frame, textvariable=self.legend_label_var).pack(fill="x", pady=(2, 10))

        ttk.Label(self.legend_detail_frame, text="Schlüsselwörter", font=("", 10, "bold")).pack(anchor="w")

        list_row = ttk.Frame(self.legend_detail_frame)
        list_row.pack(fill="both", expand=True, pady=(2, 6))
        kw_scroll = ttk.Scrollbar(list_row, orient="vertical")
        self.keyword_listbox = tk.Listbox(
            list_row, height=10, exportselection=False, yscrollcommand=kw_scroll.set, activestyle="none"
        )
        kw_scroll.config(command=self.keyword_listbox.yview)
        kw_scroll.pack(side="right", fill="y")
        self.keyword_listbox.pack(side="left", fill="both", expand=True)

        for kw in category.keywords:
            self.keyword_listbox.insert("end", kw)

        self.keyword_listbox.bind("<<ListboxSelect>>", self._handle_keyword_selected)

        edit_row = ttk.Frame(self.legend_detail_frame)
        edit_row.pack(fill="x", pady=(0, 10))
        self.keyword_edit_var = tk.StringVar()
        self.keyword_edit_entry = ttk.Entry(edit_row, textvariable=self.keyword_edit_var)
        self.keyword_edit_entry.pack(side="left", fill="x", expand=True)
        self.keyword_edit_entry.bind("<Return>", lambda _: self._handle_keyword_edit_commit())
        button_row = ttk.Frame(self.legend_detail_frame)
        button_row.pack(fill="x", pady=(0, 10))
        ttk.Button(button_row, text="Ändern", command=lambda: self._handle_keyword_edit_commit()).pack(side="left",
                                                                                                       padx=(4, 0))
        ttk.Button(button_row, text="Entfernen", command=lambda: self._handle_keyword_remove()).pack(side="left",
                                                                                                     padx=(4, 0))
        ttk.Button(button_row, text="Hinzufügen", command=lambda: self._handle_keyword_add()).pack(side="left",
                                                                                                   padx=(4, 0))

        delete_row = ttk.Frame(self.legend_detail_frame)
        delete_row.pack(fill="x")
        self.exclusion_checkbox = ttk.Checkbutton(
            delete_row,
            text="Von Analyse ausgeschlossen",
            command=self._on_exclusion_toggle,
        )
        self.exclusion_checkbox.state(
            ["!alternate", "selected"] if self.selected_category.excluded else ["!alternate", "!selected"]
        )
        self.exclusion_checkbox.pack(side="left")
        ttk.Button(
            delete_row, text="Löschen",
            command=lambda: self.on_delete_category(self.selected_category),
        ).pack(side="right")

        ttk.Button(
            self.legend_detail_frame, text="Übernehmen",
            command=lambda: self.on_legend_apply(category),
        ).pack(anchor="e")

        if self.selected_keyword in category.keywords:
            idx = category.keywords.index(self.selected_keyword)
            self.keyword_listbox.selection_set(idx)
            self.keyword_listbox.see(idx)
            self.keyword_edit_var.set(self.selected_keyword)

    def rebuild_legend(self) -> None:
        self.color_map = build_color_map(self.session.categories)
        self._populate_legend()
        categories = list(self.session.categories.values())
        if categories:
            self.legend_select(categories[-1])

    def _handle_keyword_selected(self, _) -> None:
        sel = self.keyword_listbox.curselection()
        if not sel:
            return
        self.keyword_edit_var.set(self.keyword_listbox.get(sel[0]))

    def _handle_keyword_edit_commit(self) -> None:
        sel = self.keyword_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        new_value = self.keyword_edit_var.get().strip()
        if not new_value:
            return
        self.keyword_listbox.delete(idx)
        self.keyword_listbox.insert(idx, new_value)
        self.keyword_listbox.selection_set(idx)

    def _handle_keyword_remove(self) -> None:
        sel = self.keyword_listbox.curselection()
        if not sel:
            return
        self.keyword_listbox.delete(sel[0])
        self.keyword_edit_var.set("")

    def _handle_keyword_add(self) -> None:
        self.keyword_listbox.insert("end", self.keyword_edit_entry.get())
        idx = self.keyword_listbox.size() - 1
        self.keyword_listbox.selection_set(idx)
        self.keyword_edit_entry.focus_set()
        self.keyword_edit_var.set("")

    # -- event glue: translate raw Tk events into the plain callbacks above --

    def _handle_canvas_click(self, event: tk.Event) -> None:
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        index = self.session.transaction_at(self.current_page + 1, cx, cy,
                                            RENDER_SCALE / (SCREEN_SCALE_MAX / self.screen_scale))
        if index is not None and self.on_transaction_clicked:
            self.on_transaction_clicked(index)

    def _handle_tree_select(self, _event: tk.Event) -> None:
        selection = self.tree.selection()
        if selection and self.on_transaction_clicked:
            self.on_transaction_clicked(int(selection[0]))

    def _handle_apply_clicked(self) -> None:
        if self.category_var.get() and self.on_category_chosen:
            self.on_category_chosen(self.category_var.get())

    # -- drawing --

    def draw_page(self, page_index: int) -> None:
        self.current_page = page_index
        self.canvas.delete("all")

        # Copy the page so the original stays unchanged.
        page = self.page_images[page_index].copy()

        # Transparent overlay.
        overlay = Image.new("RGBA", page.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        for txn in self.session.transactions:
            if txn.page_number != page_index + 1 or txn.bbox is None:
                continue

            category = txn.auto_category if self.show_before else txn.category
            color = self.color_map.get(category, "#DDDDDD")

            x0, y0, x1, y1 = transform_bbox(txn.bbox, RENDER_SCALE)

            if not self.show_before and txn.category != txn.auto_category:
                outline = "#333333"
                width = 2
            else:
                outline = color
                width = 1

            fill = ImageColor.getrgb(color) + (80,)  # alpha = 80
            outline = ImageColor.getrgb(outline) + (255,)

            draw.rectangle(
                (x0, y0, x1, y1),
                fill=fill,
                outline=outline,
                width=width,
            )

        # Blend overlay onto page.
        page = Image.alpha_composite(page, overlay)

        # Convert for Tkinter.
        draw_size = (int(page.width * self.screen_scale / SCREEN_SCALE_MAX),
                     int(page.height * self.screen_scale / SCREEN_SCALE_MAX))
        self.tk_page = ImageTk.PhotoImage(page.resize(draw_size, Image.Resampling.NEAREST))
        self.canvas.create_image(0, 0, anchor="nw", image=self.tk_page, tags="page", )
        self.canvas.config(scrollregion=(0, 0, page.width, page.height))

        # Draw interactive selection on top.
        self._draw_selection_outline()

        self.page_label.config(text=f"Seite {page_index + 1} / {len(self.page_images)}")
        self.prev_button.config(state="normal" if page_index > 0 else "disabled")
        self.next_button.config(state="normal" if page_index < len(self.page_images) - 1 else "disabled")

    def _draw_selection_outline(self) -> None:
        self.canvas.delete("selection")
        if self.selected_index is None:
            return
        txn = self.session.transactions[self.selected_index]
        if txn.page_number != self.current_page + 1 or txn.bbox is None:
            return
        x0, y0, x1, y1 = transform_bbox(txn.bbox, RENDER_SCALE / (SCREEN_SCALE_MAX / self.screen_scale), padding=3.0)
        if txn.description_bbox:
            dx0, dy0, dx1, dy1 = transform_bbox(txn.description_bbox,
                                                RENDER_SCALE / (SCREEN_SCALE_MAX / self.screen_scale), padding=3.0)
            x0 = min(x0, dx0)
            x1 = max(x1, dx1)
            y0 = min(y0, dy0)
            y1 = max(y1, dy1)
        self.canvas.create_rectangle(x0, y0, x1, y1, outline="black", width=2, tags="selection")

    def set_before_after(self, show_before: bool) -> None:
        self.show_before = show_before
        self.toggle_button.config(
            text="Zeige: Vorher (automatisch)" if show_before else "Zeige: Nachher (aktuell)"
        )
        self._update_apply_button_state()
        self.draw_page(self.current_page)

    def refresh_transaction_list(self, *, keep_selection: int | None = None) -> None:
        """Repopulate the sidebar transaction table from session.transactions."""
        self.tree.delete(*self.tree.get_children())
        for index, txn in enumerate(self.session.transactions):
            tags = ("manual",) if txn.category != txn.auto_category else ()
            self.tree.insert(
                "", "end", iid=str(index),
                values=(
                    txn.date.strftime("%d.%m.%Y"), txn.description[:40], format_euro(txn.amount), txn.category
                ),
                tags=tags,
            )
        if keep_selection is not None:
            self.tree.selection_set(str(keep_selection))
            self.tree.see(str(keep_selection))
        total = len(self.session.transactions)
        manual = sum(1 for t in self.session.transactions if t.category != t.auto_category)
        self.status_label.config(text=f"{total} Buchungen erkannt · {manual} manuell angepasst")

    def _update_apply_button_state(self) -> None:
        # Enabled only when something is selected AND we're not viewing the
        # read-only "before" (automatic) state.
        can_apply = self.selected_index is not None and not self.show_before
        self.apply_button.config(state="normal" if can_apply else "disabled")

    def show_detail(self, index: int | None) -> None:
        """Update the 'selected transaction' detail panel."""
        self.selected_index = index
        if self.current_page < len(self.page_images):
            self._draw_selection_outline()
        self._update_apply_button_state()

        if index is None:
            self.detail_label.config(text="Keine Auswahl")
            self.category_var.set("")
            return

        txn = self.session.transactions[index]
        auto_note = "" if txn.category == txn.auto_category else f"  (automatisch: {txn.auto_category})"
        self.detail_label.config(
            text=(
                f"Datum: {txn.date:%d.%m.%Y}\n"
                f"Beschreibung: {txn.description}\n"
                f"Betrag: {format_euro(txn.amount)}\n"
                f"Kategorie: {txn.category}{auto_note}"
            )
        )
        self.category_var.set(txn.category)
