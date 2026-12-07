"""
Basic text statistics for Mongolian (Cyrillic) and other text.
Deliberately simple: counts and frequencies you can check by hand. Topic models, clustering
and anomaly detection come later, once the collected dataset is large enough to support them.
"""
from __future__ import annotations

import re
from collections import Counter

from core.text_utils import detect_language, normalize_text

MONGOLIAN_LETTERS = "ҮүӨө"


def tokenize(text: str) -> list[str]:
    """Lower-cased words made of letters (any script) and inner hyphens or apostrophes."""
    return re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", text.lower())


def analyze_text(text: str, top: int = 15) -> dict:
    clean = normalize_text(text)
    words = tokenize(clean)
    letters = [c for c in clean if c.isalpha()]
    cyrillic = sum("\u0400" <= c <= "\u04ff" for c in letters)
    counts = Counter(words)
    return {
        "characters": len(clean),
        "words": len(words),
        "unique_words": len(counts),
        "sentences": len([s for s in re.split(r"[.!?…]+", clean) if s.strip()]),
        "average_word_length": round(sum(map(len, words)) / len(words), 2) if words else 0.0,
        "cyrillic_share": round(cyrillic / len(letters), 3) if letters else 0.0,
        "mongolian_letter_counts": {c: clean.count(c) for c in MONGOLIAN_LETTERS},
        "language_guess": detect_language(clean),
        "top_words": counts.most_common(top),
    }
