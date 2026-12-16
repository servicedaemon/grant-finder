"""Find any of a short list of words or phrases in a line of text.

An organization describes its cause in plain words ("park", "soup kitchen").
This turns such a list into one pattern that finds them as whole words, so
"park" is found in "EXAMPLE PARK FRIENDS" and not in "PARKINSON FOUNDATION".
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Pattern, Tuple

NOTHING = re.compile(r"(?!)")  # matches no text at all


@lru_cache(maxsize=None)
def pattern(words: Tuple[str, ...]) -> Pattern[str]:
    """One pattern for the whole list. Capitals and extra spaces don't matter.

    A word ending in * also finds longer words that start with it:
    "grocer*" finds "grocery" and "groceries".
    """
    if not words:
        return NOTHING
    return re.compile(r"\b(?:" + "|".join(_one(word) for word in words) + r")\b", re.IGNORECASE)


def _one(word: str) -> str:
    stem = word.rstrip("*")
    if not re.search(r"\w", stem):
        # "*" alone, or a blank, would turn into a pattern that matches everything.
        raise ValueError(f"the entry {word!r} has no letters in it")
    spaced = r"\s+".join(re.escape(piece) for piece in stem.split())
    return spaced + (r"\w*" if word.endswith("*") else "")
