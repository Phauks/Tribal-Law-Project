#!/usr/bin/env python3
"""Test a comment or an essay about the model code against part 11 of the drafting standards and the rules of parts 1 to 9 that part 11 applies to it.

The patterns for wording come from check_draft.py. Rules that govern only the law, such as "shall" for a duty, are left out, and the changed rules are tested in their changed form. test_sections.py calls this file; it has no command of its own.

A commentary file has three headings: "## Comment", "## Illustrations" and "## Source Note". Each note is a numbered item such as "1. Subsection (a). Source. Adapted from [@key, § 12]." An essay is any Markdown file whose front matter has "code_choice", the number of the choice it explains.
"""
import re

import check_draft
from check_draft import AVERAGE_SENTENCE, LONGEST_SENTENCE, sentences, words

HEADINGS = ["Comment", "Illustrations", "Source Note"]   # rule 10.2, in this order
LABELS = ("Source", "In dispute", "Drafting choice")     # rule 11.5
SHORTEST_ESSAY, LONGEST_ESSAY = 600, 1200                # words, rule 11.12
SHORTEST_QUOTATION = 5                                   # words; a shorter one is a term, not a passage

CITATION = re.compile(r"\[@[^\]]*\]|\[\^[^\]]*\]")
SECTION_NUMBER = re.compile(r"§+\s*[\w.:()-]*\w\)*")
QUOTATION = re.compile(r"\"([^\"]+)\"")
ITALIC = re.compile(r"(?<!\*)\*[^*\s][^*]*\*(?!\*)|(?<!\w)_[^_\s][^_]*_(?!\w)")
# A citation written out in parentheses, as the essays have it, and the page or section inside one.
WRITTEN = re.compile(r"\]\(|§|\((?:[^()]*\s)?(?:1[5-9]|20)\d\d\)|\bId\.|\b(?:Rule|art\.|ch\.|tit\.) ?[\dIVX]|\bat \d|^Project search\b")
PINNED = re.compile(r"§|\bId\.|\b(?:Rules?(?: of(?: [A-Z]\w+)+)?|[Aa]rt(?:\.|icle)|ch\.|Canon) ?[\dIVX]|\bpp?\. ?\d|\bat \d|\d, \d+(?:[-\u2013]\d+)?(?: n\.\d+)? \(")
LINK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\((?:[^()\s]|\([^()\s]*\))+\)")
OWN_SENTENCE = re.compile(r"\b(?:is|are|was|were|has|have|must|may|shall|should|will)\b")
PART = r"\((?:[0-9A-Za-z]{1,4})\)"
NOTE = re.compile(rf"^(?:Alternative ([A-Z])|(?:Alternative ([A-Z]), )?(?:[Tt]his section|(?:[Ss]ubsection|[Pp]aragraph|[Ss]ubparagraph) ((?:{PART})+)))\. ({'|'.join(LABELS)})\. ")

# The rules that change, in the form part 11 gives them. Rules 2.2 and 8.2 need a reader.
CHANGED = [
    ("READ", "2.7", r"\b(he|she|him|her|his|hers|himself|herself)\b", "is this a real person whose pronouns are known? If not, use \"they\" or repeat the noun"),
    ("FAIL", "2.7", r"\b(?:he or she|she or he|his or her|him or her|s/he)\b", "use \"they\" or repeat the noun"),
    ("FAIL", "4.4", r"[\u2014]|\s\u2013\s|--", "no dash"),
    ("FAIL", "4.4", r"!", "no exclamation point"),
    ("READ", "4.6", ITALIC.pattern, "is this the name of a case or the title of a work? If not, use plain type"),
    ("FAIL", "4.6", r"\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|</?(?:b|strong|u|ins|s|del|strike)>", "no bold, underlined or struck-through type"),
    ("READ", "7.4", r"\b(custom\w*|tradition\w*|elders?|clans?|ceremon\w+|sacred|spiritual\w*)\b", "has the nation published this, and is it cited?"),
]
PART_11 = [
    ("FAIL", "11.2", r"\bshall\b", "say what the section requires"),
    ("FAIL", "11.9", r"\b(?:we (?:believe|think|feel)|in our (?:view|opinion)|in the project['\u2019]s view|project analysis|(?:^|(?<=[.?] ))clearly|clearly(?=,)|obviously|of course|undoubtedly|needless to say|it is clear that)\b", "begin our own view with \"In our judgment\", or cite a source"),
    ("FAIL", "11.10", r"\b(?:nations?|tribes?|bands?|pueblos?|councils?|(?:tribal|nation['\u2019]s) courts?) should\b", "say what a nation may do, or what an alternative suits"),
    ("READ", "11.10", r"\b(?:best|better|worst|worse|leading|most advanced|superior|inferior|ahead of|behind|a model for)\b", "does this rank nations or their laws?"),
]
CHANGED, PART_11 = ([(kind, rule, re.compile(pattern, re.I), advice) for kind, rule, pattern, advice in checks] for checks in (CHANGED, PART_11))


def mark_citations(text):
    """The text with each written citation turned into [@written], or [@written, pinned] if it gives a page or a section. Its periods and numbers are then not read as ours. A citation stands in parentheses, or it is a link whose words give the place cited."""
    out, start = [], 0
    while (start := text.find("(", start_of_rest := start)) >= 0:
        depth, end = 0, start
        for end in range(start, len(text)):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            if not depth:
                break
        inside = text[start + 1:end]
        # A parenthesis with a sentence of our own in it is prose, even if it names a section.
        prose = OWN_SENTENCE.search(ITALIC.sub("", check_draft.QUOTED.sub("", re.sub(r"\[[^\]]*\]\([^)]*\)", "", inside))))
        if not depth and text[start - 1:start] != "]" and WRITTEN.search(inside) and not prose:
            seen = re.sub(r"\]\([^)\s]*\)", "]", inside)
            out.append(text[start_of_rest:start] + ("[@written, pinned]" if PINNED.search(seen) else "[@written]"))
            start = end + 1
        else:
            out.append(text[start_of_rest:start + 1])
            start += 1
    text = "".join(out) + text[start_of_rest:]
    return LINK.sub(lambda link: "[@written, pinned]" if PINNED.search(link[1]) and not OWN_SENTENCE.search(ITALIC.sub("", link[1])) else link[0], text)


def plain(text):
    """The words of our own that a reader sees: no citations, section numbers, links or quotations."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", CITATION.sub("", mark_citations(text)))
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    return SECTION_NUMBER.sub("§", text)


def paragraphs(body):
    """Each block of prose, without headings, tables, fences and block quotations. An Analysis box is our own prose, so it stays, in either form: "::: analysis Title" or "> **Analysis.**"."""
    body = re.sub(r"(?ms)^```.*?^```$", "", body)
    body = re.sub(r"(?m)^:{3,}.*$", "", body)
    body = re.sub(r"(?m)^> ?(?:\S{0,3} ?\*\*Analysis\.?\*\*\.?)((?:.*\n?)(?:^>.*\n?)*)", lambda box: re.sub(r"(?m)^> ?", "", box.group(1)), body)
    for block in re.split(r"\n\s*\n|\n(?=\d+\. )", body):
        line = " ".join(block.split())
        if line and not line.startswith(("#", "|", ">")):
            yield line


def labels_of(body):
    """The headings and the cells of each table. They are our own words, but they are not sentences."""
    for line in re.findall(r"(?m)^(?:#|\|).*$", re.sub(r"(?ms)^```.*?^```$", "", body)):
        yield from (cell for cell in (cell.strip() for cell in line.lstrip("# ").split("|")) if re.search(r"\w", cell))


def check_wording(text, place, found, as_written):
    """Every pattern check_draft.py has for a rule that applies as written, and the changed rules in their own form."""
    unquoted = check_draft.QUOTED.sub(lambda quoted: "\"\"" + ("," if quoted[0][-2:-1] == "," else ""), plain(text))
    own = [("FAIL", *entry) for entry in check_draft.FAIL if entry[0] in as_written or entry[0] == "4.5"] + [("READ", *entry) for entry in check_draft.READ if entry[0] in as_written]
    for kind, rule, pattern, advice in own + CHANGED + PART_11:
        # The name of a case or a work keeps its own words. Only rule 4.6 looks at the italics.
        searched = unquoted if rule == "4.6" else ITALIC.sub("\"\"", unquoted)
        for match in pattern.finditer(searched):
            before = re.search(r"(?:\S+\s+){0,4}\S*$", searched[:match.start()]).group(0)
            after = re.match(r"\S*(?:\s+\S+){0,4}", searched[match.end():]).group(0)
            found.add(kind, rule, place, before + match.group(0) + after, advice)


def check_sentences(body, name, found):
    lengths = []
    for paragraph in paragraphs(body):
        # A period inside a closing quotation mark ends a sentence too.
        for sentence in (sentence for piece in re.split(r"(?<=\.\")\s+", re.sub(r"^\d+\. ", "", plain(paragraph))) for sentence in sentences(piece)):
            count = words(sentence)
            lengths.append(count)
            if count > LONGEST_SENTENCE:
                found.add("FAIL", "2.4", name, sentence, f"{count} words; the limit is {LONGEST_SENTENCE}")
    if lengths and sum(lengths) / len(lengths) > AVERAGE_SENTENCE:
        found.add("FAIL", "2.4", name, "", f"sentences average {sum(lengths) / len(lengths):.0f} words; the limit is {AVERAGE_SENTENCE}")


def check_sources(body, name, found):
    """Rules 11.9 and 11.11: a citation follows each fact and each quotation."""
    for paragraph in map(mark_citations, paragraphs(body)):
        # One note is about one part, so its citation may stand in another sentence than the quotation. A reader checks that it is the right one.
        whole_note = NOTE.match(re.sub(r"^\d+\. ", "", paragraph)) and (re.search(r"\[@(?!written\])", paragraph) or "§" in paragraph)
        # A citation after the period belongs to the sentence before it.
        for sentence in re.split(r"(?<=[.?])\s+(?=[A-Z\"*(])|(?<=\])\s+(?=[A-Z\"*(])", paragraph):
            cited = CITATION.search(sentence) or "§" in sentence
            for quotation in QUOTATION.findall(sentence):
                if words(quotation) < SHORTEST_QUOTATION:
                    continue
                if whole_note or cited and "[@written]" not in sentence:
                    found.add("READ", "11.11", name, quotation, "does this match the page word for word, and is the page or section cited?")
                else:
                    found.add("FAIL", "11.11", name, quotation, "cite the page or section of the quotation")
            if not cited and re.search(r"\b(?:1[5-9]|20)\d\d\b|\b(?:Act|Code|Constitution|Supreme Court)\b", sentence):
                found.add("READ", "11.9", name, sentence, "does this state a fact or a law? If so, cite a source at the end")


def parts_of(body):
    return {match.group(1): match.group(2) for match in re.finditer(r"(?ms)^## (.+?)\s*$\n(.*?)(?=^## |\Z)", body)}


def items(text):
    return [" ".join(item.split()) for item in re.split(r"(?m)^\d+\. ", text)[1:]]


def subsections(provision):
    """What needs a note: the top level of a section, and that of each alternative. A section with no subsections needs one note of its own."""
    fence = re.compile(r"```alternative ([A-Z])\n(.*?)```", re.S)

    def tops(text):
        return list(dict.fromkeys(path[0] for path, _, numbered in check_draft.units_of(text) if numbered and path))

    needed = [(None, label) for label in tops(fence.sub("", provision))]
    for match in fence.finditer(provision):
        needed += [(match.group(1), label) for label in tops(match.group(2))] or [(match.group(1), None)]
    return needed or [(None, None)]


def check_notes(text, provision, name, found):
    explained = set()
    for number, note in enumerate(items(text), 1):
        place = f"{name} note {number}"
        match = NOTE.match(note)
        if not match:
            found.add("FAIL", "11.5", place, note, "begin with the part and a label, such as \"Subsection (a). Source.\"")
            continue
        version, alternative, part, label = match.groups()
        labels = re.findall(PART, part or "")
        explained.add((version or alternative, labels[0].strip("()") if part else None))
        if label == "Source":
            if not (CITATION.search(mark_citations(note)) or "§" in note):
                found.add("FAIL", "11.6", place, note, "name the law and the section")
            if not re.search(r"\b(?:cop(?:y|ies|ied)|adapt(?:s|ed)?|compare[sd]?)\b", note, re.I):
                found.add("FAIL", "11.6", place, note, "say whether the draft copies, adapts or only compares the source")
    if provision is None:
        found.add("FAIL", "11.5", name, "", "there is no section with this number")
        return
    for alternative, label in subsections(provision):
        if (alternative, label) not in explained:
            part = f"subsection ({label})" if label else "the section"
            found.add("FAIL", "11.5", name, "", f"{f'alternative {alternative}, ' if alternative else ''}{part} has no note")


def check_comment(body, provision, name, found, as_written):
    parts = parts_of(body)
    if list(parts) != HEADINGS:
        found.add("FAIL", "10.2", name, ", ".join(parts), "use the headings Comment, Illustrations and Source Note, in that order")
    for number, illustration in enumerate(items(parts.get("Illustrations", "")), 1):
        if not re.search(r"\b(?:(?:subsection|paragraph|subparagraph|alternative)s?|this section)\b", illustration, re.I):
            found.add("FAIL", "11.11", f"{name} illustration {number}", illustration, "name the part of the section the illustration shows")
    check_notes(parts.get("Source Note", ""), provision, name, found)
    check_prose(body, name, found, as_written)


def check_essay(body, name, found, as_written):
    count = sum(words(plain(paragraph)) for paragraph in paragraphs(body))
    if not SHORTEST_ESSAY <= count <= LONGEST_ESSAY:
        found.add("FAIL", "11.12", name, "", f"{count} words; an essay has {SHORTEST_ESSAY} to {LONGEST_ESSAY:,}")
    check_prose(body, name, found, as_written)


def check_prose(body, name, found, as_written):
    check_sentences(body, name, found)
    check_sources(body, name, found)
    for paragraph in [*paragraphs(body), *labels_of(body)]:
        check_wording(re.sub(r"^\d+\. ", "", paragraph), name, found, as_written)
