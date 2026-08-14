"""Producing a copy of the statement PDF with transactions highlighted by category."""

import io
from collections import defaultdict
from pathlib import Path

from pypdf import PageObject, PdfReader, PdfWriter
from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .geometry import transform_bbox
from .models import Transaction


def create_highlighted_pdf(
    pdf_path: Path,
    transactions: list[Transaction],
    color_map: dict[str, str],
    output_path: Path,
) -> None:
    """Write a copy of `pdf_path` to `output_path`, with each transaction's
    line highlighted in its category's color (via geometry.transform_bbox),
    plus an appended legend page mapping category -> color.

    Transactions without a page_number/bbox (e.g. constructed by hand
    rather than via read_transactions()) are silently skipped for
    highlighting purposes.
    """
    reader = PdfReader(pdf_path)
    writer = PdfWriter()

    by_page: dict[int, list[Transaction]] = defaultdict(list)
    for txn in transactions:
        if txn.page_number is not None and txn.bbox is not None:
            by_page[txn.page_number].append(txn)

    for page_number, page in enumerate(reader.pages, start=1):
        page_transactions = by_page.get(page_number, [])
        if page_transactions:
            _overlay_highlights(page, page_transactions, color_map)
        writer.add_page(page)

    writer.add_page(_build_legend_page(color_map))

    with output_path.open("wb") as f:
        writer.write(f)


def _overlay_highlights(
    page: PageObject, page_transactions: list[Transaction], color_map: dict[str, str]
) -> None:
    """Draw one highlight rectangle per transaction onto `page`, in place.
    A transaction with continuation description lines gets a second
    rectangle over `.description_bbox`, in the same color, so the primary
    line and its continuation read as one visual unit."""
    width = float(page.mediabox.width)
    height = float(page.mediabox.height)

    buffer = io.BytesIO()
    overlay = canvas.Canvas(buffer, pagesize=(width, height))
    overlay.setFillAlpha(0.4)
    for txn in page_transactions:
        overlay.setFillColor(HexColor(color_map.get(txn.category, "#DDDDDD")))
        for bbox in (txn.bbox, txn.description_bbox):
            if bbox is None:
                continue
            x0, y0, x1, y1 = transform_bbox(bbox, scale=1.0, page_height=height)
            overlay.rect(x0, y0, x1 - x0, y1 - y0, fill=1, stroke=0)
    overlay.save()
    buffer.seek(0)

    overlay_page = PdfReader(buffer).pages[0]
    page.merge_page(overlay_page, over=False)  # highlight goes BEHIND the original text


def _build_legend_page(color_map: dict[str, str]) -> PageObject:
    """Build a standalone PDF page listing each category with its color swatch."""
    buffer = io.BytesIO()
    page_width, page_height = A4
    c = canvas.Canvas(buffer, pagesize=A4)

    c.setFont("Helvetica-Bold", 16)
    c.setFillColor(black)
    c.drawString(50, page_height - 60, "Legende: Kategorie-Farben")

    c.setFont("Helvetica", 12)
    y = page_height - 100
    box_size = 14
    for category, color_hex in color_map.items():
        c.setFillColor(HexColor(color_hex))
        c.rect(50, y - box_size + 3, box_size, box_size, fill=1, stroke=0)
        c.setFillColor(black)
        c.drawString(50 + box_size + 10, y, category)
        y -= box_size + 10
        if y < 50:  # more categories than fit one page -- start another
            c.showPage()
            c.setFont("Helvetica", 12)
            y = page_height - 60

    c.save()
    buffer.seek(0)
    return PdfReader(buffer).pages[0]
