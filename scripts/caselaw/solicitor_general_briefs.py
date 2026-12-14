#!/usr/bin/env python3
"""Find, store and record the Solicitor General's briefs, and the other briefs, in the Supreme Court's Native cases.

The Office of the Solicitor General lists the United States' Supreme Court briefs on
justice.gov/osg/supreme-court-briefs, from the October 1982 term on: one row per brief, with the term, docket number,
caption, the PDF (justice.gov/osg/media/<id>/dl), the kind of brief (petition, petition-stage response or reply, amicus
brief at the Court's invitation or uninvited, merits brief, reply, merits amicus brief, post-argument brief, original
action filing), its subjects and the day filed (the list gives subjects and days only for recent briefs). The briefs
are works of the United States government (17 U.S.C. § 105), so the site serves them.

The Court's own docket pages (supremecourt.gov/docket/docketfiles/html/public/<docket>.html) link every filing since
electronic filing began in November 2017. The parties' and the other amici's briefs there belong to their authors, so
the bucket keeps a private copy of each and the records link the Court's file (docs/data-roadmap.md, "Hosting rules").

Which cases. The Native cases are the Supreme Court case records on the project's list
(research/supreme-court-coverage/native-cases-scdb.csv and research/reviews/2026-11-24-supreme-court-native-cases.csv);
those argued or decided since the October 1982 term are looked for. Each case's docket numbers come from the
Supreme Court Database's docket file and the record's own links (scripts/caselaw/supreme_court_argument_audio.py),
with any docket the Court's page says was consolidated with it.

How. justice.gov's robots.txt asks for 10 seconds between requests and closes the list's page and facet
parameters to robots, so the list is searched, one request at a time, by each docket number (`text=<docket>`), and
then once for each term by its subject "Indian Law" (`subject=1611`), which also finds briefs in Native cases that
have no record yet. supremecourt.gov asks for 1 second. A brief belongs to a case when the docket it is listed under
is one of the case's docket numbers.

Subcommands, run from the repository root in this order:

  list     Search the Solicitor General's list and write research/supreme-court-coverage/solicitor-general-briefs.csv
           (one row per file, with its case). Indian Law briefs in cases with no record are listed with no case and
           are not downloaded.
  dockets  Read the Court's docket page of each case filed since November 2017 and write
           research/supreme-court-coverage/docket-briefs.csv: each petition, brief and reply of the parties and the
           other amici (the United States' own filings come from the Solicitor General's list), main documents and
           appendices only.
           Both steps add their files to the download list, research/acquisition/solicitor-general-briefs/manifest.csv
           (research/acquisition/playbook.md).
  fetch    Download each file the manifest marks todo or failed, one host at a time each, check that it is a PDF, hash
           it, put it in the R2 bucket (solicitor-general-briefs/<term>/, served; supreme-court-briefs/<docket>/,
           private) and add it to the capture index and the page list. The manifest is written after each file, so a
           run that stops resumes where it stopped.
  records  Write each case's solicitor_general_briefs and docket_briefs blocks from the plans and the capture index.

    python3 scripts/caselaw/solicitor_general_briefs.py list --cache ~/solicitor-general-cache
    python3 scripts/caselaw/solicitor_general_briefs.py dockets --cache ~/solicitor-general-cache
    python3 scripts/caselaw/solicitor_general_briefs.py fetch --work ~/solicitor-general-work
    python3 scripts/caselaw/solicitor_general_briefs.py records

R2 credentials come from the environment (scripts/captures/mirror_captures.py).
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import html
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "captures"))

import supreme_court_argument_audio as audio  # noqa: E402

ROOT = audio.ROOT
PLAN = ROOT / "research" / "supreme-court-coverage" / "solicitor-general-briefs.csv"
DOCKET_PLAN = ROOT / "research" / "supreme-court-coverage" / "docket-briefs.csv"
MANIFEST = ROOT / "research" / "acquisition" / "solicitor-general-briefs" / "manifest.csv"
NATIVE_LIST = ROOT / "research" / "supreme-court-coverage" / "native-cases-scdb.csv"
NATIVE_REVIEW = ROOT / "research" / "reviews" / "2026-11-24-supreme-court-native-cases.csv"
TOPIC = "solicitor-general-briefs"
DOCKET_TOPIC = "supreme-court-briefs"
HOST = "https://www.justice.gov"
COURT = "https://www.supremecourt.gov"
DOCKET_PAGE = COURT + "/docket/docketfiles/html/public/{docket}.html"
# Electronic filing at the Court began on Nov. 13, 2017; dockets numbered before 2016 have no files on their pages.
FIRST_FILED_DOCKET_YEAR = 16
DOCKET_ID = "supreme-court-docket/"
LIST_PAGE = HOST + "/osg/supreme-court-briefs"
USER_AGENT = "TribalLawProject/1.0 (research archive)"
FIRST_TERM = 1982
FIRST_DAY = dt.date(FIRST_TERM, 10, 1)
INDIAN_LAW = "1611"
SOURCE = "Office of the Solicitor General, United States Department of Justice"
PLAN_FIELDS = ["id", "case", "docket", "term", "caption", "brief_type", "subjects", "filed", "page", "link", "found_by"]
DOCKET_FIELDS = ["id", "case", "docket", "filed", "description", "document", "page", "link"]
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
RIGHTS = ("Brief of the United States in the Supreme Court, filed by the Office of the Solicitor General and published "
          "by the Department of Justice (justice.gov/osg); a work of the United States government (17 U.S.C. § 105).")
DOCKET_RIGHTS = ("Brief filed in the Supreme Court of the United States by a party or an amicus curiae, from the Court's "
                 "docket (supremecourt.gov); its authors hold the copyright. A private copy: the site links to the Court's file.")
BACKOFF = [2, 4, 8, 16, 60]
# The documents of a docket entry that are not the brief itself.
NOT_BRIEFS = {"proof of service", "certificate of word count", "certificate of service", "blanket consent",
              "motion for leave to proceed in forma pauperis", "affidavit", "declaration", "rule 29.6 statement"}
# A docket entry for a petition, brief or reply (not a motion, letter, consent or notice).
BRIEF_ENTRY = re.compile(r"^(?:Petition for (?:a )?writ|Brief|Reply|Supplemental brief|Joint appendix|Appendix)", re.I)
# The United States' own filings, which the Solicitor General's list serves.
UNITED_STATES = re.compile(r"\bfederal (?:petitioners?|respondents?|parties|defendants)\b|\bSolicitor General\b"
                           r"|\b(?:of|for|by) (?:the )?(?:petitioners? |respondents? )?United States(?=[ ,.(]|$)"
                           r"(?! (?:Attorneys|Senators|Representatives|Congress|House|Senate|Conference|Chamber))", re.I)


class PoliteClient:
    """One request at a time to one host, `delay` seconds apart (the host's Crawl-delay), backing off on 429 and 5xx."""

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.lock = threading.Lock()
        self.last = 0.0

    def wait(self) -> None:
        pause = self.last + self.delay - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        self.last = time.monotonic()

    def open(self, url: str):
        """The response to a GET (the caller reads and closes it), after any back-off; an HTTPError for 4xx."""
        for attempt in range(len(BACKOFF) + 1):
            with self.lock:
                self.wait()
            try:
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                return urllib.request.urlopen(request, timeout=180)
            except urllib.error.HTTPError as error:
                if error.code != 429 and error.code < 500 or attempt == len(BACKOFF):
                    raise
                retry = error.headers.get("Retry-After") if error.headers else None
                time.sleep(int(retry) if retry and retry.isdigit() else BACKOFF[attempt])
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == len(BACKOFF):
                    raise
                time.sleep(BACKOFF[attempt])
        raise RuntimeError(url)

    def get(self, url: str) -> bytes:
        with self.open(url) as response:
            return response.read()


# Each host's robots.txt: justice.gov "Crawl-delay: 10", supremecourt.gov "Crawl-delay:1".
CLIENTS = {"www.justice.gov": PoliteClient(10.0), "www.supremecourt.gov": PoliteClient(1.0)}


def client_for(url: str) -> PoliteClient:
    return CLIENTS[urllib.parse.urlsplit(url).hostname]


def cached(cache: Path, name: str, url: str) -> str:
    path = cache / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(client_for(url).get(url))
    return path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- our cases


def native_keys() -> set[str]:
    """The records of the Supreme Court Native cases list."""
    keys = set()
    with NATIVE_REVIEW.open(encoding="utf-8") as handle:
        keys |= {row["key"] for row in csv.DictReader(handle) if row["key"]}
    with NATIVE_LIST.open(encoding="utf-8") as handle:
        keys |= {row["our_record"] for row in csv.DictReader(handle) if row["our_record"]}
    return keys


def our_cases(cache: Path) -> dict[str, dict]:
    """The Native case records argued or decided since the October 1982 term, with their docket numbers."""
    native = native_keys()
    cases = {}
    for key, case in audio.our_cases(cache).items():
        if key not in native:
            continue
        if not (case["decided"] and case["decided"] >= FIRST_DAY) and not any(day >= FIRST_DAY for day in case["argued"]):
            continue
        # The Database's file spells a few docket numbers with an en dash, read as Latin-1 ("21â\x80\x93707"),
        # and a few not at all ("NA"): those are left out.
        dockets = {re.sub("\u2013|\u00e2\u0080\u0093", "-", docket) for docket in case["dockets"]}
        case["dockets"] = {docket for docket in dockets if re.fullmatch(r"\d{1,2}-\d{1,5}|\d+orig", docket)}
        cases[key] = case
    # Dockets the Court consolidated with a case's own after electronic filing began, from its docket page.
    for case in cases.values():
        for docket in filed_dockets(case):
            try:
                page = cached(cache, f"court/docket/{docket}.html", DOCKET_PAGE.format(docket=docket))
            except urllib.error.HTTPError:
                continue
            case["dockets"] |= set(consolidated_with(docket_entries(page)))
    return cases


def consolidated_with(entries: list[dict]) -> list[str]:
    """The dockets a docket page says were consolidated with it ("The petition ... in No. 20-544 is granted. The cases
    are consolidated")."""
    return sorted({d for entry in entries if re.search(r"consolidated", entry["description"], re.I)
                   for d in re.findall(r"\b(\d{2}-\d{1,5})\b", entry["description"])})


# ---------------------------------------------------------------- the Solicitor General's list


def list_url(**query: str) -> str:
    fields = {"text": "", "sc_term": "All", "type": "All", "subject": "All"} | query
    return LIST_PAGE + "?" + urllib.parse.urlencode(fields)


def cell(row: str, name: str) -> str:
    found = re.search(rf'<td headers="view-{name}-table-column"[^>]*>(.*?)</td>', row, flags=re.S)
    return found.group(1) if found else ""


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def list_rows(page: str) -> list[dict]:
    """The briefs on one page of the list: one entry per brief, with each of its files."""
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", page, flags=re.S):
        title = re.search(r'<a href="(/osg/brief/[^"]+)"[^>]*>(.*?)</a>', cell(row, "title"), flags=re.S)
        if not title:
            continue
        files = [HOST + href.replace("?inline", "") for href in re.findall(r'<a href="([^"]+/media/\d+/dl[^"]*)"',
                                                                               cell(row, "field-brief-attachments"))]
        filed = re.search(r'datetime="(\d{4}-\d{2}-\d{2})', cell(row, "field-date"))
        term = re.search(r"(\d{4})", text_of(cell(row, "field-sc-term")))
        rows.append({"docket": text_of(cell(row, "field-number")), "term": term.group(1) if term else "",
                     "caption": text_of(title.group(2)), "page": HOST + title.group(1), "files": files,
                     "brief_type": text_of(cell(row, "field-brief-type")),
                     "subjects": text_of(cell(row, "field-topic")), "filed": filed.group(1) if filed else ""})
    return rows


def dockets_of(text: str, caption: str = "") -> set[str]:
    """The docket numbers a list row names ("18-9526", "22-51, 22-52", "No. 65, Orig.", or "No. 8" for a brief
    whose caption begins "Original:")."""
    found = {audio.docket_form(number) for number in re.findall(r"\d{1,2}-\d{1,5}|\d{1,3},?\s*Orig(?:inal)?\.?", text, flags=re.I)}
    original = re.fullmatch(r"(?:No\.\s*)?(\d{1,3})", text.strip())
    if original and caption.lower().startswith("original"):
        found.add(f"{original.group(1)}orig")
    return {number.replace(",", "") for number in found}


# Words of a case name too common to tell one case from another in a search.
COMMON_WORDS = set("""v united states state county city department tribe tribes indian indians nation nations band bands
of the and inc co corp company commission commissioner board reservation community village native confederated
mission secretary interior new north south west east""".split())


# Words that name many cases (states, agencies, kinds of business), passed over when picking a word to search by.
BROAD_WORDS = set("""alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho
illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri
montana nebraska nevada hampshire jersey mexico york carolina dakota ohio oklahoma oregon pennsylvania rhode tennessee
texas utah vermont virginia washington wisconsin wyoming government division employment human resources finance
taxation tax insurance companies constructors contractors manufacturing technologies petroleum wildlife fish
equalization union national farmers""".split())


def name_word(title: str) -> str:
    """What to search the list for to find a case by name: its longest distinctive word ("Venetie", "Cabazon"), or
    the whole name when every word is common ("Arizona v. California")."""
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+", title) if w.lower() not in COMMON_WORDS | BROAD_WORDS]
    return max(words, key=len) if words else title


def same_case_by_name(row: dict, case: dict) -> bool:
    """A brief listed with no docket of ours belongs to a case when it is filed in the case's term or the term
    before, under one of its docket numbers or none, and its caption names both sides by their first words."""
    if not (row["term"] and case["decided"]):
        return False
    term = audio.term_of(case["decided"])
    if not term - 1 <= int(row["term"]) <= term:
        return False
    listed = dockets_of(row["docket"], row["caption"])
    if listed and not listed & case["dockets"]:
        return False
    if listed & case["dockets"]:
        return True
    return names_both_sides(row["caption"], case)


def names_both_sides(caption: str, case: dict) -> bool:
    """Whether a caption names each side of the case by an uncommon word of its name."""
    words = lambda text: set(re.findall(r"[a-z]+", text.lower())) - COMMON_WORDS  # noqa: E731
    sides = [words(side) for side in re.split(r"\s+v\.?\s+", case["title"] or "", maxsplit=1)]
    return len(sides) == 2 and all(side and side & words(caption) for side in sides)


def media_id(link: str) -> str:
    return re.search(r"/media/(\d+)/", link).group(1)


def search_terms(case: dict) -> list[str]:
    """What to search the list for: each docket number, in the list's spelling."""
    terms = []
    for docket in sorted(case["dockets"]):
        original = re.fullmatch(r"(\d+)orig", docket)
        terms.append(f"{original.group(1)} Orig" if original else docket)
    return terms


def list_briefs(args: argparse.Namespace) -> None:
    cache = Path(args.cache).expanduser()
    cases = our_cases(cache)
    no_docket = sorted(key for key, case in cases.items() if not case["dockets"])
    print(f"{len(cases)} Native cases argued or decided since Oct. {FIRST_TERM}; {len(no_docket)} with no docket number: {no_docket}")
    by_docket = collections.defaultdict(set)
    for key, case in cases.items():
        for docket in case["dockets"]:
            by_docket[docket].add(key)

    found: dict[str, dict] = {}

    def keep(row: dict, how: str) -> None:
        keys = sorted({key for docket in dockets_of(row["docket"]) for key in by_docket.get(docket, ())})
        for link in row["files"]:
            entry = found.get(media_id(link))
            if entry:
                entry["case"] = ";".join(sorted(set(filter(None, entry["case"].split(";"))) | set(keys)))
                continue
            found[media_id(link)] = {"id": media_id(link), "case": ";".join(keys), "docket": row["docket"], "term": row["term"],
                                     "caption": row["caption"], "brief_type": row["brief_type"], "subjects": row["subjects"],
                                     "filed": row["filed"], "page": row["page"], "link": link, "found_by": how}

    searches = sorted({term for case in cases.values() for term in search_terms(case)})
    for number, term in enumerate(searches, 1):
        page = cached(cache, f"osg/docket/{term.replace(' ', '-')}.html", list_url(text=term))
        rows = list_rows(page)
        if len(rows) >= 25:
            print(f"  {term}: a full page of 25; later pages are closed to robots", file=sys.stderr)
        for row in rows:
            if dockets_of(row["docket"]) & {audio.docket_form(term.replace(" ", ""))}:
                keep(row, "docket")
        if number % 20 == 0:
            print(f"  searched {number} of {len(searches)} docket numbers", flush=True)

    # Cases the docket search found nothing for: older briefs are often listed with no docket number, or for an
    # original action under "No. 8" and a caption that begins "Original:", so search by a word of the case name.
    named = {key for row in found.values() for key in row["case"].split(";") if key}
    for key, case in sorted(cases.items()):
        word = name_word(case["title"] or "")
        if key in named or not word:
            continue
        for row in list_rows(cached(cache, f"osg/name/{slug(word)}.html", list_url(text=word))):
            if same_case_by_name(row, case):
                row = dict(row, docket=row["docket"] or "")
                for link in row["files"]:
                    entry = found.get(media_id(link))
                    if entry:
                        entry["case"] = ";".join(sorted(set(filter(None, entry["case"].split(";"))) | {key}))
                    else:
                        found[media_id(link)] = {"id": media_id(link), "case": key, "docket": row["docket"], "term": row["term"],
                                                 "caption": row["caption"], "brief_type": row["brief_type"],
                                                 "subjects": row["subjects"], "filed": row["filed"], "page": row["page"],
                                                 "link": link, "found_by": f"name ({word})"}

    latest = audio.term_of(dt.date.today())
    for term in range(FIRST_TERM, latest + 1):
        value = "2025_term" if term == 2025 else str(term)  # the list's own value for that term
        page = cached(cache, f"osg/indian-law/{term}.html", list_url(sc_term=value, subject=INDIAN_LAW))
        rows = list_rows(page)
        if len(rows) >= 25:
            for kind in ("petition_for_writ_of_certiorari", "appendix_to_petition", "petition_stage_reply_brief",
                         "petition_stage_amicus_brief_invitation", "petition_stage_amicus_brief_uninvited",
                         "petition_stage_supplemental_brief", "petition_stage_response", "merits_stage_brief",
                         "merits_stage_reply_brief", "merits_stage_amicus_brief", "post_argument_brief", "original_actions_all"):
                rows += list_rows(cached(cache, f"osg/indian-law/{term}-{kind}.html", list_url(sc_term=value, type=kind, subject=INDIAN_LAW)))
        for row in rows:
            keep(row, "Indian Law subject")

    # An Indian Law brief listed under a docket number not ours, filed in a case's own term and naming both its sides,
    # is that case's brief listed under a misprinted number (Ysleta del Sur Pueblo v. Texas, No. 20-493, is listed as 21-493).
    for row in found.values():
        if row["case"] or not row["term"]:
            continue
        matches = [key for key, case in cases.items() if case["decided"] and audio.term_of(case["decided"]) == int(row["term"])
                   and names_both_sides(row["caption"], case)]
        if len(matches) == 1:
            row["case"], row["found_by"] = matches[0], f"{row['found_by']}; name and term (listed as {row['docket']})"

    plan = sorted(found.values(), key=lambda row: row["id"])
    write_csv(PLAN, PLAN_FIELDS, plan)
    covered = {key for row in plan for key in row["case"].split(";") if key}
    print(f"{len(plan)} files; {sum(1 for row in plan if row['case'])} in {len(covered)} of our cases; "
          f"{sum(1 for row in plan if not row['case'])} Indian Law files in cases with no record")
    print("cases with none: " + ", ".join(sorted(set(cases) - covered)))

    add_to_manifest([(row["id"], row["link"], "" if row["case"] else "Indian Law brief in a case with no record") for row in plan])


def add_to_manifest(entries: list[tuple[str, str, str]], docket_files: bool = False) -> None:
    """Add (id, address, why skipped) to the download list, keeping what it already says of files it lists. Files of
    the same kind (docket files or the Solicitor General's) that the list no longer names are dropped if never fetched."""
    manifest = {row["id"]: row for row in read_csv(MANIFEST)} if MANIFEST.exists() else {}
    named = {identifier for identifier, _, _ in entries}
    for identifier, row in list(manifest.items()):
        if identifier.startswith(DOCKET_ID) == docket_files and identifier not in named and row["status"] in ("todo", "skipped"):
            del manifest[identifier]
    for identifier, link, skipped in entries:
        row = manifest.get(identifier)
        if row and row["status"] in ("todo", "skipped"):  # never fetched: follow the listing's latest word
            row["status"], row["note"] = ("skipped", skipped) if skipped else ("todo", "")
        if identifier not in manifest:
            manifest[identifier] = {"id": identifier, "url": link, "expected_bytes": "", "status": "skipped" if skipped else "todo",
                                    "http_status": "", "bytes": "", "sha256": "", "r2_key": "", "fetched": "", "note": skipped}
    write_manifest(manifest.values())


# ---------------------------------------------------------------- the Court's docket pages


def court_date(text: str) -> str:
    return dt.datetime.strptime(re.sub(r"\s+", " ", text.strip()), "%b %d %Y").date().isoformat()


def docket_entries(page: str) -> list[dict]:
    """Each entry of a docket page: the day, what was filed, and its documents (name, address)."""
    entries = []
    for day, body in re.findall(r'<td class="ProceedingDate">([^<]*)</td>\s*<td>(.*?)</td>', page, flags=re.S):
        description = text_of(body.split('<span class="documentlinks">')[0])
        documents = [(text_of(name), html.unescape(link)) for link, name in
                     re.findall(r'<a\s+href=\s*"?([^\s">]+)"?[^>]*>(.*?)</a>', body, flags=re.S) if "/DocketPDF/" in link]
        entries.append({"filed": court_date(day), "description": description, "documents": documents})
    return entries


def filed_dockets(case: dict) -> list[str]:
    numbered = [d for d in case["dockets"] if re.fullmatch(r"\d{2}-\d{1,5}", d)]
    return sorted(d for d in numbered if FIRST_FILED_DOCKET_YEAR <= int(d.split("-")[0]) < 80)


def docket_id(link: str) -> str:
    """The download list's id of a docket file: the docket, the entry's folder and the file's time stamp."""
    path = urllib.parse.unquote(link.split("/DocketPDF/", 1)[1])
    year, docket, folder, name = path.split("/", 3)
    return f"{DOCKET_ID}{docket}/{folder}/{Path(name).stem}"


def list_docket_briefs(args: argparse.Namespace) -> None:
    cache = Path(args.cache).expanduser()
    cases = our_cases(cache)
    found: dict[str, dict] = {}
    looked = 0
    for key, case in sorted(cases.items()):
        queue, seen = filed_dockets(case), set()
        while queue:
            docket = queue.pop(0)
            if docket in seen:
                continue
            seen.add(docket)
            try:
                page = cached(cache, f"court/docket/{docket}.html", DOCKET_PAGE.format(docket=docket))
            except urllib.error.HTTPError as error:
                print(f"  {docket}: HTTP {error.code}", file=sys.stderr)
                continue
            looked += 1
            entries = docket_entries(page)
            queue += [d for d in consolidated_with(entries) if d not in seen]
            for entry in entries:
                if not BRIEF_ENTRY.match(entry["description"]) or UNITED_STATES.search(entry["description"]):
                    continue
                for name, link in entry["documents"]:
                    if name.lower() in NOT_BRIEFS:
                        continue
                    identifier = docket_id(link)
                    if identifier in found:
                        continue
                    found[identifier] = {"id": identifier, "case": key, "docket": docket, "filed": entry["filed"],
                                         "description": entry["description"], "document": name,
                                         "page": DOCKET_PAGE.format(docket=docket), "link": link}
    plan = sorted(found.values(), key=lambda row: row["id"])
    write_csv(DOCKET_PLAN, DOCKET_FIELDS, plan)
    covered = {row["case"] for row in plan}
    print(f"{looked} docket pages read; {len(plan)} files in {len(covered)} cases")
    add_to_manifest([(row["id"], row["link"], "") for row in plan], docket_files=True)


# ---------------------------------------------------------------- files


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def write_manifest(rows) -> None:
    write_csv(MANIFEST, MANIFEST_FIELDS, sorted(rows, key=lambda row: row["id"]))


def update_manifest(changed: list[dict]) -> None:
    """Write these rows into the download list as it stands on disk, so a listing run at the same time loses nothing."""
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    manifest |= {row["id"]: row for row in changed}
    write_manifest(manifest.values())


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def storage_key(row: dict) -> str:
    if row["id"].startswith(DOCKET_ID):
        name = urllib.parse.unquote(row["link"].rsplit("/", 1)[1])
        folder = row["id"].split("/")[2]
        return f"{DOCKET_TOPIC}/{row['docket']}/{folder}/{re.sub(r'[^A-Za-z0-9._-]+', '-', name)}"
    docket = sorted(dockets_of(row["docket"]))
    return f"{TOPIC}/{row['term'] or 'unknown'}/{docket[0] if docket else 'no-docket'}-{slug(row['brief_type']) or 'brief'}-{row['id']}.pdf"


def solicitor_general_title(brief: dict) -> str:
    """The capture index title of a Solicitor General's brief: kind, docket, caption and day filed, where the list gives them."""
    parts = ["Solicitor General brief", brief["brief_type"], brief["docket"] or None]
    title = ", ".join(part for part in parts if part) + f": {brief['caption']}"
    return (title + (f" (filed {brief['filed']})" if brief["filed"] else ""))[:300]


def capture_row(mirror_captures, row: dict, brief: dict, key: str, size: int, sha256: str, existing: set) -> dict:
    if row["id"].startswith(DOCKET_ID):
        return mirror_captures.index_row(
            key=key, size=size, digest=sha256, media="application/pdf", topic=DOCKET_TOPIC,
            title=f"Supreme Court docket No. {brief['docket']}, filed {brief['filed']}: {brief['description']} ({brief['document']})"[:300],
            nations="", obtained="downloaded from the Supreme Court's docket page (supremecourt.gov) by script",
            links=[row["url"], brief["page"]], record=brief["case"], redistribution="no", rights=DOCKET_RIGHTS,
            existing_keys=existing)
    return mirror_captures.index_row(
        key=key, size=size, digest=sha256, media="text/plain" if key.endswith(".txt") else "application/pdf", topic=TOPIC,
        title=solicitor_general_title(brief),
        nations="", obtained="downloaded from the Solicitor General's Supreme Court briefs list (justice.gov/osg) by script",
        links=[row["url"], brief["page"]], record=brief["case"], redistribution="yes", rights=RIGHTS,
        existing_keys=existing)


def fetch(args: argparse.Namespace) -> None:
    import concurrent.futures

    import mirror_captures

    work = Path(args.work).expanduser()
    plan = {row["id"]: row for row in read_csv(PLAN)} if PLAN.exists() else {}
    if DOCKET_PLAN.exists():
        plan |= {row["id"]: row for row in read_csv(DOCKET_PLAN)}
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    index = mirror_captures.load_index()
    filed = {row["key"]: row for row in index}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    todo = [row for row in manifest.values() if row["status"] in ("todo", "failed") and (not args.host or args.host in row["url"])]
    if args.limit:
        todo = todo[:args.limit]
    by_host = collections.defaultdict(list)
    for row in todo:
        by_host[urllib.parse.urlsplit(row["url"]).hostname].append(row)
    print(f"{len(todo)} files to fetch: " + ", ".join(f"{len(rows)} from {host}" for host, rows in by_host.items()), flush=True)
    started = time.monotonic()
    lock = threading.Lock()
    done = collections.Counter()
    changed: list[dict] = []

    def one(row: dict) -> None:
        brief = plan[row["id"]]
        key = storage_key(brief)
        path = work / key
        path.parent.mkdir(parents=True, exist_ok=True)
        fetched = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        result = {"fetched": fetched}
        size, content_type = 0, ""
        try:
            with client_for(row["url"]).open(row["url"]) as response, path.open("wb") as out:
                result["http_status"] = str(response.status)
                result["expected_bytes"] = response.headers.get("Content-Length") or row["expected_bytes"]
                content_type = response.headers.get("Content-Type", "")
                digest = hashlib.sha256()
                while chunk := response.read(1 << 20):
                    digest.update(chunk)
                    out.write(chunk)
                    size += len(chunk)
        except urllib.error.HTTPError as error:
            result["http_status"] = str(error.code)
            result["status"] = "missing" if error.code in (404, 410) else "refused" if error.code in (401, 403) else "failed"
            result["note"] = f"HTTP {error.code}"
        except Exception as error:  # noqa: BLE001  (a network failure is retried on the next run)
            result["status"], result["note"] = "failed", type(error).__name__
        if "status" not in result:
            head = path.read_bytes()[:1024]
            # The Solicitor General's list serves some briefs of the 1980s and 1990s as plain text ("sg860095.txt").
            plain_text = (content_type.startswith("text/plain") and not row["id"].startswith(DOCKET_ID)
                          and b"<html" not in head.lower() and b"<!doctype" not in head.lower())
            if plain_text:
                key = key.removesuffix(".pdf") + ".txt"
                path = path.rename(work / key)
            media = "text/plain" if plain_text else "application/pdf"
            if size == 0:
                result["status"], result["note"] = "missing", "empty file"
            elif not (head.startswith(b"%PDF") or plain_text):
                result["status"] = "refused" if b"<html" in head.lower() or b"<!doctype" in head.lower() else "failed"
                result["note"] = "not a PDF: " + head[:40].decode("latin-1").strip()
            elif result["expected_bytes"] and int(result["expected_bytes"]) != size:
                result["status"], result["note"] = "failed", f"short read: {size} of {result['expected_bytes']} bytes"
            else:
                sha256 = digest.hexdigest()
                if mirror_captures.store(s3, bucket, key, digest=sha256, content_type=media, path=path):
                    result.update(status="done", bytes=str(size), sha256=sha256, r2_key=key, note="")
                else:
                    result["status"], result["note"] = "failed", "upload did not verify"
        if result["status"] != "done":
            path.unlink(missing_ok=True)
        with lock:
            row.update(result)
            changed.append(row)
            update_manifest(changed)
            done[row["status"]] += 1
            print(f"{sum(done.values())}/{len(todo)} {row['status']}: {key} ({size:,} bytes)", flush=True)

    def host_run(rows: list[dict]) -> None:
        for row in rows:
            if args.minutes and time.monotonic() - started > args.minutes * 60:
                print("stopping for time; run again to resume", flush=True)
                return
            one(row)

    with concurrent.futures.ThreadPoolExecutor(max(1, len(by_host))) as pool:
        for future in [pool.submit(host_run, rows) for rows in by_host.values()]:
            future.result()
    update_manifest(changed)
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    # Every stored file gets its capture index row here, including files a run that stopped early stored.
    for row in sorted(manifest.values(), key=lambda row: row["id"]):
        if row["status"] == "done" and row["r2_key"] not in filed:
            index.append(capture_row(mirror_captures, row, plan[row["id"]], row["r2_key"], int(row["bytes"]), row["sha256"], set(filed)))
            filed[row["r2_key"]] = index[-1]
    sys.path.insert(0, str(ROOT / "scripts" / "library"))
    import count_pages
    mirror_captures.count_new_pages = lambda rows: None
    mirror_captures.write_index(index)
    count_pages.count_new([filed[row["r2_key"]] for row in manifest.values()
                           if row["r2_key"] in filed and filed[row["r2_key"]]["redistribution"] == "yes"], [work])
    print(", ".join(f"{n} {s}" for s, n in sorted(collections.Counter(r["status"] for r in manifest.values()).items())))


# ---------------------------------------------------------------- records


def block_yaml(entries: list[dict]) -> str:
    lines = ["solicitor_general_briefs:"]
    for entry in entries:
        docket = re.sub(r"^Nos?\.\s*", "", entry["docket"])
        lines.append(f"- term: {entry['term']}")
        if docket:
            lines.append(f"  docket: {json.dumps(docket)}")
        if entry["filed"]:
            lines.append(f"  filed: '{entry['filed']}'")
        if entry["brief_type"]:
            lines.append(f"  brief_type: {json.dumps(entry['brief_type'])}")
        lines.append(f"  caption: {json.dumps(entry['caption'], ensure_ascii=False)}")
        lines.append(f"  source: {SOURCE}")
        lines.append(f"  page: {entry['page']}")
        lines.append(f"  link: {entry['link']}")
        if entry.get("pages"):
            lines.append(f"  pages: {entry['pages']}")
        if entry.get("file"):
            f = entry["file"]
            lines.append("  file:")
            lines.append(f"    storage_key: {f['storage_key']}")
            lines.append(f"    checksum: {f['checksum']}")
            lines.append(f"    media_type: {f['media_type']}")
            lines.append(f"    bytes: {f['bytes']}")
        lines.append("  review: unverified")
    return "\n".join(lines) + "\n"


def docket_block_yaml(entries: list[dict]) -> str:
    """The other briefs: a link to the Court's file only, since the bucket's copy is private."""
    lines = ["docket_briefs:"]
    for entry in entries:
        lines.append(f"- docket: {json.dumps(entry['docket'])}")
        lines.append(f"  filed: '{entry['filed']}'")
        lines.append(f"  description: {json.dumps(entry['description'], ensure_ascii=False)}")
        lines.append(f"  document: {json.dumps(entry['document'], ensure_ascii=False)}")
        lines.append("  source: Supreme Court of the United States")
        lines.append(f"  page: {entry['page']}")
        lines.append(f"  link: {json.dumps(entry['link'], ensure_ascii=False)}")
        lines.append("  private_copy: true" if entry.get("stored") else "  private_copy: false")
        lines.append("  review: unverified")
    return "\n".join(lines) + "\n"


def place(text: str, name: str, block: str) -> str:
    """Put a block in a record, in place of any block of that name, before `rights:` when the record has one."""
    text = re.sub(rf"(?m)^{name}:\n(?:[- ] .*\n)*", "", text)
    anchor = "\nrights:\n" if "\nrights:\n" in text else None
    return text.replace(anchor, "\n" + block + "rights:\n", 1) if anchor else text.rstrip("\n") + "\n" + block


def records(args: argparse.Namespace) -> None:
    import mirror_captures

    index = {row["key"]: row for row in mirror_captures.load_index()}
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    pages = {}
    pages_list = ROOT / "research" / "copy-pages.csv"
    if pages_list.exists():
        pages = {row["sha256"]: row["pages"] for row in read_csv(pages_list)}
    by_case = collections.defaultdict(list)
    for row in read_csv(PLAN):
        if not row["case"]:
            continue
        entry = {key: row[key] for key in ("filed", "docket", "term", "brief_type", "caption", "page", "link")}
        stored = index.get(manifest.get(row["id"], {}).get("r2_key", ""))
        if stored:
            entry["file"] = {"storage_key": stored["key"], "checksum": stored["sha256"], "media_type": stored["media_type"],
                             "bytes": stored["bytes"]}
            entry["pages"] = pages.get(stored["sha256"], "")
        for key in row["case"].split(";"):
            by_case[key].append(entry)
    docket_by_case = collections.defaultdict(list)
    if DOCKET_PLAN.exists():
        for row in read_csv(DOCKET_PLAN):
            entry = dict(row, stored=manifest.get(row["id"], {}).get("r2_key", "") in index)
            docket_by_case[row["case"]].append(entry)
    written = 0
    for path in sorted(audio.SOURCES.rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        key = re.search(r"(?m)^key: (\S+)", text)
        if not key or (key.group(1) not in by_case and key.group(1) not in docket_by_case):
            continue
        if key.group(1) in by_case:
            entries = sorted(by_case[key.group(1)], key=lambda e: (e["term"], e["filed"] or "9999", e["docket"], e["brief_type"], e["link"]))
            text = place(text, "solicitor_general_briefs", block_yaml(entries))
        if key.group(1) in docket_by_case:
            entries = sorted(docket_by_case[key.group(1)], key=lambda e: (e["filed"], e["docket"], e["link"]))
            text = place(text, "docket_briefs", docket_block_yaml(entries))
        path.write_text(text, encoding="utf-8")
        written += 1
    print(f"wrote briefs for {written} records")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list")
    p.add_argument("--cache", required=True)
    p = sub.add_parser("dockets")
    p.add_argument("--cache", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("--work", required=True)
    p.add_argument("--host", default="", help="fetch only files from this host")
    p.add_argument("--limit", type=int, default=0, help="fetch at most this many files")
    p.add_argument("--minutes", type=float, default=100, help="stop after this many minutes (resumable)")
    sub.add_parser("records")
    args = parser.parse_args()
    {"list": list_briefs, "dockets": list_docket_briefs, "fetch": fetch, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
