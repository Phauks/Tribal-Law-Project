#!/usr/bin/env python3
"""Where each letter, report or numbered paper begins inside a long Serial Set volume (thread "Plan reading the long
Serial Set volumes", Jan. 1, 2027). The scan stays whole; only its text is divided, so a model can read each section in
full and a volume's page can list what is inside it.

Three rules find a beginning, each on the lines of the stored text (pages are divided by form feeds):

  letter    a greeting ("Sir:", "Gentlemen:") with a date line in the seven lines above it
  heading   a line in capitals that starts with a word that opens a paper ("REPORT OF PIMA AGENCY."); a line printed at
            the top of many pages is a running head, not a beginning
  number    a line that holds only "No. 12.", when the numbers run in order

A heading or number just above a letter is part of that letter. A section longer than LONGEST characters (testimony, a
study, a run of statutes) is divided again at a line in capitals or the naming of a witness, or at the end of a page where
there is none; those are marked "part". Every character of the text falls in exactly one section:
what stands before the first beginning is the first section. Nothing here is a model's reading.

Usage:
  python3 scripts/law/serial_set_sections.py show TEXT_FILE [--pages 200-240]
"""
from __future__ import annotations

import argparse
import bisect
import collections
import difflib
import functools
import re
from pathlib import Path

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = re.compile(rf"(?:{MONTHS})\s+\d{{1,2}}\s*(?:st|d|nd|rd|th)?\s*[,.]?\s*[1lI][789S][\dSlIO]{{2}}"
                  rf"|\d{{1,2}}(?:st|d|nd|rd|th)?\s+(?:{MONTHS})[,.]?\s*[1lI][789S][\dSlIO]{{2}}", re.IGNORECASE)
GREETING = re.compile(r"^\W{0,3}(?:S[il1]r|SIR|Gentlemen|GENTLEMEN|(?:My\s)?[Dd]ear\s[Ss]ir|General|Governor|Major|Colonel|Captain|"
                      r"Friends\sand\s[Bb]rothers|Brothers)\s?[:;,.]")
OPENING = re.compile(r"^(?:REPO\w{1,2}S?|LETTERS?|MEMORIAL|MESSAGE|STATEMENT|PETITION|RESOLUTIONS?|CORRESPONDENCE|TREATY|ARTICLES|"
                     r"AGREEMENT|EXHIBIT|APPENDIX|PROCEEDINGS|JOURNAL|TESTIMONY|DEPOSITION|AFFIDAVIT|CONSTITUTION|AN ACT|DOCUMENTS?|"
                     r"PAPERS|CHAPTER|CHAP\.|PROCLAMATIONS?|EXECUTIVE ORDERS?|INDEX)\b.{0,110}$")
NUMBER = re.compile(r"^\W{0,3}N[o0][.,*]?\s?(\d{1,3})\s?[.,]?\W*$")
# The line above a date line belongs to the letter when it names an office ("Indian Agency, Santa Fe,"); when it names a
# person ("To Levi Colbert, Chickasaw Chief.") it ends the letter before.
OFFICE = re.compile(r"Department|Offi|Agency|Head-?\s?[Qq]uarters|Mission|School|House of Rep|Senate|Camp\b|Fort\b|Cantonment|REPORT|Report|Bureau", re.IGNORECASE)
ADDRESSEE = re.compile(r"^(?:To|Hon|Col|Gen|Maj|Capt|Gov|Messrs|The)\b|Esq|Secretary|Commissioner|\bAgent\b|Superintendent|Governor|General\b", re.IGNORECASE)
WITNESS = re.compile(r"^(?:TESTIMONY OF|STATEMENT OF|Testimony of|Statement of)\b.{3,100}$|^.{4,90}\b(?:sworn|affirmed)(?: and examined)?\s?[.:,;]"
                     r"|^(?:\[?C[Hh][Aa][Pp]\.?|S[Ee][Cc]\.? 1\b|PART |Article |ARTICLE )")
LONGEST = 60_000  # characters in one section before it is divided again
SHORTEST_PART = 20_000
RUNNING_HEAD_LINES = 3  # how many lines at the top of a page can hold its running head
RUNNING_HEAD_PAGES = 4  # a line at the top of this many pages is a running head

NATIVE = re.compile(
    r"\b(?:Indians?|INDIANS?|[Tt]ribes?|TRIBES?|[Tt]ribal|TRIBAL|[Ss]quaws?|[Hh]alf-breeds?|[Aa]llottees?|[Aa]borigin\w+|Eskimos?|"
    r"Esquimaux|Aleuts?|Pueblos?|Cherokees?|Choctaws?|Chickasaws?|Creeks|Seminoles?|Osages?|Sioux|Apaches?|Navajos?|Navajoes|"
    r"Comanches?|Kiowas?|Shawnees?|Pawnees?|Utes?|Crows|Chippewas?|Winnebago\w*|Menomon\w+|Menominees?|Pott?awatt?om\w+|Blackfeet|"
    r"Nez Perc\w+|Modocs?|Cheyennes|Arapaho\w*|Poncas?|Delawares|Ottawas|Omahas|Klamaths?|Kickapoos?|Wyandott?\w*|Iroquois|Mohawks?|"
    r"Oneidas|Senecas|Onondagas?|Stockbridges?|Munsees?|Miamies|Miamis|Quapaws?|Caddoe?s?|Wichitas|Shoshon\w+|Bannocks?|Pi-?Utes?|"
    r"Paiutes?|Pimas?|Papagoe?s?|Maricopas|Mojaves?|Yumas|Hopis?|Moquis?|Zunis?|Flatheads?|Spokanes|Yakimas?|Umatillas?|Puyallups?|"
    r"Arickarees?|Mandans?|Gros Ventres?|Assiniboines?)\b")


def letters(line: str) -> str:
    return re.sub(r"[^a-z]", "", line.lower())


def running_heads(pages: list[list[str]]) -> set[str]:
    """The lines printed at the top of many pages, compared by their letters alone and by their first 18 (OCR varies)."""
    seen = collections.Counter()
    for page in pages:
        seen.update({letters(line)[:18] for line in page[:RUNNING_HEAD_LINES] if len(letters(line)) >= 8})
    return {line for line, count in seen.items() if count >= RUNNING_HEAD_PAGES}


def divide_long(kept: list, paged: list, is_head, length: int) -> list:
    """The same beginnings, with more inside any section over LONGEST characters."""
    lines = [(at, number, index, line) for number, page in enumerate(paged, 1) for index, (at, line) in enumerate(page)]
    places = [line[0] for line in lines]
    divided = []
    for position, start in enumerate(kept):
        divided.append(start)
        end = kept[position + 1][0] if position + 1 < len(kept) else length
        at = start[0]
        while end - at > LONGEST:
            inside = lines[bisect.bisect_left(places, at + SHORTEST_PART):bisect.bisect_left(places, min(at + LONGEST, end - 1))]
            likely = [line for line in inside if not is_head(line[2], line[3])
                      and (WITNESS.match(line[3]) or (line[3].upper() == line[3] and 8 < len(letters(line[3])) and len(line[3]) < 100 and not re.search(r"\d{3}|\.{3}", line[3])))]
            pages = [line for line in inside if line[2] == 0]
            if not (likely or pages):
                break  # one enormous page: it stays whole
            chosen = likely[0] if likely else pages[-1]
            divided.append((chosen[0], chosen[1], "part", chosen[3][:200] if likely else ""))
            at = chosen[0]
    return divided


def sections(text: str) -> list[dict]:
    """The text's sections in order, each with the page and the characters where it begins and ends."""
    starts: list[tuple[int, int, str, str]] = []  # offset, page, rule, heading
    numbers: list[tuple[int, int, int, str]] = []
    offset, paged = 0, []
    for page in text.split("\f"):
        lines = []
        for line in page.split("\n"):
            clean = re.sub(r"\s+", " ", line).strip()
            if clean:
                lines.append((offset, clean))
            offset += len(line) + 1
        paged.append(lines)
    heads = running_heads([[line for _, line in page] for page in paged])

    @functools.cache
    def is_head(index: int, line: str) -> bool:
        if DATE.search(line):
            return False  # "Office of Indian Affairs, November 2, 1831." opens letter after letter
        whole = letters(line)
        if len(whole) >= 15 and whole[:18] in heads and not re.search(r"AGEN[CT]|SCHOOL|SUPERINTENDENCY", line):
            return True  # on a page of tables the stored text can put the running head anywhere
        if index >= RUNNING_HEAD_LINES:
            return False
        words = letters(line)[:18]  # a misread running head ("REPOET OF THE SECEETAEY") still matches most of its letters
        return words in heads or any(difflib.SequenceMatcher(None, words, head).ratio() >= 0.75 for head in heads if abs(len(head) - len(words)) <= 3)

    for number, lines in enumerate(paged, 1):
        for index, (at, line) in enumerate(lines):
            if GREETING.match(line):
                above = [(place, words, index_above) for index_above, (place, words) in enumerate(lines[max(0, index - 9):index], max(0, index - 9))
                         if not is_head(index_above, words)]
                if not any(DATE.search(words) for _, words, _ in above[-7:]):
                    continue
                near = [entry for entry in above if OPENING.match(entry[1]) or NUMBER.match(entry[1]) or re.match(r"^Report o[fp]\b", entry[1])]
                dated = next(entry for entry in reversed(above) if DATE.search(entry[1]))
                before = above[above.index(dated) - 1] if above.index(dated) else dated
                first = near[-1] if near else before if OFFICE.search(before[1]) and not ADDRESSEE.search(before[1]) else dated
                starts.append((first[0], number, "letter", " / ".join(words for place, words, _ in above if place >= first[0])[:200]))
            elif OPENING.match(line) and line.upper() == line and len(letters(line)) > 8 and not is_head(index, line):
                starts.append((at, number, "heading", line[:200]))
            elif found := NUMBER.match(line):
                numbers.append((at, number, int(found[1]), line[:200]))

    # A number opens a paper only where the numbers run in order: the next is at most three on, or the count begins again.
    last = 0
    for index, (at, number, value, line) in enumerate(numbers):
        following = [entry[2] for entry in numbers[index + 1:index + 4]]
        if (last < value <= last + 3) or (value == 1 and 2 in following):
            starts.append((at, number, "number", line))
            last = value
    starts.sort()

    kept: list[tuple[int, int, str, str]] = []
    for start in starts:
        # A heading, a number and a letter within a few lines of one another open one paper.
        if kept and start[0] - kept[-1][0] < 250 and start[1] == kept[-1][1] and kept[-1][2] != "letter":
            kept[-1] = (kept[-1][0], kept[-1][1], start[2], kept[-1][3] if start[3].startswith(kept[-1][3]) else f"{kept[-1][3]} / {start[3]}"[:200])
        elif not kept or start[0] > kept[-1][0]:
            kept.append(start)
    if not kept or kept[0][0] > 0:
        kept.insert(0, (0, 1, "front", ""))
    kept = divide_long(kept, paged, is_head, len(text))
    found_sections = []
    for index, (at, number, rule, heading) in enumerate(kept):
        end = kept[index + 1][0] if index + 1 < len(kept) else len(text)
        body = text[at:end]
        found_sections.append({"section": index + 1, "page": number, "last_page": number + body.rstrip("\f\n ").count("\f"), "start": at, "end": end,
                               "rule": rule, "heading": heading, "native_words": len(NATIVE.findall(body))})
    assert found_sections[0]["start"] == 0 and sum(each["end"] - each["start"] for each in found_sections) == len(text), "a section lost text"
    return found_sections


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["show"])
    parser.add_argument("text_file")
    parser.add_argument("--pages", default="")
    args = parser.parse_args()
    first, last = (int(part) for part in args.pages.split("-")) if args.pages else (1, 10**9)
    for each in sections(Path(args.text_file).read_text(encoding="utf-8", errors="replace")):
        if first <= each["page"] <= last:
            print(f"p. {each['page']}-{each['last_page']}  {each['end'] - each['start']:>7} characters  {each['native_words']:>4} Native words  "
                  f"{each['rule']:<7} {each['heading'][:110]}")


if __name__ == "__main__":
    main()
