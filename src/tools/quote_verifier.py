"""Line-wrap-safe verbatim quote and numeric-anchor grounding verifier."""
from __future__ import annotations

import re

_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\u00ad": "",
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
}
_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z])-\s*\n\s*([A-Za-z])")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?%?")
_WS_RE = re.compile(r"\s+")


def normalize_pdf_text(text: str) -> str:
    """Normalize ligatures, hyphenated line wraps, smart quotes, and whitespace."""
    out = text or ""
    for src, dst in _LIGATURES.items():
        out = out.replace(src, dst)
    out = _HYPHEN_WRAP_RE.sub(r"\1\2", out)
    out = _WS_RE.sub(" ", out)
    return out.strip().lower()


def verify_quote_on_pages(quote: str, page_texts: dict[int, str]) -> tuple[bool, int | None]:
    """Return (True, page_number) only when the normalized quote AND all its numbers exist on that page."""
    norm_quote = normalize_pdf_text(quote)
    if len(norm_quote) < 10:
        return False, None
    quote_numbers = _NUMBER_RE.findall(norm_quote)
    for page_no in sorted(page_texts):
        norm_page = normalize_pdf_text(page_texts[page_no])
        if norm_quote in norm_page and all(num in norm_page for num in quote_numbers):
            return True, page_no
    return False, None
