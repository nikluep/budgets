"""Windows-specific best-effort compatibility shims.

Both functions are side-effecting and deliberately fail silently — a
failure here is cosmetic (wrong console encoding, a small/blurry window),
never functional, so best-effort-with-fallback is the right behavior, not
an exception. Not unit-tested (see tests/ — nothing here is pure
domain logic); exercised by actually running the CLI/GUI on Windows.
"""

import ctypes
import sys

import unicodedata


def normalize_text(text: str) -> str:
    """Fold accented/special chars to plain ASCII for loose matching.
    'café' -> 'cafe', 'Straße' -> 'Strasse'. Not for display, just matching."""
    text = text.replace("ß", "ss")
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))

def ensure_utf8_console() -> None:
    """Reconfigure stdout/stderr to UTF-8, if possible. Prevents
    UnicodeEncodeError on the classic Windows console (cp1252/cp850) when
    printing umlauts or the € sign."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def enable_windows_dpi_awareness() -> None:
    """Register the process as DPI-aware on Windows, so Tk windows aren't
    tiny/blurry on scaled displays. No-op on other platforms."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:
        pass  # older Windows without shcore, etc. -- window is just unscaled
