"""Find the decisions and opinions printed in a volume of *Decisions of the Department of the Interior*, and say which
are about Indian affairs (used by scripts/law/interior_decisions.py).

The volumes are scans with a text layer. pdftotext reads each page; volumes 79-89 (1972-1982) are printed in two
columns, so their pages are read one column at a time. Each page's running head gives its printed page number, and
the run of numbers fixes each scan page's printed page where a head was misread.

Each item begins with a caption in capitals (in the Land Decisions, a subject heading such as "INDIAN LANDS-ALLOTMENT."
above the party's name), followed within a few lines by one of these marks, which the script looks for:

  "Decided <date>" (1911 on), after any board citation ("70 IBLA 264", "11 IBIA 168", "A-24591");
  "Secretary Lamar to Commissioner Sparks, August 21, 1886." (the Land Decisions' letters);
  "Opinion, October 25, 1934", "Instructions", "[Circular No. 1338]";
  a Solicitor's M-number and date ("M-36914 (Supp. II)   February 16, 1983"); an appeal number and date ("A-26604").

An item runs from its caption to the next item's caption. Items about Indian affairs are those whose caption names
Indians, a tribe, a nation, allotments or Alaska Natives ("caption"), whose headnotes or syllabus begin with such a
heading ("headnote"), or that are decisions of the Interior Board of Indian Appeals or the Alaska Native Claims Appeal
Board ("board"). An item that only uses such words often in its text is a "candidate", listed for a person to read.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

TWO_COLUMNS = range(79, 90)
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
DATE = MONTH + r"\s*\d{1,2}\s*[,.]?\s*['`]?\d{4}"
DATE_PARTS = re.compile(r"(" + MONTH + r")\s*(\d{1,2})\s*[,.]?\s*['`]?(\d{4})")
MARKS = [
    ("decided", re.compile(r"Decided\s*[:,]?\s*" + DATE + r"\s*[.,]?\s*\S{0,3}\s*$")),
    ("letter", re.compile(r"^\s*(?:(?:Acting|First|Assistant)\s+)*(?:Secretary|Commissioner|Assistant\s+Attorney[- ]?General|Solicitor)\s+"
                          r"[A-Z][\w.']{1,20}(?:\s+[A-Z][\w.']{1,20})?\s+to\s+(?:the\s+)?(?:[A-Z]|acting|register)")),
    ("opinion", re.compile(r"^\s*(?:Opinion|Instructions|Circular|Order|Regulations|Memorandum|Letter)[^\n]{0,40}?,?\s*" + DATE + r"\s*[.:]?\s*$")),
    ("circular", re.compile(r"^\s*\[\s*Circular\s+No\.")),
    ("opinion", re.compile(r"^\s*M[-.]\s?\d{4,5}\b[^a-z]{0,14}\s{3,}\S.{2,25}\d\s*[.,;]?\s*$")),
    ("appeal", re.compile(r"^\s*A[-.]\s?\d{4,5}\b(?:\s*\([^)]*\))?\.?\s{3,}" + DATE + r"\s*\.?\s*$")),
    ("opinion", re.compile(r"^\s*M[-.]\s?\d{4,5}\b(?:\s*\((?:Supp|S)[^)]*\))?\.?\s+(?:" + DATE + r"|$)", re.I)),
]
RUNNING_TITLE = re.compile(r"DECISIONS\s+(?:RELATING|OF\s+THE)")
INDIAN = re.compile(r"\bIndians?\b|\bTrib(?:e|es|al)\b|Alaska Natives?\b|\bNative (?:allotments?|villages?|corporations?|groups?)\b|Native Claims|"
                    r"\bPueblos?\b|\bAllottees?\b|\bOsage\b|\bCherokee|\bChoctaw|\bChickasaw|\bCreek Nation|\bSeminole|\bNavajo|\bSioux\b|"
                    r"\bChippewa|\bMenominee|\bKlamath|Five Civilized|\bANCSA\b|Native Hawaiians?", re.I)
HEADING = re.compile(r"^\s*(?:\d+\.\s*)?(?:INDIANS?|Indians?|Alaska\s*(?::|-)?\s*Natives?|ALASKA\s+NATIVES?|Alaska Native Claims|"
                     r"Native\s+(?:Allotments?|Villages?)|Tribal|TRIBAL|Trib(?:e|es)|TRIBES?|Osage|OSAGE|Five Civilized|Pueblos?|PUEBLOS?)\b"
                     r"(?:\s*(?:[:—-]|[A-Z][a-z]+\s*[:—-]|[A-Z]{3,}))", re.M)
WORDS = re.compile(r"\bIndians?\b|\btrib(?:e|es|al)\b|\bNatives?\b|\ballottees?\b|\bpueblos?\b", re.I)
HEADNOTES_END = re.compile(r"APPEARANCES:|OPINION BY|^\s*TO THE |^\s*To:|^\s*MEMORANDUM|^[A-Z][A-Z .]+, (?:First )?Assistant Secretary|^\s*I (?:am|have)\b", re.M)
BOARD = re.compile(r"\b(\d{1,3})\s+(IBIA|IBLA|ANCAB|IBCA|IBSMA|IBMA|OHA)\s+(\d{1,4})\b|\b(IBCA)[- ]?(\d{3,4}-[\w-]+)|\b(A)-(\d{5})\b|\b(M)[-.]\s?(\d{5})\b")


def page_texts(pdf: Path, volume: int) -> list[str]:
    """The text of each scan page, a column at a time in the two-column volumes."""
    if volume not in TWO_COLUMNS:
        return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, errors="replace").stdout.split("\f")
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    width, height = (float(value) for value in re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info).groups())
    half = int(width / 2)

    def column(left: int, wide: int) -> list[str]:
        return subprocess.run(["pdftotext", "-layout", "-r", "72", "-x", str(left), "-y", "0", "-W", str(wide), "-H", str(int(height) + 1), str(pdf), "-"],
                              capture_output=True, text=True, errors="replace").stdout.split("\f")

    pages = []
    for left, right in zip(column(0, half), column(half, int(width) - half + 1)):
        lines = right.splitlines()
        for number, line in enumerate(lines[:3]):  # the right half of the running head
            if line.strip():
                if capitals(line) or "I.D" in line or "I. D" in line or re.fullmatch(r"\W*\d{1,4}\W*", line.strip()):
                    lines[number] = ""
                break
        pages.append(left + "\n" + "\n".join(lines))
    return pages


def capitals(line: str) -> bool:
    letters = [character for character in line.strip() if character.isalpha()]
    return len(line.strip()) >= 3 and len(letters) >= 3 and sum(character.isupper() for character in letters) / len(letters) > 0.85


def head_number(page: str) -> int | None:
    for line in [line for line in page.splitlines() if line.strip()][:2]:
        text = line.strip()
        found = re.match(r"^[^\w\[]{0,3}(\d{1,4})\s{2,}", text) or re.search(r"\s{2,}(\d{1,4})[^\w\]]{0,3}$", text)
        if found:
            return int(found.group(1))
    return None


def printed_pages(pages: list[str]) -> list[int | None]:
    """Each scan page's printed page: the offset most of its neighbors' running heads agree on."""
    offsets = [(number - index) if number is not None else None for index, number in enumerate(head_number(page) for page in pages)]
    out: list[int | None] = []
    for index in range(len(pages)):
        window = [offset for offset in offsets[max(0, index - 6):index + 7] if offset is not None]
        best = max(set(window), key=window.count) if window else None
        out.append(index + best if best is not None and window.count(best) >= 3 and index + best >= 1 else None)
    return out


def lines_of(pages: list[str]) -> list[tuple[int, str, bool]]:
    """Every line as (scan page, text, is part of the running head)."""
    lines = []
    for index, page in enumerate(pages):
        rows = page.splitlines()
        first = next((number for number, row in enumerate(rows) if row.strip()), 0)
        heads, number = {first}, first + 1
        while number < len(rows) and number <= first + 3 and rows[number].strip() and (
                capitals(rows[number]) or re.fullmatch(r"\s*" + DATE + r"\s*\.?\s*", rows[number], re.I)):
            heads.add(number)
            number += 1
        lines += [(index, row, number in heads) for number, row in enumerate(rows)]
    return lines


def caption_start(lines, mark: int) -> int | None:
    """The first line of the capitals caption above a mark, or None when there is none within 40 lines."""
    at, steps = mark - 1, 0
    while at >= 0 and steps < 40:
        _, text, head = lines[at]
        if not head and text.strip():
            steps += 1
            if capitals(text) and not RUNNING_TITLE.search(text):
                break
        at -= 1
    else:
        return None
    if at < 0:
        return None
    start, gap, at = at, 0, at - 1
    while at >= 0:
        _, text, head = lines[at]
        if head:
            break
        if not text.strip():
            gap += 1
            if gap > 3:
                break
        elif (capitals(text) or re.fullmatch(r"\s*[Vv][.,]?\s*", text)) and not RUNNING_TITLE.search(text):
            start, gap = at, 0
        else:
            break
        at -= 1
    return start


def find_items(pages: list[str]) -> tuple[list, list[tuple[int, int, str]]]:
    lines = lines_of(pages)
    found: list[tuple[int, int, str]] = []
    for number, (_, text, head) in enumerate(lines):
        if head:
            continue
        kind = None
        for name, pattern in MARKS:
            match = pattern.search(text)
            if not match:
                continue
            before = text[:match.start()].split()
            if name == "decided" and (len(before) > 6 or any(re.fullmatch(r"[a-z]{4,}[.,;]?", word) for word in before)):
                continue
            kind = name
            break
        if not kind:
            continue
        start = caption_start(lines, number)
        if start is None:
            if kind == "opinion":
                continue
            start = number
        if found and (start <= found[-1][1] or start == found[-1][0]):
            continue
        if found and text.strip() == lines[found[-1][1]][1].strip() and abs(lines[start][0] - lines[found[-1][0]][0]) <= 1:
            continue
        found.append((start, number, kind))
    return lines, found


def date_of(text: str) -> str:
    import datetime as dt
    match = DATE_PARTS.search(text)
    if not match:
        return ""
    month = match.group(1).rstrip(".")[:3].title()
    try:
        return dt.datetime.strptime(f"{month} {int(match.group(2))} {match.group(3)}", "%b %d %Y").date().isoformat()
    except ValueError:
        return ""


def describe(pdf: Path, volume: int) -> list[dict]:
    pages = page_texts(pdf, volume)
    printed = printed_pages(pages)
    lines, found = find_items(pages)
    items = []
    for number, (start, mark, kind) in enumerate(found):
        end = found[number + 1][0] if number + 1 < len(found) else len(lines)
        caption = [lines[at][1].strip() for at in range(start, mark) if lines[at][1].strip() and not lines[at][2]]
        head = "\n".join(lines[at][1] for at in range(start, min(end, mark + 40)) if not lines[at][2])
        cut = HEADNOTES_END.search(head)
        headnotes = head[:cut.start()] if cut else head
        body = "\n".join(lines[at][1] for at in range(start, end) if not lines[at][2])
        first, last = lines[start][0], lines[max(start, end - 1)][0]
        words = len(WORDS.findall(body))
        span = last - first + 1
        joined = " ".join(caption)
        if re.search(r"\bIBIA\b|\bANCAB\b", joined + " " + lines[mark][1]):
            method = "board"
        elif INDIAN.search(joined) and words >= 2:
            method = "caption"
        elif HEADING.search(headnotes) and words >= 2:
            method = "headnote"
        else:
            method = ""
        candidate = not method and bool(INDIAN.search(headnotes) or words >= 8)
        board = BOARD.search(joined + " " + lines[mark][1])
        items.append({
            "volume": volume, "kind": kind, "caption": caption, "mark": lines[mark][1].strip(),
            "date": date_of(lines[mark][1]) or date_of(re.sub(r"-\s*\n\s*", "", "\n".join(lines[at][1].strip() for at in range(mark, min(end, mark + 3))))),
            "board": " ".join(part for part in board.groups() if part) if board else "",
            "scan_first": first + 1, "scan_last": last + 1, "page": printed[first], "page_last": printed[last],
            "indian": method, "candidate": candidate, "indian_words": words, "pages": span,
            "child": bool(re.search(r"\b(minors?|guardian(?:ship)?|conservator|juvenile|custody|child support|adoption)\b", headnotes + " " + joined, re.I)),
        })
    return items
