#!/usr/bin/env python3
"""Indian affairs documents cut from the Federal Register's daily issues of
1936-1993 (corpus gap 2, research/analyses/2026-12-13-corpus-gaps.md;
Trevor approved collecting every gap on Dec. 13, 2026).

The Federal Register API starts in 1994. Before then GovInfo holds each day's
issue only as one scanned PDF with a text layer, with no split into
documents (https://www.govinfo.gov/app/collection/fr). GovInfo's search finds
4,661 issues of 1936-1993 that use the words "Indian Affairs" and 2,167 more
that use "Indian tribe(s)", "Indian reservation", "Indian Health", "Alaska
Native", "Native American" or "Indian Claims" but not "Indian Affairs"
(counted Dec. 13, 2026). This script reads each of those issues and cuts out
the documents about Indian affairs, as scripts/law/recognition_lists.py does
for the recognition lists.

How an issue is read. Every Federal Register document ends with its filing
line, "[F.R. Doc. 65-6023; Filed, June 9, 1965; 8:47 a.m.]", so the text
between one filing line and the next is one document. The scans are printed
in two or three columns and their text layer often runs a line across
columns, so the script takes each word's place on the page (pdftotext
-bbox), finds the white gaps between columns, and reads each column top to
bottom. Where the page is clean three-column print it finds the gaps again
every inch and a half or so down the page, because a skewed scan leans them
out of one straight line. Pages of contents, reader aids and lists of parts affected are left
out. The printed page number in each page's running head gives the
document's citation (volume and first page).

Which documents are kept. A document is kept when an Indian affairs office
issued it (the Office or Bureau of Indian Affairs, the Commissioner or
Assistant Secretary for Indian affairs, the Indian Health Service and its
forerunners, the Indian Claims Commission, the Indian Arts and Crafts Board,
the Navajo and Hopi Indian Relocation Commission, the Office of Indian
Education, the Administration for Native Americans, the National Indian
Gaming Commission) or amends Title 25 of the Code of Federal Regulations
("office"); or when its heading names Indians, tribes or Native Americans,
or its text does at least three times ("subject"). A document that names
them once or twice ("mention") is listed in the issue's results but not
stored, so a later pass can take it up. Every kept document is stored as the
issue's pages that hold it, unchanged, with the text read from them.

Steps:
  plan     Ask GovInfo's search for the issues and write the download list
           research/acquisition/federal-register-1936-1993/manifest.csv.
  cut      Download a shard of the issues, cut the documents and write one
           results file per issue plus the kept documents' pages and text
           (run on GitHub runners by a temporary workflow, Dec. 14, 2026).
           --again reads the issues already cut with the rules as they are
           now: it writes every document's text, and pages only for the
           documents that have no stored file (run Jan. 2027, after a whole
           reading found notices joined to their neighbors by leaning columns
           and by filing lines the scan misread).
  file     Store the kept documents from the downloaded results in the
           bucket under federal-register/<year>/<id>.pdf and .txt, add them
           to the capture index and update the manifest.
  repair   Give its own id to each document whose number was read twice,
           cut it again from its issue and correct the index rows of the
           piece already stored under the shared key. Safe to run again.
  records  Write content/sources/f/federal-register-<number>.yaml for each
           document an Indian affairs office issued, whose heading names
           Indians or tribes, or that names them ten times or more; list the
           rest in candidates.csv for a later reading.

Usage:
  python3 scripts/law/federal_register_issues.py plan
  python3 scripts/law/federal_register_issues.py cut --shard 0 --shards 60 --out DIR
  python3 scripts/law/federal_register_issues.py cut --issues FR-1965-06-10 --out DIR
  python3 scripts/law/federal_register_issues.py file --results DIR
  python3 scripts/law/federal_register_issues.py repair --results DIR
  python3 scripts/law/federal_register_issues.py records --results DIR
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import html
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "research/acquisition/federal-register-1936-1993"
MANIFEST = FOLDER / "manifest.csv"
FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
SEARCH = "https://api.govinfo.gov/search?api_key="
ISSUE_PDF = "https://www.govinfo.gov/content/pkg/{0}/pdf/{0}.pdf"
AGENT = "TribalLawProject/1.0 (research archive)"
QUERIES = {
    "indian-affairs": 'collection:FR AND publishdate:range(1936-01-01,1993-12-31) AND "Indian Affairs"',
    "other-terms": ('collection:FR AND publishdate:range(1936-01-01,1993-12-31) AND ("Indian tribe" OR "Indian tribes" OR '
                    '"Indian reservation" OR "Indian Health" OR "Alaska Native" OR "Native American" OR "Indian Claims") AND NOT "Indian Affairs"'),
}

# ---------------------------------------------------------------- reading a scanned issue

WORD = re.compile(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>')
PAGE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">')
# The filing line. OCR turns "Doc." into "Doe." or "D oc," and drops the brackets now and then.
FILED = re.compile(r"F\s*\.?\s*R\s*\.?\s*(?:(D\s*o\s*[ce]\s*[.,:;]?)\s*)?(\d)\s*(\d)\s*[-–—~]\s*([\dlIO](?:\s?[\dlIO]){0,5})(\s*[;,:.]?\s*[FP]\s*[iIlU1í]\s*[lI1i]?\s*[eqoc]\s*d)?", re.I)
TIME = re.compile(r"^\d{3,4}[ap]m")  # matched against a short line's letters and digits only: "8 :5 1 a .m .]"
# A filing line the scan misread ("[P. R. Doc. 52-10148; Piled, Sept. 16"), its filing word, the word with a month or a date after it,
# and the hour that closes it on a line of its own. Looser than FILED, so a line has to start with the number and hold two of them.
LOOSE_FILED = re.compile(r"[FPEB]\s*\.?\s*[RBKE]\s*[.,]?\s*,?\s*D\s*[o0ae]\s*[ceoé]\s*[.,:;]?\s*(\d)\s*(\d)\s*[-–—~]\s*([\dlIO](?:\s?[\dlIO]){0,5})")
FILED_WORD = re.compile(r"[FP]\s*[iIl1í]\s*[lI1i]\s*[eoc]\s*d", re.I)
FILED_DAY = re.compile(r"[FP]\s*[iIl1í]\s*[lI1i]\s*[eoc]\s*d\W{0,4}(J\W?a\W?n|F\W?e\W?b|M\W?a\W?r|A\W?p\W?r|M\W?a\W?y|J\W?u\W?n|J\W?u\W?l|A\W?u\W?g|"
                       r"S\W?e\W?p|O\W?c\W?t|N\W?o\W?v|D\W?e\W?c|\d{1,2}\s*[-–]\s*\d{1,2}\s*[-–])", re.I)
CLOCK = re.compile(r"^\W{0,3}\d{1,2}\W{0,3}[:;.]\W{0,2}\d\s?\d\s*[ap]\W{0,3}m\W{0,5}$", re.I)
# Pages that hold no documents: contents, reader aids, lists of parts affected and of public laws.
MATTER = re.compile(r"contents|readeraids|cfrpartsaffected|listofcfrparts|listofpubliclaws|selectedsubjects|"
                    r"informationandassistance|federalregisterpages|codeoffederalregulationsfederalregister")


def words_of(pdf: Path) -> list[tuple[float, float, list]]:
    """Each page's width, height and words (x0, y0, x1, y1, text)."""
    out = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, text=True, errors="replace").stdout
    pages = []
    for chunk in out.split("<page ")[1:]:
        size = PAGE.match("<page " + chunk)
        words = [(float(a), float(b), float(c), float(d), html.unescape(t)) for a, b, c, d, t in WORD.findall(chunk)]
        pages.append((float(size.group(1)), float(size.group(2)), words))
    return pages


def squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def lines_of(words: list) -> list[str]:
    """Words grouped into lines by height on the page, each line read left to right."""
    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines, line, middle = [], [], 0.0
    for word in words:
        y = (word[1] + word[3]) / 2
        if line and abs(y - middle) > max(2.5, 0.45 * (word[3] - word[1])):
            lines.append(line)
            line = []
        if not line:
            middle = y
        line.append(word)
    if line:
        lines.append(line)
    return [" ".join(w[4] for w in sorted(line, key=lambda w: w[0])) for line in lines]


def running_head(height: float, words: list) -> tuple[list, list]:
    """The page's top line when it is a running head (it holds a page number or the
    words Federal Register, Rules, Notices or Contents), and the rest of the words."""
    if not words:
        return [], words
    top = min(w[1] for w in words)
    if top > 0.14 * height:
        return [], words
    head = [w for w in words if w[1] < top + 6]
    text = " ".join(w[4] for w in sorted(head, key=lambda w: w[0]))
    if len(head) <= 30 and (re.search(r"\b\d{1,5}\b", text) or re.search(
            r"federalregister|rules|regulations|notices|proposed|contents|presidential|readeraids|sunshine", squash(text))):
        return head, [w for w in words if w not in head]
    return [], words


def occupancy(width: float, words: list) -> list[int] | None:
    """How many words cover each point across the page (None for a page too empty to tell)."""
    body = [w for w in words if (w[2] - w[0]) < 0.4 * width]
    if len(body) < 40:
        return None
    bins = [0] * (int(width) + 3)
    for x0, _, x1, _, _ in body:
        for x in range(max(0, int(x0)), min(len(bins), int(x1) + 1)):
            bins[x] += 1
    return bins


def gutters(width: float, height: float, words: list) -> list[float] | None:
    """The x positions of the white gaps between the page's columns (None for a page too empty to tell)."""
    bins = occupancy(width, words)
    if bins is None:
        return None
    limit = max(1, sorted(bins)[int(len(bins) * 0.9)] * 0.03)
    found, start = [], None
    for x in range(int(0.12 * width), int(0.88 * width)):
        if bins[x] <= limit:
            start = x if start is None else start
        else:
            if start is not None and x - start >= 4:
                found.append((start + x) / 2)
            start = None
    return found


def emptiest(words: list, low: float, high: float, want: float) -> tuple[float, int]:
    """The emptiest upright strip between low and high, the nearest to `want` of equals, and how many words cross it."""
    near = [w for w in words if w[0] < high + 3 and w[2] > low - 3]
    best = None
    x = low
    while x <= high:
        crossing = sum(1 for w in near if w[0] < x - 1.5 and w[2] > x + 1.5)
        touching = sum(1 for w in near if w[0] < x + 2 and w[2] > x - 2)
        rank = (crossing * 3 + touching, abs(x - want))
        if best is None or rank < best[0]:
            best = (rank, x, crossing)
        x += 1
    return best[1], best[2]


def leaning_columns(height: float, words: list) -> list[list] | None:
    """The words of a three-column page by column, its gaps found band by band down the page so that a skewed scan's
    leaning columns stay apart. None where more than one word in fifty crosses a gap: a table, a form, a page in one or
    two columns, or a page too empty to tell."""
    body = [w for w in words if w[4].strip()]
    if len(body) < 40:
        return None
    left = sorted(w[0] for w in body)[int(len(body) * 0.01)]
    across = sorted(w[2] for w in body)[int(len(body) * 0.99) - 1] - left
    crossing = 0
    for band in range(7):
        inside = [w for w in body if band <= w[1] / height * 7 < band + 1]
        for third in (1, 2):
            want = left + across * third / 3
            crossing += emptiest(inside, want - 26, want + 26, want)[1]
    if crossing >= 0.02 * len(body):
        return None
    top, bottom = min(w[1] for w in body), max(w[3] for w in body)
    usual = [emptiest(body, left + across * third / 3 - 22, left + across * third / 3 + 22, left + across * third / 3)[0] for third in (1, 2)]
    columns = [[], [], []]
    bands = max(1, int((bottom - top) / 110))
    for band in range(bands):
        start, end = top + (bottom - top) * band / bands, top + (bottom - top) * (band + 1) / bands + (1 if band == bands - 1 else 0)
        inside = [w for w in body if start <= (w[1] + w[3]) / 2 < end]
        gaps = [emptiest(inside, gap - 8, gap + 8, gap)[0] if len(inside) > 12 else gap for gap in usual]
        for word in inside:
            columns[sum(1 for gap in gaps if (word[0] + word[2]) / 2 > gap)].append(word)
    return columns


def read_issue(pdf: Path, year: int = 1993) -> list[dict]:
    """Each page's running head, printed page number (if any) and lines in reading order."""
    pages = words_of(pdf)
    split = [running_head(h, words) for _, h, words in pages]
    found = [gutters(w, h, body) for (w, h, _), (_, body) in zip(pages, split)]
    counts = collections.Counter(len(g) for g in found if g is not None)
    usual = max(counts, key=lambda c: (counts[c], -c)) if counts else 0
    typical = [statistics.median(g[i] for g in found if g is not None and len(g) == usual) for i in range(usual)]
    read = []
    for (width, height, _), (head, body), gaps in zip(pages, split, found):
        gaps = gaps or []
        if len(gaps) > usual:
            # A table's own gaps: keep only the gaps where the issue's columns usually are.
            gaps = [min(gaps, key=lambda x: abs(x - t)) for t in typical if any(abs(x - t) < 15 for x in gaps)]
        elif len(gaps) < usual:
            # A masthead or a wide table crosses a gap: take the issue's usual gap where the page is nearly empty.
            bins = occupancy(width, body)
            if bins:
                peak = sorted(bins)[int(len(bins) * 0.9)] or 1
                for t in typical:
                    if not any(abs(x - t) < 15 for x in gaps):
                        window = range(max(0, int(t) - 8), min(len(bins), int(t) + 9))
                        low = min(window, key=lambda x: bins[x])
                        if bins[low] <= 0.2 * peak:
                            gaps.append(float(low))
                gaps.sort()
        columns = leaning_columns(height, body)
        if columns is None:
            columns = [[] for _ in range(len(gaps) + 1)]
            for word in body:
                middle = (word[0] + word[2]) / 2
                columns[sum(1 for x in gaps if middle > x)].append(word)
        head_text = " ".join(lines_of(head))
        numbers = [int(n) for n in re.findall(r"(?<![\d.,])(\d{1,5})(?![\d.,])", head_text)]
        lines = []
        for column in columns:
            lines += lines_of(column)
        read.append({"head": head_text, "numbers": numbers, "lines": lines})
    # The printed page number: the page's own running head where a page near it agrees (same distance from its
    # place in the pdf), else the distance its confirmed neighbours on both sides share. An issue's scan can skip
    # or reorder pages, so the distance is found page by page, not once for the issue.
    candidates = [{n - i for n in page["numbers"] if n > 0} for i, page in enumerate(read)]
    confirmed = {}
    for i, offsets in enumerate(candidates):
        near = set().union(*(candidates[j] for j in range(max(0, i - 3), min(len(read), i + 4)) if j != i)) if len(read) > 1 else set()
        agreed = offsets & near
        if agreed:
            confirmed[i] = min(agreed)
    for i, page in enumerate(read):
        page["own"] = i in confirmed
        if i in confirmed:
            page["number"] = i + confirmed[i]
            continue
        before = next((confirmed[j] for j in range(i - 1, -1, -1) if j in confirmed), None)
        after = next((confirmed[j] for j in range(i + 1, len(read)) if j in confirmed), None)
        if before is not None and before == after:
            page["number"] = i + before
        elif not page["numbers"] and (before is None) != (after is None):
            page["number"] = i + (before if before is not None else after)  # the masthead page, or a last page with no head
        else:
            page["number"] = None
    offset = 0 if confirmed else None
    for i, page in enumerate(read):
        leaders = sum(1 for line in page["lines"] if LEADER.search(line))
        # Pages of leaders (reminders, lists of parts affected) hold no documents from 1972 on; before then the contents
        # box shares the masthead page with documents.
        listing = year >= 1972 and not page["own"] and leaders >= min(20, max(8, 0.25 * len(page["lines"])))
        page["matter"] = bool(MATTER.search(squash(page["head"]))) or listing or (
            offset is not None and page["number"] is None and bool(re.search(r"^[ivxlcI1l]{1,5}$|\b[IVXL]{1,5}\b", page["head"])))
    return read

# ---------------------------------------------------------------- telling documents about Indian affairs

OFFICES = re.compile(
    r"officeofindianaffairs|bureauofindianaffairs|commissionerofindianaffairs|"
    r"assistantsecretaryindianaffairs|deputyassistantsecretaryindianaffairs|indianhealthservice|divisionofindianhealth|"
    r"indianclaimscommission|indianartsandcraftsboard|navajoandhopiindianrelocation|officeofindianeducation|"
    r"administrationfornativeamericans|nationalindiangamingcommission|indianhealthfacilities|title25indians|"
    r"chapteribureauofindianaffairs|chapteriofficeofindianaffairs|25cfr")
# "Indian" as in Native nations, not Indiana, Indian Head, the Indian Ocean or the West Indies.
NOT_NATIVE = re.compile(r"indiana|indianhead|indianocean|westindian|eastindian|indianapolis|indianola|indiantown|indianriver|"
                        r"indianrupee|indiangovernmentofindia|indianfood|indianjute|indianmills|indianpoint|indiansummer|indianink|indiancreekcoal")
TERMS = re.compile(r"indians?|tribes?|tribal|alaskanatives?|nativeamericans?|rancheria|eskimos?|aleuts?(?!ian)")
HEADING = re.compile(r"\b(indians?|tribes?|tribal|alaska natives?|native americans?|rancheria|pueblos? of|eskimos?)\b", re.I)
# A contents or index line: dotted or ruled leaders, then a page number.
LEADER = re.compile(r"(\.\s?){4,}\s*\d|_{4,}\s*\d|(-\s?){5,}\s*\d")
TRAILING_NUMBER = re.compile(r"[.\s_-]{2,}\d{1,5}\s*$|\s\d{3,5}\s*$")


def native_terms(text: str) -> int:
    """How many times the text names Indians, tribes, Alaska Natives or Native Americans."""
    words = squash(text)
    count = len(TERMS.findall(words))
    count -= len(NOT_NATIVE.findall(words))
    # "tribute" and "distribute" hold "trib" but not "tribe"; "attribute" neither. Count only whole spellings in the letters.
    return max(0, count)


def heading_of(lines: list[str]) -> list[str]:
    """The document's opening lines, up to its first sentence of text, AGENCY line or date line."""
    head = []
    for line in lines[:30]:
        stripped = line.strip()
        if not stripped or (not head and (re.match(r"^bi\w{2,3}ngcode", squash(stripped)) or len(TIME.findall(squash(stripped))) and len(stripped) < 25)):
            continue  # the billing code and the end of the filing line above, printed before the document
        if re.match(r"^(agency|action|summary)$", squash(stripped.split(":")[0])) and ":" in stripped or (len(head) >= 3 and re.search(r"[a-z]{3,}\.\s*$", stripped) and len(stripped) > 45):
            break
        head.append(stripped)
        if len(head) >= 14:
            break
    return head


def classify(lines: list[str]) -> tuple[str, str, int]:
    """("office" | "subject" | "mention" | "", why, count of Native terms)."""
    head = heading_of(lines)
    opening = squash(" ".join(head))
    count = native_terms(" ".join(lines))
    office = OFFICES.search(squash(" ".join(head[:8])))
    if office:
        return "office", office.group(0), count
    named = [h for h in head if HEADING.search(h) and not NOT_NATIVE.search(squash(h))]
    if named:
        return "subject", "heading: " + named[0][:80], count
    words = max(1, len(" ".join(lines).split()))
    if count >= 10 or (count >= 3 and count * 1000 / words >= 0.5):
        return "subject", f"names Indians or tribes {count} times", count
    if count >= 1:
        return "mention", f"names Indians or tribes {count} times", count
    return "", "", count


def genre_of(head: str) -> str:
    words = squash(head)
    for needle, name in (("proposedrule", "Proposed rule"), ("rulesandregulations", "Rule"), ("notices", "Notice"),
                         ("presidentialdocuments", "Presidential document"), ("sunshineact", "Sunshine Act meeting")):
        if needle in words:
            return name
    return ""


def filing_line(lines: list[str], i: int, year: int) -> tuple[str, int] | None:
    """The document number a filing line gives ("" when the scan lost it) and the line's last line; None for any other line."""
    line, following = lines[i], lines[i + 1] if i + 1 < len(lines) else ""
    timed = len(following) < 26 and bool(TIME.match(squash(following)) or CLOCK.match(following.strip()))
    end = i + 1 if timed else i
    match = FILED.search(line)
    # The filing word, or a bracketed line: "In F.R. Doc. 68-5171 appearing at page ..." in a correction is not a filing line.
    if match and (match.group(5) or (match.group(1) and re.match(r"^\W{0,3}[\[(|{]", line))):
        prefix = int(match.group(2) + match.group(3))
        number = re.sub(r"[lI]", "1", re.sub(r"\s", "", match.group(4))).replace("O", "0")
        if prefix not in (year % 100, (year - 1) % 100) and match.group(5):
            prefix = year % 100  # the year misread ("87-1340" in a 1937 issue): the filing word confirms the line
        if prefix in (year % 100, (year - 1) % 100) and number.isdigit():
            return f"{prefix:02d}-{int(number)}", end
    match = LOOSE_FILED.search(line)
    if match and match.start() <= 6:
        next_word = FILED_WORD.match(following.strip())
        if FILED_WORD.search(line[match.end():]) or next_word or timed or re.match(r"^\W{0,2}[\[(|{I]", line):
            if next_word and not timed:
                end = i + 2 if i + 2 < len(lines) and CLOCK.match(lines[i + 2].strip()) else i + 1
            prefix = int(match.group(1) + match.group(2))
            number = re.sub(r"\D", "", re.sub(r"[lI]", "1", match.group(3).replace("O", "0")))
            return f"{prefix if prefix in (year % 100, (year - 1) % 100) else year % 100:02d}-{int(number)}" if number else "", end
    if FILED_DAY.search(line) and len(line) < 70 and (timed or re.search(r"[ap]\W{0,3}m\W{0,4}$", line)):
        return "", end
    return None


def documents(read: list[dict], year: int) -> list[dict]:
    """The issue's documents: each one's filing line, pdf pages, printed pages and lines."""
    found, lines, places = [], [], []
    # From about 1972 an issue opens with a cover of highlights and pages of contents and reminders before the first
    # document: start at the first page with a running head of its own, after the section's opening note.
    opening = 0
    first_body = next((i for i, page in enumerate(read) if not page["matter"] and (page["own"] or genre_of(page["head"]))), 0)
    front = read[:first_body]
    if (front and len(front[0]["lines"]) < 80 and not any(FILED.search(line) for page in front for line in page["lines"])
            and any(re.search(r"highlights|contents|reminders|justreleased", squash(" ".join(page["lines"][:60]))) for page in front)):
        opening = first_body
    for index, page in enumerate(read):
        if page["matter"] or index < opening:
            continue
        page_lines = page["lines"]
        if index == opening and opening:
            note = next((k for k, line in enumerate(page_lines[:40]) if "thissectionofthefederalregistercontains" in squash(" ".join(page_lines[k:k + 2]))), None)
            if note is not None:
                ends = next((k for k in range(note, min(len(page_lines), note + 12)) if re.search(r"(issue|sale|week|order|month)s?\.\s*$", page_lines[k])), note + 3)
                page_lines = page_lines[ends + 1:]
        for line in page_lines:
            lines.append(line)
            places.append(index)
    start = 0
    seen = set()
    i = 0
    while i < len(lines):
        filing = filing_line(lines, i, year)
        if not filing:
            i += 1
            continue
        document, end = filing
        body = lines[start:i]
        if found == [] and not opening:
            # The issue's first document follows the masthead and contents: drop their short lines ending in page numbers.
            while body and (TRAILING_NUMBER.search(body[0]) or len(body[0]) < 4):
                body.pop(0)
            near = sum(1 for k in range(start, i) if places[k] <= places[start] + 1)  # the masthead pages only
            listed = [k for k, line in enumerate(body[:min(near, int(len(body) * 0.6))]) if TRAILING_NUMBER.search(line)]
            if len(listed) >= 5:
                body = body[listed[-1] + 1:]
        filed_text = " ".join(lines[i:end + 1])
        first_page, last_page = places[start] if start < len(places) else places[i], places[end]
        if body:
            first_line = lines[start:i].index(body[0]) + start if body[0] in lines[start:i] else start
            first_page = places[first_line]
        document = document or f"page-{read[first_page]['number'] or first_page + 1}"  # named by its page, as a lost filing line is
        same = sum(1 for other in seen if other == document or other.startswith(document + "-again"))
        document += "-again" + (str(same) if same > 1 else "") if same else ""
        record = {
            "document": document,
            "filed": filed_text.strip()[:160],
            "pdf_pages": [first_page + 1, last_page + 1],
            "page": read[first_page]["number"],
            "end_page": read[last_page]["number"],
            "genre": genre_of(read[first_page]["head"]) or genre_of(read[max(0, first_page - 1)]["head"]),
            "lines": body + lines[i:end + 1],
        }
        seen.add(document)
        found.append(record)
        start = end + 1
        i = end + 1
    # A long run of text after the last filing line is a document whose filing line the scan lost (reader aids are left out above).
    if len(lines) - start > 40:
        page = read[places[start]]["number"]
        name = f"page-{page or places[start] + 1}"
        found.append({"document": name + "-again" * (name in seen), "filed": "", "pdf_pages": [places[start] + 1, places[-1] + 1],
                      "page": page, "end_page": read[places[-1]]["number"], "lines": lines[start:],
                      "genre": genre_of(read[places[start]]["head"])})
    return found


def cut_issue(package: str, pdf: Path, out: Path, stored: set[str] | None = None) -> dict:
    """Read one issue, keep its Indian affairs documents (pages + text), and say what was found. `stored` names the issue's
    documents that already have a file: they give their text alone, as does a long document that names Indians or tribes
    only three to nine times."""
    from pypdf import PdfReader, PdfWriter

    year = int(package[3:7])
    read = read_issue(pdf, year)
    reader = None
    results = []
    for document in documents(read, year):
        tier, why, count = classify(document["lines"])
        entry = {key: document[key] for key in ("document", "filed", "pdf_pages", "page", "end_page", "genre")}
        entry.update({"tier": tier, "why": why, "native_terms": count, "heading": heading_of(document["lines"])})
        again = stored is not None
        name = f"{package}__{document['document']}" if again else document["document"]
        if tier in ("office", "subject") or (again and tier == "mention" and count >= 3):
            (out / "text").mkdir(parents=True, exist_ok=True)
            (out / "text" / f"{name}.txt").write_text("\n".join(document["lines"]) + "\n", encoding="utf-8")
        if tier in ("office", "subject") and not (again and document["document"] in stored):
            reader = reader or PdfReader(str(pdf))
            writer = PdfWriter()
            for number in range(document["pdf_pages"][0], document["pdf_pages"][1] + 1):
                writer.add_page(reader.pages[number - 1])
            (out / "pdf").mkdir(parents=True, exist_ok=True)
            with (out / "pdf" / f"{name}.pdf").open("wb") as handle:
                writer.write(handle)
        results.append(entry)
    return {"package": package, "pages": len(read), "numbered_pages": sum(1 for p in read if p["number"]),
            "matter_pages": sum(1 for p in read if p["matter"]), "documents": results}

# ---------------------------------------------------------------- steps


def read_manifest() -> list[dict]:
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_manifest(rows: list[dict]) -> None:
    rows = sorted(rows, key=lambda row: row["id"])
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def search(query: str) -> list[dict]:
    key = os.environ["DATA_GOV_API_KEY"]
    results, mark = [], "*"
    while True:
        body = json.dumps({"query": query, "pageSize": 1000, "offsetMark": mark}).encode()
        for wait in (5, 15, 30, 60, 120, 240, 0):
            try:
                request = urllib.request.Request(SEARCH + key, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=180) as response:
                    page = json.load(response)
                break
            except urllib.error.HTTPError as error:
                if error.code != 429 or not wait:
                    raise
                time.sleep(wait)
        results += page.get("results", [])
        if not page.get("results") or page.get("offsetMark") in (None, mark):
            return results
        mark = page["offsetMark"]


def plan(args) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    old = {row["id"]: row for row in read_manifest()} if MANIFEST.exists() else {}
    rows = {}
    for group, query in QUERIES.items():
        for item in search(query):
            package = item["packageId"]
            rows.setdefault(package, old.get(package) or {
                "id": package, "url": ISSUE_PDF.format(package), "expected_bytes": "", "status": "todo", "http_status": "",
                "bytes": "", "sha256": "", "r2_key": "", "fetched": "", "note": f"search: {group}"})
    write_manifest(list(rows.values()))
    print(f"{len(rows)} issues in {MANIFEST.relative_to(ROOT)}")


def download(url: str, target: Path) -> tuple[int, str]:
    """Fetch with backoff; give the HTTP status and a problem, if any."""
    status, problem = 0, ""
    for wait in (2, 4, 8, 16, 60, 0):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=600) as response, target.open("wb") as handle:
                status = response.status
                while chunk := response.read(1 << 20):
                    handle.write(chunk)
            with target.open("rb") as handle:
                if handle.read(5) != b"%PDF-":
                    return status, "not a PDF"
            return status, ""
        except urllib.error.HTTPError as error:
            status, problem = error.code, f"HTTP {error.code}"
            if error.code in (401, 403, 404, 410):
                return status, problem
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
            problem = f"network: {error}"[:120]
        if wait:
            time.sleep(wait)
    return status, problem


def stored_documents() -> dict[str, set[str]]:
    """The documents of each issue that already have a stored file, from the capture index."""
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import capture_index  # noqa: E402

    stored = collections.defaultdict(set)
    for row in capture_index.read_rows():
        key = re.match(r"federal-register/\d{4}/(.+)\.pdf$", row["key"])
        issue = re.search(r"\b(FR-\d{4}-\d\d-\d\d(?:-\w+)?)\b", row["obtained"])
        if key and issue:
            stored[issue.group(1)].add(re.sub(r"-\d{4}-\d\d-\d\d(-\d+)?$", "", key.group(1)))
    return stored


def cut(args) -> None:
    out = Path(args.out)
    (out / "issues").mkdir(parents=True, exist_ok=True)
    if args.issues:
        packages = args.issues
    else:
        rows = [row for row in read_manifest() if row["status"] in (("done",) if args.again else ("todo", "failed"))]
        packages = [row["id"] for index, row in enumerate(rows) if index % args.shards == args.shard]
    stored = stored_documents() if args.again else {}
    scratch = out / "scratch"
    scratch.mkdir(exist_ok=True)
    for package in packages:
        done = out / "issues" / f"{package}.json"
        if done.exists():
            continue
        pdf = scratch / f"{package}.pdf"
        began = time.time()
        status, problem = download(ISSUE_PDF.format(package), pdf)
        summary = {"package": package, "http_status": status, "fetched": dt.date.today().isoformat()}
        if problem:
            summary.update({"status": "refused" if status in (401, 403) else "missing" if status in (404, 410) or problem == "not a PDF" else "failed",
                            "note": problem})
        else:
            digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
            summary.update({"status": "done", "bytes": pdf.stat().st_size, "sha256": digest})
            try:
                summary.update(cut_issue(package, pdf, out, stored.get(package, set()) if args.again else None))
            except Exception as error:  # one unreadable issue must not stop the shard; the results file says why
                summary.update({"status": "failed", "note": f"could not read the issue: {type(error).__name__}: {error}"[:200]})
        pdf.unlink(missing_ok=True)
        done.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        kept = sum(1 for d in summary.get("documents", []) if d["tier"] in ("office", "subject"))
        print(f"{package}: {summary['status']} {summary.get('note', '')} {len(summary.get('documents', []))} documents, "
              f"{kept} kept, {time.time() - began:.0f} s", flush=True)


# ---------------------------------------------------------------- storing and records

SESSION = "2026-12-13-federal-register-1936-1993"
SCRIPT = "scripts/law/federal_register_issues.py"
SOURCES = ROOT / "content/sources"
MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
RIGHTS = {"status": "no-permission-needed", "basis": "us-government-work",
          "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).",
          "redistribution": True}
GENRES = {"Rule": "Rule", "Proposed rule": "Proposed Rule", "Notice": "Notice", "Presidential document": "Presidential Document",
          "Sunshine Act meeting": "Notice"}
# Heading lines that name the agency, the Code part, an order number, a date or the issue's part, not the subject.
NOT_TITLE = re.compile(r"^(department|title\d|chapter[ivx\d]|subchapter|part[ivx]+$|\d+cfr|billingcode|agency|action|"
                       r"monday|tuesday|wednesday|thursday|friday|saturday|federalregister|rulesandregulations|notices|proposedrule)")
OFFICE_LINE = re.compile(r"^(officeof|bureauof|indianaffairs|indianhealth|commissionerof|assistantsecretary|publichealthservice|"
                         r"healthservicesadministration|nationalindiangaming|indianclaims|indianartsandcrafts)")
DATE_LINE = re.compile(r"^(jan|feb|mar|apr|may|june|july|aug|sept|oct|nov|dec)[a-z]*\d{1,2}\d{4}$")
AUTHORS = [
    (r"officeofindianaffairs|indianaffairsoffice", "U.S. Department of the Interior, Office of Indian Affairs"),
    (r"bureauofindianaffairs|indianaffairsbureau|assistantsecretaryindianaffairs|commissionerofindianaffairs|title25indians",
     "U.S. Department of the Interior, Bureau of Indian Affairs"),
    (r"indianhealthservice|divisionofindianhealth|indianhealthfacilities", "Indian Health Service"),
    (r"indianclaimscommission", "Indian Claims Commission"),
    (r"indianartsandcraftsboard", "U.S. Department of the Interior, Indian Arts and Crafts Board"),
    (r"navajoandhopiindianrelocation", "Navajo and Hopi Indian Relocation Commission"),
    (r"officeofindianeducation", "Office of Indian Education"),
    (r"administrationfornativeamericans", "U.S. Department of Health and Human Services, Administration for Native Americans"),
    (r"nationalindiangamingcommission", "National Indian Gaming Commission"),
]


SHORT_WORDS = {"a", "an", "and", "as", "at", "by", "for", "i", "in", "is", "it", "of", "on", "or", "to", "the", "be", "no", "so", "we"}
SUB_AGENCY = re.compile(r"^(?:[A-Z][\w.,'&-]*\s+){0,6}(?:Administration|Service|Commission|Bureau|Office|Agency|Board|Corps|Survey|Council|Division)\.?$")


class Words:
    """Word frequencies from the documents' own text, to put spaces back into letter-spaced headings whose word
    breaks the scan lost ("G o v e r n in g t h e" -> "Governing the"), as the shortest-cost split into known words."""

    def __init__(self, texts: list[Path] | None = None) -> None:
        counts = collections.Counter()
        for path in texts or []:
            counts.update(word.lower() for word in re.findall(r"[A-Za-z]{2,}", path.read_text(encoding="utf-8", errors="replace")))
        counts.update({"a": 1000, "i": 10})
        ranked = [word for word, count in counts.most_common() if count >= 3]
        import math
        self.cost = {word: math.log((rank + 1) * math.log(len(ranked) + 2)) for rank, word in enumerate(ranked)}
        self.longest = max((len(w) for w in self.cost), default=1)

    def split(self, letters: str) -> list[str]:
        lower = letters.lower()
        best = [(0.0, 0)]
        for end in range(1, len(lower) + 1):
            choices = []
            for start in range(max(0, end - self.longest), end):
                word = lower[start:end]
                cost = self.cost.get(word, 9e9 if len(word) > 1 else 30.0)
                choices.append((best[start][0] + cost, end - start))
            best.append(min(choices))
        words, end = [], len(lower)
        while end > 0:
            size = best[end][1]
            words.append(letters[end - size:end])
            end -= size
        return list(reversed(words))


WORDS = Words()


def mend(text: str, words: Words | None = None) -> str:
    """Undo the scans' letter spacing: runs of one- and two-letter pieces are joined and split again into words."""
    words = words or WORDS
    tokens, out, run = text.split(), [], []

    def flush():
        if len(run) >= 3 and words.cost:
            pieces = words.split("".join(run))
            out.append(" ".join(pieces))
        elif len(run) >= 3:
            out.append(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", "".join(run)))
        else:
            out.extend(run)
        run.clear()

    for token in tokens:
        if len(token) <= 2 and token.isalpha():
            run.append(token)
        else:
            flush()
            out.append(token)
    flush()
    text = " ".join(out)
    # A capital left alone before the rest of its word: "F lorence" -> "Florence" (not "A new").
    return re.sub(r"\b([B-HJ-Z]) ([a-z]{2,})\b", r"\1\2", text)


def tidy(text: str) -> str:
    text = re.sub(r"(\w)[\u00ad-]\s+(?=[a-z])", r"\1", text)  # words broken across lines
    text = re.sub(r"\s+", " ", mend(text)).strip(" .;:,")
    return text


JUNK_LINE = re.compile(r"^\W*\d{1,2},\s*[1lJI]\s*9\s*\d\s*\d\W*$|\bC\s?[O0Q]\s?[O0DQ]\s?[EfF]?\w?\s+[\dA-Z]{1,4}\s?\d{2,3}\s*-\s*\d|"
                       r"^\W*B\W?[IiLl1!tH]\W?[LlI1U]{1,2}\W?\w{0,2}\W?[NG]\w{0,2}\s+C|^\W*REM\s?INDERS")


def title_of(heading: list[str]) -> str:
    """The subject lines of the heading, without the agency, Code part, order number and date lines."""
    kept, skipped_last, in_note = [], "", False
    for line in heading:
        line = line.strip()
        letters = squash(line)
        if letters.startswith("thissectionofthefederal") or in_note:
            in_note = not re.search(r"\.\s*$", line)  # the section's opening note, up to its last sentence
            continue
        if JUNK_LINE.search(line) or ("federalregister" in letters and "vol" in letters) or (letters.startswith("register") and "vol" in letters):
            continue  # a running head, the date line under it, or a billing code the scan misread
        if re.match(r"^(agency|action|summary|crossreference)", letters) or (kept and DATE_LINE.match(letters)):
            break
        continuation = skipped_last and (re.search(r"(\b(and|of|the|for|on)|[\u00ad-])\s*$", skipped_last, re.I) or line[:1].islower()
                                         or (len(line.split()) <= 3 and ("departmentof" in squash(skipped_last) or OFFICE_LINE.match(squash(skipped_last))
                                                                         or NOT_TITLE.match(squash(skipped_last)))))
        agency = ("departmentof" in letters or OFFICE_LINE.match(letters) or NOT_TITLE.match(letters) or DATE_LINE.match(letters)
                  or line.startswith(("[", "(")) or re.search(r"[ap]\s*\.?\s*m\s*\.?\s*[\]}]", line) or len(letters) < 3
                  or (not kept and SUB_AGENCY.match(tidy(line))))
        if not kept and (agency or continuation):
            skipped_last = f"{skipped_last} {line}" if continuation else line
            continue
        if kept and (NOT_TITLE.match(letters) or line.startswith("[")):
            continue
        if kept and (re.match(r"^(These|This|The|On|In|Pursuant|By|Notice is|Under|Effective|Section|Sec\.)\b", line) or line.endswith("\u00ad")):
            break  # the first sentence of the document's text
        kept.append(line)
        skipped_last = ""
        if len(kept) >= 5:
            break
    title = tidy(" ".join(kept))
    return title[:300] if title else ""


def author_of(heading: list[str]) -> str:
    """An Indian affairs office named in the heading, else the department that heads it."""
    words = squash(" ".join(heading[:8]))
    for pattern, name in AUTHORS:
        if re.search(pattern, words):
            return name
    for index, line in enumerate(heading[:6]):
        found = re.search(r"department\s+of\s+(.*)$", line, re.I)
        if found:
            rest = found.group(1)
            if re.search(r"(\b(and|of|the)|[\u00ad-])\s*$", rest, re.I) and index + 1 < len(heading):
                rest += " " + heading[index + 1]
            rest = tidy(rest)
            name = " ".join(word if word.lower() not in {"and", "of", "the"} else word.lower() for word in rest.title().split())
            return f"U.S. Department of {name}" if name else ""
    return ""


def kept_documents(results: Path) -> list[dict]:
    """Every kept document in the downloaded results, with its issue."""
    found = []
    for path in sorted(results.rglob("issues/*.json")):
        issue = json.loads(path.read_text(encoding="utf-8"))
        for document in issue.get("documents", []):
            if document["tier"] in ("office", "subject"):
                document = dict(document, package=issue["package"], folder=str(path.parent.parent), id=document.get("id", document["document"]))
                found.append(document)
    # Record keys follow the 1994+ scheme (federal-register-<document number>). A piece with no filing line, and a number
    # printed again in another year's issue, take the issue's year too, so no two records share a key.
    plain = collections.Counter(_plain_key(document) for document in found if gets_record(document))
    for document in found:
        year = document["package"][3:7]
        if document["id"].startswith("page-") or (plain[_plain_key(document)] > 1 and not document["id"].startswith(year[2:] + "-")):
            document["record"] = f"federal-register-{year}-" + _plain_key(document).removeprefix("federal-register-")
    return found


def _plain_key(document: dict) -> str:
    return "federal-register-" + re.sub(r"[^a-z0-9]+", "-", document["id"].lower()).strip("-")


def record_key(document: dict) -> str:
    return document.get("record") or _plain_key(document)


def file(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402

    results = Path(args.results)
    rows = mirror_captures.load_index()
    filed = {row["key"] for row in rows}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    manifest = {row["id"]: row for row in read_manifest()}
    added = failed = 0
    for path in sorted(results.rglob("issues/*.json")):
        issue = json.loads(path.read_text(encoding="utf-8"))
        row = manifest.get(issue["package"])
        if row is not None:
            kept = [d for d in issue.get("documents", []) if d["tier"] in ("office", "subject")]
            row.update({"status": issue["status"], "http_status": str(issue.get("http_status") or ""), "bytes": str(issue.get("bytes") or ""),
                        "sha256": issue.get("sha256", ""), "fetched": issue.get("fetched", ""),
                        "note": issue.get("note") or f"{len(issue.get('documents', []))} documents read, {len(kept)} kept"})
    jobs = []
    for document in kept_documents(results):
        folder, number = Path(document["folder"]), document["id"]
        for suffix, media in ((".pdf", "application/pdf"), (".txt", "text/plain")):
            key = f"federal-register/{document['package'][3:7]}/{number}{suffix}"
            local = folder / ("pdf" if suffix == ".pdf" else "text") / f"{number}{suffix}"
            if key not in filed and local.exists():
                jobs.append((document, suffix, media, key, local))
                filed.add(key)

    def put(job):
        document, suffix, media, key, local = job
        digest = mirror_captures.sha256_of(local)
        sent = mirror_captures.store(s3, bucket, key, digest=digest, content_type=media + ("; charset=utf-8" if suffix == ".txt" else ""), path=local)
        return job, digest, sent

    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(args.streams) as pool:
        for (document, suffix, media, key, local), digest, sent in pool.map(put, jobs):
            if not sent:
                print("verification failed", key, file=sys.stderr)
                failed += 1
                continue
            first, last = document["pdf_pages"]
            title = title_of(document["heading"]) if not document["document"].startswith("page-") else ""
            title = title or "Federal Register document"
            obtained = (f"pages {first}-{last} of the issue {document['package']} downloaded from GovInfo, kept unchanged by {SCRIPT}" if suffix == ".pdf"
                        else f"text layer of pages {first}-{last} of the issue {document['package']}, read column by column by {SCRIPT}")
            rows.append(mirror_captures.index_row(
                key=key, size=local.stat().st_size, digest=digest, media=media, topic="federal-register",
                title=title + (" (text from the scan)" if suffix == ".txt" else ""), nations="", obtained=obtained,
                links=[ISSUE_PDF.format(document["package"])], record=record_key(document), redistribution="yes",
                rights="United States government work (17 U.S.C. § 105).", existing_keys=filed))
            added += 1
    # Page counts for the statistics come from the local copies, linked under their bucket keys, not from the bucket.
    import tempfile
    with tempfile.TemporaryDirectory() as links:
        for document, suffix, media, key, local in jobs:
            if suffix == ".pdf":
                target = Path(links) / key
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(local.resolve())
        sys.path.insert(0, str(ROOT / "scripts/library"))
        import count_pages  # noqa: E402
        ours = [row for row in rows if row["key"] in {job[3] for job in jobs}]
        # Only this run's files: the shared counter would also fetch every other uncounted file from the bucket.
        mirror_captures.count_new_pages = lambda _rows: count_pages.count_new(ours, [Path(links)])
        mirror_captures.write_index(rows)
    write_manifest(list(manifest.values()))
    print(f"filed {added} files; {failed} failed")


def long_date(year: int, month: int, day: int) -> str:
    return f"{MONTHS[month - 1]} {day}, {year}"


def records(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/law"))
    import federal_register_documents as later  # noqa: E402
    from federal_register_readings import readings  # noqa: E402
    from nation_names import NationNames  # noqa: E402

    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402

    read_whole = readings()  # their titles come from a reading of the whole document, not from the rules here
    index = mirror_captures.load_index()
    stored = {row["key"]: row for row in index if re.match(r"federal-register/\d{4}/", row["key"])}
    existing = later.existing_records()
    names = NationNames()
    global WORDS
    WORDS = Words(sorted(Path(args.results).rglob("text/*.txt")))
    written = skipped = 0
    candidates = []
    kept = kept_documents(Path(args.results))
    older = earlier_records()
    # Records cut from one issue share the issue's link; each names the later ones, so the link check knows they differ.
    same_issue = collections.defaultdict(list)
    for document in kept:
        if gets_record(document) and not (number_of(document) in existing and existing[number_of(document)] != record_key(document)):
            match = same_as_earlier(document, older)
            if match:
                existing[number_of(document)] = match
            else:
                same_issue[document["package"]].append(record_key(document))
    for document in kept:
        key = record_key(document)
        if not gets_record(document):
            candidates.append(document)
            continue
        if number_of(document) in existing and existing[number_of(document)] != key:
            for suffix in (".pdf", ".txt"):
                row = stored.get(f"federal-register/{document['package'][3:7]}/{document['id']}{suffix}")
                if row:
                    row.update({"records": existing[number_of(document)], "record_kinds": "source", "orphan": "no"})
            skipped += 1
            continue  # a record that already covers the document (a recognition list, say) keeps it
        path = SOURCES / "f" / f"{key}.yaml"
        if path.exists() and (SESSION not in path.read_text(encoding="utf-8")
                              or f"{document['package'][3:7]}/{document['id']}" in read_whole):
            skipped += 1
            continue
        year, month, day = (int(part) for part in document["package"][3:].split("-"))
        volume = year - 1935
        text_path = Path(document["folder"]) / "text" / f"{document['id']}.txt"
        text = text_path.read_text(encoding="utf-8") if text_path.exists() else ""
        found_heading = not document["document"].startswith("page-")
        title = (title_of(document["heading"]) if found_heading else "") or "Federal Register document (heading not read from the scan)"
        author = author_of(document["heading"]) if found_heading else ""
        link = ISSUE_PDF.format(document["package"])
        page = document.get("page")
        citation = {"type": "legislation", "title": title, "container-title": "Federal Register", "container-title-short": "Fed. Reg.",
                    "volume": str(volume)}
        if page:
            end = document.get("end_page")
            citation["page"] = f"{page}-{end}" if end and end != page else str(page)
        if author:
            citation["author"] = [{"literal": author}]
        if not document["document"].startswith("page-"):
            citation["number"] = f"FR Doc. {number_of(document)}"
        if document.get("genre") in GENRES:
            citation["genre"] = GENRES[document["genre"]]
        citation.update({"URL": link, "issued": {"date-parts": [[year, month, day]]}, "accessed": {"date-parts": [[2026, 12, 13]]}})
        where = f"{volume} Fed. Reg. {page:,}" if page and page >= 10000 else f"{volume} Fed. Reg. {page}" if page else f"{volume} Fed. Reg."
        why = {"office": "issued by an Indian affairs office or amending 25 C.F.R.", "subject": "about Indians or tribes"}[document["tier"]]
        notes = (f"Indigo Book citation: {title}, {where} ({long_date(year, month, day)}). "
                 f"Cut from the day's issue on GovInfo ({document['package']}, pages {document['pdf_pages'][0]}-{document['pdf_pages'][1]} of the scan), "
                 f"kept because it is {why} ({document['why']}). Title, author, kind and page read from the scan's text by {SCRIPT}; "
                 "the scan's text has reading errors, and the title, page and kind have not been checked by a person (Unverified).")
        record = {"key": key, "kind": "federal-register-notice", "citation": citation, "original_link": link, "retrieved": "2026-12-13"}
        later_ones = sorted(other for other in same_issue[document["package"]] if other > key)
        later_ones += sorted(earlier["key"] for earlier in older.get(document["package"], []))
        if later_ones:
            record["shares_link_with"] = later_ones
        storage_key = f"federal-register/{year}/{document['id']}"
        if storage_key + ".pdf" in stored:
            row = stored[storage_key + ".pdf"]
            record["file"] = {"storage_key": row["key"], "checksum": row["sha256"], "media_type": row["media_type"], "bytes": int(row["bytes"])}
        for suffix in (".pdf", ".txt"):  # the stored files name the record (its key may differ from the one they were filed under)
            if storage_key + suffix in stored:
                stored[storage_key + suffix].update({"records": key, "record_kinds": "source", "orphan": "no"})
        record["rights"] = RIGHTS
        record["jurisdictions"] = [{"level": "federal"}]
        nations = names.find(f"{title}. {text[:4000]}")
        if nations:
            record["tribes"] = nations
        record.update({"access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION], "notes": notes,
                       "review": {"status": "unverified", "by": SCRIPT, "date": "2026-12-13",
                                  "checks": [{"check": "citation", "result": "missing",
                                              "detail": f"Read from the scanned issue {document['package']} by script; not compared with the printed page"}]}})
        path.write_text(later.dump(record), encoding="utf-8")
        written += 1
    mirror_captures.count_new_pages = lambda _rows: None  # nothing new to count
    mirror_captures.write_index(index)
    print(f"wrote {written} records; {skipped} documents already had a record; {len(candidates)} stored without a record")
    list_candidates(Path(args.results), candidates)


def earlier_records() -> dict[str, list[dict]]:
    """Records another session made from a 1936-1993 issue (a retrocession notice, a recognition list), by issue."""
    import yaml  # noqa: PLC0415
    found = collections.defaultdict(list)
    for path in sorted(SOURCES.rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        link = re.search(r"^original_link: https://www\.govinfo\.gov/content/pkg/(FR-19\d\d-\d\d-\d\d)/pdf/\1\.pdf$", text, re.M)
        if not link or SESSION in text:
            continue
        record = yaml.safe_load(text)
        page = str((record.get("citation") or {}).get("page") or "").split("-")[0]
        found[link.group(1)].append({"key": record["key"], "page": int(page) if page.isdigit() else None,
                                     "title": (record.get("citation") or {}).get("title", "")})
    return found


def same_as_earlier(document: dict, older: dict[str, list[dict]]) -> str:
    """The key of an earlier record of the same document: same issue, its page inside the document, and a like title."""
    def words(text: str) -> set[str]:
        return {word for word in re.findall(r"[a-z]{4,}", text.lower())}
    first, last = document.get("page"), document.get("end_page") or document.get("page")
    heading = words(" ".join(document["heading"][:8]))
    for earlier in older.get(document["package"], []):
        if not (first and earlier["page"] and first <= earlier["page"] <= last):
            continue
        title = words(earlier["title"])
        if title and len(title & heading) >= 0.5 * len(title):
            return earlier["key"]
    return ""


def number_of(document: dict) -> str:
    """The FR Doc. number as printed (a second filing line with the same number in one issue was read as "-again")."""
    return document["document"].removesuffix("-again")


def repair(args) -> None:
    """Give every kept document its own key. A document number read twice (a filing line repeated in one issue, a
    document printed again in a later issue, or a misread digit) and the pieces with no filing line ("page-N") shared one
    key, so only one of them was stored. The one the capture index already describes keeps the key; each other one gets
    "-<issue date>" (and "-2", "-3" within one issue), is cut again from its issue and is filed by the next `file`."""
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402

    results = Path(args.results)
    index = mirror_captures.load_index()
    by_key = {row["key"]: row for row in index}
    issues = {path: json.loads(path.read_text(encoding="utf-8")) for path in sorted(results.rglob("issues/*.json"))}
    groups = collections.defaultdict(list)
    for path, issue in issues.items():
        for document in issue.get("documents", []):
            if document["tier"] in ("office", "subject"):
                groups[(issue["package"][3:7], document["document"])].append((path, issue, document))
    recut = collections.defaultdict(list)
    fixed = 0
    for (year, number), found in groups.items():
        if len(found) == 1:
            continue
        row = by_key.get(f"federal-register/{year}/{number}.pdf")
        described = re.search(r"issue (FR-\d{4}-\d{2}-\d{2})", row["obtained"]).group(1) if row else None
        mine = [item for item in found if item[1]["package"] == described]
        # One folder held one file per number, so a number read twice in one shard kept the last piece's pages.
        folder = mine[0][0].parent if mine else None
        same_folder = [item for item in found if item[0].parent == folder]
        bound = same_folder[-1] if same_folder else None
        if bound is not None and row is not None and bound is not mine[0] and f"pages {bound[2]['pdf_pages'][0]}-{bound[2]['pdf_pages'][1]} of the issue {bound[1]['package']}" not in row["obtained"]:
            first, last = bound[2]["pdf_pages"]
            for suffix in (".pdf", ".txt"):
                stored = by_key.get(f"federal-register/{year}/{number}{suffix}")
                if stored:
                    stored["obtained"] = re.sub(r"pages \d+-\d+ of the issue FR-[\d-]+", f"pages {first}-{last} of the issue {bound[1]['package']}", stored["obtained"])
                    stored["link"] = ISSUE_PDF.format(bound[1]["package"])
                    title = (title_of(bound[2]["heading"]) if not number.startswith("page-") else "") or "Federal Register document"
                    stored["title"] = title + (" (text from the scan)" if suffix == ".txt" else "")
                    fixed += 1
        counts = collections.Counter()
        for item in found:
            if item is bound:
                continue
            path, issue, document = item
            counts[issue["package"]] += 1
            base = number_of(document) if not number.startswith("page-") else number
            document["id"] = f"{base}-{issue['package'][3:]}" + (f"-{counts[issue['package']]}" if counts[issue["package"]] > 1 else "")
            done = f"federal-register/{year}/{document['id']}.pdf" in by_key or (path.parent.parent / "pdf" / f"{document['id']}.pdf").exists()
            if not done:  # an earlier repair already cut or filed it
                recut[(path, issue["package"])].append(document)
    scratch = results / "scratch"
    scratch.mkdir(exist_ok=True)
    for (path, package), wanted in recut.items():
        pdf = scratch / f"{package}.pdf"
        if not pdf.exists():
            status, problem = download(ISSUE_PDF.format(package), pdf)
            if problem:
                sys.exit(f"{package}: {problem}")
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(str(pdf))
        read = read_issue(pdf, int(package[3:7]))
        pieces = {(d["document"], tuple(d["pdf_pages"])): d for d in documents(read, int(package[3:7]))}
        out = path.parent.parent
        for document in wanted:
            piece = pieces[(document["document"], tuple(document["pdf_pages"]))]
            writer = PdfWriter()
            for number in range(document["pdf_pages"][0], document["pdf_pages"][1] + 1):
                writer.add_page(reader.pages[number - 1])
            (out / "pdf").mkdir(exist_ok=True)
            with (out / "pdf" / f"{document['id']}.pdf").open("wb") as handle:
                writer.write(handle)
            (out / "text" / f"{document['id']}.txt").write_text("\n".join(piece["lines"]) + "\n", encoding="utf-8")
        pdf.unlink()
    for path, issue in issues.items():
        path.write_text(json.dumps(issue, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    mirror_captures.count_new_pages = lambda _rows: None
    mirror_captures.write_index(index)
    print(f"{sum(len(v) for v in recut.values())} documents given their own key and cut again from {len(recut)} issues; {fixed} index rows corrected")


def gets_record(document: dict) -> bool:
    """A record for a document an Indian affairs office issued, whose heading names Indians or tribes, or that names
    them ten times or more. One that names them three to nine times is stored but waits for a reading (candidates.csv)."""
    return document["tier"] == "office" or document["why"].startswith("heading") or document["native_terms"] >= 10


def list_candidates(results: Path, stored_only: list[dict]) -> None:
    """candidates.csv: the stored documents without a record, and the documents that name Indians or tribes once or
    twice (not stored), for a later reading. Their stored files lose the record key they were filed under."""
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402

    rows = []
    for path in sorted(results.rglob("issues/*.json")):
        issue = json.loads(path.read_text(encoding="utf-8"))
        for document in issue.get("documents", []):
            stored = document["tier"] in ("office", "subject")
            if document["tier"] == "mention" or (stored and not gets_record(document)):
                rows.append({"issue": issue["package"], "document": document.get("id", document["document"]), "pdf_pages": "-".join(map(str, document["pdf_pages"])),
                             "page": document.get("page") or "", "native_terms": document["native_terms"],
                             "stored": f"federal-register/{issue['package'][3:7]}/{document.get('id', document['document'])}.pdf" if stored else "",
                             "heading": " / ".join(document["heading"][:6])[:300]})
    with (FOLDER / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["issue", "document", "pdf_pages", "page", "native_terms", "stored", "heading"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: (row["issue"], row["document"])))
    unrecorded = {f"federal-register/{d['package'][3:7]}/{d['id']}{suffix}" for d in stored_only for suffix in (".pdf", ".txt")}
    index = mirror_captures.load_index()
    changed = 0
    for row in index:
        if row["key"] in unrecorded and row["records"]:
            row.update({"records": "", "record_kinds": "", "orphan": "yes"})
            changed += 1
    if changed:
        mirror_captures.count_new_pages = lambda _rows: None  # nothing new to count
        mirror_captures.write_index(index)
    print(f"candidates.csv: {len(rows)} documents; {changed} stored files no longer name a record")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    p = sub.add_parser("cut")
    p.add_argument("--out", required=True)
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--issues", nargs="*")
    p.add_argument("--again", action="store_true", help="read the issues already cut, writing pages only for documents with no stored file")
    for name in ("file", "records", "repair"):
        sub.add_parser(name).add_argument("--results", required=True, help="the folder the workflow artifacts were unpacked into")
    sub.choices["file"].add_argument("--streams", type=int, default=12, help="files sent to the bucket at once")
    args = parser.parse_args()
    {"plan": plan, "cut": cut, "file": file, "records": records, "repair": repair}[args.command](args)


if __name__ == "__main__":
    main()
