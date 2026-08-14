import pytest

from budget_core.geometry import transform_bbox


def test_transform_bbox_canvas_mode_no_y_flip() -> None:
    # page_height=None -> top-left origin, straight scale + padding, no flip.
    result = transform_bbox((10.0, 20.0, 50.0, 30.0), scale=2.0, padding=1.0, page_height=None)
    assert result == pytest.approx((19.0, 39.0, 101.0, 61.0))


def test_transform_bbox_pdf_mode_flips_y() -> None:
    # page_height=<value> -> bottom-left origin (reportlab). The return
    # contract is always a NORMALIZED box (x0 < x1, y0 < y1), regardless of
    # coordinate system -- so reportlab callers can do (x, y, w, h) =
    # (x0, y0, x1 - x0, y1 - y0) directly, width/height always positive.
    result = transform_bbox((10.0, 20.0, 50.0, 30.0), scale=1.0, padding=0.0, page_height=100.0)
    x0, y0, x1, y1 = result
    assert (x0, x1) == pytest.approx((10.0, 50.0))
    assert y0 < y1
    # top=20 (nearer the visual top) maps to the larger PDF-space y (70..80 window)
    assert (y0, y1) == pytest.approx((70.0, 80.0))


def test_transform_bbox_zero_padding_is_a_pure_scale() -> None:
    result = transform_bbox((0.0, 0.0, 10.0, 10.0), scale=3.0, padding=0.0, page_height=None)
    assert result == pytest.approx((0.0, 0.0, 30.0, 30.0))
