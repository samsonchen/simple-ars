"""Raw word cloud: used before AI grouping finishes, or when AI is unavailable (design-plan §8.6)."""

from __future__ import annotations

import unicodedata
from collections import Counter

TERM_MAX = 20


def normalize(text: str) -> str:
    """NFKC, collapse whitespace, trim, lowercase Latin letters (CJK is unaffected by lower())."""
    text = unicodedata.normalize("NFKC", text)
    return " ".join(text.split()).lower()


def raw_term(text: str) -> str:
    n = normalize(text)
    return n if len(n) <= TERM_MAX else n[:TERM_MAX].rstrip() + "…"


def raw_terms(answers: list[str], hidden: set[str]) -> list[dict]:
    """[{label, lines, count, hidden}] sorted by count desc, then label. Identical normalized answers merge."""
    counts = Counter(raw_term(a) for a in answers if a)
    return [
        {"label": label, "lines": [label], "count": n, "hidden": label in hidden}
        for label, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
