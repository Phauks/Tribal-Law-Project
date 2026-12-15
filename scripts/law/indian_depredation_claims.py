#!/usr/bin/env python3
"""Published records of the Indian depredation claims (corpus gap rank 23, Dec. 15, 2026).

By the Act of March 3, 1891 (26 Stat. 851), the Court of Claims heard claims by citizens (from 1915, inhabitants,
38 Stat. 791) for property that Indians of a band, tribe or nation in amity with the United States took or destroyed.
The National Archives keeps the case files in Record Group 123 ("Indian Depredation Case Files", series 2734773):
cases numbered 1 to 10,842, filed from March 5, 1891, to March 17, 1894 (and one in 1917), 332.5 linear feet, not
digitized. Copies of those files would mean a request to the National Archives, which the acquisition rules forbid
(research/acquisition/playbook.md), so Trevor chose on Dec. 15, 2026 to collect by script what is published:

  opinions        The Court of Claims' published opinions in these cases, from the Caselaw Access Project's volumes of
                  the Court of Claims Reports (volumes 22 to 62, 1887-1923), found by the court's own docket label
                  ("Indian Depredations, No. 1549"), a caption naming the Indians as defendants with the United States,
                  or a short list read by hand (OPINIONS_READ). Writes opinions.csv: every case found, its claim
                  numbers, the record that holds it, or why none is written (an appeal summary of a Supreme Court
                  decision, which has its own record).
  opinion-records Writes a federal-case record for each opinion no record holds, files the court's opinion as a page in
                  the bucket (federal-court-opinions/us-ct-cl/...), and tags every depredation opinion's record, old or
                  new, with the topic indian-depredation-claims.
  search          GovInfo's full-text search of the Serial Set for "Indian depredation", "Indian depredations",
                  "depredation claims" and "depredations committed by", and titles with "depredation"; reads each
                  package's summary into packages.csv, leaving out packages a record already holds.
  triage          Downloads each candidate of up to --max-pages pages, counts the words about depredation claims in its
                  text layer (pdftotext), and decides keep or not by the rule in keep_rule(); larger volumes are kept
                  only when they are the Attorney General's annual reports (whose Indian depredation section gave the
                  claims' yearly account) or lists of private claims. Writes triage.csv and the download list
                  (manifest.csv, the playbook's columns); kept PDFs stay in --work for fetch.
  fetch           Stores each kept PDF in the bucket at serial-set/<package>.pdf (checked as a PDF and by SHA-256),
                  from --work when triage left it there, else from GovInfo.
  index           Adds the stored files to the capture index (capture_index.write_rows; page counts from GovInfo).
  records         Writes one congressional-document record per stored package, Unverified (as
                  scripts/law/serial_set_govinfo.py does), with the topic indian-depredation-claims.

Run from the repository root (DATA_GOV_API_KEY for GovInfo; R2 keys for the bucket):

    python3 scripts/law/indian_depredation_claims.py opinions --work DIR
    python3 scripts/law/indian_depredation_claims.py opinion-records --work DIR [--file]
    python3 scripts/law/indian_depredation_claims.py search
    python3 scripts/law/indian_depredation_claims.py triage --work DIR [--workers 12]
    python3 scripts/law/indian_depredation_claims.py fetch --work DIR
    python3 scripts/law/indian_depredation_claims.py index
    python3 scripts/law/indian_depredation_claims.py records
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
sys.path.insert(0, str(ROOT / "scripts/law"))
sys.path.insert(0, str(ROOT / "scripts/caselaw"))
import capture_index  # noqa: E402
import mirror_captures  # noqa: E402
import serial_set_govinfo as serial  # noqa: E402

SCRIPT = "scripts/law/indian_depredation_claims.py"
FOLDER = ROOT / "research/acquisition/indian-depredation-claims"
OPINIONS = FOLDER / "opinions.csv"
PACKAGES = FOLDER / "packages.csv"
TRIAGE = FOLDER / "triage.csv"
MANIFEST = FOLDER / "manifest.csv"
SOURCES = ROOT / "content/sources"
SESSION = "2026-12-15-indian-depredation-claims"
TOPIC = "indian-depredation-claims"
AGENT = "TribalLawProject/1.0 (research archive)"
STATIC = "https://static.case.law"
VOLUMES = range(22, 63)  # Court of Claims Reports, 1887-1923: the Act's years with a margin on each side

# ---------------------------------------------------------------- the Court of Claims' opinions

DOCKET = re.compile(r"Indian\s+Depre\w+\s*,?\s*(?:Nos?\.?\s*)?([\d][\d, and]*\d|\d)", re.I)
CAPTION = re.compile(r"UNITED STATES,? (?:AND|&) (?:THE )?[A-Z][A-Za-z.,' -]*(?:INDIANS|TRIBES?|NATION|BANDS?)", re.I)
APPEAL = re.compile(r"(\d+)\s*U\.\s?S\.(?:\s?R\.)?,?\s*(\d+)")
SUMMARY = re.compile(r"^[^\[(]{0,300}[\[(]([^\])]*(?:C\.\s?Cls\.|U\.\s?S\.)[^\])]*)[\])]")
# Cases the docket label and caption miss, each read by hand on Dec. 15, 2026: the court's opinions in depredation
# cases printed without the label, and its rulings on the Act itself (attorney's fees, the 1915 reinstatements).
OPINIONS_READ = {
    ("28", "Beddo v. United States"), ("28", "Baker v. United States"), ("29", "Giddings v. United States"),
    ("29", "Love v. United States"), ("31", "Leighton v. United States"), ("31", "Johnson v. United States"),
    ("32", "Stone v. United States"), ("32", "Gorham v. United States"), ("33", "Navarre v. United States"),
    ("34", "Collier v. United States"), ("36", "Montoya v. United States"), ("36", "Conners v. United States"),
    ("44", "Campbell v. United States"), ("44", "Hayes v. United States"), ("44", "Byrd v. United States"),
    ("46", "Brandon v. United States"), ("47", "Brandon v. United States"), ("48", "Church v. United States"),
    ("49", "Thurston v. United States"), ("50", "In re Reinstatement of Indian Depredation Cases"),
    ("57", "Stanton v. United States"),
}
# Captions the caption test matches that are not depredation claims: Native nations' own claims against the United States.
NOT_DEPREDATION = {"Western Cherokee Indians v. United States", "Sisseton & Wahpeton Bands v. United States", "Choctaw v. United States"}
# The Supreme Court's decisions on depredation claims (appeals from the Court of Claims and suits over claimants'
# attorney's fees), found in the Caselaw Access Project's volumes 138-256 of the United States Reports by the same
# words and each read by hand on Dec. 15, 2026. Their records come from scripts/caselaw/supreme_court_native_cases.py.
SUPREME_COURT_CASES = {
    "160 U.S. 546": "Johnson v. United States", "161 U.S. 72": "Ball v. Halsell", "161 U.S. 291": "Leighton v. United States",
    "161 U.S. 297": "Marks v. United States", "164 U.S. 380": "Stone v. United States",
    "164 U.S. 686": "United States v. Northwestern Express, Stage & Transportation Co.", "165 U.S. 316": "United States v. Gorham",
    "173 U.S. 77": "United States v. Navarre", "173 U.S. 79": "Collier v. United States", "173 U.S. 439": "Yerke v. United States",
    "174 U.S. 373": "Price v. United States & Osage Indians", "178 U.S. 280": "Corralitos Co. v. United States",
    "179 U.S. 96": "United States v. Andrews", "180 U.S. 261": "Montoya v. United States", "180 U.S. 271": "Conners v. United States",
    "186 U.S. 153": "Nesbitt v. United States", "193 U.S. 451": "Gagnon v. United States", "195 U.S. 469": "United States v. Martinez",
    "210 U.S. 168": "Sanderson v. United States", "232 U.S. 469": "Thurston v. United States", "250 U.S. 208": "Capital Trust Co. v. Calhoun",
    "251 U.S. 382": "Rex v. United States", "253 U.S. 170": "Calhoun v. Massie",
}
SUPREME_COURT_LIST = FOLDER / "supreme-court.csv"
OPINION_FIELDS = ["citation", "name", "date", "claim_numbers", "how", "kind", "record", "status", "link"]


def get(url: str, attempts: int = 5) -> bytes:
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=300) as response:
                return response.read()
        except Exception:  # noqa: BLE001  (retried, then raised)
            if attempt == attempts - 1:
                raise
            time.sleep([2, 4, 8, 16, 60][attempt])
    raise RuntimeError(url)


def read_csv(path: Path) -> list[dict]:
    return serial.read_csv(path)


def write_csv(path: Path, fields: list[str], rows: list[dict], sort: str) -> None:
    serial.write_csv(path, fields, rows, sort)


def volume_zip(work: Path, volume: int) -> zipfile.ZipFile:
    path = work / "us-ct-cl" / f"{volume}.zip"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(f"{STATIC}/us-ct-cl/{volume}.zip"))
    return zipfile.ZipFile(path)


def case_text(case: dict) -> str:
    body = case.get("casebody") or {}
    return (body.get("head_matter") or "") + "\n" + "\n".join(opinion.get("text") or "" for opinion in body.get("opinions", []))


def found_cases(work: Path) -> list[dict]:
    """Every depredation case in the volumes, with the full case for writing."""
    found = []
    for volume in VOLUMES:
        archive = volume_zip(work, volume)
        for name in archive.namelist():
            if not (name.startswith("json/") and name.endswith(".json")):
                continue
            case = json.loads(archive.read(name))
            text = case_text(case)
            if not re.search(r"depredation", text, re.I) or not re.search(r"\bIndians?\b|\btribes?\b|\bband\b", text, re.I):
                continue
            head = " ".join(((case.get("casebody") or {}).get("head_matter") or "").split())
            short = case.get("name_abbreviation") or ""
            docket = DOCKET.search(head[:700])
            caption = CAPTION.search(head[:600] + " " + (case.get("name") or ""))
            if short in NOT_DEPREDATION:
                continue
            how = "docket label" if docket else "caption" if caption else "read by hand" if (str(volume), short) in OPINIONS_READ else ""
            if not how:
                continue
            # The Reports print a summary of each Supreme Court decision on appeal, headed by the citations in brackets.
            bracket = SUMMARY.search(head[:400])
            summary = bool(bracket)
            us_cite = APPEAL.search(bracket.group(1)) if bracket else None
            found.append({"volume": str(volume), "file": name.split("/")[-1], "case": case, "how": how,
                          "claim_numbers": re.sub(r"\s*and\s*|\s+", ",", docket.group(1)).strip(",").replace(",,", ",") if docket else "",
                          "summary": summary, "us_cite": f"{us_cite.group(1)} U.S. {us_cite.group(2)}" if us_cite else "", "head": head})
    return found


def opinions(args) -> None:
    """List the depredation opinions and which record holds each (opinions.csv); writes no record."""
    from state_court_opinions import existing_citations  # noqa: PLC0415
    work = Path(args.work)
    _, cites, ours = existing_citations(SESSION)
    mine = {path_link: path.stem for path_link, path in ours.items()}
    held = held_cites()
    rows = []
    for item in found_cases(work):
        case = item["case"]
        cite = " ".join(((case.get("citations") or [{}])[0].get("cite") or "").split())
        link = f"{STATIC}/us-ct-cl/{item['volume']}/html/{item['file'].removesuffix('.json')}.html"
        record = mine.get(link) or held.get(cite, "")
        if item["summary"] and item["us_cite"]:
            status = f"appeal summary: the Supreme Court's decision ({item['us_cite']}), printed in the Court of Claims Reports; the Supreme Court case's record holds it"
        else:
            status = "held" if record else "to write"
        rows.append({"citation": cite, "name": case.get("name_abbreviation"), "date": case.get("decision_date") or "",
                     "claim_numbers": item["claim_numbers"], "how": item["how"], "kind": "appeal summary" if item["summary"] else "opinion",
                     "record": record, "status": status, "link": link})
    FOLDER.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda row: (int(row["citation"].split()[0]) if row["citation"] else 0, int(row["citation"].split()[-1]) if row["citation"] else 0))
    with OPINIONS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OPINION_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    counts = {status: sum(1 for row in rows if row["status"].split(":")[0] == status) for status in ("held", "to write", "appeal summary")}
    print(f"{len(rows)} depredation opinions and summaries; {counts}")


def held_cites() -> dict[str, str]:
    """Record keys by "volume Ct. Cl. page" citation, from every case record's citation and notes."""
    import yaml  # noqa: PLC0415
    held = {}
    for path in SOURCES.rglob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        if "type: legal_case" not in text or "Ct. Cl" not in text and "C. Cls" not in text:
            continue
        record = yaml.safe_load(text)
        citation = record.get("citation") or {}
        if citation.get("volume") and citation.get("page") and "Ct" in str(citation.get("container-title")):
            held.setdefault(f"{citation['volume']} Ct. Cl. {citation['page']}", path.stem)
        for match in re.finditer(r"\b(\d+) (?:Ct\. ?Cl\.|C\. ?Cls\.(?: R\.)?),? (\d+)\b", str(record.get("notes") or "")):
            held.setdefault(f"{match.group(1)} Ct. Cl. {match.group(2)}", path.stem)
    return held


def add_topic(path: Path) -> bool:
    """Tag a record with the topic by text, so nothing else in it changes; False when it has it already."""
    text = path.read_text(encoding="utf-8")
    if re.search(rf"^- {TOPIC}$", text, re.M):
        return False
    if re.search(r"^topics:\n", text, re.M):
        text = re.sub(r"^topics:\n", f"topics:\n- {TOPIC}\n", text, count=1, flags=re.M)
    elif re.search(r"^topics: \[\]$", text, re.M):
        text = re.sub(r"^topics: \[\]$", f"topics:\n- {TOPIC}", text, count=1, flags=re.M)
    else:
        text = text.replace("\nfound_in:", f"\ntopics:\n- {TOPIC}\nfound_in:", 1)
    path.write_text(text, encoding="utf-8")
    return True


def opinion_records(args) -> None:
    """Write a record for each opinion no record holds, file its page, and tag every depredation opinion's record."""
    import yaml  # noqa: PLC0415
    from state_court_opinions import (FEDERAL_CAPTURE_TOPIC, RIGHTS_NOTE, case_title, court_title, dump, opinion_page,  # noqa: PLC0415
                                      parse_cite, readable, slug, specific_names, GENERIC_NATION_NAMES, existing_citations, tidy_capitals)
    from supreme_court_native_cases import Nations  # noqa: PLC0415
    from nation_names import NationNames  # noqa: PLC0415
    work = Path(args.work)
    rows = {row["link"]: row for row in read_csv(OPINIONS)}
    keys, _, ours = existing_citations(SESSION)
    keys |= {path.stem for path in ours.values()}
    nations, names = Nations(), NationNames()
    today = dt.date.today().isoformat()
    pages, written, tagged = [], 0, 0
    for item in found_cases(work):
        case = item["case"]
        link = f"{STATIC}/us-ct-cl/{item['volume']}/html/{item['file'].removesuffix('.json')}.html"
        row = rows[link]
        if row["status"] != "to write" and not (row["record"] and link in ours):
            if row["record"]:
                path = next(iter(SOURCES.glob(f"*/{row['record']}.yaml")), None)
                tagged += bool(path and add_topic(path))
            continue
        year = (case.get("decision_date") or "0000")[:4]
        base = f"{slug(case_title(case) or 'case')}-{year}-ct-cl"
        key = ours[link].stem if link in ours else base
        number = 2
        while key in keys and link not in ours:
            key, number = f"{base}-{number}", number + 1
        keys.add(key)
        cite_list = [c["cite"] for c in case.get("citations") or [] if c.get("cite")]
        first = parse_cite(cite_list[0]) if cite_list else None
        # The Reports print the caption in capitals ("THE UNITED STATES AND THE COMANCHE INDIANS"); the matchers read it in mixed case.
        caption = tidy_capitals(re.split(r"[\[(]", item["head"])[0][:400])
        named, not_linked = nations.propose(caption or case.get("name") or "")
        named = specific_names(named)
        for nation, named_as in names.named(caption):
            if nation not in {n["nation"] for n in named} and named_as.strip().lower() not in GENERIC_NATION_NAMES:
                named.append({"nation": nation, "named_as": named_as, "role": "party",
                              "note": "Matched by the script to a name the nation record gives; not yet checked."})
                not_linked = [n for n in not_linked if named_as.lower() not in n["named_as"].lower() and n["named_as"].lower() not in named_as.lower()]
        date_parts = [int(part) for part in (case.get("decision_date") or year).split("-") if part]
        citation = {"type": "legal_case", "title": case_title(case), "authority": court_title((case.get("court") or {}).get("name"), first[1] if first else "", int(year))}
        if first:
            citation |= {"container-title": first[1], "volume": first[0], "page": first[2]}
        citation |= {"issued": {"date-parts": [date_parts]}, "URL": link, "accessed": {"date-parts": [[int(part) for part in today.split("-")]]}}
        claims = item["claim_numbers"]
        if item["summary"]:
            # A Supreme Court decision on appeal that the United States Reports do not print: the Court of Claims
            # Reports' summary is its only printing.
            citation["authority"] = "Supreme Court of the United States"
        how = {"docket label": "the court's docket label for an Indian depredation case", "caption": "a caption naming Indians as defendants with the United States",
               "read by hand": "a reading of the opinion, which concerns the Indian depredation claims"}[item["how"]]
        record = {
            "key": key, "kind": "federal-case", "citation": citation, "original_link": link, "retrieved": today, "archives": [],
            "history": {"status": "live", "last_checked": today},
            "rights": {"status": "no-permission-needed", "basis": "government-edict", "basis_note": RIGHTS_NOTE, "redistribution": True},
            **({"tribes": [n["nation"] for n in named]} if named else {}),
            "nations_in_case": {"checked": today, "named": named, **({"not_linked": not_linked} if not_linked else {})},
            "jurisdictions": [{"level": "federal"}],
            "topics": ["federal-court-indian-law", TOPIC],
            "found_in": [SESSION],
            "notes": (f"Published at {'; '.join(cite_list)}. Decided by the {citation['authority']}"
                      + (f" on {readable(case['decision_date'])}" if case.get("decision_date") else "")
                      + (f". An Indian depredation case under the Act of March 3, 1891 (26 Stat. 851); the court's claim number{'s' if ',' in claims else ''} {claims.replace(',', ', ')}, "
                         "which is also the number of its case file in the National Archives (Record Group 123, Indian Depredation Case Files)" if claims else
                         ". Concerns the Indian depredation claims under the Act of March 3, 1891 (26 Stat. 851)")
                      + (". The Supreme Court's decision on appeal, not printed in the United States Reports; this is the Court of Claims Reports' summary of it" if item["summary"] else "")
                      + f". Found by {SCRIPT} in the Caselaw Access Project's volumes of the Court of Claims Reports, by {how}."),
            "review": {"status": "unverified", "by": SCRIPT, "date": today, "checks": [
                {"check": "Indian depredation case: the court's docket label, the caption or a reading of the opinion", "result": "agree", "detail": item["how"]},
                {"check": "Nations named in the caption, matched to nation records by name", "result": "agree" if not not_linked else "missing",
                 "detail": f"{len(named)} matched, {len(not_linked)} not linked"}]},
        }
        path = SOURCES / key[0] / f"{key}.yaml"
        path.write_text(unicodedata.normalize("NFC", dump(record)), encoding="utf-8")
        written += 1
        row.update(record=key, status="written")
        if args.file:
            capture = f"{FEDERAL_CAPTURE_TOPIC}/us-ct-cl/{item['volume']}/{item['file'].removesuffix('.json')}.html"
            pages.append((capture, opinion_page(case, capture, link), record))
    with OPINIONS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OPINION_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows.values())
    # The Supreme Court's depredation cases: tag the records that hold them, and list the ones no record holds yet.
    court = {}
    for path in SOURCES.rglob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        if "container-title: U.S.\n" in text and "Supreme Court of the United States" in text:
            citation = yaml.safe_load(text).get("citation") or {}
            court.setdefault(f"{citation.get('volume')} U.S. {citation.get('page')}", path)
    listed = []
    for cite, name in SUPREME_COURT_CASES.items():
        path = court.get(cite)
        tagged += bool(path and add_topic(path))
        listed.append({"citation": cite, "name": name, "record": path.stem if path else "", "status": "held" if path else "no record yet"})
    with SUPREME_COURT_LIST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["citation", "name", "record", "status"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(listed)
    if args.file and pages:
        s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
        index = capture_index.read_rows()
        by_key = {row["key"]: row for row in index}
        for capture, data, record in pages:
            digest = hashlib.sha256(data).hexdigest()
            if not mirror_captures.store(s3, bucket, capture, digest=digest, content_type="text/html; charset=utf-8", data=data, metadata={"captured": today}):
                sys.exit(f"verification failed for {capture}")
            new = {field: "" for field in capture_index.FIELDS}
            new |= {"key": capture, "bytes": len(data), "sha256": digest, "media_type": "text/html", "topic": FEDERAL_CAPTURE_TOPIC,
                    "title": record["citation"]["title"], "nations": ";".join(record.get("tribes", [])),
                    "obtained": f"built from the Caselaw Access Project's files, {today}", "link": record["original_link"], "captured": today,
                    "records": record["key"], "record_kinds": "source", "rights": mirror_captures.TOPIC_RIGHTS[FEDERAL_CAPTURE_TOPIC],
                    "redistribution": "yes", "keep_local": "no", "orphan": "no"}
            if capture in by_key:
                by_key[capture].update(new)
            else:
                index.append(new)
                by_key[capture] = new
        capture_index.write_rows(index)
    print(f"{written} records written, {len(pages)} pages filed, {tagged} held records tagged {TOPIC}")


# ---------------------------------------------------------------- the Serial Set

QUERIES = {
    "indian-depredation": 'collection:SERIALSET AND "Indian depredation"',
    "indian-depredations": 'collection:SERIALSET AND "Indian depredations"',
    "depredation-claims": 'collection:SERIALSET AND "depredation claims"',
    "depredations-committed-by": 'collection:SERIALSET AND "depredations committed by"',
    "title": "collection:SERIALSET AND title:depredation",
}
PACKAGE_FIELDS = serial.PACKAGE_FIELDS + ["queries"]
TRIAGE_FIELDS = ["package", "date_issued", "pages", "title", "depredation_words", "claim_words", "indian_words", "keep", "reason"]
# Big volumes (over --max-pages) kept without a reading: their whole subject or a standing section concerns the claims.
BIG_KEEP = re.compile(r"^Annual Report of the Attorney[- ]General of the United States|List of private claims|"
                      r"alphabetical list of private claims|Record and index of private claims|Digested summary and alphabetical list of private claims", re.I)
WORDS = {
    "depredation_words": re.compile(r"depredation", re.I),
    "claim_words": re.compile(r"Indian depredation|depredation claims?|depredations? committed by (?:the )?(?:\w+ )?Indians|Indian Depredations?,? No|Indian depredation act", re.I),
    "indian_words": re.compile(r"\bIndians?\b|\btribes?\b", re.I),
}


def search(args) -> None:
    """GovInfo's searches, less packages a record holds, into packages.csv (with each package's summary)."""
    held = serial.held_packages()
    found: dict[str, set] = {}
    for name, query in QUERIES.items():
        results = serial.search(query)
        if name == "title":
            results = [row for row in results if "depredation" in (row.get("title") or "").lower()]
        for row in results:
            found.setdefault(row["packageId"], set()).add(name)
        print(f"{name}: {len(results)}", flush=True)
    known = {row["package"]: row for row in read_csv(PACKAGES)}
    wanted = sorted(package for package in found if package not in held)

    def one(package: str) -> dict:
        row = known.get(package) or serial.summary_row(package, "depredation")
        return row | {"queries": ";".join(sorted(found[package]))}

    with cf.ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(one, wanted))
    write_csv(PACKAGES, PACKAGE_FIELDS, rows, "package")
    print(f"{len(found)} packages found, {len(found) - len(wanted)} already held, {len(rows)} listed")


# Volumes of general business that name the claims among much else: an index of documents, a journal, a pension or
# payroll list. Kept only when the claims fill a long part of them.
GENERAL = re.compile(r"^(?:Index|Indexes|Finding list|List of reports|Journal of|Clerks and employ|Receipts and (?:expenditures|disbursements)|"
                     r"Pensions and increase|Changes in|Property in possession|United States senators|Official congressional directory|"
                     r"Catalogue|Checklist|Table of|Executive documents printed|The reports of committees|Report of expenditures|Expenditures|Consolidated index|"
                     r"References to laws|Reports to be made to Congress|Standing and select committees|Rules of the|Alphabetical list of members|"
                     r"Miscellaneous documents printed|Public documents,? printed|A list of reports|Cost of printing|Building for|Annual report of the American Historical|Report of the Clerk of the House|"
                     r"(?:Annual )?report of (?:[\w. ]+, )?(?:the )?Secretary of the (?:United States )?Senate)", re.I)
# Appropriation bills and estimates: kept when they say more than one line about paying the judgments.
MONEY = re.compile(r"appropriation|deficienc|estimates", re.I)
OTHER_DEPREDATIONS = re.compile(r"timber|mail|waterfowl|French|spoliation|France|Spanish|post office", re.I)
# Claims commissions of other wars, whose papers cite the Indian depredation claims only as a precedent.
OTHER_CLAIMS = re.compile(r"Spanish Treaty Claims", re.I)


def keep_rule(counts: dict, pages: int, title: str) -> tuple[str, str]:
    """Keep a document about Indian depredation claims, not one that names them in passing."""
    claims, words, indians = counts["claim_words"], counts["depredation_words"], counts["indian_words"]
    named = f"names Indian depredation claims {claims} times and depredation {words} times in {pages} pages"
    if BIG_KEEP.search(title):
        return "yes", f"{named}; the Attorney General's report, whose section on the Indian depredation claims gave their yearly account, or a list of private claims"
    if GENERAL.search(title):
        return "no", f"{named}: an index, journal, account or list of general business"
    if MONEY.search(title):
        return ("yes", f"{named}, an appropriation paying the claims") if claims >= 5 else ("no", f"{named}: an appropriation bill or estimate naming the claims in passing")
    if OTHER_CLAIMS.search(title):
        return "no", f"{named}: another claims commission, citing these claims as a precedent"
    if not claims and OTHER_DEPREDATIONS.search(title):
        return "no", f"{named}: depredations of another kind (timber, mail, French spoliations)"
    if pages > 60 and claims < 10 and not re.search(r"depredation", title, re.I):
        return "no", f"{named}: a long document that names them in passing"
    # A single mention is often only the name of the House Committee on Indian Depredation Claims.
    if claims >= 3 or (claims >= 1 and words >= 3) or (claims >= 2 and pages <= 20):
        return "yes", named
    if re.search(r"depredation", title, re.I) and indians and not OTHER_DEPREDATIONS.search(title):
        return "yes", f"the title names depredations and the text names Indians ({named})"
    if words >= max(3, pages // 4) and indians >= 3:
        return "yes", f"{named}, with Indians"
    return "no", f"{named}: in passing"


def triage(args) -> None:
    """Download and read each candidate (or keep a big volume by its title), and decide which to keep."""
    work = Path(args.work) / "serial-set"
    work.mkdir(parents=True, exist_ok=True)
    packages = {row["package"]: row for row in read_csv(PACKAGES)}
    decided = {row["package"]: row for row in read_csv(TRIAGE)}
    lock = threading.Lock()

    def save() -> None:
        write_csv(TRIAGE, TRIAGE_FIELDS, list(decided.values()), "package")

    def one(row: dict) -> None:
        package = row["package"]
        pages = int(row["pages"] or 0)
        out = {"package": package, "date_issued": row["date_issued"], "pages": row["pages"], "title": row["title"],
               "depredation_words": "", "claim_words": "", "indian_words": ""}
        if pages > args.max_pages:
            keep = bool(BIG_KEEP.search(row["title"]))
            out |= {"keep": "yes" if keep else "no",
                    "reason": ("a volume whose standing section or whole subject is claims (the Attorney General's report, a list of private claims)" if keep
                               else f"a volume of {pages} pages (journal, annual report, estimates or compilation) that names depredations in passing; not read")}
        else:
            path = work / f"{package}.pdf"
            if not (path.exists() and path.read_bytes()[:5] == b"%PDF-"):
                result = subprocess.run(["curl", "-sL", "-m", "1800", "-A", AGENT, "-o", str(path), "-w", "%{http_code}", serial.pdf_link(package)],
                                        capture_output=True, text=True)
                if result.stdout.strip() != "200" or not path.exists() or path.read_bytes()[:5] != b"%PDF-":
                    out |= {"keep": "", "reason": f"not read: HTTP {result.stdout.strip()}"}
                    path.unlink(missing_ok=True)
                    with lock:
                        decided[package] = out
                    return
            text = subprocess.run(["pdftotext", "-q", str(path), "-"], capture_output=True, text=True, errors="ignore").stdout
            counts = {name: len(pattern.findall(text)) for name, pattern in WORDS.items()}
            keep, reason = keep_rule(counts, pages, row["title"])
            out |= {name: str(value) for name, value in counts.items()} | {"keep": keep, "reason": reason}
            if keep != "yes":
                path.unlink(missing_ok=True)
        with lock:
            decided[package] = out
            if len(decided) % 50 == 0:
                save()
                print(f"{len(decided)} decided, {sum(r['keep'] == 'yes' for r in decided.values())} kept", flush=True)

    # A document read before is decided again from its counts, so a change to the rule needs no new download.
    for package, row in decided.items():
        if row["depredation_words"] != "":
            counts = {name: int(row[name]) for name in WORDS}
            row["keep"], row["reason"] = keep_rule(counts, int(row["pages"] or 0), row["title"])
    todo = [row for package, row in packages.items() if package not in decided or not decided[package]["keep"]]
    print(f"{len(packages)} candidates, {len(todo)} to read", flush=True)
    with cf.ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, todo))
    save()
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    for package, row in decided.items():
        if row["keep"] == "yes" and package not in manifest:
            manifest[package] = {"id": package, "url": serial.pdf_link(package), "expected_bytes": "", "status": "todo"}
        elif row["keep"] != "yes" and manifest.get(package, {}).get("status") == "todo":
            del manifest[package]  # no longer kept, and not stored yet
    write_csv(MANIFEST, serial.MANIFEST_FIELDS, list(manifest.values()), "id")
    print(f"{sum(r['keep'] == 'yes' for r in decided.values())} kept of {len(decided)}; {len(manifest)} in the download list")


def fetch(args) -> None:
    """Store each kept package in the bucket, from --work when triage left it there."""
    work = Path(args.work) / "serial-set"
    work.mkdir(parents=True, exist_ok=True)
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    known = {row["key"]: row for row in capture_index.read_rows()}
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    lock = threading.Lock()
    todo = [row for row in manifest.values() if row["status"] in ("todo", "failed")]
    print(f"{len(manifest)} in the download list, {len(todo)} to store", flush=True)

    def one(row: dict) -> None:
        package = row["id"]
        r2_key = f"serial-set/{package}.pdf"
        path = work / f"{package}.pdf"
        status, code, note = "failed", "", ""
        if r2_key in known and known[r2_key]["records"]:
            status, note = "skipped", f"already in the capture index for {known[r2_key]['records']}"
        else:
            if path.exists() and path.read_bytes()[:5] == b"%PDF-":
                status, code = "done", "200"
            else:
                for attempt in range(5):
                    result = subprocess.run(["curl", "-sL", "-m", "1800", "-A", AGENT, "-o", str(path), "-w", "%{http_code}", row["url"]],
                                            capture_output=True, text=True)
                    code = result.stdout.strip()
                    if code == "200" and path.exists() and path.read_bytes()[:5] == b"%PDF-":
                        status = "done"
                        break
                    if code in ("401", "403", "404"):
                        status, note = ("missing", "GovInfo has no PDF at this address") if code == "404" else ("refused", "the host refused the request")
                        break
                    note = f"curl exit {result.returncode}, HTTP {code}"
                    time.sleep([2, 4, 8, 16, 60][attempt])
        if status == "done":
            digest, size = serial.sha256(path), path.stat().st_size
            if mirror_captures.store(s3, bucket, r2_key, digest=digest, content_type="application/pdf", path=path):
                row.update(bytes=str(size), sha256=digest, r2_key=r2_key, note="")
            else:
                status, note = "failed", "the bucket's copy does not match"
        with lock:
            row.update(status=status, http_status=code, fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), note=note)
            write_csv(MANIFEST, serial.MANIFEST_FIELDS, list(manifest.values()), "id")

    with cf.ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, todo))
    done = [row for row in manifest.values() if row["status"] == "done"]
    print(f"{len(done)} stored, {sum(int(row['bytes'] or 0) for row in done) / 1e9:.2f} GB; "
          f"{sum(row['status'] in ('todo', 'failed') for row in manifest.values())} left")


def index(args) -> None:
    """Capture index rows for the stored packages, and their page counts from GovInfo (research/copy-pages.csv)."""
    packages = {row["package"]: row for row in read_csv(PACKAGES)}
    pages_path = ROOT / "research/copy-pages.csv"
    counts = {row["sha256"]: row["pages"] for row in read_csv(pages_path)}
    rows = capture_index.read_rows()
    known = {row["key"] for row in rows}
    added = 0
    for entry in read_csv(MANIFEST):
        if entry["status"] != "done":
            continue
        package = packages[entry["id"]]
        if package["pages"].isdigit():
            counts.setdefault(entry["sha256"], package["pages"])
        if entry["r2_key"] in known:
            continue
        row = mirror_captures.index_row(
            key=entry["r2_key"], size=int(entry["bytes"]), digest=entry["sha256"], media="application/pdf", topic="serial-set",
            title=html.unescape(package["title"]) or entry["id"], nations="", obtained=f"downloaded from GovInfo by {SCRIPT}, {entry['fetched'][:10]}",
            links=[entry["url"]], record=serial.record_key(entry["id"]), redistribution="yes",
            rights=f"Public domain: a document of the United States Congress, {package['date_issued'][:4]} (17 U.S.C. § 105).", existing_keys=known)
        row["captured"] = entry["fetched"][:10]
        rows.append(row)
        known.add(entry["r2_key"])
        added += 1
    capture_index.write_rows(rows)
    with pages_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["sha256", "pages"])
        for digest in sorted(counts):
            writer.writerow([digest, counts[digest]])
    print(f"{added} files added to the capture index")


def records(args) -> None:
    """One congressional-document record per stored package, as serial_set_govinfo.py writes them, under this session."""
    import yaml  # noqa: PLC0415
    packages = {row["package"]: row for row in read_csv(PACKAGES)}
    decided = {row["package"]: row for row in read_csv(TRIAGE)}
    held = serial.held_packages()
    mine = {path.stem for path in SOURCES.glob("s/serial-set-*.yaml") if f"by: {SCRIPT}" in path.read_text(encoding="utf-8")}
    today = dt.date.today()
    written = skipped = 0
    for entry in read_csv(MANIFEST):
        package, row = entry["id"], packages[entry["id"]]
        key = serial.record_key(package)
        if entry["status"] != "done" or (package in held and key not in mine):
            skipped += 1
            continue
        chamber = {"HOUSE": "house", "SENATE": "senate"}.get(row["chamber"].upper(), "congress")
        genre = serial.DOCUMENT_TYPES.get(row["document_type"], ("", "Congressional document"))[1]
        details = f"https://www.govinfo.gov/app/details/{package}"
        title = html.unescape(row["title"]).strip().rstrip(" :;,/") or package
        citation: dict = {"type": "report", "title": title, "genre": genre,
                          "author": [{"literal": {"house": "United States House of Representatives", "senate": "United States Senate"}.get(chamber, "United States Congress")}]}
        number = serial.citation_number(row)
        if number:
            citation["number"] = number
        citation["container-title"] = "U.S. Congressional Serial Set"
        if row["serial_number"]:
            citation["collection-number"] = row["serial_number"]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date_issued"]):
            parts = [int(part) for part in row["date_issued"].split("-")]
            unknown = row.get("date_not_specified", "")
            citation["issued"] = {"date-parts": [parts[:1] if "month" in unknown else parts[:2] if "day" in unknown else parts]}
        if row["pages"].isdigit():
            citation["number-of-pages"] = row["pages"]
        citation |= {"URL": details, "accessed": {"date-parts": [[today.year, today.month, today.day]]}}
        legislative: dict = {"chamber": chamber}
        if row["congress"].isdigit():
            legislative["congress"] = int(row["congress"])
        if row["session"].isdigit() and 1 <= int(row["session"]) <= 4:
            legislative["session"] = int(row["session"])
        legislative["govinfo_package"] = package
        reason = decided.get(package, {}).get("reason", "")
        subjects = f" GovInfo's subjects: {row['subjects']}." if row["subjects"] else ""
        record: dict = {"key": key, "kind": "congressional-document", "citation": citation, "original_link": details,
                        "retrieved": today.isoformat(), "legislative": legislative,
                        "file": {"storage_key": entry["r2_key"], "checksum": entry["sha256"], "media_type": "application/pdf", "bytes": int(entry["bytes"])},
                        "rights": serial.GOVERNMENT, "jurisdictions": [{"level": "federal"}], "topics": ["serial-set", TOPIC],
                        "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
                        "notes": (f"Found by GovInfo's full-text search of the Serial Set for the Indian depredation claims (Dec. 15, 2026); GovInfo's package {package}.{subjects} "
                                  f"Kept because its text layer {reason}." if reason.startswith("names") else
                                  f"Found by GovInfo's search of the Serial Set for the Indian depredation claims (Dec. 15, 2026); GovInfo's package {package}.{subjects} Kept because {reason}.")
                                 + f" Generated by {SCRIPT} from GovInfo's package summary and a count of words in the document's text layer; nobody has read the document against the record yet (Unverified).",
                        "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                                   "checks": [{"check": "listing", "result": "missing", "detail": "Only GovInfo's package summary and a word count of the text layer were read, not the document"}]}}
        path = SOURCES / key[0] / f"{key}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
        written += 1
    print(f"{written} records written, {skipped} packages skipped (not stored, or a record already holds them)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("opinions", "opinion-records", "triage", "fetch"):
        command = sub.add_parser(name)
        command.add_argument("--work", required=True, help="a folder outside the repository for downloads")
        if name == "opinion-records":
            command.add_argument("--file", action="store_true", help="also file each opinion's page in the bucket and the capture index")
        if name in ("triage", "fetch"):
            command.add_argument("--workers", type=int, default=12)
        if name == "triage":
            command.add_argument("--max-pages", type=int, default=300)
    for name in ("search", "index", "records"):
        sub.add_parser(name)
    args = parser.parse_args()
    {"opinions": opinions, "opinion-records": opinion_records, "search": search, "triage": triage, "fetch": fetch,
     "index": index, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
