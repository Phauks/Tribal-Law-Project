#!/usr/bin/env python3
"""Source records and stored copies for the oversight reports on Native
affairs: the Government Accountability Office's reports and testimony, and
the Inspectors General's reports on the Bureau of Indian Affairs, the Indian
Health Service, tribal grants and the other federal programs for Native
nations (corpus gap 19; Trevor approved collecting it on Dec. 13, 2026).

Where they come from, all by script (research/acquisition/playbook.md):

- GovInfo's GAO Reports collection (GAOREPORTS, about 16,600 products from
  1994 to 2008), through its search API and the free api.data.gov key in
  DATA_GOV_API_KEY. A product is a candidate when its title, or its text,
  holds a Native term or a nation's name; GovInfo's text of each candidate is
  read to decide.
- ERIC, the Education Department's library (api.ies.ed.gov/eric and
  files.eric.ed.gov), which keeps the full text of the Accountability
  Office's reports on education, Indian education among them, before and
  after 2008. gao.gov itself answers scripts with 403 (Dec. 13, 2026).
- The Interior Department's Inspector General (www.doioig.gov), whose
  robots.txt asks for 30 seconds between requests: its sitemap's report
  addresses that name Native people or a nation, and its report lists for the
  Bureau of Indian Affairs and the Special Trustee for American Indians.
- The Health and Human Services Inspector General (oig.hhs.gov): every report
  on the Indian Health Service, and the reports its search finds for tribal,
  tribe, Indian, Alaska Native and Native Hawaiian.
- The Justice Department's Inspector General (oig.justice.gov): its sitemap's
  report addresses that name Native people or a nation.
- The Treasury Inspector General (oig.treasury.gov): its report tables.

oversight.gov (every Inspector General's reports) and the Education
Department's Inspector General (oig.ed.gov) answer scripts with 406, so they
are not read.

A report is kept when its title names Native people or a nation (the tests of
scripts/law/congressional_documents.py), when the office filed it under the
Bureau of Indian Affairs, the Indian Health Service or the Special Trustee,
or, for an Accountability Office product whose title does not say, when its
GovInfo summary names Native people. Every candidate and the decision on it
is in research/reviews/2026-12-13-oversight-reports.csv.

Every report is a work of the United States government (17 U.S.C. § 105), so
the project keeps its PDF in the bucket under oversight-reports/<key>.pdf and
serves it. The download list is research/acquisition/oversight-reports/
manifest.csv (playbook section 2): the fetch step does only its todo and
failed rows and writes each row as it finishes, so a run that stops resumes.

Steps:
  accountability  Search GovInfo and read each candidate's text. Writes --work/accountability.json.
  education       Search ERIC for the Accountability Office's reports. Writes --work/education.json.
  interior        Read doioig.gov's sitemap, lists and report pages (slow). Writes --work/interior.json.
  health          Read oig.hhs.gov's lists and report pages. Writes --work/health.json.
  justice         Read oig.justice.gov's sitemap and report pages. Writes --work/justice.json.
  treasury        Read oig.treasury.gov's report tables. Writes --work/treasury.json.
  review          Merge the lists into the review file and the manifest.
  fetch           Download each manifest row's PDF, check it, store it in the bucket.
  index           Add each stored PDF to the capture index.
  records         Write content/sources/<letter>/<key>.yaml for each kept report.

Usage:
  python3 scripts/law/oversight_reports.py accountability --work DIR
  python3 scripts/law/oversight_reports.py fetch --work DIR [--host www.doioig.gov] [--minutes 100]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from congressional_documents import NATIVE_TITLE, NOT_NATIVE, RIGHTS, nations_in  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content/sources"
ACQUISITION = ROOT / "research/acquisition/oversight-reports"
MANIFEST = ACQUISITION / "manifest.csv"
REVIEW = ROOT / "research/reviews/2026-12-13-oversight-reports.csv"
SESSION = "2026-12-13-oversight-reports"
SCRIPT = "scripts/law/oversight_reports.py"
TODAY = "2026-12-13"
TOPIC = "oversight-reports"
AGENT = "TribalLawProject/1.0 (research archive)"
GOVINFO = "https://api.govinfo.gov"
MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
REVIEW_FIELDS = ["id", "office", "decision", "reason", "number", "genre", "date", "title", "page", "pdf", "nations"]

# Each office: the citation's author, the short name its records give, and the key's middle word.
OFFICES = {
    "accountability": {"author": "U.S. Government Accountability Office", "short": "Government Accountability Office", "key": "gao"},
    "interior": {"author": "U.S. Department of the Interior, Office of Inspector General", "short": "Interior Inspector General", "key": "inspector-general-interior"},
    "health": {"author": "U.S. Department of Health and Human Services, Office of Inspector General", "short": "Health and Human Services Inspector General", "key": "inspector-general-health"},
    "justice": {"author": "U.S. Department of Justice, Office of the Inspector General", "short": "Justice Inspector General", "key": "inspector-general-justice"},
    "treasury": {"author": "U.S. Department of the Treasury, Office of Inspector General", "short": "Treasury Inspector General", "key": "inspector-general-treasury"},
}

# Words that make a report about Native people or programs, in a title or a summary.
NATIVE_WORDS = re.compile(
    r"\b(American Indians?|Indian (?:tribes?|tribal|Country|Affairs|Health|Education|lands?|reservations?|trust|Self-Determination|Gaming|Child|housing|schools?|programs?|Arts|Claims|Water)|"
    r"Indians\b|tribal|tribes?\b|tribally|intertribal|Native Americans?|Alaska Natives?|Native Hawaiians?|Hawaiian Home ?Lands?|Native villages?|Rancherias?|Pueblos? of|"
    r"Bureau of Indian|BIA|BIE|IHS|Office of (?:the )?Special Trustee|Indian Health Service|Navajo|Hopi|Sioux|Cherokee|Choctaw|Chickasaw|Seminole|Muscogee|Osage|Apache|Pueblo|Ute Tribe|Chippewa|Ojibwe|Oneida|Seneca|Mohawk|Lumbee|"
    r"Eskimos?|Aleuts?|Inupiat|Yup'ik|Tlingit|Haida)\b", re.I)
STRONG_WORDS = re.compile(r"\b(American Indians?|Indian tribes?|tribal|tribes\b|Native Americans?|Alaska Natives?|Native Hawaiians?|Bureau of Indian|Indian Health|Indian reservations?|Indian Country)\b", re.I)
NOT_NATIVE_TEXT = re.compile(r"\b(Indian Ocean|Indiana|West Indi|East Indi|Indian[- ]American|India's|Indian (?:Navy|Army|Government|Prime Minister|economy|subcontinent)|tribal (?:areas of Pakistan|militias?|leaders in (?:Iraq|Afghanistan))|Federally Administered Tribal Areas|Apache (?:helicopters?|Longbow|AH-64|Enterprises)|Black Hawk|Tomahawk|Comanche (?:Program|helicopters?|RAH-66)|Pueblo (?:Environmental|Chemical|Depot)|Pueblo, Colo(?:rado)?|Klamath (?:River|Basin|Project|Falls|Irrigation)|Sioux (?:City|Falls|Center))\b", re.I)


# ---------------------------------------------------------------- fetching

# Documented public APIs, made for programs: their robots.txt (an error page) is not read as a crawler's rules.
APIS = {"api.govinfo.gov", "api.ies.ed.gov"}


class Pacer:
    """One request at a time per host stream, with the host's spacing: robots.txt's Crawl-delay, else one second."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.next_at: dict[str, float] = {}
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.spacing: dict[str, float] = {"api.govinfo.gov": 0.0, "www.govinfo.gov": 0.0, "files.eric.ed.gov": 0.5, "api.ies.ed.gov": 0.5}

    def rules(self, host: str):
        if host in APIS:
            return None
        if host not in self.robots:
            parser = urllib.robotparser.RobotFileParser()
            try:
                request = urllib.request.Request(f"https://{host}/robots.txt", headers={"User-Agent": AGENT})
                with urllib.request.urlopen(request, timeout=60) as response:
                    parser.parse(response.read().decode("utf-8", "replace").splitlines())
                delay = parser.crawl_delay(AGENT)
                if delay:
                    self.spacing[host] = float(delay)
                self.robots[host] = parser
            except urllib.error.HTTPError as problem:
                # A robots.txt the host does not have (4xx) allows everything; one it cannot serve (5xx) allows nothing (RFC 9309),
                # except on the documented APIs, which are made for programs and keyed (api.govinfo.gov answers its robots.txt with 500).
                self.robots[host] = None if problem.code < 500 or host in APIS else False
            except Exception:  # noqa: BLE001 - an unreachable robots.txt is treated as no rules
                self.robots[host] = None
        return self.robots[host]

    def allowed(self, url: str) -> bool:
        host = urllib.parse.urlsplit(url).netloc
        rules = self.rules(host)
        if rules is False:
            return False
        return rules is None or rules.can_fetch(AGENT, url)

    def wait(self, host: str) -> None:
        spacing = self.spacing.get(host, 1.0)
        while True:
            with self.lock:
                now = time.time()
                ready = self.next_at.get(host, 0.0)
                if now >= ready:
                    self.next_at[host] = now + spacing
                    return
            time.sleep(min(ready - now, 5))


PACER = Pacer()


class Refused(Exception):
    """The host said no (401, 403, 406 or a challenge page), or robots.txt asks scripts to keep out."""


def fetch(url: str, *, data: bytes | None = None, headers: dict | None = None, attempts: int = 5) -> tuple[int, bytes, str]:
    """GET (or POST) a URL politely: robots.txt, the host's spacing, and backing off on 429 and 5xx (2, 4, 8, 16, 60 s)."""
    host = urllib.parse.urlsplit(url).netloc
    if not PACER.allowed(url):
        raise Refused(f"robots.txt asks scripts not to fetch {url}")
    waits = [2, 4, 8, 16, 60]
    for attempt in range(attempts):
        PACER.wait(host)
        try:
            request = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, **(headers or {})})
            with urllib.request.urlopen(request, timeout=300) as response:
                return response.status, response.read(), response.headers.get("Content-Type", "") + f"; length={response.headers.get('Content-Length') or ''}"
        except urllib.error.HTTPError as problem:
            if problem.code in (401, 403, 406):
                raise Refused(f"HTTP {problem.code}") from problem
            if problem.code in (404, 410, 400):
                raise
            if attempt == attempts - 1:
                raise
            time.sleep(waits[attempt] * (3 if problem.code == 429 else 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if attempt == attempts - 1:
                raise
            time.sleep(waits[attempt])
    raise RuntimeError("unreachable")


def text_of(url: str, **options) -> str:
    return fetch(url, **options)[1].decode("utf-8", "replace")


def cached(work: Path, folder: str, name: str, url: str) -> str:
    """A page's text, from the work folder when it was read before."""
    path = work / folder / (re.sub(r"[^A-Za-z0-9._-]+", "_", name)[-180:] + ".html")
    if path.exists():
        return path.read_text(encoding="utf-8")
    page = text_of(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return page


def key_param() -> str:
    key = os.environ.get("DATA_GOV_API_KEY")
    if not key:
        sys.exit("Set DATA_GOV_API_KEY (the free api.data.gov key) first.")
    return key


def plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


# ---------------------------------------------------------------- deciding

_NAMES = None


def names():
    global _NAMES
    if _NAMES is None:
        from nation_names import NationNames  # noqa: PLC0415

        _NAMES = NationNames()
    return _NAMES


# congressional_documents.NOT_NATIVE less its county rule, which, matched without regard to case, takes a whole title that ends
# in a county ("... Awarded to the Pueblo of Jemez, Sandoval County"); a county is taken out here by its capitalized name alone.
NOT_NATIVE_TITLE = re.compile(NOT_NATIVE.pattern.replace("|[A-Z][a-z]+(?:,? (?:and )?[A-Z][a-z]+)* Count(?:y|ies)", ""), re.I)
COUNTY = re.compile(r"\b[A-Z][a-z]+ Count(?:y|ies)\b")


def title_reason(title: str) -> str | None:
    """Why a title makes a report one on Native affairs, or None."""
    cleaned = NOT_NATIVE_TEXT.sub(" ", NOT_NATIVE_TITLE.sub(" ", COUNTY.sub(" ", title)))
    if NATIVE_TITLE.search(cleaned) or NATIVE_WORDS.search(cleaned) or re.search(r"\b[A-Z][\w'-]+ (?:Indian )?Reservations?\b", cleaned):
        return "title"
    if nations_in(names(), cleaned):
        return "nation named"
    return None


def native_mentions(text: str) -> int:
    text = re.sub(r"\s+", " ", text)
    return len(NATIVE_WORDS.findall(NOT_NATIVE_TEXT.sub(" ", text)))


def nations_of(title: str) -> list[str]:
    return nations_in(names(), NOT_NATIVE_TEXT.sub(" ", NOT_NATIVE_TITLE.sub(" ", COUNTY.sub(" ", title))))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def save(work: Path, name: str, items: list[dict]) -> None:
    (work / f"{name}.json").write_text(json.dumps(items, indent=0, ensure_ascii=False), encoding="utf-8")
    kept = sum(1 for item in items if item["decision"] == "kept")
    print(f"{name}: {len(items)} candidates, {kept} kept")


# ---------------------------------------------------------------- the Accountability Office on GovInfo

GOVINFO_TERMS = ('(Indian OR Indians OR tribal OR tribe OR tribes OR "Native American" OR "Native Americans" OR "Alaska Native" OR "Alaska Natives" '
                 'OR "Native Hawaiian" OR "Native Hawaiians" OR Navajo OR Cherokee OR Sioux OR Pueblo OR Apache OR Hopi OR Choctaw OR Seminole OR Chickasaw '
                 'OR Rancheria OR Eskimo OR Osage OR Chippewa OR Lumbee)')


def govinfo_search(query: str) -> list[dict]:
    found, mark = [], "*"
    while mark:
        body = json.dumps({"query": query, "pageSize": 1000, "offsetMark": mark, "sorts": [{"field": "dateIssued", "sortOrder": "ASC"}]}).encode()
        page = json.loads(fetch(f"{GOVINFO}/search?api_key={key_param()}", data=body, headers={"Content-Type": "application/json"}, attempts=8)[1])
        results = page.get("results", [])
        found += results
        mark = page.get("offsetMark") if results and page.get("offsetMark") != mark else None
    return found


# GovInfo's text of a product starts with its full title on a line, then the title again with its kind, date and number:
# "Title (Testimony, 09/15/1999, GAO/T-RCED-99-287)." before 2002, "Title (12-JUN-03, GAO-03-867R)." after.
HEADING = re.compile(r"\((?:(?P<genre>[A-Za-z][A-Za-z ./-]*?),\s*)?(?P<date>\d{2}/\d{2}/\d{2,4}|\d{2}-[A-Z]{3}-\d{2}),\s*(?P<number>(?:GAO|B|OGC)[-/][^()]*?)\)\.")


# GovInfo has no text for a few products and titles them only "GAO Report from GAO-06-849T"; these titles are read from their PDFs' covers.
COVER_TITLES = {
    "GAOREPORTS-GAO-06-849T": "Indians' Additional Compensation Claims: Calculations for the Crow Creek Sioux and Lower Brule Sioux Tribes Differ from Approach Used in Prior GAO Reports",
    "GAOREPORTS-GAO-06-874T": "Alaska Native Corporations: Increased Use of Special 8(a) Provisions Calls for Tailored Oversight",
}


def accountability_key(number: str) -> str:
    """gao-05-290 for GAO-05-290, gao-t-rced-99-287 for GAO/T-RCED-99-287, gao-b-261111 for a decision."""
    return "gao-" + slug(re.sub(r"^GAO[-/]", "", number.split(";")[0].split(",")[0]))


def accountability(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    search_path = work / "accountability-search.json"
    if search_path.exists():
        candidates = json.loads(search_path.read_text(encoding="utf-8"))
    else:
        candidates = {}
        for label, query in (("title", f"collection:GAOREPORTS AND title:{GOVINFO_TERMS}"), ("text", f"collection:GAOREPORTS AND {GOVINFO_TERMS}")):
            results = govinfo_search(query)
            for result in results:
                entry = candidates.setdefault(result["packageId"], {"packageId": result["packageId"], "title": result.get("title", ""), "dateIssued": result.get("dateIssued", ""), "asked": []})
                entry["asked"].append(label)
            print(f"{label}: {len(results)}")
        search_path.write_text(json.dumps(candidates, indent=0), encoding="utf-8")

    def read(package: str) -> str:
        path = work / "accountability-texts" / f"{package}.txt"
        if path.exists():
            return path.read_text(encoding="utf-8")
        try:
            page = text_of(f"{GOVINFO}/packages/{package}/htm?api_key={key_param()}")
            text = html.unescape(re.sub(r"<[^>]+>", "", page))
        except Exception:  # noqa: BLE001 - a product with no text on GovInfo is read from its PDF
            try:
                text = pdf_text(fetch(f"https://www.govinfo.gov/content/pkg/{package}/pdf/{package}.pdf")[1])
            except Exception as problem:  # noqa: BLE001 - noted on the candidate
                return f"ERROR {problem}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return text

    packages = sorted(candidates)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        texts = dict(zip(packages, pool.map(read, packages)))
    items = []
    for package in packages:
        entry, text = candidates[package], texts[package]
        heading = HEADING.search(text[:3000])
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        # The title is the paragraph the heading closes; GovInfo's own title line is sometimes cut short.
        paragraph = re.split(r"\n\s*\n", text[:heading.start()])[-1] if heading else ""
        title = re.sub(r"\s+", " ", paragraph).strip() or (re.sub(r"\s+", " ", first_line) if first_line and not first_line.startswith("ERROR") else entry["title"])
        # A product GovInfo has no text for was read from its PDF: its cover gives no plain title line.
        from_pdf = re.match(r"GAO Report from", entry["title"]) is not None
        if from_pdf:
            title = COVER_TITLES.get(package, entry["title"])
        genre = (heading.group("genre") or "").strip() if heading else ""
        number = re.sub(r"\s+", "", heading.group("number")) if heading else ""
        number = re.sub(r"^(?:GAO|B)/", "", number) if number.startswith("GAO/") else number
        if not number:
            number = package.removeprefix("GAOREPORTS-")
        date = entry.get("dateIssued", "")
        # The summary: what follows the heading, up to the report's own text (GovInfo puts a line of dashes or "Indexing Terms" between).
        body = text[heading.end():] if heading else text
        summary = re.split(r"\n\s*-{10,}|Indexing Terms|\n\s*\*{5,}", body, maxsplit=1)[0][:6000]
        reason = title_reason(title)
        mentions_summary, mentions_all = native_mentions(summary), native_mentions(text)
        # A summary that names Native people twice, once at least as a people or a program rather than only a nation's name
        # (which keeps out the Army's Apache helicopters and Pueblo, Colorado's depot).
        if not reason and not from_pdf and mentions_summary >= 2 and STRONG_WORDS.search(re.sub(r"\s+", " ", summary)):
            reason = "summary"
        if text.startswith("ERROR"):
            reason = None
        decision = "kept" if reason else "not kept"
        items.append({"id": accountability_key(number), "office": "accountability", "decision": decision,
                      "reason": reason or (f"text not read ({text[6:80]})" if text.startswith("ERROR") else f"title and summary do not name Native people ({mentions_summary} in the summary, {mentions_all} in the text)"),
                      "number": number if number.startswith(("GAO", "B-", "OGC", "AIMD", "GGD", "HEHS", "RCED", "NSIAD", "T-", "OSI", "PEMD", "AFMD", "IMTEC", "HRD")) else number,
                      "genre": genre, "date": date, "title": title, "page": f"https://www.govinfo.gov/app/details/{package}",
                      "pdf": f"https://www.govinfo.gov/content/pkg/{package}/pdf/{package}.pdf", "package": package,
                      "nations": ";".join(nations_of(title)), "mentions": mentions_all, "summary_mentions": mentions_summary})
    save(work, "accountability", items)


# ---------------------------------------------------------------- the Accountability Office in ERIC

ERIC = "https://api.ies.ed.gov/eric/"
ERIC_TERMS = '(Indian OR Indians OR tribal OR tribe OR tribes OR "Native American" OR "Native Americans" OR "Alaska Native" OR "Alaska Natives" OR "Native Hawaiian" OR "Native Hawaiians" OR Navajo)'


def education(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    docs: dict[str, dict] = {}
    for field, name in [(field, name) for field in ("publisher", "institution") for name in ("Government Accountability Office", "General Accounting Office")]:
        start = 0
        while True:
            query = urllib.parse.urlencode({"search": f'{field}:"{name}" AND {ERIC_TERMS}', "format": "json", "rows": 200, "start": start,
                                            "fields": "id,title,author,description,subject,publicationdateyear,publicationdate,publicationtype,publisher,institution,e_fulltextauth"})
            page = json.loads(text_of(f"{ERIC}?{query}"))["response"]
            for doc in page["docs"]:
                docs[doc["id"]] = doc
            start += 200
            if start >= page["numFound"]:
                break
    items = []
    for identifier, doc in sorted(docs.items()):
        title = html.unescape(doc.get("title", ""))
        found = re.search(r"\b(GAO[-/][A-Z0-9/-]+[A-Z0-9]|(?:HRD|RCED|HEHS|GGD|PEMD|CED|AIMD|AFMD|NSIAD|OCG)-\d{2}-\d{1,4}[A-Z]{0,3})\b", f"{title} {doc.get('description', '')}")
        number = found.group(1).replace("GAO/", "") if found else ""
        clean_title = re.split(r"\.\s+(?:Report|Testimony|Statement|Briefing|Letter|Fact Sheet|Q&A|General Accounting|Government Accountability|Comptroller|United States|GAO)\b", title)[0].strip().rstrip(".")
        reason = title_reason(clean_title)
        subjects = " ".join(doc.get("subject") or [])
        if not reason and re.search(r"American Indian|Alaska Natives|Native Hawaiians|Tribal|Reservation", subjects) and native_mentions(doc.get("description", "")) >= 2:
            reason = "summary"
        full_text = str(doc.get("e_fulltextauth", "")) in ("1", "True", "true")
        decision = "kept" if reason and full_text else "not kept"
        why = reason or "title and summary do not name Native people"
        if reason and not full_text:
            why = f"{reason}; ERIC has no full text"
        date = (doc.get("publicationdate") or "")[:10] if re.match(r"\d{4}-\d{2}-\d{2}", doc.get("publicationdate") or "") else str(doc.get("publicationdateyear") or "")
        date = re.sub(r"(-00)+$", "", date)
        items.append({"id": accountability_key(number) if number else f"gao-{identifier.lower()}", "office": "accountability", "decision": decision, "reason": why,
                      "number": number, "genre": "Testimony" if re.search(r"Testimony|Statement", title) else "Report", "date": date, "title": clean_title,
                      "page": f"https://eric.ed.gov/?id={identifier}", "pdf": f"https://files.eric.ed.gov/fulltext/{identifier}.pdf", "eric": identifier,
                      "nations": ";".join(nations_of(clean_title))})
    save(work, "education", items)


# ---------------------------------------------------------------- Interior's Inspector General

INTERIOR = "https://www.doioig.gov"


def interior_page(work: Path, path: str) -> dict:
    page = cached(work, "interior-pages", path, INTERIOR + path)
    main = re.search(r"<main.*?</main>", page, re.S)
    text = plain(main.group(0)) if main else plain(page)
    title = plain(re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S).group(1)) if re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) else ""
    def field(label: str) -> str:
        found = re.search(rf"{label}\s+(.*?)\s+(?:Report Number|Report Type|External Entity|Description|Joint Report|Local File|Agency|Component|Date Issued|$)", text)
        return found.group(1).strip() if found else ""
    pdfs = re.findall(r'href="([^"]+\.pdf)"', page, re.I)
    issued = field("Date Issued")
    try:
        date = dt.datetime.strptime(issued, "%B %d, %Y").date().isoformat()
    except ValueError:
        date = ""
    return {"title": title, "date": date, "number": field("Report Number"), "type": field("Report Type"),
            "description": field("Description"), "pdf": urllib.parse.urljoin(INTERIOR, pdfs[0]) if pdfs else "", "text": text}


def interior(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    addresses: set[str] = set()
    for number in (1, 2):
        page = cached(work, "interior-lists", f"sitemap-{number}", f"{INTERIOR}/sitemap.xml?page={number}")
        addresses |= {urllib.parse.urlsplit(loc).path for loc in re.findall(r"<loc>([^<]+)</loc>", page) if "/reports/" in loc}
    candidates: dict[str, str] = {}
    for path in sorted(addresses):
        words = path.rsplit("/", 1)[-1].replace("-", " ")
        if title_reason(words) or re.search(r"\b(bia|bie|ost|indian|tribe|tribes|tribal|navajo|hopi)\b", words):
            candidates[path] = "address"
    # The reports filed under the Bureau of Indian Affairs and the Special Trustee for American Indians.
    for component in ("95", "12", "72", "22"):
        number = 0
        while True:
            page = cached(work, "interior-lists", f"component-{component}-{number}", f"{INTERIOR}/reports?field_component_1={component}&page={number}")
            found = re.findall(r'<article about="(/reports/[^"]+)"', page)
            for path in found:
                candidates.setdefault(path, f"component {component}")
            if not found or f"page={number + 1}" not in page:
                break
            number += 1
    print(f"{len(candidates)} report pages to read (30 seconds apart, as doioig.gov's robots.txt asks)", flush=True)
    items = []
    for count, (path, why) in enumerate(sorted(candidates.items()), 1):
        try:
            report = interior_page(work, path)
        except Exception as problem:  # noqa: BLE001 - noted on the candidate
            items.append({"id": f"inspector-general-interior-{slug(path.rsplit('/', 1)[-1])[:60]}", "office": "interior", "decision": "not kept", "reason": f"page not read: {problem}",
                          "number": "", "genre": "", "date": "", "title": "", "page": INTERIOR + path, "pdf": "", "nations": ""})
            continue
        reason = title_reason(report["title"])
        if not reason and why.startswith("component"):
            reason = "filed under the Bureau of Indian Affairs" if why in ("component 95", "component 12") else "filed under the Special Trustee for American Indians"
        if not reason and native_mentions(report["description"]) >= 1:
            reason = "summary"
        decision = "kept" if reason and report["pdf"] else "not kept"
        identifier = slug(report["number"]) if report["number"] else slug(path.rsplit("/", 1)[-1])[:60]
        items.append({"id": f"inspector-general-interior-{identifier}", "office": "interior", "decision": decision,
                      "reason": (reason or "title and summary do not name Native people") + ("" if report["pdf"] or not reason else "; no PDF on its page"),
                      "number": report["number"], "genre": report["type"], "date": report["date"], "title": report["title"], "page": INTERIOR + path,
                      "pdf": report["pdf"], "nations": ";".join(nations_of(report["title"])), "description": report["description"]})
        if count % 25 == 0:
            print(f"{count}/{len(candidates)}", flush=True)
            save(work, "interior-partial", items)
    # doioig.gov carries many reports twice, from two site migrations: the same title and number, an address ending in -0, and a date a day apart.
    # Some twins differ a little in title but share the PDF's file name.
    kept: dict[tuple[str, str], list[dict]] = {}
    files: dict[str, dict] = {}
    for item in sorted(items, key=lambda item: (item["page"].endswith("-0"), item["page"])):
        if item["decision"] != "kept":
            continue
        twins = kept.setdefault((item["title"].lower().strip(), item["number"]), [])
        twin = next((other for other in twins if not other["date"] or not item["date"]
                     or abs((dt.date.fromisoformat(other["date"]) - dt.date.fromisoformat(item["date"])).days) <= 2), None)
        name = urllib.parse.unquote(urllib.parse.unquote(item["pdf"].rsplit("/", 1)[-1])).lower()
        twin = twin or files.get(name)
        files.setdefault(name, twin or item)
        if twin:
            item["decision"], item["reason"] = "not kept", f"the same report as {twin['page']}"
            twin["date"] = twin["date"] or item["date"]
            if item["pdf"] != twin["pdf"]:
                twin.setdefault("alternates", []).append(item["pdf"])
        else:
            twins.append(item)
    # Files once under www.doi.gov/oig, or linked to oversight.gov, are also in doioig.gov's 2021-migration folder; some links
    # encode their spaces twice (%2520).
    for item in items:
        name = re.match(r"https?://www\.(?:doi|doioig|oversight)\.gov/(?:oig/(?:news/oig/)?reports/upload|sites/default/files/oig-reports)/(.+)$", item["pdf"])
        if name:
            item.setdefault("alternates", []).append(f"{INTERIOR}/sites/default/files/2021-migration/{name.group(1)}")
        for address in [item["pdf"], *item.get("alternates", [])]:
            if "%25" in address and address.replace("%25", "%") not in item.get("alternates", []):
                item.setdefault("alternates", []).append(address.replace("%25", "%"))
    # Kept reports first, so that a report keeps its plain key when a left-out page shares its number.
    items.sort(key=lambda item: item["decision"] != "kept")
    save(work, "interior", items)


# ---------------------------------------------------------------- Health and Human Services' Inspector General

HEALTH = "https://oig.hhs.gov"


def health_cards(page: str) -> list[dict]:
    cards = []
    for card in re.findall(r'<li class="usa-card.*?</li>', page, re.S):
        link = re.search(r'href=["\']?([^"\' >]+)["\']?>(.*?)</a>', card, re.S)
        terms = dict(zip([plain(term) for term in re.findall(r'<dt class="pep-metadata__term">(.*?)</dt>', card, re.S)],
                         [plain(value) for value in re.findall(r'<dd class="pep-metadata__def[^"]*">(.*?)</dd>', card, re.S)]))
        if link:
            cards.append({"path": link.group(1), "title": plain(link.group(2)), "terms": terms})
    return cards


def health(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    found: dict[str, dict] = {}
    asks = [("agency", {"hhs-agency": "IHS"})] + [(f"search {term}", {"search": term}) for term in ("tribal", "tribe", "tribes", "Indian", "Alaska Native", "Native Hawaiian", "Native American")]
    for label, parameters in asks:
        number = 1
        while True:
            query = urllib.parse.urlencode({**parameters, "page": number})
            page = cached(work, "health-lists", f"{slug(label)}-{number}", f"{HEALTH}/reports/all/?{query}")
            cards = health_cards(page)
            for card in cards:
                entry = found.setdefault(card["path"], {**card, "asked": []})
                entry["asked"].append(label)
            if not cards or f"page={number + 1}" not in page:
                break
            number += 1
    print(f"{len(found)} candidates", flush=True)

    def read(path: str) -> dict:
        page = cached(work, "health-pages", path.strip("/"), urllib.parse.urljoin(HEALTH, path))
        main = re.search(r"<main.*?</main>", page, re.S)
        links = re.findall(r'<a[^>]+href=["\']?([^"\' >]+\.pdf)["\']?[^>]*>(.*?)</a>', page, re.S)
        full = next((href for href, label in links if "Full Report" in plain(label)), "") or next((href for href, label in links if "highlight" not in href.lower()), "")
        return {"text": plain(main.group(0)) if main else "", "pdf": urllib.parse.urljoin(HEALTH, full) if full else ""}

    items = []
    paths = sorted(found)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        pages = dict(zip(paths, pool.map(lambda path: _safe(read, path), paths)))
    for path in paths:
        card, page = found[path], pages[path]
        title, terms = card["title"], card["terms"]
        agency = terms.get("HHS Agency", "")
        reason = title_reason(title)
        if not reason and "IHS" in agency.split(", ") + agency.split("/"):
            reason = "filed under the Indian Health Service"
        if not reason and native_mentions(page.get("text", "")[:4000]) >= 3:
            reason = "summary"
        number = next((value for term, value in terms.items() if term not in ("HHS Agency", "Issued")), "")
        genre = next((term for term in terms if term not in ("HHS Agency", "Issued")), "")
        issued = terms.get("Issued", "")
        date = f"{issued[6:10]}-{issued[0:2]}-{issued[3:5]}" if re.match(r"\d{2}/\d{2}/\d{4}$", issued) else ""
        pdf = page.get("pdf", "")
        decision = "kept" if reason and pdf else "not kept"
        identifier = slug(number) if number else slug(path.rstrip("/").rsplit("/", 1)[-1])[:60]
        items.append({"id": f"inspector-general-health-{identifier}", "office": "health", "decision": decision,
                      "reason": (reason or "title and summary do not name Native people") + ("" if pdf or not reason else "; no PDF on its page") + (f"; {page['error']}" if page.get("error") else ""),
                      "number": number, "genre": genre, "date": date, "title": title, "page": urllib.parse.urljoin(HEALTH, path), "pdf": pdf,
                      "nations": ";".join(nations_of(title)), "agency": agency})
    save(work, "health", items)


def _safe(function, argument) -> dict:
    try:
        return function(argument)
    except Exception as problem:  # noqa: BLE001 - noted on the candidate
        return {"error": f"page not read: {problem}"}


# ---------------------------------------------------------------- Justice's Inspector General

JUSTICE = "https://oig.justice.gov"


def justice(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    addresses: set[str] = set()
    for number in (1, 2, 3):
        page = cached(work, "justice-lists", f"sitemap-{number}", f"{JUSTICE}/sitemap.xml?page={number}")
        addresses |= {urllib.parse.urlsplit(loc).path for loc in re.findall(r"<loc>([^<]+)</loc>", page) if "/reports/" in loc}
    candidates = sorted(path for path in addresses if title_reason(path.rsplit("/", 1)[-1].replace("-", " ")) or re.search(r"\b(indian|tribe|tribes|tribal|pueblo|pueblos|rancheria|reservation|navajo|alaska native)\b", path.rsplit("/", 1)[-1].replace("-", " ")))
    print(f"{len(candidates)} report pages to read", flush=True)

    def read(path: str) -> dict:
        page = cached(work, "justice-pages", path.strip("/"), JUSTICE + path)
        title = plain(re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S).group(1)) if re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) else ""
        main = re.search(r"<main.*?</main>", page, re.S)
        text = plain(main.group(0)) if main else plain(page)
        # Reports before about 2009 are web pages in the office's legacy folder, not PDFs.
        pdfs = re.findall(r'href="([^"]+\.pdf)"', page, re.I) or re.findall(r'href="((?:https://oig\.justice\.gov)?/(?:sites/default/files/legacy|archives)/[^"]+\.html?)"', page, re.I)
        number = re.search(r"Report Number\s+([A-Z0-9][A-Za-z0-9.-]*\d)\b", text)
        issued = re.search(r"Date Issued\s+([A-Z][a-z]+ \d{1,2}, \d{4})", text) or re.search(r"\b((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4})\b", text)
        kind = re.search(r"Report Type\s+([A-Z][A-Za-z /]+?)\s+(?:Report Number|Component|Location|Date)", text)
        try:
            date = dt.datetime.strptime(issued.group(1), "%B %d, %Y").date().isoformat() if issued else ""
        except ValueError:
            date = ""
        return {"title": title, "text": text, "pdf": urllib.parse.urljoin(JUSTICE, pdfs[0]) if pdfs else "", "number": number.group(1).strip() if number else "",
                "date": date, "type": kind.group(1).strip() if kind else ""}

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        pages = dict(zip(candidates, pool.map(lambda path: _safe(read, path), candidates)))
    items = []
    for path in candidates:
        page = pages[path]
        title = page.get("title", "")
        reason = title_reason(title) if title else None
        pdf = page.get("pdf", "")
        identifier = slug(page.get("number") or "") or slug(path.rsplit("/", 1)[-1])[:60]
        items.append({"id": f"inspector-general-justice-{identifier}", "office": "justice", "decision": "kept" if reason and pdf else "not kept",
                      "reason": (reason or page.get("error") or "title does not name Native people") + ("" if pdf or not reason else "; no PDF on its page"),
                      "number": page.get("number", ""), "genre": page.get("type", ""), "date": page.get("date", ""), "title": title, "page": JUSTICE + path, "pdf": pdf,
                      "nations": ";".join(nations_of(title)) if title else ""})
    save(work, "justice", items)


# ---------------------------------------------------------------- the Treasury's Inspector General

TREASURY = "https://oig.treasury.gov"
TREASURY_LISTS = ["/reports/audit-and-evaluation/", "/cares-act-reports/", "/investigations-reports/", "/other-reports/", "/other-reports-testimonies/", "/reports/testimonies-other-documents/"]


def treasury(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    rows: dict[str, dict] = {}
    for path in TREASURY_LISTS:
        try:
            page = cached(work, "treasury-lists", path.strip("/"), TREASURY + path)
        except Exception as problem:  # noqa: BLE001 - a list that cannot be read is reported
            print(f"{path}: {problem}")
            continue
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
            link = re.search(r"<a href=\"?([^\" >]+)\"?[^>]*>(.*?)</a>", row, re.S)
            when = re.search(r"datetime=\"?(\d{4}-\d{2}-\d{2})", row)
            if not link or ".pdf" not in link.group(1).lower():
                continue
            name = plain(link.group(2))
            rows[link.group(1)] = {"name": name, "date": when.group(1) if when else "", "list": path, "agency": plain(re.search(r"<td[^>]*>(.*?)</td>", row, re.S).group(1)) if re.search(r"<td[^>]*>(.*?)</td>", row, re.S) else ""}
    items = []
    for href, row in sorted(rows.items()):
        found = re.match(r"((?:OIG|OIG-CA|OIG-SBLF|OIG-ERA|OIG-HRF)?-?[A-Z]*-?\d{2}-\d{3}[A-Z]?)\s+(.*)", row["name"])
        number, title = (found.group(1), found.group(2)) if found else ("", row["name"])
        reason = title_reason(title)
        identifier = slug(number) if number else slug(href.rsplit("/", 1)[-1].rsplit(".", 1)[0])[:60]
        items.append({"id": f"inspector-general-treasury-{identifier}", "office": "treasury", "decision": "kept" if reason else "not kept",
                      "reason": reason or "title does not name Native people", "number": number, "genre": {"/cares-act-reports/": "CARES Act report", "/investigations-reports/": "Investigation"}.get(row["list"], "Audit"),
                      "date": row["date"], "title": title, "page": urllib.parse.urljoin(TREASURY, href), "pdf": urllib.parse.urljoin(TREASURY, href), "nations": ";".join(nations_of(title))})
    # Only candidates whose title says something about Native people are listed for review; the rest are thousands of unrelated audits.
    items = [item for item in items if item["decision"] == "kept" or NATIVE_WORDS.search(item["title"])]
    save(work, "treasury", items)


# ---------------------------------------------------------------- the review file and the manifest

LISTS = ["accountability", "education", "interior", "health", "justice", "treasury"]


def existing_reports() -> dict[str, str]:
    """Report numbers that records from other work already cite in their titles ("(GAO-12-348)"), by number: the record's key."""
    out = {}
    for path in sorted((SOURCES / "g").glob("gao-*.yaml")):
        text = path.read_text(encoding="utf-8")
        if SESSION in text:
            continue
        found = re.search(r"\((GAO-[0-9A-Z-]+)\)", text)
        if found:
            out[found.group(1).upper()] = path.stem
    return out


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["id"]))


def is_page(url: str) -> bool:
    """A report kept as the office's own web page (the Justice Inspector General's before about 2009), not a PDF."""
    return re.search(r"\.html?$", urllib.parse.urlsplit(url).path, re.I) is not None


def title_words(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", title.lower())[:8])


def review(args) -> None:
    work = Path(args.work)
    items: list[dict] = []
    for name in LISTS:
        path = work / f"{name}.json"
        if path.exists():
            items += json.loads(path.read_text(encoding="utf-8"))
        else:
            print(f"{name}: not listed yet")
    elsewhere = existing_reports()
    # ERIC often gives no report number; its copy of a product GovInfo holds is found by the title's first eight words.
    govinfo_titles = {title_words(item["title"]): item["id"] for item in items if item.get("package")}
    chosen: dict[str, dict] = {}
    eric_copies: dict[str, str] = {}
    for item in items:
        identifier = item["id"]
        twin = govinfo_titles.get(title_words(item["title"])) if item.get("eric") else None
        if twin and item["decision"] == "kept":
            eric_copies[twin] = item["pdf"]
        if twin and twin != identifier:
            if item["decision"] == "kept":
                item["decision"], item["reason"] = "not kept", f"{item['reason']}; GovInfo's copy {twin} kept instead"
            chosen.setdefault(identifier, item)
            continue
        # GovInfo's copy of an Accountability Office product comes before ERIC's.
        if identifier in chosen and item.get("eric"):
            if chosen[identifier]["decision"] != "kept" and item["decision"] == "kept":
                chosen[identifier]["decision"], chosen[identifier]["reason"] = "not kept", chosen[identifier]["reason"] + "; ERIC's copy kept instead"
            else:
                continue
        suffix = 2
        while identifier in chosen and identifier.startswith("inspector-general"):
            identifier = f"{item['id']}-{suffix}"
            suffix += 1
        if identifier in chosen and not item.get("eric"):
            continue
        item["id"] = identifier
        number = (item.get("number") or "").upper()
        if item["decision"] == "kept" and number in elsewhere:
            item["decision"], item["reason"] = "not kept", f"{item['reason']}; already cited by the record {elsewhere[number]}"
        chosen[identifier] = item
    write_csv(REVIEW, REVIEW_FIELDS, list(chosen.values()))
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    for identifier, item in chosen.items():
        if item["decision"] != "kept":
            continue
        row = manifest.get(identifier)
        # GovInfo has no PDF of some products (it answers with a page): ERIC's PDF of the same report is kept instead when ERIC has it,
        # else GovInfo's own text page.
        if row and row["status"] == "missing" and row["url"] == item["pdf"] and item.get("package") and "an HTML page" in row["note"]:
            if identifier in eric_copies:
                row.update({"url": eric_copies[identifier], "status": "todo", "http_status": "", "note": "GovInfo has no PDF of it; ERIC's copy instead"})
            else:
                row.update({"url": f"https://www.govinfo.gov/content/pkg/{item['package']}/html/{item['package']}.htm", "status": "todo", "http_status": "",
                            "r2_key": f"{TOPIC}/{identifier}.html", "note": "GovInfo has no PDF of it; its text page instead"})
            continue
        # A page's link that answers 404 is tried again at the same report's other address on the office's site.
        tried = [row["url"], *re.findall(r"answered 404: (\S+)", row["note"])] if row else []
        others = [address for address in item.get("alternates", []) if address not in tried]
        if row and row["status"] == "missing" and row["http_status"] == "404" and others:
            row.update({"url": others[0], "status": "todo", "http_status": "", "note": "; ".join(filter(None, [f"the report page's link answered 404: {row['url']}", row["note"] if "answered 404:" in row["note"] else ""]))})
            continue
        if row and (row["url"] in (item["pdf"], *item.get("alternates", [])) or row["note"].startswith("GovInfo has no PDF")):
            continue
        manifest[identifier] = {"id": identifier, "url": item["pdf"], "expected_bytes": "", "status": "todo", "http_status": "", "bytes": "", "sha256": "",
                                "r2_key": f"{TOPIC}/{identifier}{'.html' if is_page(item['pdf']) else '.pdf'}", "fetched": "", "note": ""}
    for identifier, row in manifest.items():
        if identifier not in chosen or chosen[identifier]["decision"] != "kept":
            if row["status"] in ("todo", "failed"):
                row["status"], row["note"] = "skipped", "no longer kept by the review"
    write_csv(MANIFEST, MANIFEST_FIELDS, list(manifest.values()))
    by_office: dict[str, list[int]] = {}
    for item in chosen.values():
        counts = by_office.setdefault(item["office"], [0, 0])
        counts[0] += 1
        counts[1] += item["decision"] == "kept"
    for office, (found, kept) in sorted(by_office.items()):
        print(f"{office}: {found} candidates, {kept} kept")
    print(f"manifest: {sum(1 for row in manifest.values() if row['status'] != 'skipped')} rows")


# ---------------------------------------------------------------- fetching the PDFs

MANIFEST_LOCK = threading.Lock()
# Streams per host: GovInfo is slow per stream, so 16; doioig.gov asks for 30 seconds between requests, so 1.
STREAMS = {"www.govinfo.gov": 16, "www.doioig.gov": 1}


def pdf_text(data: bytes, last_page: int = 0) -> str:
    """A PDF's text by pdftotext (poppler), all pages or the first few."""
    import subprocess  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    with tempfile.NamedTemporaryFile(suffix=".pdf") as handle:
        handle.write(data)
        handle.flush()
        pages = ["-l", str(last_page)] if last_page else []
        return subprocess.run(["pdftotext", *pages, "-layout", handle.name, "-"], capture_output=True, timeout=300).stdout.decode("utf-8", "replace")


def first_pages(work: Path, identifier: str, data: bytes) -> None:
    """The text of a PDF's first two pages, kept in the work folder, for the issue date a list did not give."""
    try:
        text = pdf_text(data, last_page=2)
    except Exception:  # noqa: BLE001 - a PDF whose text cannot be read is dated from its list only
        return
    (work / "first-pages").mkdir(parents=True, exist_ok=True)
    (work / "first-pages" / f"{identifier}.txt").write_text(text, encoding="utf-8")


def date_on_cover(work: Path, identifier: str) -> list[int]:
    """The first full date on a report's first two pages ("September 30, 2026"), as [year, month, day]."""
    path = work / "first-pages" / f"{identifier}.txt"
    if not path.exists():
        return []
    names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    found = re.search(r"\b(" + "|".join(names) + r")\s+(\d{1,2}),\s+((?:19|20)\d{2})\b", path.read_text(encoding="utf-8"))
    return [int(found.group(3)), names.index(found.group(1)) + 1, int(found.group(2))] if found else []


def fetch_all(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402,PLC0415

    work = Path(args.work)
    (work / "pdf").mkdir(parents=True, exist_ok=True)
    rows = read_csv(MANIFEST)
    by_id = {row["id"]: row for row in rows}
    filed = {row["key"]: row for row in mirror_captures.load_index()}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    deadline = time.time() + args.minutes * 60
    todo = [row for row in rows if row["status"] in ("todo", "failed") and (not args.host or urllib.parse.urlsplit(row["url"]).netloc == args.host)]
    hosts: dict[str, list[dict]] = {}
    for row in todo:
        hosts.setdefault(urllib.parse.urlsplit(row["url"]).netloc, []).append(row)
    print(f"{len(todo)} to fetch: " + ", ".join(f"{host} {len(items)}" for host, items in sorted(hosts.items())), flush=True)

    def finish(row: dict, **changes) -> None:
        with MANIFEST_LOCK:
            row.update(changes, fetched=dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
            write_csv(MANIFEST, MANIFEST_FIELDS, list(by_id.values()))

    def one(row: dict) -> str:
        if time.time() > deadline:
            return "later"
        key = row["r2_key"]
        if key in filed and filed[key]["sha256"] and not filed[key]["records"].split(";")[0].startswith(("inspector-general", "gao")):
            finish(row, status="failed", note=f"bucket key {key} is already used by another record")
            return "failed"
        try:
            status, data, media = fetch(row["url"])
        except Refused as problem:
            finish(row, status="refused", http_status=re.sub(r"\D", "", str(problem))[:3], note=str(problem)[:200])
            return "refused"
        except urllib.error.HTTPError as problem:
            finish(row, status="missing" if problem.code in (404, 410) else "failed", http_status=str(problem.code), note=str(problem)[:200])
            return "missing"
        except Exception as problem:  # noqa: BLE001 - retried on the next run
            finish(row, status="failed", note=str(problem)[:200])
            return "failed"
        page = is_page(row["url"])
        if page:
            head = data[:20000].decode("utf-8", "replace").lower()
            # An office's report page: an HTML file with the report's own words in it, not a "not found" or challenge page.
            good = "<html" in head and not re.search(r"<title>[^<]*(not found|error|access denied|just a moment)", head)
            if not good:
                finish(row, status="missing", http_status=str(status), note=f"not the report's page ({media})")
                return "missing"
        elif not data.startswith(b"%PDF"):
            looks = "an HTML page" if data[:200].lstrip().lower().startswith((b"<!doctype", b"<html")) else "not a PDF"
            finish(row, status="refused" if b"captcha" in data[:5000].lower() or b"challenge" in data[:5000].lower() else "missing", http_status=str(status), note=f"{looks} ({media})")
            return "missing"
        expected = re.search(r"length=(\d+)", media)
        row["expected_bytes"] = expected.group(1) if expected else ""
        digest = hashlib.sha256(data).hexdigest()
        if not page:
            first_pages(work, row["id"], data)
        remote = mirror_captures.remote_state(s3, bucket, key)
        if remote and remote != (len(data), digest) and key not in filed:
            finish(row, status="failed", http_status=str(status), note=f"bucket key {key} holds other bytes; not overwritten")
            return "failed"
        if not mirror_captures.store(s3, bucket, key, digest=digest, content_type="text/html" if page else "application/pdf", data=data, metadata={"records": row["id"]}):
            finish(row, status="failed", http_status=str(status), note="bucket copy did not verify")
            return "failed"
        finish(row, status="done", http_status=str(status), bytes=str(len(data)), sha256=digest, note=row["note"] if row["note"].startswith("GovInfo has no PDF") else "")
        return "done"

    def host_worker(host: str, items: list[dict]) -> dict:
        tally: dict[str, int] = {}
        with concurrent.futures.ThreadPoolExecutor(STREAMS.get(host, 4)) as pool:
            for result in pool.map(one, items):
                tally[result] = tally.get(result, 0) + 1
        return tally

    with concurrent.futures.ThreadPoolExecutor(max(1, len(hosts))) as pool:
        results = dict(zip(hosts, pool.map(lambda host: host_worker(host, hosts[host]), hosts)))
    for host, tally in sorted(results.items()):
        print(host, tally)


# ---------------------------------------------------------------- the capture index

def media_of(key: str) -> str:
    return "text/html" if key.endswith(".html") else "application/pdf"


def index(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402,PLC0415

    reviewed = {row["id"]: row for row in read_csv(REVIEW)}
    sys.path.insert(0, str(ROOT / "scripts/library"))
    import capture_index  # noqa: E402,PLC0415
    import count_pages  # noqa: E402,PLC0415

    rows = capture_index.read_rows()
    filed = {row["key"] for row in rows}
    added: list[dict] = []
    for row in read_csv(MANIFEST):
        if row["status"] != "done" or row["r2_key"] in filed:
            continue
        item = reviewed[row["id"]]
        rows.append(mirror_captures.index_row(
            key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media=media_of(row["r2_key"]), topic=TOPIC, title=item["title"],
            nations=item["nations"], obtained=f"downloaded from {urllib.parse.urlsplit(row['url']).netloc} by script", links=[row["url"], item["page"]],
            record=row["id"], redistribution="yes", rights="United States government work (17 U.S.C. § 105).", existing_keys=filed))
        filed.add(row["r2_key"])
        added.append(rows[-1])
    # capture_index.write_rows, not mirror_captures.write_index: the latter counts the pages of every uncounted file in the bucket.
    capture_index.write_rows(rows)
    print(f"added {len(added)} rows to the capture index", flush=True)
    # Pages are counted for these rows only, each PDF read back from the bucket (the fetch keeps no local copy).
    count_pages.count_new(added)


# ---------------------------------------------------------------- records

GENRES = {"accountability": "Government Accountability Office report", "interior": "Inspector General report", "health": "Inspector General report",
          "justice": "Inspector General report", "treasury": "Inspector General report"}


def accountability_genre(genre: str, number: str) -> str:
    if re.match(r"B-\d", number) or "Decision" in genre:
        return "Comptroller General decision"
    if "Testimony" in genre or re.search(r"(^|-)T-|-\d+T$", number):
        return "Government Accountability Office testimony"
    return "Government Accountability Office report"


def dump(value) -> str:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=float("inf"))


def records(args) -> None:
    reviewed = {row["id"]: row for row in read_csv(REVIEW)}
    written = 0
    for row in read_csv(MANIFEST):
        if row["status"] != "done":
            continue
        item = reviewed[row["id"]]
        dated_from_cover = False
        office = OFFICES["accountability" if item["office"] in ("accountability", "education") else item["office"]]
        title = re.sub(r"\s+", " ", item["title"]).strip()
        number = item["number"]
        date = item["date"]
        parts = [int(part) for part in date.split("-")] if re.match(r"\d{4}(-\d{2}){0,2}$", date) else []
        if len(parts) < 3 and args.work:
            cover = date_on_cover(Path(args.work), row["id"])
            if cover and (not parts or cover[0] == parts[0]):
                parts, dated_from_cover = cover, True
        is_accountability = item["office"] in ("accountability", "education")
        genre = accountability_genre(item["genre"], number) if is_accountability else GENRES[item["office"]]
        shown_number = (f"GAO/{number}" if number and is_accountability and not number.startswith(("GAO", "B-")) else number)
        if is_accountability and parts and tuple((parts + [1, 1])[:3]) < (2004, 7, 7):
            # The office was the General Accounting Office until July 7, 2004 (Pub. L. No. 108-271).
            office = {**office, "author": "U.S. General Accounting Office", "short": "General Accounting Office"}
            genre = genre.replace("Government Accountability Office", "General Accounting Office")
        when = f"{MONTHS[parts[1] - 1]} {parts[2]}, {parts[0]}" if len(parts) == 3 else f"{MONTHS[parts[1] - 1]} {parts[0]}" if len(parts) == 2 else (str(parts[0]) if parts else "n.d.")
        citation_text = f"{office['author']}, {title}{', ' + shown_number if shown_number else ''} ({when})"
        citation = {"type": "report", "title": title, "genre": genre, "author": [{"literal": office["author"]}], "publisher": office["author"]}
        if shown_number:
            citation["number"] = shown_number
        citation["URL"] = item["page"]
        if parts:
            citation["issued"] = {"date-parts": [parts]}
        fetched = row["fetched"][:10] or TODAY
        citation["accessed"] = {"date-parts": [[int(part) for part in fetched.split("-")]]}
        record = {"key": row["id"], "kind": "federal-agency-document", "citation": citation, "original_link": item["page"], "retrieved": fetched,
                  "file": {"storage_key": row["r2_key"], "checksum": row["sha256"], "media_type": media_of(row["r2_key"]), "bytes": int(row["bytes"])},
                  "rights": RIGHTS, "jurisdictions": [{"level": "federal"}]}
        nations = [nation for nation in item["nations"].split(";") if nation]
        if nations:
            record["tribes"] = nations
        why = {"title": "its title names Native people", "nation named": "its title names a Native nation", "summary": "its summary names Native people",
               "filed under the Bureau of Indian Affairs": "the office filed it under the Bureau of Indian Affairs",
               "filed under the Special Trustee for American Indians": "the office filed it under the Special Trustee for American Indians",
               "filed under the Indian Health Service": "the office filed it under the Indian Health Service"}.get(item["reason"].split(";")[0], item["reason"])
        names = {"www.govinfo.gov": "GovInfo's GAO Reports collection", "files.eric.ed.gov": "ERIC, the Education Department's library (gao.gov refuses scripts)",
                 "eric.ed.gov": "ERIC, the Education Department's library (gao.gov refuses scripts)", "www.oversight.gov": "oversight.gov"}
        copy_host = urllib.parse.urlsplit(row["url"]).netloc
        page_host = urllib.parse.urlsplit(item["page"]).netloc
        where = names.get(page_host, page_host)
        copied = names.get(copy_host, copy_host)
        source_sentence = f"Copy and metadata from {where}" if copied == where else f"Metadata from {where}; copy from {copied}"
        copy_note = ""
        short = int(row["bytes"]) < 15000
        if row["r2_key"].endswith(".html") and copy_host == "www.govinfo.gov":
            copy_note = " GovInfo has no PDF of it; the copy is GovInfo's text" + (", its summary only, which is all GovInfo keeps." if short else ".")
        elif row["r2_key"].endswith(".html"):
            copy_note = " The copy is the office's own web page for it, not a PDF" + (": its summary only, which is all the office published there." if short else ".")
        elif row["note"].startswith("GovInfo has no PDF"):
            copy_note = " GovInfo has no PDF of it; the copy is ERIC's."
        kind_note = f" ({item['genre']}) of the {office['short']}" if item["genre"] and not is_accountability else "" if is_accountability else f" of the {office['short']}"
        record.update({"access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
                       "notes": (f"Indigo Book citation: {citation_text}. {genre}{kind_note}; kept because {why}. "
                                 f"{source_sentence}{'; date read from the report’s first pages' if dated_from_cover else ''}; nations matched by name in the title. "
                                 f"Generated by {SCRIPT}; not yet read by a person (Unverified).{copy_note}"),
                       "review": {"status": "unverified", "by": SCRIPT, "date": TODAY,
                                  "checks": [{"check": "citation", "result": "missing", "detail": f"Metadata from {where} only: {shown_number or row['id']}"}]}})
        path = SOURCES / row["id"][0] / f"{row['id']}.yaml"
        if path.exists() and SESSION not in path.read_text(encoding="utf-8"):
            print(f"kept the existing record {path.name}", file=sys.stderr)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    print(f"wrote {written} records")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    steps = {"accountability": accountability, "education": education, "interior": interior, "health": health, "justice": justice, "treasury": treasury,
             "review": review, "fetch": fetch_all, "index": index, "records": records}
    for name in steps:
        step = sub.add_parser(name)
        step.add_argument("--work", required=True)
        if name == "fetch":
            step.add_argument("--host", default="", help="fetch only this host's rows")
            step.add_argument("--minutes", type=float, default=100, help="take no new row after this many minutes")
    args = parser.parse_args()
    steps[args.command](args)


if __name__ == "__main__":
    main()
