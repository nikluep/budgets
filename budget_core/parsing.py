"""Turning PDF text into transactions.

parse_line(), group_words_into_lines(), and group_lines_into_blocks() are
pure — no pdfplumber types, no disk access — specifically so the fragile,
bank-layout-dependent parsing logic can be tested with plain strings and
dicts. read_transactions() is the thin I/O wrapper that actually opens a
PDF; it delegates to all three.

A transaction may span multiple physical lines: a PRIMARY line (date,
title, amount) followed by zero or more CONTINUATION lines of further
description text. Two problems make this harder than a single regex can
express:

1. The continuation line count is unknown and unbounded (varies per
   transaction) -- so this can't be a fixed-repeat regex; it has to be a
   line-by-line walk with real stopping conditions (see
   group_lines_into_blocks()).
2. Unrelated text at a similar page position (a sidebar note, a
   page-number stamp) must never be absorbed into a transaction's own
   text. This is handled at the LINE level, in group_lines_into_blocks():
   a continuation candidate is rejected if its left edge doesn't match
   the transaction's own column (see `column_tolerance`). This is a much
   more reliable signal than any horizontal-gap heuristic between words
   on the same row would be -- word spacing varies too much with font,
   kerning, and justification to threshold on, so group_words_into_lines()
   deliberately does NOT attempt to split same-row text; it only clusters
   by vertical position.
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pdfplumber

from .models import Transaction

logger = logging.getLogger(__name__)

# Matches a line like:
# "14.03.2026  REWE SAGT DANKE MUENCHEN  -85,32" (date, description, German-format amount).
LINE_PATTERN: re.Pattern[str] = re.compile(
    r"""
    (?P<date>\d{1,2}\.\d{1,2}\.\d{2,4})           # date, DD.MM.YYYY or DD.MM.YY
    \s+
    (?P<description>.+?)                          # description (non-greedy)
    \s+
    (?P<amount>-?\d{1,3}(?:\.\d{3})*,\d{2}(?:\d+)?\s?€?)   # German-format amount
    \s*$
    """,
    re.VERBOSE,
)

# A bare leading date on a continuation line (statements often repeat the
# transaction's date on the first continuation line) -- stripped before
# merging into .description, since it's redundant with .date.
_LEADING_DATE_PATTERN = re.compile(r"^\d{1,2}\.\d{1,2}\.\d{2,4}\s*")


@dataclass
class ParsedLine:
    """The result of successfully parsing one line of statement text."""

    date: datetime
    description: str
    amount: float


def parse_amount(raw: str) -> float:
    """Parse a German-format amount ('-1.234,56 €') into a float. Raises
    ValueError if `raw` isn't a recognizable amount."""
    cleaned = raw.replace("€", "").strip().replace(".", "").replace(",", ".")
    return float(cleaned)  # raises ValueError on its own for genuinely bad input


def parse_date(raw: str) -> datetime:
    """Parse a German-format date ('14.03.2026' or '14.03.26'). Raises
    ValueError if `raw` isn't a recognizable date."""
    for fmt in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unbekanntes Datumsformat: {raw!r}")


def parse_line(text: str) -> ParsedLine | None:
    """Parse one line of statement text into a ParsedLine, or None if the
    line doesn't look like a (primary) transaction line -- no regex match,
    or an unparseable date/amount within an otherwise-matching line.

    Pure: no I/O, no pdfplumber. Only ever matches a full
    date+description+amount line -- continuation lines never match this
    and are handled separately, by group_lines_into_blocks().
    """
    match = LINE_PATTERN.match(text.strip())
    if match is None:
        return None
    try:
        date = parse_date(match["date"])
        amount = parse_amount(match["amount"])
    except ValueError:
        return None
    return ParsedLine(date=date, description=match["description"].strip(), amount=amount)


def _is_usable_word(word: dict) -> bool:
    """A word is usable (kept for line grouping) if it's both upright and
    forward-reading. Rotated text (upright=False, e.g. a stamp or margin
    note) and reversed/mirrored text (direction < 0) are both dropped
    entirely -- pdfplumber doesn't reconstruct a sensible reading order
    for either once extracted as words (confirmed: a vertical
    "VERTRAULICH" extracts as "HCILUARTREV"), so there's nothing
    meaningful to keep. Words missing either key (e.g. hand-built test
    fixtures) are treated as upright/forward by default."""
    return word.get("upright", True) and word.get("direction", "") == "ltr"


def group_words_into_lines(words: list[dict], tolerance: float = 3.0) -> list[dict]:
    """Cluster word dicts (each with 'text', 'x0', 'x1', 'top', 'bottom',
    optionally 'upright' and 'direction' -- the shape pdfplumber's
    `page.extract_words()` returns) into lines, based purely on vertical
    proximity (`tolerance`, points).

    Rotated or reversed words are dropped first (see _is_usable_word()).
    The remaining words are clustered into rows by `top`, and each row
    becomes exactly one line -- words are joined left-to-right regardless
    of how far apart they are horizontally. This function does NOT try to
    split a row into multiple lines based on word spacing; that heuristic
    is unreliable (font, kerning, and justification all change typical
    word gaps) and the real problem it was aimed at -- unrelated same-row
    text like a sidebar note -- is handled far more robustly one level up,
    in group_lines_into_blocks() via column-alignment checks.

    Returns one dict per line: {'text', 'x0', 'x1', 'top', 'bottom'},
    ordered top-to-bottom then left-to-right. A row containing only
    dropped (rotated/reversed) words produces no output line at all.

    Pure: takes plain dicts, not a pdfplumber Page — testable with
    hand-built fixtures, no PDF involved.
    """
    usable_words = [w for w in words if _is_usable_word(w)]
    dropped = len(words) - len(usable_words)
    if dropped:
        logger.debug("%d Wort/Wörter verworfen (rotiert oder umgekehrt)", dropped)

    ordered = sorted(usable_words, key=lambda w: (round(w["top"]), w["x0"]))

    rows: list[list[dict]] = []
    for word in ordered:
        if rows and abs(word["top"] - rows[-1][0]["top"]) <= tolerance:
            rows[-1].append(word)
        else:
            rows.append([word])

    result: list[dict] = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        result.append(
            {
                "text":   " ".join(w["text"] for w in row),
                "x0":     min(w["x0"] for w in row),
                "x1":     max(w["x1"] for w in row),
                "top":    min(w["top"] for w in row),
                "bottom": max(w["bottom"] for w in row),
            }
        )
    result.sort(key=lambda line: (line["top"], line["x0"]))
    return result


def _strip_leading_date(text: str) -> str:
    """Remove a leading repeated date from a continuation line, if
    present. No-op (besides whitespace trimming) if there's none."""
    return _LEADING_DATE_PATTERN.sub("", text.strip(), count=1).strip()


def _union_bbox(
        a: tuple[float, float, float, float] | None, b: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    if a is None:
        return b
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def group_lines_into_blocks(
        lines: list[dict],
        page_number: int,
        *,
        column_tolerance: float = 15.0,
        max_line_gap: float = 20.0,
        max_continuation_lines: int = 10,
) -> list[Transaction]:
    """Group already-clustered lines (from group_words_into_lines()) into
    Transaction objects, absorbing description-continuation lines that
    follow a transaction's primary (date, title, amount) line.

    A candidate line is accepted as a continuation of the currently open
    transaction only if ALL of:
    - it does not itself match the full transaction pattern (parse_line);
      a match always starts a NEW transaction and closes whatever was open
    - it lies within the transaction's own row bounds, i.e. its x0 is not
      left of the primary line's x0 and its x1 is not right of the
      primary line's x1 (both with `column_tolerance` points of slack).
      This is containment, not left-edge equality: a continuation line
      legitimately starts further right than the primary line when it
      skips the date column, so anchoring on left-edge distance alone
      would wrongly reject it. Containment still rejects text from a
      genuinely different column at a similar height -- e.g. a sidebar
      note to the left of the table, or a page-number stamp beyond the
      amount column's right edge.
    - the vertical gap since the last accepted line is at most
      `max_line_gap` points (rejects drift into unrelated document text,
      e.g. a footer directly below the last real transaction)
    - fewer than `max_continuation_lines` have already been accepted for
      this transaction (a generous safety backstop, NOT the primary
      stopping mechanism -- tune the three above first)

    A repeated leading date on an accepted continuation line is stripped
    before merging into `.description` (redundant with `.date`).

    Pure: takes plain dicts, not a pdfplumber Page.
    """
    transactions: list[Transaction] = []
    current: Transaction | None = None
    current_x0 = 0.0
    current_x1 = 0.0
    last_top = 0.0
    continuation_count = 0
    description_bbox: tuple[float, float, float, float] | None = None

    def close_current() -> None:
        nonlocal current, description_bbox
        if current is not None:
            current.description_bbox = description_bbox
            transactions.append(current)
        current = None
        description_bbox = None

    for line in lines:
        parsed = parse_line(line["text"])
        if parsed is not None:
            close_current()
            current = Transaction(
                date=parsed.date,
                description=parsed.description,
                amount=parsed.amount,
                page_number=page_number,
                bbox=(line["x0"], line["top"], line["x1"], line["bottom"]),
            )
            current_x0 = line["x0"]
            current_x1 = line["x1"]
            last_top = line["top"]
            continuation_count = 0
            continue

        if current is None:
            logger.debug(
                "Seite %d: Zeile ignoriert (keine offene Transaktion): %r", page_number, line["text"]
            )
            continue

        if continuation_count >= max_continuation_lines:
            logger.debug(
                "Seite %d: Zeile ignoriert (Höchstzahl Fortsetzungszeilen erreicht): %r",
                page_number, line["text"],
            )
            continue

        if line["x0"] < current_x0 - column_tolerance or line["x1"] > current_x1 + column_tolerance:
            logger.debug(
                "Seite %d: Zeile ignoriert (außerhalb der Spalte, x0=%.1f x1=%.1f vs. Zeile %.1f-%.1f): %r",
                page_number, current_x0, current_x1, line["x0"], line["x1"], line["text"],
            )
            # Still update last_top: we DID pass this vertical position on
            # the page, just with irrelevant content (e.g. a same-row
            # sidebar note) -- the gap check below should catch a genuine
            # vertical jump, not one inflated by skipping over this line.
            last_top = line["top"]
            continue

        if line["top"] - last_top > max_line_gap:
            logger.debug(
                "Seite %d: Transaktion abgeschlossen (Abstand %.1fpt zu groß): %r",
                page_number, line["top"] - last_top, line["text"],
            )
            close_current()
            continue

        text = _strip_leading_date(line["text"])
        if not text:
            continue

        current.description = f"{current.description} {text}"
        bbox = (line["x0"], line["top"], line["x1"], line["bottom"])
        description_bbox = _union_bbox(description_bbox, bbox)
        last_top = line["top"]
        continuation_count += 1

    close_current()
    return transactions


def read_transactions(
        pdf_path: Path,
        *,
        column_tolerance: float = 15.0,
        max_line_gap: float = 15.0,
        max_continuation_lines: int = 10,
) -> list[Transaction]:
    """Open `pdf_path`, extract words per page, and turn them into
    Transaction objects via group_words_into_lines() + group_lines_into_blocks().

    Sets `.page_number`, `.bbox` (primary line), and `.description_bbox`
    (continuation lines, if any) on each Transaction. Does NOT categorize
    -- that's categorization.categorize_all(). Returns an empty list if
    nothing was recognized; does not raise for "no transactions found"
    (that's a normal, valid result -- it's the caller's decision whether
    an empty result is an error).

    The three keyword parameters tune how aggressively continuation lines
    are absorbed into the preceding transaction -- see
    group_lines_into_blocks() for what each one does. Defaults are
    reasonable starting points for typical statement typography, NOT
    verified against any specific bank's real layout -- run with
    `--debug` (budget_core.cli) to see exactly which lines get rejected
    and why, and tune from there.
    """
    transactions: list[Transaction] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(keep_blank_chars=False)
            lines = group_words_into_lines(words)
            transactions += group_lines_into_blocks(
                lines,
                page_number,
                column_tolerance=column_tolerance,
                max_line_gap=max_line_gap,
                max_continuation_lines=max_continuation_lines,
            )

    return transactions