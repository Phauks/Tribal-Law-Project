#!/usr/bin/env python3
"""Federal court orders from the dockets that lawyers and readers have shared with the Free Law Project, which the Internet
Archive holds as items named gov.uscourts.<court>.<case> (rank 8 of the Jan. 1, 2027 list of new sources).

Only the courts' own papers are kept: orders, opinions, judgments, and a magistrate judge's reports and recommendations. No
one owns the copyright in those (Georgia v. Public.Resource.Org, Inc., 590 U.S. 255 (2020)). Complaints, motions, briefs and
exhibits belong to the lawyers who wrote them, so this script reads each one just far enough to see what it is and keeps none.

A paper about a child or a protected person is held back and is not named in the manifest: the rules are the ones
scripts/caselaw/state_court_opinions.py uses (decision records 0057 and 0060), and one word about a family, a protection order or abuse
is enough to hold a paper until someone reads it. Those are listed only in --private, and a docket with no other paper is not in dockets.csv.

Files, in research/acquisition/court-dockets/:
  dockets.csv   One row per docket found, with the decision (take or skip) and why.
  manifest.csv  One row per court paper stored: address, size, SHA-256, docket number, entry number, date and heading.
  read.csv      How many papers were read on each docket, so a run that stops can go on.
  nations.csv   The nations in cases whose captions the script cannot match or matches wrongly, from the papers themselves. A row
                with no nation gives a name that fits no nation record, and why.

Steps:
  list     Search the Internet Archive by party name and write dockets.csv.
  fetch    Read each docket's papers and store the courts' own, each with its text. Safe to run again.
  dates    Fill in the docket number and date a court's stamp did not give, from the paper's own caption and signature block.
  index    Add the stored files to the capture index, and their page counts to research/copy-pages.csv.
  records  Write one Unverified source record for each case. A case that already has a record gets the papers and no second record.
  nations  Put the rows of nations.csv in the records already written.

Usage:
  python3 scripts/law/court_docket_orders.py list
  python3 scripts/law/court_docket_orders.py fetch --work DIR --private DIR [--workers 4]
  python3 scripts/law/court_docket_orders.py dates | index | records | nations
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlencode

ROOT = Path(__file__).resolve().parents[2]
for place in ("scripts/captures", "scripts/law", "scripts/caselaw"):
    sys.path.insert(0, str(ROOT / place))
import capture_index  # noqa: E402
import internet_archive_volumes as volumes  # noqa: E402
import mirror_captures  # noqa: E402
import nation_names  # noqa: E402
import scan_texts  # noqa: E402
import state_court_opinions  # noqa: E402

SCRIPT = "scripts/law/court_docket_orders.py"
TOPIC = "court-dockets"
SESSION = "2027-01-01-internet-archive-volumes"
FOLDER = ROOT / "research/acquisition" / TOPIC
DOCKET_FIELDS = ["item", "decision", "reason", "court", "title", "nations"]
MANIFEST_FIELDS = ["id", "item", "url", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note", "pages", "text_bytes", "text_sha256",
                   "text_key", "docket", "entry", "filed", "heading"]
READ_FIELDS = ["item", "papers", "kept"]
BASIS_NOTE = "An order or opinion of a court has no copyright (Georgia v. Public.Resource.Org, Inc., 590 U.S. 255 (2020))."
WORDS = ["tribe", "tribes", "tribal", "pueblo", "rancheria", '"indian community"', '"indian nation"', '"band of"', '"navajo nation"', '"cherokee nation"',
         '"creek nation"', '"choctaw nation"', '"chickasaw nation"', '"oneida nation"', '"seneca nation"', '"osage nation"', '"native village"',
         '"bureau of indian affairs"', '"indian health service"']
NATIVE = re.compile(r"\b(?:Indians?|Tribes? of|Rancheria|Bands? of|Tribal (?:Court|Council|Business|Housing|Police|Casino|Gaming)|Native Village|Nation|Pueblo of|, Pueblo of|"
                    r"(?<!Spirit )(?<!One )(?<!Facio )Tribes?(?!,? (?:Inc|LLC|Express|Media|Mortgage|Called|Dynamics|Hospitality|Collective)))\b", re.I)
PRODUCT_SUITS = re.compile(r"Purdue|McKesson|Amerisource|Cardinal Health|Juul|McKinsey|Endo |Teva |Mallinckrodt|Johnson & Johnson|Eli Lilly|Express Scripts|Walgreen|CVS|"
                           r"Walmart|Actavis|Cephalon|Janssen|Insys|Abbott|AbbVie|Allergan|Altria|Meta Platforms|Tiktok|Publicis", re.I)
# Companies, and groups whose names borrow the word, that are not Native nations.
NAMESAKES = re.compile(r"Music Tribe|Empower Tribe|Tribe App|Wild Tribe Screen|Tribe Records|Tribe Mediterranean|Mi Pueblo|Soul Tribe|Holy Band|Moors\b|\bEl Tribe|Al'Maurii|"
                       r"Autochthorn|Aboriginal Republic|Eagle Band of California|Pyramid Tribe|Tribal Court Services", re.I)
# Words that mark a paper about a child, a protected person or a victim of abuse. One is enough to hold a paper until someone reads it: the
# counts state_court_opinions.py uses suit long opinions, and a short order can name a family once.
PROTECTED_TEXT = re.compile(r"\bminor child|, a minor\b|\bchild custody|custody of (?:his|her|their|the (?:couple|parties))|\b(?:his|her|their) (?:minor )?(?:son|daughter|child(?:ren)?)\b|"
                            r"\bprotection order|order (?:of|for) protection|domestic violence|domestic abuse|sexual(?:ly)? (?:abus|assault)|\brape|\b(?:elder|child) abuse|abuse of an elder|"
                            r"guardian ad litem|next friend|as (?:her|his|their) guardian|parents? and guardians?|conservator of|\bdivorce\b|found incompetent|parental rights|"
                            r"Indian Child Welfare Act|\bICWA\b|Child Protective Services|\bCPS\b", re.I)
# A paper's kind is its first heading in capitals that names one: an order word, or a filing word before any order word.
COURTS_WORD = (r"ORDER(?:ED|S)?|OPINION|JUDGMENT|MEMORANDUM DECISION|DECISION|DECREE|FINDINGS|RECOMMENDATIONS?|RECOMMENDED DISPOSITION|RULING|MANDATE")
FILING_WORD = (r"MOTIONS?|COMPLAINT|PETITION|BRIEF|RESPONSE|REPLY|NOTICE|MEMORANDUM (?:IN|OF)|STIPULAT(?:ION|ED)|DECLARATION|AFFIDAVIT|ANSWER|EXHIBIT|APPLICATION|"
               r"OBJECTIONS?|STATEMENT|SUMMONS|COVER SHEET|DISCLOSURE|CERTIFICATE|APPEARANCE|TRANSCRIPT|REQUEST|CONSENT|SETTLEMENT|CROSS-?CLAIM|COUNTERCLAIMS?")
KIND_WORD = re.compile(rf"\b(?:(?P<court>{COURTS_WORD})|(?P<filing>{FILING_WORD}))\b")
LAWYERS = re.compile(r"Attorneys? for|Counsel for|State Bar|Bar No|\bSBN\b", re.I)
FOLLOWS = "AND|OR|ON|RE|RE:|TO|OF|FOR|FROM|IN|AS|WITH|WITHOUT|THAT|UPON|AFTER|PURSUANT|BY|REGARDING|CONCERNING|UNDER|AGAINST|CONFIRMING|NUNC|NOT|ENTERED"
UNFINISHED = re.compile(r"\b(?:TO|AND|FOR|OF|THE|IN|ON|AS|BY|WITH|RE|MOTIONS?|GRANTING|DENYING|PARTIAL|SUMMARY|PRELIMINARY|[’'][A-Z]?)$|[,:’']$")
SIGNED = re.compile(r"\b(?:DISTRICT|MAGISTRATE|CIRCUIT|CHIEF|SENIOR|PRESIDING|BANKRUPTCY)\s+(?:COURT\s+)?JUDGES?\b|FOR THE COURT|PER CURIAM|Before:|, Judge\b|Judge of the|\bORDERED\b|ORDERS\b", re.I)
STAMP = re.compile(r"(?:Case|No\.|Appeal(?:: | )?)[:\s]*(\d{1,2}:\d{2}-[a-z]{2}-\d{3,6}|\d{2}-\d{2,5})\S*.{0,40}?(?:Document|Doc(?:ument)?\.?|DktEntry|ECF No\.)[:\s#]*(\d+(?:[-.]\d+)?).{0,30}?(?:Filed|Date Filed|Entered|FILED)[:\s]*(\d{1,2}/\d{1,2}/\d{2,4})", re.I | re.S)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
CIRCUITS = {"cadc": "District of Columbia", "cafc": "Federal", "ca1": "First", "ca2": "Second", "ca3": "Third", "ca4": "Fourth", "ca5": "Fifth", "ca6": "Sixth",
            "ca7": "Seventh", "ca8": "Eighth", "ca9": "Ninth", "ca10": "Tenth", "ca11": "Eleventh"}
STATES = {"al": "Alabama", "ak": "Alaska", "az": "Arizona", "ar": "Arkansas", "ca": "California", "co": "Colorado", "ct": "Connecticut", "de": "Delaware",
          "dc": "Columbia", "fl": "Florida", "ga": "Georgia", "hi": "Hawaii", "id": "Idaho", "il": "Illinois", "in": "Indiana", "ia": "Iowa", "ks": "Kansas",
          "ky": "Kentucky", "la": "Louisiana", "me": "Maine", "md": "Maryland", "ma": "Massachusetts", "mi": "Michigan", "mn": "Minnesota", "ms": "Mississippi",
          "mo": "Missouri", "mt": "Montana", "ne": "Nebraska", "nv": "Nevada", "nh": "New Hampshire", "nj": "New Jersey", "nm": "New Mexico", "ny": "New York",
          "nc": "North Carolina", "nd": "North Dakota", "oh": "Ohio", "ok": "Oklahoma", "or": "Oregon", "pa": "Pennsylvania", "ri": "Rhode Island",
          "sc": "South Carolina", "sd": "South Dakota", "tn": "Tennessee", "tx": "Texas", "ut": "Utah", "vt": "Vermont", "va": "Virginia", "wa": "Washington",
          "wv": "West Virginia", "wi": "Wisconsin", "wy": "Wyoming"}
PARTS = {"n": "Northern", "s": "Southern", "e": "Eastern", "w": "Western", "c": "Central", "m": "Middle"}


def court_name(code: str) -> str:
    """The court's name from the Free Law Project's short code ("nmd"), or "" for a court this collection leaves out."""
    if code == "uscfc":
        return "United States Court of Federal Claims"
    if code in CIRCUITS:
        return f"United States Court of Appeals for the {CIRCUITS[code]} Circuit"
    match = re.fullmatch(r"([a-z]{2})([nsewcm]?)d", code)
    if not match or match.group(1) not in STATES:
        return ""
    return f"United States District Court for the {PARTS[match.group(2)] + ' ' if match.group(2) else ''}District of {STATES[match.group(1)]}"


def tidy_title(title: str) -> str:
    """A caption in ordinary capitals, as the docket prints some of its sides all in capitals."""
    small = {"of", "the", "and", "for", "in", "on", "to", "et"}
    sides = re.sub(r"\s+", " ", title).strip().split(" v. ")
    for place, side in enumerate(sides):
        if side.upper() == side and re.search(r"[A-Z]{4}", side):
            sides[place] = " ".join(word.lower() if number and word.lower() in small else word if re.fullmatch(r"(?:[A-Z]\.)+|LLC|USA|DOI|HUD|EPA|BNSF|FZE|II|III", word)
                                    else re.sub(r"[a-z]", lambda letter: letter.group().upper(), word.lower(), count=1) for number, word in enumerate(side.split()))
    return " v. ".join(sides)


def withheld_dockets(private: Path) -> set[str]:
    """The dockets whose papers are all held back for privacy. Their captions stay out of dockets.csv too."""
    held = private / "court-dockets-held.csv"
    if not held.exists():
        return set()
    with held.open(encoding="utf-8", newline="") as handle:
        dockets = {".".join(row[0].split(".")[:4]) for row in csv.reader(handle) if row}
    kept = {row["item"] for row in volumes.read_csv(FOLDER / "manifest.csv")} if (FOLDER / "manifest.csv").exists() else set()
    return dockets - kept


def find_dockets(args) -> None:
    query = f"mediatype:texts AND identifier:gov.uscourts* AND title:({' OR '.join(WORDS)})"
    path = Path(args.work) / "dockets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = {"q": query, "fl[]": "identifier,title", "rows": 5000, "output": "json"}
    if volumes.curl(f"https://archive.org/advancedsearch.php?{urlencode(fields)}", path, 120) != "200":
        raise SystemExit("the Internet Archive's search did not answer")
    names = nation_names.NationNames()
    import congressional_documents

    rows, withheld = [], withheld_dockets(Path(args.private))
    for entry in json.loads(path.read_text(encoding="utf-8"))["response"]["docs"]:
        if entry["identifier"] in withheld:
            continue
        title = entry["title"] if isinstance(entry["title"], str) else entry["title"][0]
        court = court_name(entry["identifier"].split(".")[2])
        nations = congressional_documents.nations_in(names, tidy_title(title))
        reason = ("A bankruptcy or other court" if not court else "A suit about a product, joined with thousands of others" if PRODUCT_SUITS.search(title)
                  else "A person named Tribe" if re.search(r"^Tribe\b|^[A-Z][a-z]+ (?:[A-Z]\.? )?Tribe v\.? (?:Social|Barnhart|Astrue|Colvin|Comm)", title)
                  else "A company or group that only shares the word" if NAMESAKES.search(title)
                  else "" if nations or NATIVE.search(title) else "No Native party in the caption")
        rows.append({"item": entry["identifier"], "decision": "skip" if reason else "take", "reason": reason or "A Native party in the caption", "court": court,
                     "title": tidy_title(title), "nations": " | ".join(nations)})
    volumes.write_csv(FOLDER / "dockets.csv", DOCKET_FIELDS, rows, "item")
    print(len(rows), "dockets,", sum(row["decision"] == "take" for row in rows), "to read")


def plain_text(path: Path) -> str:
    result = subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(path), "-"], capture_output=True, timeout=300)
    return result.stdout.decode("utf-8", errors="replace") if result.returncode == 0 else ""


def in_capitals(words: str) -> bool:
    letters = [letter for letter in words if letter.isalpha()]
    return len(letters) > 4 and sum(letter.isupper() for letter in letters) / len(letters) > 0.85


def court_paper(text: str) -> str:
    """The heading of a court's own paper, or "" for a lawyer's filing or one whose kind is not plain."""
    parts = []  # a caption is often two columns, with the heading in the right one
    for line in "\n".join(text.split("\f")[:2]).splitlines()[:140]:
        line = re.sub(r"^\s*\d{1,2}\s{2,}(?=\D)", "", line)  # California's numbered lines
        parts += [cleaned for part in re.split(r"\s{3,}|\)\s|\|", line) if (cleaned := re.sub(r"\s+", " ", part).strip(" _*|)(§:"))]
    if "Respectfully submitted" in text[-4000:] or not SIGNED.search(text):
        return ""
    for number, part in enumerate(parts):
        word = KIND_WORD.search(part) if in_capitals(part) else None
        if not word:
            continue
        if word.group("filing") or LAWYERS.search("\n".join(parts[:number])):
            return ""
        heading = [part[part.rfind(",", 0, word.start()) + 1:].strip()]
        for more in parts[number + 1:number + 7]:
            if in_capitals(more) and not re.search(r"\bCOURT\b|^THIS |^BEFORE|JUDGE|\b(?:TRIBES?|BAND|INDIANS?|COMMUNITY|NATION|PLAINTIFFS?,|DEFENDANTS?,|INC|LLC|ET AL|UNITED STATES|STATE OF)\b|\bV\.?$", more):
                heading.append(more)
            elif not UNFINISHED.search(heading[-1]):  # the left column of the caption can fall between two lines of the heading
                break
        found = " ".join(heading)
        return "" if "PROPOSED" in found and "PROPOSED FINDINGS" not in found else found[:200]
    if re.search(r"\bIT IS (?:\w+ ){0,2}ORDERED\b", text) and re.search(r"(?:District|Magistrate) (?:Court )?Judge", text, re.I) and not re.search(r"stipulat|proposed order|Attorneys? for", text[:5000], re.I):
        return "ORDER"
    return ""


def read_docket(s3, bucket: str, docket: dict, work: Path, private: Path, lock) -> tuple[int, list[dict]]:
    item = docket["item"]
    listing = work / f"{item}.json"
    if volumes.curl(f"https://archive.org/metadata/{item}/files", listing, 120) != "200":
        raise RuntimeError("the Internet Archive's file list did not answer")
    files = json.loads(listing.read_text(encoding="utf-8")).get("result") or []
    listing.unlink()
    # <item>.<entry>.<attachment>.pdf: attachment 0 is the paper itself. Attachments to an order are not read.
    papers = [entry for entry in files if re.search(r"\.\d+\.0(?:_\d+)?\.pdf$", entry["name"])]
    kept = []
    for entry in papers:
        path = work / entry["name"]
        url = f"https://archive.org/download/{item}/{quote(entry['name'])}"
        try:
            code = volumes.curl(url, path, 900)
            time.sleep(0.5)
            if code != "200" or not path.exists():
                continue
            text = plain_text(path)
            heading = court_paper(text)
            if not heading:
                continue
            case = {"name": docket["title"], "name_abbreviation": docket["title"], "casebody": {"opinions": [{"text": text}]}}
            reason = state_court_opinions.sensitivity(case)
            if (not reason or reason == "estate") and PROTECTED_TEXT.search(re.sub(r"\s+", " ", text)):
                reason = "to read: may name a child or a protected person"
            if reason and reason != "estate":
                with lock, (private / "court-dockets-held.csv").open("a", encoding="utf-8") as handle:
                    handle.write(f"{entry['name']},{reason}\n")
                continue
            stamp = STAMP.search(text)
            sha = volumes.digest(path, "sha256")
            key = f"{TOPIC}/{item.removeprefix('gov.uscourts.')}/{entry['name']}"
            mark = {"records": TOPIC}
            if not mirror_captures.store(s3, bucket, key, digest=sha, content_type="application/pdf", path=path, metadata=mark):
                continue
            row = {"id": entry["name"].removesuffix(".pdf"), "item": item, "url": url, "status": "done", "http_status": code, "bytes": str(path.stat().st_size), "sha256": sha,
                   "r2_key": key, "fetched": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "pages": volumes.page_count(path),
                   "docket": stamp.group(1) if stamp else "", "entry": re.search(r"\.(\d+)\.0(?:_\d+)?\.pdf$", entry["name"]).group(1),
                   "filed": stamp.group(3) if stamp else "", "heading": heading}
            data = scan_texts.clean(text).encode("utf-8")
            text_sha = hashlib.sha256(data).hexdigest()
            text_key = key.removesuffix(".pdf") + ".txt"
            if mirror_captures.store(s3, bucket, text_key, digest=text_sha, content_type="text/plain; charset=utf-8", data=data, metadata=mark):
                row |= {"text_bytes": str(len(data)), "text_sha256": text_sha, "text_key": text_key}
            kept.append(row)
        finally:
            path.unlink(missing_ok=True)
    return len(papers), kept


def fetch(args) -> None:
    work, private = Path(args.work), Path(args.private)
    work.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    rows = {row["id"]: row for row in volumes.read_csv(FOLDER / "manifest.csv")}
    done = {row["item"]: row for row in volumes.read_csv(FOLDER / "read.csv")}
    todo = [row for row in volumes.read_csv(FOLDER / "dockets.csv") if row["decision"] == "take" and row["item"] not in done][:args.limit or None]
    print(f"{len(todo)} dockets to read", flush=True)
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    lock = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(read_docket, s3, bucket, docket, work, private, lock): docket["item"] for docket in todo}
        for number, future in enumerate(concurrent.futures.as_completed(futures), start=1):
            item = futures[future]
            try:
                papers, kept = future.result()
            except Exception as error:  # noqa: BLE001  (one docket that fails is read again by the next run)
                print(f"{number}/{len(todo)} {item}: {type(error).__name__}: {error}", flush=True)
                continue
            rows |= {row["id"]: row for row in kept}
            done[item] = {"item": item, "papers": papers, "kept": len(kept)}
            volumes.write_csv(FOLDER / "manifest.csv", MANIFEST_FIELDS, list(rows.values()), "id")
            volumes.write_csv(FOLDER / "read.csv", READ_FIELDS, list(done.values()), "item")
            print(f"{number}/{len(todo)} {item}: {papers} papers, {len(kept)} kept", flush=True)


def filed_on(row: dict) -> list[int]:
    if not row["filed"]:
        return []
    month, day, year = (int(part) for part in row["filed"].split("/"))
    return [year if year > 99 else year + 2000 if year < 50 else year + 1900, month, day]


def number_in(text: str, appeals: bool) -> str:
    """The docket number a paper's own caption prints, such as "1:18-cv-00958" or a court of appeals' "18-35704"."""
    top = text[:4000]
    match = re.search(r"\b(?:Nos?\.?|Case|Case:|#):? ?#?(\d{2}-\d{2,5})\b", top) if appeals else None
    if match:
        return match.group(1)
    match = re.search(r"\b(\d{1,2}:\d{2}-[a-zA-Z]{2}-\d{3,6})", top) or re.search(r"\b(\d{2}-[a-zA-Z]{2}-\d{3,6})", top)
    if match:
        return match.group(1).lower()
    match = re.search(r"\bC(IV|V|R)?[-. ]{0,2}(\d{2})-(\d{3,5})\b", top)
    if match:
        return f"{match.group(2)}-{'cr' if match.group(1) == 'R' else 'cv'}-{match.group(3).zfill(5)}"
    match = re.search(r"\bNos?\.?:? ?(\d{2}-\d{2,5})\b", top)
    return match.group(1) if match else ""


def date_in(text: str) -> str:
    """The day a paper was filed or signed, as MM/DD/YYYY, from the clerk's stamp at its head or the date by its signature."""
    month = "(" + "|".join(MONTHS) + r")[a-z]*\.?"
    top, end = re.sub(r"\s+", " ", text[:2500]), text.replace("\f", "\n")[-3500:]
    stamp = re.search(r"^.{0,60}?Case:? #?\d{2}-\d+.{0,40}?\b(\d{2}/\d{2}/\d{4})", top)  # an appeals court's own stamp
    if stamp:
        return stamp.group(1)
    found = re.search(rf"\bFILED\b.{{0,120}}?\b{month}\s+(\d{{1,2}}),?\s+(\d{{4}})", top, re.S | re.I)
    if found and "FILED" not in found.group(0):
        found = None
    if not found:
        # "Dated: May 26, 2009" at the start of a line, or a line with only a date on it, as a clerk's order ends.
        signed = list(re.finditer(rf"^[ \t]*(?:\d{{1,2}}[ \t]+)?(?:(?:DATED?|Dated?|ENTERED|Entered|SIGNED|Signed)\b[ :_]*(?:at [\w .,]+?)?)?[ \t]*{month}\s+(\d{{1,2}}),?\s+(\d{{4}})[ \t.]*(?:$|[ \t]{{2}})", end, re.M | re.I))
        found = signed[-1] if signed else None
    if found:
        name, day, year = found.groups()
    else:
        days = list(re.finditer(rf"\b(?:DATED|ORDERED|SIGNED|DONE|ENTERED)\b[^.]{{0,80}}?\bthis\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+day\s+of\s+{month},?\s+(\d{{4}})", end, re.S | re.I))
        if not days:
            return ""
        day, name, year = days[-1].groups()
    month_number = MONTHS.index(name[:3].lower()) + 1
    try:
        when = dt.date(int(year), month_number, int(day))
    except ValueError:
        return ""
    return when.strftime("%m/%d/%Y") if dt.date(1980, 1, 1) <= when <= dt.date.today() else ""


def dates(args) -> None:
    """Read each stored text whose stamp gave no date or no docket number, and take them from the paper itself."""
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    rows = volumes.read_csv(FOLDER / "manifest.csv")

    def fill(row: dict) -> None:
        if (row["filed"] and row["docket"]) or not row["text_key"]:
            return
        text = s3.get_object(Bucket=bucket, Key=row["text_key"])["Body"].read().decode("utf-8")
        row["docket"] = row["docket"] or number_in(text, bool(re.match(r"gov\.uscourts\.ca(?:\d+|dc|fc)\.", row["item"])))
        row["filed"] = row["filed"] or date_in(text)

    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        list(pool.map(fill, rows))
    volumes.write_csv(FOLDER / "manifest.csv", MANIFEST_FIELDS, rows, "id")
    print(sum(not row["filed"] for row in rows), "papers without a date,", sum(not row["docket"] for row in rows), "without a docket number")


def name_of(row: dict) -> str:
    """The paper's heading in ordinary capitals, such as "Order Granting Motion to Dismiss", with its date."""
    small = {"of", "the", "and", "for", "in", "on", "to", "a", "an", "re", "as", "by", "with", "from"}
    heading = row["heading"]
    # A heading read from two columns can run into the parties' names: "ORDER Dion Jackson, Kara Longie".
    for word in re.finditer(rf"\b(?:{COURTS_WORD})\b", heading):
        following = re.match(r"\s+([^\s,]+)", heading[word.end():])
        if following and not re.fullmatch(rf"&|\w+ING|{FOLLOWS}|{COURTS_WORD}", following.group(1)):
            heading = heading[:word.end()]
            break
    while (shorter := re.sub(r"[\s,(]*\b(?:TO|AND|FOR|OF|THE|IN|ON|AS|BY|WITH|RE|A|AN|PURSUANT|AT)$|[\s,(:'’/]+$", "", heading)) != heading:
        heading = shorter
    words = re.sub(r"[^\w\s,.&'’()/-]", " ", heading).split()
    name = " ".join(word.lower() if number and word.lower() in small else word.capitalize() for number, word in enumerate(words)).strip(" .,-")
    issued = filed_on(row)
    return f"{name}, {readable(issued)}" if issued else name


def readable(date: list[int]) -> str:
    """A date as the style guide writes it, such as "Sept. 4, 2018"."""
    return f"{['Jan.', 'Feb.', 'Mar.', 'Apr.', 'May', 'June', 'July', 'Aug.', 'Sept.', 'Oct.', 'Nov.', 'Dec.'][date[1] - 1]} {date[2]}, {date[0]}"


def plain_number(number: str) -> str:
    """A docket number without its division and leading zeros, so "3:18-cv-00045" and "18-cv-45" are one."""
    match = re.fullmatch(r"(?:\d{1,2}:)?(\d{2})-([a-z]{2})-0*(\d+)", number.lower())
    return "-".join(match.groups()) if match else number


def held_cases() -> dict[tuple[str, str], list[str]]:
    """The federal cases that already have a record, by court and docket number."""
    held: dict[tuple[str, str], list[str]] = {}
    for path in volumes.SOURCES.glob("*/*.yaml"):
        text = path.read_text(encoding="utf-8")
        if "\nkind: federal-case\n" not in text or f"by: {SCRIPT}" in text:
            continue
        court = re.search(r"^  authority: ['\"]?(.*?)['\"]?$", text, re.M)
        numbers = re.findall(r"(?:Docket (?:No\. )?|^  number: ['\"]?(?:Nos?\. )?)(\d{1,2}:\d{2}-[a-zA-Z]{2}-\d+|\d{2}-[a-zA-Z]{2}-\d+|\d{2}-\d{2,5})", text, re.M)
        for number in set(numbers):
            if court:
                held.setdefault((court.group(1), plain_number(number)), []).append(path.stem)
    return held


def cases() -> list[tuple[dict, list[dict]]]:
    """Each docket with a stored paper, and its papers in the order of the docket."""
    dockets = {row["item"]: row | {"title": tidy_title(row["title"])} for row in volumes.read_csv(FOLDER / "dockets.csv")}
    papers: dict[str, list[dict]] = {}
    for row in volumes.read_csv(FOLDER / "manifest.csv"):
        if row["status"] == "done" and dockets[row["item"]]["decision"] == "take":
            papers.setdefault(row["item"], []).append(row)
    return [(dockets[item], sorted(rows, key=lambda row: (filed_on(row) or [9999], int(row["entry"])))) for item, rows in sorted(papers.items())]


def number_of(papers: list[dict]) -> str:
    """The docket number most of a case's papers give."""
    numbers = [row["docket"].lower() for row in papers if row["docket"]]
    return max(set(numbers), key=lambda number: (numbers.count(number), number)) if numbers else ""


def keys_of(docket: dict, papers: list[dict], held: dict) -> tuple[list[str], bool]:
    """The records a case's papers belong to: the ones it already has, or (True) a new one."""
    already = held.get((docket["court"], plain_number(number_of(papers))))
    if already:
        return sorted(already), False
    words = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", docket["title"]).encode("ascii", "ignore").decode().lower()).strip("-").split("-")[:9]
    return [f"court-docket-{'-'.join(words)}-{docket['item'].removeprefix('gov.uscourts.').replace('.', '-')}"], True


def index(args) -> None:
    rows, held = mirror_captures.load_index(), held_cases()
    known = {row["key"] for row in rows}
    pages, added = {}, 0
    for docket, papers in cases():
        keys, _ = keys_of(docket, papers, held)
        for row in papers:
            pages[row["sha256"]] = row["pages"]
            if row["r2_key"] in known:
                continue
            when = row["fetched"][:10]
            title = f"{docket['title']}: {name_of(row)}"
            new = mirror_captures.index_row(
                key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=TOPIC, title=title, nations="",
                obtained=f"downloaded from the Internet Archive (item {row['item']}) by {SCRIPT}, {when}", links=[row["url"], f"https://archive.org/details/{row['item']}"],
                record=";".join(keys), redistribution="yes", rights=BASIS_NOTE, existing_keys=known)
            new["captured"] = when
            rows.append(new)
            known.add(row["r2_key"])
            added += 1
            if row["text_key"]:
                rows.append(new | {"key": row["text_key"], "bytes": row["text_bytes"], "sha256": row["text_sha256"], "media_type": "text/plain", "title": f"{title} (text)",
                                   "derived_from": row["r2_key"], "keep_local": "no", "obtained": f"text of {row['r2_key']}, taken with pdftotext by {SCRIPT}, {when}"})
                known.add(row["text_key"])
                added += 1
    capture_index.write_rows(rows)
    counts = {row["sha256"]: row["pages"] for row in volumes.read_csv(volumes.PAGES)} | pages
    volumes.write_csv(volumes.PAGES, ["sha256", "pages"], [{"sha256": sha, "pages": count} for sha, count in counts.items()], "sha256")
    print(f"{added} files added to the capture index")


def nations_by_hand() -> dict[str, list[dict]]:
    """The rows of nations.csv, by docket."""
    found: dict[str, list[dict]] = {}
    for row in volumes.read_csv(FOLDER / "nations.csv"):
        found.setdefault(row["item"], []).append(row)
    return found


def nations_in_case(rows: list[dict], checked: str) -> dict:
    """A record's nations_in_case, from a docket's rows in nations.csv."""
    named = [{field: row[field] for field in ("nation", "named_as", "role", "note") if row[field]} for row in rows if row["nation"]]
    not_linked = [{"named_as": row["named_as"], "reason": row["note"]} for row in rows if not row["nation"]]
    return {"checked": checked, "named": named} | ({"not_linked": not_linked} if not_linked else {})


def nations(args) -> None:
    """Put the nations in nations.csv in the records already written. Running it again changes nothing."""
    import yaml

    by_hand, held, changed = nations_by_hand(), held_cases(), 0
    for docket, papers in cases():
        rows = by_hand.get(docket["item"])
        if not rows:
            continue
        for key in keys_of(docket, papers, held)[0]:
            path = volumes.SOURCES / key[0] / f"{key}.yaml"
            record = yaml.safe_load(path.read_text(encoding="utf-8"))
            if record["review"]["by"] != SCRIPT:
                continue
            tribes = list(dict.fromkeys(row["nation"] for row in rows if row["nation"]))
            case = nations_in_case(rows, record["nations_in_case"]["checked"])
            if record.get("tribes", []) == tribes and record["nations_in_case"] == case:
                continue
            case["checked"] = dt.date.today().isoformat()
            updated = {}
            for field, value in record.items():
                if field == "nations_in_case":
                    updated |= ({"tribes": tribes} if tribes else {}) | {"nations_in_case": case}
                elif field != "tribes":
                    updated[field] = value
            path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(updated, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
            changed += 1
    print(f"{changed} records changed")


def nations_in_caption(names, docket: dict) -> list[dict]:
    """How the caption names each nation found in it, by the side of the case it is on."""
    import congressional_documents

    named = []
    for side in re.split(r" v\.? ", docket["title"]):
        side = re.sub(r",? et al\.?$", "", side).strip()
        role = "government" if re.search(r"Hous|Casino|Enterprise|Council|Court|Inc\b|LLC|Corp|Hospital|Authority|Board|Gaming|Resort|College|School|Entertainment|Bank|Utility|Police|Health|Head Start", side) else "party"
        named += [{"nation": nation, "named_as": side, "role": role} for nation in congressional_documents.nations_in(names, side) if nation not in {entry["nation"] for entry in named}]
    return named


def records(args) -> None:
    import yaml

    names, by_hand = nation_names.NationNames(), nations_by_hand()
    held, today = held_cases(), dt.date.today()
    written = joined = 0
    for docket, papers in cases():
        keys, is_new = keys_of(docket, papers, held)
        if not is_new:
            joined += 1
            continue
        # The record opens on the longest paper, which is most often the court's main opinion.
        main_paper = max(papers, key=lambda row: int(row["pages"] or 0))
        number, issued = number_of(papers), filed_on(main_paper)
        citation = {"type": "legal_case", "title": docket["title"], "authority": docket["court"]}
        if number:
            citation["number"] = number
        citation |= {"URL": f"https://archive.org/details/{docket['item']}", "accessed": {"date-parts": [[today.year, today.month, today.day]]}}
        if issued:
            citation["issued"] = {"date-parts": [issued]}
        days = sorted(filed_on(row) for row in papers if row["filed"])
        span = "" if not days else f", dated {readable(days[0])}" if days[0] == days[-1] else f", dated from {readable(days[0])} to {readable(days[-1])}"
        link = f"https://archive.org/details/{docket['item']}"
        case = nations_in_case(by_hand[docket["item"]], today.isoformat()) if docket["item"] in by_hand else {"checked": today.isoformat(), "named": nations_in_caption(names, docket)}
        tribes = list(dict.fromkeys([entry["nation"] for entry in case["named"]] + ([] if docket["item"] in by_hand else volumes.several(docket["nations"]))))
        record = {"key": keys[0], "kind": "federal-case", "citation": citation, "original_link": link, "retrieved": papers[0]["fetched"][:10],
                  "file": {"storage_key": main_paper["r2_key"], "checksum": main_paper["sha256"], "media_type": "application/pdf", "bytes": int(main_paper["bytes"])},
                  "rights": {"status": "no-permission-needed", "basis": "government-edict", "basis_note": BASIS_NOTE, "redistribution": True},
                  "tribes": tribes, "nations_in_case": case, "jurisdictions": [{"level": "federal"}], "topics": ["federal-court-indian-law"],
                  "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
                  "notes": f"Docket {number or 'number not read'}. The site keeps {len(papers)} of the court's own paper{'s' if len(papers) > 1 else ''} in this case{span}. This record opens on the longest, "
                           f"{name_of(main_paper)} (docket entry {main_paper['entry']}). They are the papers people shared through the Free Law Project's RECAP collection, not the whole docket. "
                           f"Generated by {SCRIPT}; not yet read by a person (Unverified).",
                  "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                             "checks": [{"check": "court paper", "result": "agree", "detail": "Each paper's heading and a judge's name or signature line, matched by the script."}]}}
        path = volumes.SOURCES / keys[0][0] / f"{keys[0]}.yaml"
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump({field: value for field, value in record.items() if value}, sort_keys=False, allow_unicode=True,
                                                                      width=float("inf"))), encoding="utf-8")
        written += 1
    print(f"{written} records written, {joined} cases joined to records already held")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["list", "fetch", "dates", "index", "records", "nations"])
    parser.add_argument("--work", default="/tmp/court-dockets", help="folder for the downloads, each deleted once read")
    parser.add_argument("--private", default="/tmp/court-dockets-private", help="folder for the list of papers held for privacy; never in git")
    parser.add_argument("--workers", type=int, default=4, help="dockets read at a time (the playbook's limit for one host is 4)")
    parser.add_argument("--limit", type=int, default=0, help="read only this many dockets, to try the rules")
    args = parser.parse_args()
    {"list": find_dockets, "fetch": fetch, "dates": dates, "index": index, "records": records, "nations": nations}[args.command](args)


if __name__ == "__main__":
    main()
