"""Give a redacted opinion the same caption wherever another opinion cites it.

An opinion whose parties are shown by initials (scripts/caselaw/redaction.py) is often cited by other opinions under
its full caption, next to its citation, which would undo the initials. This module finds those captions in an
opinion's HTML and puts the redacted caption's initials in their place, without brackets, as captions are written.
The volume, reporter, page and docket number stay, so the citation still leads to the case.

A caption counts as the redacted case's when both parties' names stand on either side of "v.", or when the case's
own citation or docket number follows within a short distance. Two cases can share a caption ("Smith v. Smith"), so a
caption followed by the citation of some other case is left alone, and one with the same name on both sides, or a nation, court
or agency on one side, counts only in an opinion that also gives the case's own citation. After that, the case's short name is replaced where
it stands alone as a case name (in italics, or before a citation or "supra"). Any other use of the short name is
returned for a person to read, since it can belong to someone else.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from redaction import Redactor, compile_alternation, name_words, plain, visible_text

TAG = r"(?:<[^>]*>)*"
ANY_CITATION = re.compile(r"[\s,;]*(?:\*\d+\s+)?(\d+)\s+([A-Z][A-Za-z.\s]{0,20}?(?:[23]d|4th)?)\s*(\d+)\b")  # "115 Ariz. 299" right after a caption
OWN_REPORTERS = re.compile(r"^(?:N(?:av|T)|Am\.?\s*Tr|Indian)")
INSTITUTION = re.compile(r"\b(?:Nation|Tribes?|Court|State|Department|Division|Office|Council|Commission|Authority|Community|Services|Board|Agency|Co|Company|Inc)\b", re.IGNORECASE)
OTHER_CITATION = re.compile(r"\b\d+\s+(?:U\.\s?S\.|S\.\s?Ct\.|F\.\s?(?:Supp\.\s?)?(?:[23]d)?|[A-Z][A-Za-z]*\.(?:\s?[A-Z]\.)?\s?[23]d|Nav\.\s?R\.|Am\.\s?Tribal\s?Law)\s+\d+")
CAPTION_WINDOW = 260  # characters of text before a citation that can hold the case's caption
SENTENCE_START = re.compile(r";|</p>|<p\b[^>]*>|\)\s*[.,]?\s*(?=[A-Z<(])|[.?!][”\"’']?\s+(?=(?:<em>)?(?:See|Cf|Accord|But|The|In|This|We)\b)")


def outside_tag(fragment: str, position: int, direction: int) -> int:
    """The position itself, or when it falls inside a tag, the end of that tag (1) or its start (-1)."""
    opened = fragment.rfind("<", 0, position)
    if opened <= fragment.rfind(">", 0, position):
        return position
    return opened if direction < 0 else fragment.index(">", position) + 1


@dataclass
class CitedCase:
    key: str
    redactor: Redactor
    names: list[str]  # the protected words of its caption
    citation: re.Pattern
    versus: re.Pattern | None
    same_names: bool = False  # the same surname on both sides, as in "Smith v. Smith"
    institution: bool = False  # a nation, court or agency on one side, as in "Smith v. Example Nation"
    mentioned: re.Pattern = field(init=False)

    def __post_init__(self) -> None:
        self.mentioned = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(name) for name in self.names) + ")", re.IGNORECASE)


def citation_pattern(citations: list[str], docket: str) -> re.Pattern:
    """The case's citations as opinions print them ("1 Nav. R. 1", "1 Am. Tribal Law 1"), and its docket number."""
    forms = []
    for citation in citations:
        match = re.fullmatch(r"(\d+) (Navajo Rptr\.|Am\. Tribal Law) (\d+)", citation)
        if match is None:
            continue
        reporter = r"Nav(?:ajo|\.)?\s*R(?:ptr|eporter|ep)?\.?" if match.group(2).startswith("Navajo") else r"Am\.?\s*Trib(?:al|\.)\s*(?:Law|L\.)"
        forms.append(rf"\b{match.group(1)}\s+{TAG}{reporter}\s*{TAG}{match.group(3)}\b")
    for number in re.findall(r"\b[A-Z]{1,3}(?:-[A-Z]{1,3})?-\d{1,4}-\d{2,4}\b", docket or ""):
        forms.append(r"\b" + r"[-\s]\s*".join(re.escape(part) for part in number.split("-")) + r"\b")
    return re.compile("|".join(forms) if forms else r"(?!x)x")


def cited_case(key: str, entry: dict, case: dict) -> CitedCase | None:
    """What to look for when another opinion cites this one, or None when its caption has no protected name in it."""
    caption = f"{case.get('name_abbreviation') or ''} ; {case.get('name') or ''}"
    redactor = Redactor(entry)
    words = {word for person in redactor.people for word in name_words(person.full_name) if len(re.sub(r"\W", "", word)) > 2 and "." not in word}
    printed = plain(caption).lower()
    names = sorted(word for word in words if re.search(r"(?<!\w)" + re.escape(plain(word).lower()) + r"(?!\w)", printed))
    if not names:
        return None
    versus, same_names = None, False
    sides = re.split(r"\s+v\.?\s+", case.get("name_abbreviation") or "")
    if len(sides) == 2:
        ends = [name_words(side)[-1] for side in sides if name_words(side)]
        if len(ends) == 2 and any(end in names for end in ends) and all(len(end) > 2 for end in ends):
            same_names = ends[0].lower() == ends[1].lower()
            versus = re.compile(rf"(?<!\w){re.escape(ends[0])}{TAG},?\s*{TAG}\s*v(?:s)?\.?{TAG}\s*{TAG}(?:[A-Z][\w.]*\s+){{0,2}}{re.escape(ends[1])}(?!\w)", re.IGNORECASE)
    docket = case.get("docket_number") or ""
    institution = bool(INSTITUTION.search(case.get("name_abbreviation") or ""))
    return CitedCase(key, redactor, names, citation_pattern([c["cite"] for c in case.get("citations", [])], docket), versus, same_names, institution)


class CitedCaptions:
    def __init__(self, cases: list[CitedCase], by_hand: dict[str, dict[str, str]] | None = None) -> None:
        self.cases = cases
        self.by_hand = by_hand or {}  # for a citing opinion, the uses a person has read: the words, and what replaces them

    def rewrite(self, fragment: str, own_key: str) -> tuple[str, list[tuple[str, int]], list[tuple[str, str, str]]]:
        """The HTML with the captions of redacted cases replaced, how many for each case, and the uses of a short
        name left for a person to read (case, name, the words around it)."""
        changed, unread = [], []
        plain_text = visible_text(fragment)
        for case in self.cases:
            if case.key == own_key or not case.mentioned.search(plain_text):
                continue
            cited = list(case.citation.finditer(fragment))
            spans = self._captions(fragment, case, bool(cited))
            for match in cited:
                end = outside_tag(fragment, match.start(), -1)  # a citation is also in its link's address
                spans.append((min(self._caption_start(fragment, end), end), end))
            if not spans:
                continue
            fragment, count = self._replace(fragment, spans, case)
            if not count:
                continue
            fragment, short = self._short_names(fragment, case)
            changed.append((case.key, count + short))
            text = visible_text(fragment)
            for hit in compile_alternation(case.names).finditer(text):
                if hit.group(0)[:1].isupper():
                    unread.append((case.key, hit.group(0), text[max(0, hit.start() - 70):hit.end() + 50]))
        for words, label in self.by_hand.get(own_key, {}).items():
            fragment, count = re.subn(r"(?<!\w)" + r"\s+".join(re.escape(html.escape(word, quote=False)) for word in words.split()) + r"(?!\w)", lambda _: label, fragment)
            if count:
                changed.append(("read by a person", count))
        return fragment, changed, unread

    @staticmethod
    def _captions(fragment: str, case: CitedCase, cited: bool) -> list[tuple[int, int]]:
        """Where the case's caption stands with both names, leaving out other cases that share it."""
        if case.versus is None:
            return []
        # Cases against an institution or with one surname on both sides are common, so they count only in an opinion that
        # gives the case's own citation, and another citation means another case.
        # For the rest, another citation to the same reporters is a misprint of this case's own.
        shared = case.same_names or INSTITUTION.search(case.versus.pattern) or case.institution
        if shared and not cited:
            return []
        spans = []
        for match in case.versus.finditer(fragment):
            after = fragment[match.end():match.end() + 400]
            other = ANY_CITATION.match(visible_text(after))
            own = case.citation.search(after)
            if other and not (own and len(visible_text(after[:own.start()])) <= 12):
                if shared or not OWN_REPORTERS.search(other.group(2)):
                    continue
            spans.append(match.span())
        return spans

    @staticmethod
    def _caption_start(fragment: str, end: int) -> int:
        """Where the caption before a citation can begin: after the last sentence or semicolon, within the window."""
        start, seen = end, 0
        while start > 0 and seen < CAPTION_WINDOW:
            start -= 1
            if fragment[start] == ">":
                start = fragment.rfind("<", 0, start)
                continue
            seen += 1
        breaks = [match.end() for pattern in (SENTENCE_START, OTHER_CITATION) for match in pattern.finditer(fragment, start, end)]
        return outside_tag(fragment, max(breaks, default=max(start, 0)), 1)

    @staticmethod
    def _replace(fragment: str, spans: list[tuple[int, int]], case: CitedCase) -> tuple[str, int]:
        merged: list[list[int]] = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(end, merged[-1][1])
            else:
                merged.append([start, end])
        before = case.redactor.count
        for start, end in reversed(merged):
            fragment = fragment[:start] + case.redactor.html(fragment[start:end], brackets=False, links=True) + fragment[end:]
        return fragment, case.redactor.count - before

    @staticmethod
    def _short_names(fragment: str, case: CitedCase) -> tuple[str, int]:
        name = "(?:" + "|".join(re.escape(n) for n in case.names) + ")"
        before = case.redactor.count
        redact = lambda match: case.redactor.html(match.group(0), brackets=False, links=True)  # noqa: E731
        fragment = re.sub(rf"(?<!v\. )(?<!v )<em>(?![^<]*\sv\.?\s)[^<]{{0,60}}(?<!\w){name}(?!\w)[^<]{{0,60}}</em>(?!\s*v\.)", redact, fragment)
        fragment = re.sub(rf"(?<!\w){name}(?=,?\s*{TAG}\s*(?:supra|{case.citation.pattern}))", redact, fragment)
        return fragment, case.redactor.count - before
