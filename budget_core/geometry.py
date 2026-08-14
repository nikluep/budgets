"""Coordinate transforms shared between highlighting.py and budget_review/view.py.

Exists specifically so this math is written once. See CODE_REVIEW.md §2 —
the old implementation had three independent, silently-divergent copies of
this transform.
"""


def transform_bbox(
    bbox: tuple[float, float, float, float],
    scale: float,
    padding: float = 2.0,
    page_height: float | None = None,
) -> tuple[float, float, float, float]:
    """Scale a PDF-point bounding box into target coordinates, with padding.

    `bbox` is (x0, top, x1, bottom) in PDF points, top-down (pdfplumber
    convention). `scale` converts points to the target unit (e.g. render
    DPI / 72).

    page_height=None:      top-left-origin target (e.g. a Tk Canvas) — no
                            Y-flip.
    page_height=<height>:  bottom-left-origin target (e.g. reportlab) — Y
                            is flipped against the given page height.

    Returns a NORMALIZED box (x0, y0, x1, y1) with x0 < x1 and y0 < y1
    ALWAYS, regardless of coordinate system — not "transformed top edge,
    transformed bottom edge" (which would invert under the Y-flip). This
    keeps callers simple: a reportlab caller can compute
    (x, y, w, h) = (x0, y0, x1 - x0, y1 - y0) directly, width/height always
    positive, no separate case for the flipped system.
    """
    x0, top, x1, bottom = bbox
    left = x0 * scale - padding
    right = x1 * scale + padding

    if page_height is None:
        return left, top * scale - padding, right, bottom * scale + padding

    # Bottom-left origin: PDF/reportlab y grows upward, so the visually
    # lower edge (bottom) becomes the smaller y value once flipped.
    y0 = page_height - bottom * scale - padding
    y1 = page_height - top * scale + padding
    return left, y0, right, y1
