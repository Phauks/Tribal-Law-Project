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
bottom. Pages of contents, reader aids and lists of parts affected are left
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
           (run on GitHub by .github/workflows/federal-register-issues.yml).
  file     Store the kept documents from the downloaded results in the
           bucket under federal-register/<document number>.pdf and .txt, add
           them to the capture index and update the manifest.
  records  Write content/sources/f/federal-register-<document number>.yaml
           for each kept document.

Usage:
  python3 scripts/law/federal_register_issues.py plan
  python3 scripts/law/federal_register_issues.py cut --shard 0 --shards 40 --out DIR
  python3 scripts/law/federal_register_issues.py cut --issues FR-1965-06-10 --out DIR
  python3 scripts/law/federal_register_issues.py file --results DIR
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
FILED = re.compile(r"F\s*\.?\s*R\s*\.?\s*(?:(D\s*o\s*[ce]\s*[.,:;]?)\s*)?(\d)\s*(\d)\s*[-–—~]\s*([\dlIO](?:\s?[\dlIO]){0,5})(\s*[;,:.]?\s*[FP]\s*[iIlU1]\s*[lI1i]?\s*e\s*d)?", re.I)
TIME = re.compile(r"^\d{3,4}[ap]m")  # matched against a short line's letters and digits only: "8 :5 1 a .m .]"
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


def read_issue(pdf: Path) -> list[dict]:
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
        page["matter"] = bool(MATTER.search(squash(page["head"]))) or (
            offset is not None and page["number"] is None and bool(re.search(r"^[ivxlcI1l]{1,5}$|\b[IVXL]{1,5}\b", page["head"])))
    return read

# ---------------------------------------------------------------- telling documents about Indian affairs

OFFICES = re.compile(
    r"officeofindianaffairs|bureauofindianaffairs|indianaffairsbureau|indianaffairsoffice|commissionerofindianaffairs|"
    r"assistantsecretaryindianaffairs|deputyassistantsecretaryindianaffairs|indianhealthservice|divisionofindianhealth|"
    r"indianclaimscommission|indianartsandcraftsboard|navajoandhopiindianrelocation|officeofindianeducation|"
    r"administrationfornativeamericans|nationalindiangamingcommission|indianhealthfacilities|title25indians|"
    r"chapteribureauofindianaffairs|chapteriofficeofindianaffairs|25cfr")
# "Indian" as in Native nations, not Indiana, Indian Head, the Indian Ocean or the West Indies.
NOT_NATIVE = re.compile(r"indiana|indianhead|indianocean|westindian|eastindian|indianapolis|indianola|indiantown|indianriver|"
                        r"indianrupee|indiangovernmentofindia|indianfood|indianjute|indianmills")
TERMS = re.compile(r"indians?|tribes?|tribal|alaskanatives?|nativeamericans?|rancheria|eskimos?|aleuts?(?!ian)")
HEADING = re.compile(r"\b(indians?|tribes?|tribal|alaska natives?|native americans?|rancheria|pueblos? of|eskimos?)\b", re.I)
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
        if re.match(r"^(AGENCY|ACTION|SUMMARY)\s*:", stripped) or (len(head) >= 3 and re.search(r"[a-z]{3,}\.\s*$", stripped) and len(stripped) > 45):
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
    if count >= 3:
        return "subject", f"names Indians or tribes {count} times", count
    named_office = OFFICES.search(squash(" ".join(lines)))
    if named_office and named_office.group(0) != "25cfr":
        return "subject", "names " + named_office.group(0), count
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


def documents(read: list[dict], year: int) -> list[dict]:
    """The issue's documents: each one's filing line, pdf pages, printed pages and lines."""
    found, lines, places = [], [], []
    for index, page in enumerate(read):
        if page["matter"]:
            continue
        for line in page["lines"]:
            # A contents-like line (short, ending in a page number) at the top of the issue is not part of a document.
            lines.append(line)
            places.append(index)
    start = 0
    seen = set()
    i = 0
    while i < len(lines):
        match = FILED.search(lines[i])
        if not match:
            i += 1
            continue
        if not (match.group(1) or match.group(5)):
            i += 1
            continue
        prefix = int(match.group(2) + match.group(3))
        number = re.sub(r"[lI]", "1", re.sub(r"\s", "", match.group(4))).replace("O", "0")
        if prefix not in (year % 100, (year - 1) % 100) and match.group(5):
            prefix = year % 100  # the year misread ("87-1340" in a 1937 issue): the filing word confirms the line
        if prefix not in (year % 100, (year - 1) % 100) or not number.isdigit():
            i += 1
            continue
        end = i + 1 if i + 1 < len(lines) and len(lines[i + 1]) < 25 and TIME.match(squash(lines[i + 1])) else i
        body = lines[start:i]
        if found == []:
            # The issue's first document follows the masthead and contents: drop their short lines ending in page numbers.
            while body and (TRAILING_NUMBER.search(body[0]) or len(body[0]) < 4):
                body.pop(0)
            last = max((k for k, line in enumerate(body[:200]) if TRAILING_NUMBER.search(line)), default=-1)
            body = body[last + 1:] if last >= 0 and last < len(body) - 5 else body
        filed_text = " ".join(lines[i:end + 1])
        document = f"{prefix:02d}-{int(number)}"
        first_page, last_page = places[start] if start < len(places) else places[i], places[end]
        if body:
            first_line = lines[start:i].index(body[0]) + start if body[0] in lines[start:i] else start
            first_page = places[first_line]
        record = {
            "document": document if document not in seen else f"{document}-again",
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
        found.append({"document": f"page-{page or places[start] + 1}", "filed": "", "pdf_pages": [places[start] + 1, places[-1] + 1],
                      "page": page, "end_page": read[places[-1]]["number"], "lines": lines[start:],
                      "genre": genre_of(read[places[start]]["head"])})
    return found


def cut_issue(package: str, pdf: Path, out: Path) -> dict:
    """Read one issue, keep its Indian affairs documents (pages + text), and say what was found."""
    from pypdf import PdfReader, PdfWriter

    year = int(package[3:7])
    read = read_issue(pdf)
    reader = None
    results = []
    for document in documents(read, year):
        tier, why, count = classify(document["lines"])
        entry = {key: document[key] for key in ("document", "filed", "pdf_pages", "page", "end_page", "genre")}
        entry.update({"tier": tier, "why": why, "native_terms": count, "heading": heading_of(document["lines"])})
        if tier in ("office", "subject"):
            reader = reader or PdfReader(str(pdf))
            writer = PdfWriter()
            for number in range(document["pdf_pages"][0], document["pdf_pages"][1] + 1):
                writer.add_page(reader.pages[number - 1])
            (out / "pdf").mkdir(parents=True, exist_ok=True)
            (out / "text").mkdir(parents=True, exist_ok=True)
            with (out / "pdf" / f"{document['document']}.pdf").open("wb") as handle:
                writer.write(handle)
            (out / "text" / f"{document['document']}.txt").write_text("\n".join(document["lines"]) + "\n", encoding="utf-8")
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


def cut(args) -> None:
    out = Path(args.out)
    (out / "issues").mkdir(parents=True, exist_ok=True)
    if args.issues:
        packages = args.issues
    else:
        rows = [row for row in read_manifest() if row["status"] in ("todo", "failed")]
        packages = [row["id"] for index, row in enumerate(rows) if index % args.shards == args.shard]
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
                summary.update(cut_issue(package, pdf, out))
            except Exception as error:  # one unreadable issue must not stop the shard; the results file says why
                summary.update({"status": "failed", "note": f"could not read the issue: {type(error).__name__}: {error}"[:200]})
        pdf.unlink(missing_ok=True)
        done.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        kept = sum(1 for d in summary.get("documents", []) if d["tier"] in ("office", "subject"))
        print(f"{package}: {summary['status']} {summary.get('note', '')} {len(summary.get('documents', []))} documents, "
              f"{kept} kept, {time.time() - began:.0f} s", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    p = sub.add_parser("cut")
    p.add_argument("--out", required=True)
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--issues", nargs="*")
    args = parser.parse_args()
    {"plan": plan, "cut": cut}[args.command](args)


if __name__ == "__main__":
    main()
