"""Text normalization and pattern matching shared by every checker.

Patterns are plain case-insensitive substrings unless they start with ``re:``,
in which case the rest is a Python regular expression (also case-insensitive).
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

_REPLACEMENTS = {
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "–": "-",
    "—": "-",
    " ": " ",
}


def normalize(text: str) -> str:
    """Lowercase, straighten quotes/dashes, strip markdown emphasis, collapse whitespace."""
    if text is None:
        return ""
    out = str(text)
    for src, dst in _REPLACEMENTS.items():
        out = out.replace(src, dst)
    out = out.replace("**", "").replace("__", "")
    out = re.sub(r"\s+", " ", out)
    return out.strip().lower()


def find(pattern: str, text: str) -> Optional[str]:
    """Return the matched snippet if ``pattern`` occurs in ``text``, else None.

    ``text`` should already be normalized. Plain patterns are compared
    lowercase; ``re:`` patterns are searched with IGNORECASE.
    """
    pattern = str(pattern)
    if pattern.startswith("re:"):
        m = re.search(pattern[3:], text, flags=re.IGNORECASE)
        return m.group(0) if m else None
    needle = normalize(pattern)
    idx = text.find(needle)
    return text[idx : idx + len(needle)] if idx >= 0 else None


def find_any(patterns: Iterable[str], text: str) -> Optional[str]:
    """Return the first snippet matched by any pattern, else None."""
    for p in patterns:
        hit = find(p, text)
        if hit is not None:
            return hit
    return None


def sentence_around(snippet: str, text: str, limit: int = 140) -> str:
    """Return the sentence of ``text`` that contains ``snippet`` (for readable reasons)."""
    snippet = snippet.lstrip(".!? ") or snippet
    idx = text.find(snippet)
    if idx < 0:
        return snippet
    start = max(text.rfind(". ", 0, idx), text.rfind("! ", 0, idx), text.rfind("? ", 0, idx))
    start = 0 if start < 0 else start + 2
    ends = [e for e in (text.find(". ", idx + len(snippet)), text.find("! ", idx + len(snippet)), text.find("? ", idx + len(snippet))) if e >= 0]
    end = min(ends) + 1 if ends else len(text)
    sentence = text[start:end].strip()
    if len(sentence) > limit:
        sentence = sentence[: limit - 3].rstrip() + "..."
    return sentence
