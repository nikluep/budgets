"""parse_line() is the highest-value test in this suite — it's the most
fragile, bank-layout-dependent part of the project. Kept as a flat table
of (input, expected) rather than one test per case, so adding a new
real-world line variation later is a one-line addition, not a new function.

group_lines_into_blocks() gets one test per distinct stopping/acceptance
rule, since those rules are independent and each needs its own regression
coverage (see parsing.py's module docstring for why there are several).
"""

from datetime import datetime

import pytest

from budget_core.parsing import (
    ParsedLine,
    group_lines_into_blocks,
    group_words_into_lines,
    parse_amount,
    parse_date,
    parse_line,
)

VALID_LINES = [
    ("14.03.2026  REWE SAGT DANKE MUENCHEN  -85,32", "REWE SAGT DANKE MUENCHEN", -85.32),
    ("01.01.26  AMAZON.DE BESTELLUNG  -1.234,56", "AMAZON.DE BESTELLUNG", -1234.56),
    (
        "18.03.2026  GEHALT GUTSCHRIFT ARBEITGEBER GMBH  2.500,00",
        "GEHALT GUTSCHRIFT ARBEITGEBER GMBH",
        2500.00,
    ),
]

INVALID_LINES = [
    "",
    "just some random text with no date or amount",
    "14.03.2026  missing amount",
    "not-a-date  REWE SAGT DANKE  -85,32",
]


@pytest.mark.parametrize("text, expected_description, expected_amount", VALID_LINES)
def test_parse_line_valid(text: str, expected_description: str, expected_amount: float) -> None:
    result = parse_line(text)
    assert isinstance(result, ParsedLine)
    assert result.description == expected_description
    assert result.amount == pytest.approx(expected_amount)


@pytest.mark.parametrize("text", INVALID_LINES)
def test_parse_line_invalid_returns_none(text: str) -> None:
    assert parse_line(text) is None


@pytest.mark.parametrize(
    "raw, expected",
    [("-85,32", -85.32), ("1.234,56", 1234.56), ("-1.234,56 €", -1234.56), ("0,00", 0.0)],
)
def test_parse_amount(raw: str, expected: float) -> None:
    assert parse_amount(raw) == pytest.approx(expected)


def test_parse_amount_invalid_raises() -> None:
    with pytest.raises(ValueError):
        parse_amount("not an amount")


@pytest.mark.parametrize("raw", ["14.03.2026", "14.03.26"])
def test_parse_date(raw: str) -> None:
    result = parse_date(raw)
    assert (result.day, result.month, result.year) == (14, 3, 2026)


def test_parse_date_invalid_raises() -> None:
    with pytest.raises(ValueError):
        parse_date("not a date")


# -- group_words_into_lines -------------------------------------------------


def _word(text: str, x0: float, top: float, width: float = 30.0, height: float = 10.0, **extra) -> dict:
    return {"text": text, "x0": x0, "x1": x0 + width, "top": top, "bottom": top + height, **extra}


def test_group_words_into_lines_clusters_by_vertical_position() -> None:
    # Realistic small inter-word gaps (~5pt), well under the horizontal
    # split threshold -- this is testing Y-clustering, not gap-splitting.
    words = [
        _word("14.03.2026", x0=50, top=100, width=45),
        _word("REWE", x0=100, top=100, width=30),
        _word("-85,32", x0=135, top=100, width=25),
        _word("15.03.2026", x0=50, top=130, width=45),
    ]
    lines = group_words_into_lines(words, tolerance=3.0)
    assert len(lines) == 2
    assert lines[0]["text"] == "14.03.2026 REWE -85,32"
    assert lines[0]["x0"] == 50
    assert lines[0]["x1"] == 160
    assert lines[1]["text"] == "15.03.2026"


def test_group_words_into_lines_empty_input() -> None:
    assert group_words_into_lines([]) == []


def test_group_words_into_lines_splits_on_large_horizontal_gap() -> None:
    # Same row, but a page-number stamp sits far to the right -- must NOT
    # be concatenated into the transaction's own text.
    words = [
        _word("14.03.2026", x0=50, top=100, width=45),
        _word("REWE", x0=100, top=100, width=30),
        _word("Seite", x0=480, top=100, width=25),  # ~350pt gap from "REWE"
        _word("1", x0=510, top=100, width=6),
    ]
    lines = group_words_into_lines(words, word_gap_threshold=15.0)
    assert len(lines) == 2
    assert lines[0]["text"] == "14.03.2026 REWE"
    assert lines[1]["text"] == "Seite 1"


def test_group_words_into_lines_drops_non_upright_words() -> None:
    words = [
        _word("14.03.2026", x0=50, top=100, width=45),
        _word("REWE", x0=100, top=100, width=30),
        _word("HCILUARTREV", x0=512, top=100, width=10, upright=False),
    ]
    lines = group_words_into_lines(words)
    assert len(lines) == 1
    assert lines[0]["text"] == "14.03.2026 REWE"


def test_group_words_into_lines_row_of_only_rotated_text_produces_nothing() -> None:
    words = [_word("HCILUARTREV", x0=512, top=100, width=10, upright=False)]
    assert group_words_into_lines(words) == []


def test_group_words_into_lines_missing_upright_key_defaults_to_upright() -> None:
    # Hand-built fixtures (like every other test in this file) don't
    # bother setting 'upright' -- must not be treated as rotated.
    words = [_word("14.03.2026", x0=50, top=100, width=45)]
    lines = group_words_into_lines(words)
    assert len(lines) == 1


# -- group_lines_into_blocks -------------------------------------------------


def _line(text: str, x0: float, top: float, width: float = 100.0, height: float = 10.0) -> dict:
    return {"text": text, "x0": x0, "x1": x0 + width, "top": top, "bottom": top + height}


TXN_LINE = "14.03.2026  REWE SAGT DANKE  -85,32"
NEXT_TXN_LINE = "15.03.2026  STARBUCKS  -6,75"


def test_group_lines_into_blocks_single_line_no_continuation() -> None:
    lines = [_line(TXN_LINE, x0=50, top=100)]
    result = group_lines_into_blocks(lines, page_number=1)
    assert len(result) == 1
    assert result[0].description == "REWE SAGT DANKE"
    assert result[0].description_bbox is None
    assert result[0].page_number == 1


def test_group_lines_into_blocks_merges_continuation_lines() -> None:
    lines = [
        _line(TXN_LINE, x0=50, top=100),
        _line("14.03.2026 Verwendungszweck ABC", x0=50, top=112),  # repeats date
        _line("Referenz XYZ-123", x0=50, top=124),  # no date
    ]
    result = group_lines_into_blocks(lines, page_number=1)
    assert len(result) == 1
    assert result[0].description == "REWE SAGT DANKE Verwendungszweck ABC Referenz XYZ-123"


def test_group_lines_into_blocks_strips_leading_date_on_continuation() -> None:
    lines = [_line(TXN_LINE, x0=50, top=100), _line("14.03.2026 Verwendungszweck ABC", x0=50, top=112)]
    result = group_lines_into_blocks(lines, page_number=1)
    assert "14.03.2026" not in result[0].description


def test_group_lines_into_blocks_sets_description_bbox_as_union_of_continuations() -> None:
    lines = [
        _line(TXN_LINE, x0=50, top=100, width=100),
        _line("erste Zeile", x0=50, top=112, width=60),
        _line("laengere zweite Zeile", x0=50, top=124, width=140),
    ]
    result = group_lines_into_blocks(lines, page_number=1)
    x0, top, x1, bottom = result[0].description_bbox
    assert (x0, top) == (50, 112)
    assert x1 == 190  # the wider second continuation line's x1
    assert bottom == 134


def test_group_lines_into_blocks_stops_at_next_transaction() -> None:
    lines = [
        _line(TXN_LINE, x0=50, top=100),
        _line("Fortsetzung", x0=50, top=112),
        _line(NEXT_TXN_LINE, x0=50, top=124),
    ]
    result = group_lines_into_blocks(lines, page_number=1)
    assert len(result) == 2
    assert result[0].description == "REWE SAGT DANKE Fortsetzung"
    assert result[1].description == "STARBUCKS"


def test_group_lines_into_blocks_rejects_column_misaligned_line() -> None:
    # A same-height sidebar note that survived word-clustering as its own
    # line record -- must not be absorbed just because nothing else is
    # obviously wrong with it.
    lines = [
        _line(TXN_LINE, x0=50, top=100),
        _line("Randnotiz", x0=480, top=112),  # way off to the right
        _line("echte Fortsetzung", x0=50, top=124),
    ]
    result = group_lines_into_blocks(lines, page_number=1, column_tolerance=15.0)
    assert len(result) == 1
    assert "Randnotiz" not in result[0].description
    assert "echte Fortsetzung" in result[0].description


def test_group_lines_into_blocks_closes_on_large_vertical_gap() -> None:
    lines = [
        _line(TXN_LINE, x0=50, top=100),
        _line("naechster Absatz, nicht mehr Teil dieser Buchung", x0=50, top=250),  # huge gap
    ]
    result = group_lines_into_blocks(lines, page_number=1, max_line_gap=20.0)
    assert len(result) == 1
    assert result[0].description == "REWE SAGT DANKE"


def test_group_lines_into_blocks_respects_max_continuation_lines_cap() -> None:
    lines = [_line(TXN_LINE, x0=50, top=100)]
    lines += [_line(f"Zeile {i}", x0=50, top=112 + i * 12) for i in range(5)]
    result = group_lines_into_blocks(lines, page_number=1, max_continuation_lines=2)
    assert len(result) == 1
    assert result[0].description.count("Zeile") == 2


def test_group_lines_into_blocks_ignores_lines_before_first_transaction() -> None:
    lines = [_line("Kontoauszug Maerz 2026", x0=50, top=50), _line(TXN_LINE, x0=50, top=100)]
    result = group_lines_into_blocks(lines, page_number=1)
    assert len(result) == 1
    assert "Kontoauszug" not in result[0].description


def test_group_lines_into_blocks_empty_input() -> None:
    assert group_lines_into_blocks([], page_number=1) == []
