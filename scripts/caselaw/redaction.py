"""Replace protected people's names in Tribal court opinions with initials.

The policy is in research/analyses/2026-11-24-redaction-practices-for-opinions.md
(PR #474) and Trevor's decisions of Nov. 24, 2026: children, protected persons,
child and sexual-offense victims, vulnerable adults, and parents in custody,
paternity and support cases are named by real initials, and so are relatives
whose names would identify them. Their addresses, birth dates and enrollment
numbers are removed.

The names map that drives this is private. It lives in the R2 bucket (key
NAMES_MAP_KEY) and in the project's private files, never in git, and names are
replaced when the pages are built. Each entry, keyed by the opinion's copy key:

    {
      "people": [{"role": "parent", "role_label": "Mother", "full_name": "...",
                  "court_initials": "", "variants": ["...", ...]}],
      "keep": ["names of people who keep their name but share a protected surname"],
      "details": [{"text": "DOB 04/08/1997", "kind": "birth_date"}],
      "labels": {"form in lower case": "the label it takes"},
      "reviewed": "2026-11-24"
    }

"labels" is optional: it settles the label of a form two people share, which is
otherwise its initial alone. It keeps pages filed before Nov. 27, 2026 as they
were filed, when that choice depended on Python's hash seed.

In the opinion's text every substitution is in brackets ("[J.D.]", Indigo Book
R8.2.3). In captions, titles and citations the initials go without brackets.
Initials a court already used are kept as the court wrote them.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import dataclass, field

NAMES_MAP_KEY = "private/redaction/tribal-court-opinions-names-map.json"

DETAIL_WORDS = {
    "birth_date": "birth date removed",
    "address": "address removed",
    "enrollment_number": "enrollment number removed",
    "ssn": "number removed",
    "phone": "phone number removed",
    "case_number": "case number removed",
    "school": "school removed",
    "location": "location removed",
}
HONORIFICS = ("Mr.", "Ms.", "Mrs.", "Miss", "Mx.", "Mr", "Ms", "Mrs")
SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}
PRIVATE_USE = ""


def plain(text: str) -> str:
    """Letters without accents, for initials ("Á" gives "A")."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def name_words(full_name: str) -> list[str]:
    words = [w for w in re.split(r"\s+", full_name.strip()) if w]
    while words and words[-1].lower().strip(",") in SUFFIXES:
        words.pop()
    return [w.strip(",") for w in words]


def initials(full_name: str) -> str:
    """Real initials of the first and last name: "Jane Ann Doe" gives "J.D."; "Mary Smith-Jones" gives "M.S-J."."""
    words = [w for w in name_words(full_name) if re.search(r"[A-Za-zÀ-ÿ]", w)]
    if not words:
        return ""
    first = plain(re.sub(r"[^A-Za-zÀ-ÿ]", "", words[0]))[:1].upper()
    if len(words) == 1:
        return f"{first}."
    last = "-".join(plain(re.sub(r"[^A-Za-zÀ-ÿ]", "", part))[:1].upper() for part in words[-1].split("-") if part)
    return f"{first}.{last}."


@dataclass
class Person:
    role: str
    label: str  # the initials, the court's own designation, or a role word when initials collide
    full_name: str
    variants: list[str] = field(default_factory=list)


def people_of(entry: dict) -> list[Person]:
    """The protected people of one opinion, each with the label that replaces their name."""
    people = []
    for raw in entry.get("people", []):
        full = (raw.get("full_name") or "").strip()
        label = (raw.get("court_initials") or "").strip() or initials(full) or (raw.get("role_label") or "Name withheld").strip()
        people.append(Person(raw.get("role", ""), label, full, [v for v in raw.get("variants", []) if v and v.strip()]))
    # Two people with the same initials: name them by role instead ("[Mother]", "[Child 2]").
    counts: dict[str, int] = {}
    for person in people:
        counts[person.label] = counts.get(person.label, 0) + 1
    raws = entry.get("people", [])
    for person, raw in zip(people, raws):
        if counts[person.label] > 1 and not (raw.get("court_initials") or "").strip():
            person.label = role_word(raw.get("role_label") or person.role)
    # Two people with the same role word too: number them ("[Mother]", "[Mother 2]").
    renamed = [person for person, raw in zip(people, raws) if not (raw.get("court_initials") or "").strip()]
    seen: dict[str, int] = {}
    for person in renamed:
        if sum(1 for other in renamed if other.label == person.label) > 1:
            seen[person.label] = seen.get(person.label, 0) + 1
            if seen[person.label] > 1:
                person.label = f"{person.label} {seen[person.label]}"
    return people


def role_word(label: str) -> str:
    """A short role word: "Parent or guardian (cited case)" gives "Parent or guardian"."""
    word = re.sub(r"\s*\(.*?\)", "", label or "").strip()
    return (word[:1].upper() + word[1:]) if word else "Name withheld"


def generated_variants(person: Person) -> list[str]:
    """Forms of a name the finder may not have listed: full, first and last, capitals, titles."""
    words = name_words(person.full_name)
    if not words:
        return []
    forms = {person.full_name, " ".join(words)}
    if len(words) >= 2:
        forms.add(f"{words[0]} {words[-1]}")
        forms.add(f"{words[0]} {plain(words[-1])[:1].upper()}.")  # "Genevieve B.", as some captions shorten it
        for honorific in HONORIFICS:
            forms.add(f"{honorific} {words[-1]}")
            forms.add(f"{honorific} {' '.join(words)}")
    forms |= {f.upper() for f in list(forms)}
    return sorted(forms)


@dataclass
class Replacement:
    text: str
    label: str
    single_word: bool
    detail: bool = False


class Redactor:
    """Applies one opinion's entry from the names map."""

    def __init__(self, entry: dict) -> None:
        self.entry = entry
        self.people = people_of(entry)
        self.spelling = spellings(self.people)
        self.keep = sorted({self._spelled(k) for k in entry.get("keep", []) if k and k.strip()}, key=longest_first)
        # Names match without regard to case ("Doe", "DOE"), so the forms are gathered the same way: a form two
        # people share in any capitalization is one form, and the build gives the same page on every run (the
        # forms used to be kept apart by case, and which label won then depended on Python's hash seed).
        by_text: dict[str, set[str]] = {}
        listed: dict[str, set[str]] = {}
        spelled: dict[str, str] = {}
        for person in self.people:
            for variant in sorted(set(person.variants) | set(generated_variants(person))):
                if same_designation(variant, person.label):
                    continue  # the court's own designation stays as the court wrote it
                text = self._spelled(variant)
                by_text.setdefault(text.lower(), set()).add(person.label)
                if variant in person.variants:
                    listed.setdefault(text.lower(), set()).add(person.label)
                spelled.setdefault(text.lower(), text)
        replacements = []
        for lowered, labels in sorted(by_text.items()):
            text = spelled[lowered]
            if not text or self._is_kept(text):
                continue
            # A form two protected people share takes the label of the one it is listed for ("Ms. Doe"). Listed for
            # both, it takes its initial alone ("[D.]"), unless the entry names the label.
            labels = labels if len(labels) == 1 else listed.get(lowered, labels)
            label = next(iter(labels)) if len(labels) == 1 else plain(without_honorific(text))[:1].upper() + "."
            label = (entry.get("labels") or {}).get(lowered, label)
            replacements.append(Replacement(text, label, " " not in text))
        for detail in entry.get("details", []):
            text = normalize(detail.get("text", ""))
            if text:
                replacements.append(Replacement(text, DETAIL_WORDS.get(detail.get("kind", ""), "detail removed"), False, True))
        self.replacements = sorted(replacements, key=lambda r: (-len(r.text), r.text.lower()))
        self.lookup = {r.text.lower(): r for r in self.replacements}
        self.pattern = compile_alternation([r.text for r in self.replacements])
        self.keep_pattern = compile_alternation(self.keep)
        self.word_forms = {fold_word(word): word for r in self.replacements if not r.detail for word in r.text.replace(",", "").split(" ")}
        self.plural_labels = self._plural_labels()
        for plural in self.plural_labels:
            self.word_forms.setdefault(fold_word(plural), plural[:1].upper() + plural[1:])
        self.broken_pattern = broken_words(self.word_forms.values())
        self.plural_pattern = plural_surnames(self.plural_labels)
        self.count = 0
        self.skipped: list[str] = []

    def _starts_other_name(self, text: str, end: int) -> bool:
        """Followed by a capitalized word that is not itself a protected name: someone else's full name."""
        following = re.match(r"\s+([A-Z][a-z][A-Za-z'’-]*)", text[end:end + 40])
        if following is None:
            return False
        word = following.group(1).rstrip("'’-").lower()
        if word in CALENDAR_WORDS or word in NOT_SURNAMES:  # "served on Sam June 24", "the Example Children"
            return False
        return word not in self.lookup and word.replace("-", "") not in self.lookup

    def _spelled(self, form: str) -> str:
        """A listed form with each word spelled one way, as mend leaves it in the text: finders sometimes listed a
        name as the scan broke it ("Exam-ple"). A comma after a word ("EXAMPLE, Jane") stays."""

        def spelled(word: str) -> str:
            bare = word.rstrip(",")
            return self.spelling.get(fold_word(bare), bare) + word[len(bare):] if len(letters(bare)) > 2 else word

        return " ".join(spelled(word) for word in normalize(form).split(" "))

    def _is_kept(self, text: str) -> bool:
        return any(text.lower() == k.lower() for k in self.keep)

    def _plural_labels(self) -> dict[str, str]:
        """A family's name in the plural ("the Examples") and the initial that stands for it."""
        kept = {word.lower() for name in self.keep for word in name.split(" ")}
        labels = {}
        for person in self.people:
            words = name_words(person.full_name)
            surname = normalize(words[-1]) if len(words) >= 2 else ""
            if len(surname) < 3:
                continue
            for ending in ("s", "es"):
                plural = (surname + ending).lower()
                if plural not in kept and plural not in self.lookup:
                    labels[plural] = plain(surname)[:1].upper() + "."
        return labels

    def mend(self, value: str) -> str:
        """The text, or the HTML, with each protected name that is printed in a broken or varied form put back as
        the map spells it: cut by a hyphen at a line's end ("Exam-ple"), by a page number or by inline markup, or
        with other accents or apostrophes. Markup taken from inside a name follows it."""

        def whole(match: re.Match) -> str:
            found = match.group(0)
            printed = re.sub(MARKUP, "", found)
            word = self.word_forms.get(fold_word(printed))
            if word is None or found.lower() == word.lower():
                return found
            word = word.upper() if printed.isupper() else word.lower() if printed[:1].islower() else word[:1].upper() + word[1:]
            return word + "".join(re.findall(MARKUP, found))

        return self.broken_pattern.sub(whole, value)

    def text(self, value: str, *, brackets: bool = True) -> str:
        """The text with every protected name and detail replaced."""
        if not self.replacements:
            return value
        value = self.mend(value)
        value = self._family_names(value, brackets)
        kept: list[str] = []

        def hold(match: re.Match) -> str:
            kept.append(match.group(0))
            return f"{PRIVATE_USE}{len(kept) - 1}{PRIVATE_USE}"

        held = self.keep_pattern.sub(hold, value) if self.keep else value

        def swap(match: re.Match) -> str:
            found = match.group(0)
            replacement = self.lookup.get(normalize(found).lower())
            if replacement is None:
                return found
            # One word on its own is a name only when it is capitalized ("Little", not "little"), and not when it
            # starts someone else's name ("David" in "David Example" when another David is protected).
            if replacement.single_word and (not found[:1].isupper() or self._starts_other_name(match.string, match.end())
                                            or names_official(match.string, match.start(), match.end())):
                self.skipped.append(normalize(match.string[match.start():match.end() + 30]))
                return found
            self.count += 1
            if replacement.detail or brackets:
                return f"[{replacement.label}]"
            return replacement.label

        swapped = self.pattern.sub(swap, held)
        return re.sub(f"{PRIVATE_USE}(\\d+){PRIVATE_USE}", lambda m: kept[int(m.group(1))], swapped)

    def _family_names(self, value: str, brackets: bool) -> str:
        """The plural of a protected surname, after "the" or before an apostrophe ("the Examples' home"), or after a
        title, where the scan lost an apostrophe ("Mr. Examples request")."""

        def swap(match: re.Match) -> str:
            self.count += 1
            label = self.plural_labels[match.group("name").lower()]
            return match.group("lead") + (f"[{label}]s" if brackets else f"{label}s")

        return self.plural_pattern.sub(swap, value)

    def html(self, fragment: str, *, brackets: bool = True, links: bool = False) -> str:
        """The opinion's HTML with names replaced in its text, never inside tags. A name or detail broken by
        inline markup ("8<sup>th</sup> Court") is replaced whole first, markup and all. Citation links are taken
        out unless links is set."""
        # The Caselaw Access Project's citation links (href="/citations/?q=…") lead nowhere on this site and
        # sometimes carry other words in their address, such as a street address read as a citation.
        if not links:
            fragment = re.sub(r"<a\b[^>]*\bclass=\"citation\"[^>]*>(.*?)</a>", r"\1", fragment, flags=re.S)
        fragment = self.mend(html.unescape(re.sub(r"&(lt|gt|amp|#60|#62|#38|#x3[cC]|#x3[eE]|#x26);", r"&amp;\1;", fragment)))
        multiword = [r.text for r in self.replacements if not r.single_word]
        if multiword:
            spanning = compile_alternation(multiword, gap=INLINE_GAP)

            def across(match: re.Match) -> str:
                found = match.group(0)
                if "<" not in found:
                    return found
                replacement = self.lookup.get(normalize(re.sub(r"<[^>]*>", " ", re.sub(PAGE_LABEL, " ", found))).lower())
                if replacement is None:
                    return found
                self.count += 1
                # Page numbers inside the name stay, after the replacement.
                return (f"[{replacement.label}]" if brackets else replacement.label) + "".join(re.findall(PAGE_LABEL, found))

            fragment = spanning.sub(across, fragment)
        if self.entry.get("pictures") == "remove":  # a scanned page or chart that prints names or addresses
            fragment, pictures = re.subn(r"<img\b[^>]*>", "[picture removed]", fragment)
            self.count += pictures
        parts = re.split(r"(<[^>]*>)", fragment)
        return "".join(part if part.startswith("<") else escape_text(self.text(html.unescape(part), brackets=brackets)) for part in parts)

    def caption(self, value: str, fuller: str = "") -> str:
        """A caption, title or citation: initials without brackets, details dropped. When the short caption
        was only a name ("Baker" giving "B."), the fuller caption is used instead."""
        result = re.sub(r"\s*\[[a-z ]+ removed\]", "", self.text(value, brackets=False))
        if fuller and result != value and len(re.sub(r"[^A-Za-z]", "", result)) <= 4:
            result = re.sub(r"\s*\[[a-z ]+ removed\]", "", self.text(fuller, brackets=False)).rstrip(".")
        return result


def without_honorific(text: str) -> str:
    first, _, rest = text.partition(" ")
    return rest if rest and first.lower() in {honorific.lower() for honorific in HONORIFICS} else text


def letters(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", text).lower()


def same_designation(variant: str, label: str) -> bool:
    """A form of the label itself, such as "CMA" or "C. M. A." for "C.M.A.": left as the court wrote it."""
    return letters(variant) == letters(label)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


# Between the words of a name: spaces, inline markup, or a page number the reporter put mid-name ("Mary Ann *265 Doe").
PAGE_LABEL = r"<a\b[^>]*\bclass=\"page-label\"[^>]*>[^<]*</a>"
INLINE_GAP = r"(?:\s|" + PAGE_LABEL + r"|</?(?:sup|sub|em|i|b|strong|span|u)\b[^>]*>)+"
CALENDAR_WORDS = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                  "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
# Capitalized words that follow a name without being part of it ("the Example Children", "Example Tribal Court").
NOT_SURNAMES = {"child", "children", "family", "families", "minor", "minors", "juvenile", "mother", "father", "parent",
                "parents", "guardian", "guardians", "grandparents", "grandmother", "grandfather", "home", "residence",
                "estate", "appellant", "appellee", "petitioner", "respondent", "plaintiff", "defendant"}
# Capitalized words of a listed form that are not part of the name ("Appellant Example's Aunt").
NOT_NAMES = {"aunt", "uncle", "the", "of", "in", "re", "matter", "mr", "ms", "mrs", "miss", "dr", "court", "tribal", "custody", "applicant",
             "decedent", "ward", "son", "daughter", "baby", "boy", "girl", "claimant", "complainant", "victim", "witness"}


OFFICIAL_TITLES = r"(?:Justices?|Judges?|Magistrate|Chief|Officer|Advocate|Attorney|Counsel(?:or)?|Clerk|Senator|Representative|President|Chairman|Chairwoman|Chairperson|Councilman|Councilwoman|Delegate|Director|Superintendent|Prosecutor|Hon\.|Honorable)"


def names_official(text: str, start: int, end: int) -> bool:
    """The word just matched comes right after an official's title ("Justice Yazzie") or stands in the line that
    names the judges ("Before YAZZIE, Chief Justice"): a judge or official, who keeps their name even when a
    protected person shares the surname."""
    if re.search(OFFICIAL_TITLES + r"\s+$", text[max(0, start - 40):start]):
        return True
    return (re.search(r"\b(?:Before|BEFORE)\b,?:?\s[^.;]{0,120}$", text[max(0, start - 130):start]) is not None
            and re.match(r"[^.;\[]{0,140}?\b(?:Justices?|Judges?|JUSTICES?|JUDGES?)\b", text[end:end + 160]) is not None)


# A name ends before anything but a letter: a footnote's number can follow it with no space ("Example1").
WORD_END = r"(?![^\W\d_\u00b2\u00b3\u00b9\u00bc-\u00be\u2070-\u209f\u2150-\u215f])"


def longest_first(text: str) -> tuple[int, str]:
    """Sorts the longest form first, and forms of one length the same way on every run."""
    return -len(text), text


def compile_alternation(texts: list[str], gap: str = r"\s+") -> re.Pattern:
    if not texts:
        return re.compile(r"(?!x)x")
    pieces = [gap.join(re.escape(word) for word in t.split(" ")) for t in sorted(texts, key=longest_first)]
    return re.compile(r"(?<![\w])(?:" + "|".join(pieces) + ")" + WORD_END, re.IGNORECASE)


# What can stand inside a printed name: markup, a page number the reporter put there, or the hyphen (or soft hyphen)
# that ended a line of the printed page.
MARKUP = r"(?:" + PAGE_LABEL + r"|</?(?:sup|sub|em|i|b|strong|span|u)\b[^>]*>)"
LINE_END_HYPHEN = r"[-\u2010\u00ad]\s*"
INSIDE_NAME = r"(?:\s*" + MARKUP + r"\s*|" + LINE_END_HYPHEN + r"(?:" + MARKUP + r"\s*)?|(?:" + MARKUP + r")?\*\d+\s*)"
APOSTROPHES = "'\u2019\u2018\u02bc`\u00b4"
COMBINING = r"[\u0300-\u036f]?"
ACCENTED = {letter: "".join(c for c in map(chr, range(0xC0, 0x250)) if plain(c).lower() == letter) for letter in "abcdefghijklmnopqrstuvwxyz"}


def fold_word(text: str) -> str:
    """A word without case, accents, apostrophe styles, hyphens or spaces, to compare two printings of one name."""
    text = re.sub("[" + APOSTROPHES + "]", "'", plain(text))
    return re.sub(r"\*\d+|[\s\u00ad\u2010-]", "", text).lower()


def one_letter(character: str) -> str:
    folded = plain(character).lower()
    if character in APOSTROPHES:
        return "[" + re.escape(APOSTROPHES) + "]"
    if folded in ACCENTED:
        return f"[{folded}{ACCENTED[folded]}]{COMBINING}"
    if character in "-\u2010":
        return f"(?:{LINE_END_HYPHEN})?"
    return re.escape(character)


def spellings(people: list[Person]) -> dict[str, str]:
    """One spelling for each word of the protected names: the full name's, or else the form with no break in it."""
    chosen: dict[str, str] = {}
    for person in people:
        for word in normalize(person.full_name).replace(",", "").split(" "):
            chosen.setdefault(fold_word(word), word)
    listed = {word for person in people for form in person.variants for word in normalize(form).replace(",", "").split(" ")}
    for word in sorted(listed, key=lambda word: ("-" in word, word.isupper(), word)):
        chosen.setdefault(fold_word(word), word)
    return chosen


def broken_words(words) -> re.Pattern:
    """Each word in any printing of it. A break inside the word needs four letters or more, two on each side."""
    forms = []
    for word in sorted(set(words), key=longest_first):
        word = unicodedata.normalize("NFC", word)
        if len(re.sub(r"[\W\d_]", "", word)) < 3:
            continue
        pieces = [one_letter(character) for character in word]
        if len(word) >= 4:
            for at in range(2, len(word) - 1):
                if word[at - 1].isalpha() and word[at].isalpha():
                    pieces[at] = INSIDE_NAME + "?" + pieces[at]
            if word[1].isalpha():
                pieces[1] = "-?" + pieces[1]  # "E-xam-ple"
        forms.append("".join(pieces))
    if not forms:
        return re.compile(r"(?!x)x")
    return re.compile(r"(?<![\w-])(?:" + "|".join(forms) + ")" + WORD_END, re.IGNORECASE)


def plural_surnames(plurals) -> re.Pattern:
    if not plurals:
        return re.compile(r"(?!x)x")
    either = "|".join(re.escape(p) for p in sorted(plurals, key=longest_first))
    apostrophe = "[" + re.escape(APOSTROPHES) + "]"
    return re.compile(r"(?P<lead>\b(?:the|Mr\.|Ms\.|Mrs\.|Miss)\s+(?=(?-i:[A-Z]))|(?=\b(?-i:[A-Z])[^\s]*" + apostrophe + r"(?!\w)))(?<!\w)(?P<name>" + either + r")(?!\w)", re.IGNORECASE)


def escape_text(text: str) -> str:
    return html.escape(text, quote=False)


def visible_text(fragment: str) -> str:
    fragment = re.sub(r"<(style|script)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    return normalize(html.unescape(re.sub(r"<[^>]*>", " ", fragment)))


BROKEN_TAG = re.compile(r"<[^<>]*(?:<|$)|<[^<>]*&[gl]t;[^<>]*>|&lt;/?(?:a|p|em)\b")


def broken_markup(page: str) -> bool:
    """Whether a replacement cut into a tag, which would hide the words after it from a reader and from the check."""
    return bool(BROKEN_TAG.search(page.split("<main>", 1)[-1]))


def leftovers(text: str, entry: dict) -> list[str]:
    """Problems that block showing a redacted opinion: a protected person's full name or any listed form of it,
    or a listed detail, still in the text outside the names of people who keep theirs. An empty list passes."""
    redactor = Redactor(entry)
    text = redactor.mend(text)
    held = redactor.keep_pattern.sub(" ", text) if redactor.keep else text
    held = re.sub(r"\[[^\]]{1,40}\]", " ", held)  # our own replacements
    problems = []
    if redactor.plural_pattern.search(held):
        problems.append("a protected surname remains in the plural")
    for person in redactor.people:
        for form in sorted({redactor._spelled(f) for f in set(person.variants) | set(generated_variants(person))}):
            if not form or redactor._is_kept(form):
                continue
            if same_designation(form, person.label):
                continue
            # A page number can sit inside a name in the visible text ("Mary Ann *265 Doe").
            matches = list(compile_alternation([form], gap=r"\s+(?:\*\d+\s*)?").finditer(held))
            if " " not in form:
                matches = [m for m in matches if m.group(0)[:1].isupper() and not redactor._starts_other_name(held, m.end())
                           and not names_official(held, m.start(), m.end())]
            hits = [m.group(0) for m in matches]
            if hits:
                problems.append(f"{person.label}: a listed form of the name remains {len(hits)} time(s)")
    for detail in entry.get("details", []):
        if normalize(detail.get("text", "")) and compile_alternation([normalize(detail["text"])]).search(held):
            problems.append(f"a {detail.get('kind', 'detail')} remains")
    return problems


def remaining_words(page: str, entry: dict) -> list[tuple[str, str]]:
    """Every place where a word of a protected name is still printed, with the words around it, for a person to read.
    It is stricter than leftovers and shares none of its exceptions: the word counts inside a longer word, before
    another name, after a title and in small letters; only the names of people who keep theirs are passed over."""
    text = re.sub(MARKUP, "", page)
    text = visible_text(re.sub(r"</?a\b[^>]*>", "", text))
    text = re.sub(r"\[[^\]]{1,40}\]", lambda m: "\u2022" * len(m.group(0)), text)
    redactor = Redactor(entry)
    if redactor.keep:
        text = redactor.keep_pattern.sub(lambda m: "\u2022" * len(m.group(0)), text)
    folded, places = [], []
    for place, character in enumerate(text):
        for letter in plain(character).lower():
            if letter.isalnum():
                folded.append(letter)
                places.append(place)
    run = "".join(folded)
    words = {word for person in redactor.people for form in [person.full_name, *person.variants] for word in name_words(form)
             if word[:1].isupper() and "." not in word and word.lower() not in NOT_SURNAMES | NOT_NAMES}
    found = {}
    for word in sorted(words):
        letters_only = re.sub(r"[^a-z]", "", plain(word).lower())
        if len(letters_only) < 4:
            if len(letters_only) > 1:
                found |= {hit.start(): word for hit in re.finditer(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text)}
            continue
        at = run.find(letters_only)
        while at >= 0:
            start, end = places[at], places[at + len(letters_only) - 1]
            starts_word = start == 0 or not text[start - 1].isalnum()
            if starts_word and end - start < len(word) + 8:
                found[start] = word
            at = run.find(letters_only, at + 1)
    return [(word, text[max(0, start - 60):start + 60]) for start, word in sorted(found.items())]


def unlisted_words(text: str, entry: dict) -> list[tuple[str, int]]:
    """Name words the finder did not list on their own that still appear capitalized: for a person to check."""
    redactor = Redactor(entry)
    held = redactor.keep_pattern.sub(" ", text) if redactor.keep else text
    found = []
    for person in redactor.people:
        listed = {normalize(v).lower() for v in person.variants}
        for word in name_words(person.full_name):
            if len(re.sub(r"\W", "", word)) < 2 or word.lower() in listed:
                continue
            pattern = re.compile(r"(?<![\w])" + re.escape(word) + r"(?![\w])", re.IGNORECASE)
            hits = sum(1 for m in pattern.finditer(held) if m.group(0)[:1].isupper())
            if hits:
                found.append((f"{person.label}:{word}", hits))
    return found


def load_map(path) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
