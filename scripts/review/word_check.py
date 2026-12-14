#!/usr/bin/env python3
"""Which words of a text are misread, measured fairly (thread "Process the documents we already have", Dec. 4, 2026;
Trevor: "14.7% misread words is a lot").

The first measure (scripts/review/text_quality.py, Nov. 28, 2026) counted every lowercase word of three or more letters
that is not in the wordfreq English list. On the Serial Set's worst pages that overstated the damage: a sample of 1,015
re-read pages found 7.7 points of the 14.7% were Spanish, Italian and French text (land grant papers and the foreign
claims conventions), 0.8 points were word halves split at line ends ("terri-" / "tory"), and much of the rest was run
together or compound words the list lacks ("clerkhire", "undercredited"). This measure:

  joins a word split at a line end before checking it ("terri-\\ntory" is read as "territory");
  finds the page's language from its words (English, Spanish, French, Italian, German or Portuguese) and counts a word
    as read when it is a word of English or of that language;
  counts a word of seven or more letters as read when it splits into two common English words.

Names, Native-language words, Latin and old spellings still count as misread, so even a perfect page of a Dakota
dictionary scores high; the measure ranks readings of the same page against each other, it does not prove a page right.

Usage (as a module):
  from word_check import misread, page_language
  checked, bad, language = misread(text)
"""
from __future__ import annotations

import re
from functools import lru_cache

from wordfreq import zipf_frequency

WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")
LANGUAGES = ("en", "es", "fr", "it", "de", "pt")
LINE_END_SPLIT = re.compile(r"([A-Za-zÀ-ÖØ-öø-ÿ])[-‐­]\s*\n\s*([a-zà-öø-ÿ])")


def joined(text: str) -> str:
    """The text with each word split across a line end put back together."""
    return LINE_END_SPLIT.sub(r"\1\2", text)


def checked_words(text: str) -> list[str]:
    """The words the measure checks: three or more letters, all lowercase (names and headings are left out)."""
    return [word for word in WORD.findall(joined(text)) if len(word) >= 3 and word.islower()]


def page_language(text: str) -> str:
    """The language most of the page's words belong to; English unless another language clearly reads better."""
    words = checked_words(text)[:400]
    if not words:
        return "en"
    known = {language: sum(1 for word in words if zipf_frequency(word, language) > 0) for language in LANGUAGES}
    best = max(known, key=known.get)
    return best if known[best] > known["en"] * 1.1 else "en"


@lru_cache(maxsize=500_000)
def is_read(word: str, language: str = "en") -> bool:
    if zipf_frequency(word, "en") > 0 or (language != "en" and zipf_frequency(word, language) > 0):
        return True
    if len(word) >= 7:  # two words run together, or a compound the list lacks
        for cut in range(3, len(word) - 2):
            if zipf_frequency(word[:cut], "en") >= 3.0 and zipf_frequency(word[cut:], "en") >= 3.0:
                return True
    return False


def spaced_share(text: str) -> float:
    """The share of a text's words that are a single letter other than "a", "I" or "A": high when an earlier reading
    spaced out the letters of every word ("c l a s s a c t i o n"), which the misread count cannot see because it
    checks only words of three or more letters."""
    tokens = WORD.findall(text)
    return sum(1 for token in tokens if len(token) == 1 and token not in "aAI") / max(len(tokens), 1)


def misread(text: str, language: str | None = None) -> tuple[int, int, str]:
    """Words checked, words misread, and the language they were checked in."""
    language = language or page_language(text)
    words = checked_words(text)
    return len(words), sum(1 for word in words if not is_read(word, language)), language


def misread_any_case(text: str, language: str | None = None) -> tuple[int, int]:
    """Words of three or more letters in any case, and how many are misread. For choosing between two engines'
    readings of the same page, not for scoring a page: names count as misread in both readings alike, while the
    lowercase measure (misread()) cannot see the capitalized gibberish tesseract makes of dotted table leaders
    ("RAMP ORUS = csc ta ee Vocals" for "Railroads . . . . ."), which on table pages hides most of its errors."""
    language = language or page_language(text)
    words = [word for word in WORD.findall(joined(text)) if len(word) >= 3]
    return len(words), sum(1 for word in words if not is_read(word.lower(), language))

