#!/usr/bin/env python3
"""Source records and stored copies for the Indian Health Manual (corpus gap 20; thread "Find gaps in the Native law
corpus", approved by Trevor on Dec. 13, 2026): every document the Indian Health Service lists on its manual site
(https://www.ihs.gov/ihm/), which is the agency's own policy for its offices and programs.

What the site lists, and what this script takes from it:

  Parts and Chapters    /ihm/pc/            the manual itself, 11 parts, one table of chapters each, and the
                                            manual exhibits each chapter links
  Circulars             /ihm/circulars/     one table a year (the site loads it from remote.cfc, getCircYr)
  Special General       /ihm/sgm/           one table a year (remote.cfc, getSGMYrs)
  Memorandums
  General Administration Manual  /ihm/gam/  the five chapters still in force and the material each links
  Delegations of Authority  /ihm/doa1/      four lists of delegations, each delegation's instruments (remote.cfc,
                                            getDOAkids)
  Transmittal Notices   /ihm/tn/            one table a year
  Organizational charts /ihm/org/           not policy issuances; left out (listed in the manifest as skipped)

The remote.cfc calls are the same read-only requests the site's own pages make to fill their tables. Rows a listing
keeps in an HTML comment (not shown on the site) and pages the site's sitemap names under /ihm/ but no listing shows are
taken too, and their records say so. Each page is saved byte for byte as served (text/html). Each file a page links on
ihs.gov (PDF, Word, Excel) is saved beside it. Every document is a work of the United States government, so it is kept in
the bucket under indian-health-manual/ and served.

The download list is research/acquisition/indian-health-manual/manifest.csv (research/acquisition/playbook.md, section
2): one row per document or file, sorted by id, with its status, size and SHA-256. `fetch` does only the rows marked todo
or failed and writes the manifest after each batch, so a run that stops resumes where it stopped.

The Indian Health Service's site sends its certificate without the intermediate that signs it (HydrantID Server CA O1,
published by IdenTrust at http://validation.identrust.com/certs/hydrantidcaO1.p7c). `certificate` writes a bundle that
adds it to the trusted roots (and to the cloud session's proxy bundle, when there is one); point SSL_CERT_FILE at the
result. Certificates are still checked. GitHub runners cannot reach ihs.gov (Dec. 3, 2026), so this runs in a cloud
session.

Steps:
  certificate  Write <work>/ca-bundle.pem (the trusted roots plus the HydrantID intermediate).
  map          Read every listing and the sitemap; add each document to the manifest (todo) and its facts to
               <work>/listing.json.
  fetch        Download the manifest's todo and failed rows into <work>/files/ (4 streams, 1 s apart, backing off on 429
               and 5xx); add the documents and files each page links, and repeat until none is left.
  file         Store each downloaded file in the bucket and add it to the capture index (capture_index.write_rows).
  records      Write content/sources/i/indian-health-manual-*.yaml, one record per document.

  The text of each stored PDF is then taken by scripts/law/scan_texts.py (topic indian-health-manual), as for the Indian
  Affairs Manual; the site reads a saved page's own text.

Usage:
  python3 scripts/law/indian_health_manual.py certificate --work DIR
  export SSL_CERT_FILE=DIR/ca-bundle.pem REQUESTS_CA_BUNDLE=DIR/ca-bundle.pem
  python3 scripts/law/indian_health_manual.py map --work DIR
  python3 scripts/law/indian_health_manual.py fetch --work DIR
  python3 scripts/law/indian_health_manual.py file --work DIR
  python3 scripts/law/indian_health_manual.py records --work DIR
  python3 scripts/law/scan_texts.py extract --topics indian-health-manual --work DIR2 && ... index --work DIR2

Credentials (file): R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and CLOUDFLARE_ACCOUNT_ID, as
scripts/captures/mirror_captures.py reads them; boto3.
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
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "captures"))
import capture_index  # noqa: E402

SOURCES = ROOT / "content/sources"
MANIFEST = ROOT / "research/acquisition/indian-health-manual/manifest.csv"
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
SESSION = "2026-12-13-indian-health-manual"
SCRIPT = "scripts/law/indian_health_manual.py"
HOST = "https://www.ihs.gov"
MANUAL = f"{HOST}/ihm/"
REMOTE = f"{HOST}/sites/ihm/themes/responsive2017/display_objects/remote.cfc"
AGENT = "TribalLawProject/1.0 (research archive)"
TOPIC = "indian-health-manual"
INTERMEDIATE = "http://validation.identrust.com/certs/hydrantidcaO1.p7c"
AUTHOR = "U.S. Department of Health and Human Services, Indian Health Service"
SHORT_AUTHOR = "Indian Health Serv., U.S. Dep’t of Health & Hum. Servs."
COLLECTION = "Indian Health Manual"
MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
RIGHTS = {"status": "no-permission-needed", "basis": "us-government-work",
          "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).",
          "redistribution": True}
RIGHTS_NOTE = "United States government work (17 U.S.C. § 105)."
FILE_TYPES = {".pdf": ("application/pdf", b"%PDF"), ".doc": ("application/msword", b"\xd0\xcf\x11\xe0"),
              ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK"),
              ".xls": ("application/vnd.ms-excel", b"\xd0\xcf\x11\xe0"),
              ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", b"PK"),
              ".ppt": ("application/vnd.ms-powerpoint", b"\xd0\xcf\x11\xe0"),
              ".pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", b"PK"),
              ".rtf": ("application/rtf", b"{\\rtf"), ".txt": ("text/plain", b""), ".zip": ("application/zip", b"PK")}
# The kinds of document, by where the site keeps them: genre, the name of its series, and its key's middle part.
KINDS = {
    "chapter": ("Indian Health Manual chapter", "Parts and Chapters", ""),
    "exhibit": ("Indian Health Manual exhibit", "Parts and Chapters", ""),
    "appendix": ("Indian Health Manual appendix", "Parts and Chapters", ""),
    "circular": ("Indian Health Service circular", "Circulars", "circular-"),
    "special-general-memorandum": ("Indian Health Service special general memorandum", "Special General Memorandums", "special-general-memorandum-"),
    "general-administration-manual": ("General Administration Manual chapter", "General Administration Manual", "general-administration-manual-"),
    "delegation": ("Indian Health Service delegation of authority", "Delegations of Authority", "delegation-"),
    "transmittal-notice": ("Indian Health Manual transmittal notice", "Transmittal Notices", "transmittal-notice-"),
}
DELEGATION_LISTS = {"administrative-delegations": "administrative", "personnel-delegations": "personnel",
                    "commissioned-corps": "commissioned-corps", "program-delegations": "program"}

_pace = threading.local()


# ---------------------------------------------------------------------------
# Fetching


class Refused(Exception):
    pass


def request(url: str, data: bytes | None = None) -> tuple[int, str, bytes]:
    """GET (or POST data) one address, at most one request a second on this stream, backing off 2, 4, 8, 16 and 60 s
    on 429 and 5xx. Returns the status, the final address and the body; a 4xx other than 429 comes back as is."""
    waits = [2, 4, 8, 16, 60]
    for attempt in range(5):
        last = getattr(_pace, "last", 0.0)
        if time.monotonic() - last < 1.0:
            time.sleep(1.0 - (time.monotonic() - last))
        _pace.last = time.monotonic()
        headers = {"User-Agent": AGENT}
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=180) as response:
                return response.status, response.geturl(), response.read()
        except urllib.error.HTTPError as error:
            if error.code == 429 or error.code >= 500:
                if attempt == 4:
                    return error.code, error.geturl() or url, b""
                retry = error.headers.get("Retry-After", "")
                time.sleep(max(waits[attempt], int(retry) if retry.isdigit() else 0))
                continue
            return error.code, error.geturl() or url, error.read() or b""
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError) as error:
            if attempt == 4:
                raise
            print(f"retrying {url}: {error}", file=sys.stderr, flush=True)
            time.sleep(waits[attempt])
    raise RuntimeError("unreachable")


def page(url: str) -> str:
    status, _, body = request(url)
    if status != 200:
        raise Refused(f"{url}: HTTP {status}")
    return body.decode("utf-8", "replace")


def remote(method: str, post: bool = False, **fields) -> str:
    query = urllib.parse.urlencode({"method": method, **fields})
    status, _, body = request(REMOTE, data=query.encode()) if post else request(f"{REMOTE}?{query}")
    if status != 200:
        raise Refused(f"remote.cfc {method}: HTTP {status}")
    text = body.decode("utf-8", "replace")
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return text
    return value


def certificate(args) -> None:
    """Write a CA bundle: the system's roots (or the cloud session's proxy bundle) plus the HydrantID intermediate."""
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(INTERMEDIATE, headers={"User-Agent": AGENT}), timeout=60) as response:
        package = response.read()
    (work / "hydrantid.p7c").write_bytes(package)
    pem = subprocess.run(["openssl", "pkcs7", "-inform", "DER", "-print_certs", "-in", str(work / "hydrantid.p7c")],
                         capture_output=True, check=True).stdout.decode()
    bases = [Path(p) for p in (os.environ.get("CA_BUNDLE_BASE", ""), "/root/.ccr/ca-bundle.crt", ssl.get_default_verify_paths().cafile or "") if p]
    base = next((p for p in bases if p.is_file()), None)
    text = (base.read_text(encoding="utf-8") if base else "") + "\n" + pem
    (work / "ca-bundle.pem").write_text(text, encoding="utf-8")
    print(f"wrote {work / 'ca-bundle.pem'} ({base or 'no base bundle'} + HydrantID Server CA O1)")


# ---------------------------------------------------------------------------
# Reading the listings


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def content_area(page_html: str) -> str:
    start = page_html.find("content content-area")
    end = page_html.find("</main>", start)
    return page_html[start:end] if start >= 0 else ""


def commented(fragment: str) -> list[tuple[int, int]]:
    """The spans of fragment inside HTML comments (the site hides some rows this way)."""
    return [(m.start(), m.end()) for m in re.finditer(r"<!--.*?-->", fragment, re.S)]


def rows_of(fragment: str) -> list[dict]:
    """Each table row of fragment: its cells' text, the first link in each cell, and whether the row is hidden in a
    comment. A row missing its opening <tr> (the site has some) is still read."""
    hidden = commented(fragment)
    rows = []
    for match in re.finditer(r"(?:<tr[^>]*>|</tr>\s*(?=<t[hd]))(.*?)(?=</tr>|<tr[^>]*>)", fragment, re.S):
        cells = re.findall(r"<t([hd])[^>]*>(.*?)</t\1>", match.group(1), re.S)
        if not cells:
            continue
        links = []
        for _, cell in cells:
            link = re.search(r'<a [^>]*href="([^"]+)"', cell)
            links.append(html.unescape(link.group(1)).strip() if link else "")
        rows.append({"cells": [text_of(cell) for _, cell in cells], "links": links,
                     "listed": not any(a <= match.start() < b for a, b in hidden)})
    return rows


def absolute(link: str, base: str = MANUAL) -> str:
    link = link.strip()
    if link.startswith("\\") or "\\sites\\" in link:
        link = link.replace("\\", "/")  # some pages link files with Windows separators ("\sites\ihm\...")
    url = urllib.parse.urljoin(base, link)
    parts = urllib.parse.urlsplit(url)
    # Spaces and other characters a request cannot carry are percent-encoded; what is already encoded stays as it is.
    parts = parts._replace(path=urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=-._~"))
    if parts.hostname in ("ihs.gov", "www.ihs.gov"):
        parts = parts._replace(scheme="https", netloc="www.ihs.gov")
        if parts.path.lower().startswith("/ihm/"):
            # The server ignores case, and the sitemap names most pages a second time under /IHM/.
            parts = parts._replace(path="/ihm/" + parts.path[5:], query="")  # the sitemap carries session tokens (CFID, CFTOKEN) on some pages
    return urllib.parse.urlunsplit(parts._replace(fragment=""))


def document_id(url: str) -> str:
    """The manifest id: the address's path (with its host when it is not www.ihs.gov), without the slashes at its ends."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(parts.path).strip("/")
    path = re.sub(r"/+", "/", path)
    if parts.hostname != "www.ihs.gov":
        path = f"{parts.hostname}/{path}"
    if parts.query:
        path += "?" + parts.query
    return path


def date_of(value: str) -> str | None:
    """"10/24/2024" or "07/13/23" as 2024-10-24; anything else as None."""
    match = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", value or "")
    if not match:
        return None
    month, day, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000 if year < 50 else 1900
    if not 1950 <= year <= dt.date.today().year + 1:
        return None  # a misprint on the listing ("5/5/0970", "1/22/1794")
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None


def kind_of(document: str) -> str | None:
    """The kind of document an id names, by where the site keeps it, or None for listing pages and anything else."""
    path = document.split("?")[0]
    if not path.startswith("ihm/"):
        return None
    parts = path.split("/")[1:]
    if len(parts) == 3 and parts[0] == "pc" and parts[1].startswith("part-"):
        slug = parts[2]
        if slug.endswith("-tn") or "transmittal-notice" in slug:
            return None  # the chapter's list of transmittal notices, a listing
        if slug.endswith("-test"):
            return None  # a test copy of a chapter (p3c18-dan-test), which the sitemap names
        if re.search(r"-ap(?:-|$)|appendix", slug):
            return "appendix"
        return "exhibit" if re.search(r"-ex(?:-|$)|exhibit", slug) else "chapter"
    if len(parts) == 3 and parts[0] == "circulars" and parts[1].isdigit():
        return "circular"
    if len(parts) == 3 and parts[0] == "sgm" and parts[1].isdigit():
        return "special-general-memorandum"
    if len(parts) == 3 and parts[0] == "tn" and parts[1].isdigit():
        return "transmittal-notice"
    if len(parts) == 2 and parts[0] == "gam":
        return "general-administration-manual"
    if len(parts) >= 3 and parts[0] in ("doa1", "doa"):
        return "delegation"
    return None


def add(found: dict, url: str, **facts) -> None:
    document = document_id(url)
    entry = found.setdefault(document, {"id": document, "url": url})
    for name, value in facts.items():
        if value in (None, "", []):
            continue
        if name == "listed":
            entry["listed"] = entry.get("listed", False) or value
        elif name == "listed_on":
            entry.setdefault("listed_on", [])
            if value not in entry["listed_on"]:
                entry["listed_on"].append(value)
        else:
            entry.setdefault(name, value)


def map_parts(found: dict) -> int:
    index = page(f"{MANUAL}pc/")
    parts = re.findall(r'data-content-title\s*=\s*"Part\+(\d+)">\s*Part\s*\d+\s*-\s*(.*?)\s*</button>', index, re.S)
    for number, name in parts:
        listing = f"{MANUAL}pc/part-{number}/"
        for row in rows_of(content_area(page(listing))):
            if len(row["cells"]) < 5 or not row["links"][2]:
                continue
            title = row["cells"][2]
            chapter = re.match(r"Chapter\s+([0-9]+[A-Za-z]?)\b\s*[-–:]?\s*(.*)", title)
            add(found, absolute(row["links"][2]), kind="chapter", part=int(number), part_name=text_of(name),
                chapter=chapter.group(1) if chapter else None, title=(chapter.group(2) if chapter else title).strip() or title,
                review=date_of(row["cells"][0]), signed=date_of(row["cells"][1]), office=row["cells"][4],
                transmittals=absolute(row["links"][3]) if row["links"][3] and "-tn" in row["links"][3] else None,
                listed=row["listed"], listed_on=listing)
    return len(parts)


def years(listing: str, folder: str) -> list[str]:
    return sorted(set(re.findall(rf'href="/ihm/{folder}/(\d{{4}})/"', page(listing))), reverse=True)


def map_circulars(found: dict) -> None:
    for year in years(f"{MANUAL}circulars/", "circulars"):
        listing = f"{MANUAL}circulars/{year}/"
        content = re.search(r"renderCircs\('([0-9A-F-]+)'", page(listing))
        if not content:
            print(f"no table on {listing}", file=sys.stderr)
            continue
        table = remote("getCircYr", post=True, contentID=content.group(1), pageNo=1, sortBy="docNumber", viewDepth=2)
        table = table if isinstance(table, str) else table.get("HTML", "")
        for row in rows_of(table):
            if len(row["cells"]) < 5 or not row["links"][3]:
                continue
            add(found, absolute(row["links"][3]), kind="circular", number=row["cells"][2], title=row["cells"][3],
                review=date_of(row["cells"][0]), signed=date_of(row["cells"][1]), office=row["cells"][4], year=int(year),
                listed=row["listed"], listed_on=listing)


def map_memorandums(found: dict) -> None:
    content = re.search(r"renderSGMs\('([0-9A-F-]+)'", page(f"{MANUAL}sgm/")).group(1)
    number, count = 1, 1
    while number <= count:
        answer = remote("getSGMYrs", contentID=content, pageNo=number, siteId="ihm", sortBy="menuTitle", nextN=2)
        count = int(answer.get("PAGECOUNT") or 1)
        for year, block in re.findall(r'data-content-title\s*=\s*"(\d{4})">(.*?)</table>', answer.get("HTML", ""), re.S):
            for row in rows_of(block):
                if len(row["cells"]) < 3 or not row["links"][1]:
                    continue
                url = absolute(row["links"][1])
                kind = "special-general-memorandum" if "/ihm/sgm/" in url else None
                add(found, url, kind=kind or "special-general-memorandum", number=row["cells"][0], title=row["cells"][1],
                    signed=date_of(row["cells"][2]), year=int(year), listed=row["listed"], listed_on=f"{MANUAL}sgm/",
                    note=None if kind else f"Special General Memorandum {row['cells'][0]} is listed with a link to {url}.")
        number += 1


def map_transmittals(found: dict) -> None:
    for year in years(f"{MANUAL}tn/", "tn"):
        listing = f"{MANUAL}tn/{year}/"
        for row in rows_of(content_area(page(listing))):
            if len(row["cells"]) < 3 or not row["links"][0]:
                continue
            add(found, absolute(row["links"][0]), kind="transmittal-notice", number=row["cells"][0], title=row["cells"][1],
                signed=date_of(row["cells"][2]), year=int(year), listed=row["listed"], listed_on=listing)


def map_general_administration(found: dict) -> None:
    listing = f"{MANUAL}gam/"
    for row in rows_of(content_area(page(listing))):
        if len(row["cells"]) < 2 or not row["links"][0]:
            continue
        number = re.search(r"Chapter\s+([0-9lI]+-\d+)", row["cells"][0])
        add(found, absolute(row["links"][0]), kind="general-administration-manual",
            number=number.group(1).replace("l", "1").replace("I", "1") if number else row["cells"][0], title=row["cells"][1],
            listed=row["listed"], listed_on=listing)


def map_delegations(found: dict) -> None:
    for folder, short in DELEGATION_LISTS.items():
        listing = f"{MANUAL}doa1/{folder}/"
        text = page(listing)
        name = text_of(re.search(r"<h1[^>]*>(.*?)</h1>", content_area(text), re.S).group(1)).split(":")[-1].strip()
        for content, heading in re.findall(r"data-contentID='([0-9A-F-]+)'[^>]*>\s*(.*?)\s*</button>", text, re.S):
            heading = text_of(heading)
            delegation = re.match(r"(\d+[A-Za-z]?)\.\s*(.*)", heading)
            table = remote("getDOAkids", siteId="ihm", contentID=content)
            for row in rows_of(table if isinstance(table, str) else json.dumps(table)):
                if len(row["cells"]) < 4 or not row["links"][2]:
                    continue
                add(found, absolute(row["links"][2]), kind="delegation", series=name, series_short=short,
                    delegation=delegation.group(1) if delegation else "", delegation_title=(delegation.group(2) if delegation else heading).title(),
                    title=row["cells"][2], review=date_of(row["cells"][0]), signed=date_of(row["cells"][1]), office=row["cells"][3],
                    listed=row["listed"], listed_on=listing)


def map_sitemap(found: dict) -> int:
    """Documents the sitemap names under /ihm/ that no listing showed."""
    sitemap = page(f"{HOST}/sitemap.xml")
    added = 0
    for url in re.findall(r"<loc>\s*(https://www\.ihs\.gov/ihm/[^<]+?)\s*</loc>", sitemap, re.I):
        url = absolute(html.unescape(url))
        document = document_id(url)
        if document in found or not kind_of(document):
            continue
        add(found, url, kind=kind_of(document), listed=False, listed_on=f"{HOST}/sitemap.xml")
        added += 1
    return added


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def write_manifest(rows: dict[str, dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    temporary = MANIFEST.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
        writer.writeheader()
        for document in sorted(rows):
            writer.writerow({field: rows[document].get(field, "") for field in MANIFEST_FIELDS})
    temporary.replace(MANIFEST)


def load_listing(work: Path) -> dict:
    path = work / "listing.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_listing(work: Path, found: dict) -> None:
    (work / "listing.json").write_text(json.dumps(found, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def map_manual(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    found = load_listing(work)
    parts = map_parts(found)
    print(f"parts: {parts}", flush=True)
    for step in (map_circulars, map_memorandums, map_transmittals, map_general_administration, map_delegations):
        step(found)
        print(f"{step.__name__}: {len(found)} documents so far", flush=True)
    print(f"sitemap only: {map_sitemap(found)}", flush=True)
    org = page(f"{MANUAL}org/")
    manifest = read_manifest()
    for link in re.findall(r'href="([^"]+)"', content_area(org)):
        url = absolute(html.unescape(link))
        if "/ihm/org/" in url or url.lower().endswith(".pdf") and "org_charts" in url:
            document = document_id(url)
            if document != "ihm/org" and document not in manifest:
                manifest[document] = {"id": document, "url": url, "status": "skipped",
                                      "note": "Organizational chart, not a policy issuance; left out of this collection."}
    for document, entry in found.items():
        if document in manifest:
            continue
        host = urllib.parse.urlsplit(entry["url"]).hostname
        if host != "www.ihs.gov":
            # A listing row that points to another agency's publication (an HHS policy the Service follows, a United States
            # Code or C.F.R. extract on GovInfo): not an Indian Health Service document, and the project collects those
            # sources on their own.
            manifest[document] = {"id": document, "url": entry["url"], "status": "skipped",
                                  "note": f"{KINDS[entry['kind']][0]} {entry.get('number') or entry.get('delegation') or ''} listed with a link to {host}, not an Indian Health Service document".replace("  ", " ")}
        else:
            manifest[document] = {"id": document, "url": entry["url"], "status": "todo"}
    save_listing(work, found)
    write_manifest(manifest)
    counts: dict[str, int] = {}
    for entry in found.values():
        counts[entry.get("kind", "?")] = counts.get(entry.get("kind", "?"), 0) + 1
    print(json.dumps(counts, indent=1))


# ---------------------------------------------------------------------------
# Downloading


def local_name(document: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._/-]+", "_", document.replace("?", "_"))
    return name if Path(name).suffix.lower() in FILE_TYPES else name + ".html"


def file_type(url: str) -> str | None:
    suffix = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    return suffix if suffix in FILE_TYPES else None


def linked(document: str, page_html: str, base: str) -> list[tuple[str, str]]:
    """The documents and files a saved page links from its content: (address, why)."""
    out = []
    content = re.sub(r"<!--.*?-->", "", content_area(page_html), flags=re.S)
    content = re.sub(r"<form.*?</form>", "", content, flags=re.S)
    for link in re.findall(r'<a [^>]*href\s*=\s*["\']([^"\']+)["\']', content, re.I):
        link = html.unescape(link).strip()
        if not link or link.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        url = absolute(link, base)
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or parts.hostname != "www.ihs.gov":
            continue
        target = document_id(url)
        if file_type(url):
            out.append((url, f"linked from {document}"))
        elif kind_of(target):
            out.append((url, f"linked from {document}"))
    return out


def fetch_one(row: dict, work: Path) -> dict:
    url = row["url"]
    target = work / "files" / local_name(row["id"])
    target.parent.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    try:
        status, final, body = request(url)
    except Exception as error:  # noqa: BLE001 - a network failure is retried on the next run
        return {**row, "status": "failed", "http_status": "", "fetched": today, "note": f"network: {str(error)[:160]}"}
    note = ""
    if final.rstrip("/") != url.rstrip("/"):
        note = f"redirects to {final}"
    if status in (401, 403):
        return {**row, "status": "refused", "http_status": status, "fetched": today, "note": "; ".join(filter(None, [note, f"HTTP {status} from {urllib.parse.urlsplit(final).hostname}"]))}
    if status in (404, 410) or "404=true" in final:
        return {**row, "status": "missing", "http_status": status, "fetched": today, "note": note or "not found"}
    if status != 200:
        return {**row, "status": "failed", "http_status": status, "fetched": today, "note": note or f"HTTP {status}"}
    if not body:
        return {**row, "status": "missing", "http_status": status, "fetched": today, "note": "; ".join(filter(None, [note, "empty"]))}
    suffix = file_type(final) or file_type(url)
    head = body[:2048].lower()
    is_html = b"<html" in head or b"<!doctype html" in head
    if suffix:
        media, magic = FILE_TYPES[suffix]
        if not body.startswith(magic) or (is_html and suffix != ".txt"):
            return {**row, "status": "missing", "http_status": status, "fetched": today, "note": "; ".join(filter(None, [note, f"not a {suffix} file (a web page came back)"]))}
        if file_type(final) and not file_type(url):  # a page address that redirects to a file: keep the file's own extension
            target = target.with_suffix(suffix)
    else:
        if not is_html:
            return {**row, "status": "missing", "http_status": status, "fetched": today, "note": "; ".join(filter(None, [note, "not a web page"]))}
        # Every manual page carries the site's settings, which name reCAPTCHA's language; a challenge page lacks the
        # manual's content area.
        if b"content content-area" not in body and (b"just a moment" in head or b"captcha" in body.lower()[:20000]):
            return {**row, "status": "refused", "http_status": status, "fetched": today, "note": "a challenge page"}
        if b"content content-area" not in body:
            return {**row, "status": "missing", "http_status": status, "fetched": today, "note": "; ".join(filter(None, [note, "not a manual page"]))}
    target.write_bytes(body)
    return {**row, "status": "done", "http_status": status, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
            "fetched": today, "note": note, "local": str(target.relative_to(work)), "final": final}


def fetch(args) -> None:
    work = Path(args.work)
    found = load_listing(work)
    manifest = read_manifest()
    lock = threading.Lock()

    def follow(document: str, page_html: str, base: str) -> None:
        """Add the documents and files a saved page links to the listing and, when new, to the manifest."""
        for url, why in linked(document, page_html, base):
            target = document_id(url)
            item = found.setdefault(target, {"id": target, "url": url})
            item.setdefault("linked_from", [])
            if document not in item["linked_from"]:
                item["linked_from"].append(document)
            if not item.get("kind") and kind_of(target):
                item["kind"], item["listed"] = kind_of(target), False
            if target not in manifest:
                manifest[target] = {"id": target, "url": url, "status": "todo", "note": why}

    # Read the links of the pages already saved again, so a change to what is followed reaches them too.
    for row in list(manifest.values()):
        entry = found.get(row["id"], {})
        if row["status"] == "done" and entry.get("local", "").endswith(".html"):
            follow(row["id"], (work / entry["local"]).read_text(encoding="utf-8", errors="replace"), entry.get("final") or row["url"])
    rounds = 0
    tried: set[str] = set()
    while True:
        # A row that failed is tried again once a run, not once a round.
        todo = [row for row in manifest.values() if row["status"] == "todo" or (row["status"] == "failed" and row["id"] not in tried)]
        tried.update(row["id"] for row in todo)
        if args.limit:
            todo = todo[: args.limit]
        if not todo:
            break
        rounds += 1
        print(f"round {rounds}: {len(todo)} to fetch", flush=True)
        done = 0
        with concurrent.futures.ThreadPoolExecutor(min(args.workers, 4)) as pool:
            futures = {pool.submit(fetch_one, {field: row.get(field, "") for field in MANIFEST_FIELDS}, work): row["id"] for row in todo}
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                local, final = result.pop("local", ""), result.pop("final", "")
                with lock:
                    manifest[result["id"]] = result
                    entry = found.setdefault(result["id"], {"id": result["id"], "url": result["url"]})
                    if local:
                        entry["local"], entry["final"] = local, final
                    if result["status"] == "done" and local.endswith(".html"):
                        follow(result["id"], (work / local).read_text(encoding="utf-8", errors="replace"), final or result["url"])
                    done += 1
                    if done % 25 == 0:
                        write_manifest(manifest)
                        save_listing(work, found)
                        print(f"  {done}/{len(todo)}", flush=True)
        write_manifest(manifest)
        save_listing(work, found)
        if args.limit:
            break
    counts: dict[str, int] = {}
    for row in manifest.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(json.dumps(counts))


# ---------------------------------------------------------------------------
# Storing


def storage_key(document: str, local: str) -> str:
    """indian-health-manual/<the path under /ihm/>.html for a page; indian-health-manual/documents/... for a file the
    manual's theme folder holds; indian-health-manual/files/<path> for another file on ihs.gov."""
    suffix = Path(local).suffix
    path = re.sub(r"[^A-Za-z0-9._/-]+", "_", document.split("?")[0])
    if path.startswith("ihm/"):
        stem = path.removeprefix("ihm/")
        return f"{TOPIC}/{stem if stem.endswith(suffix) else stem + suffix}"
    marker = "sites/ihm/themes/responsive2017/display_objects/documents/"
    if path.startswith(marker):
        return f"{TOPIC}/documents/{path.removeprefix(marker)}"
    return f"{TOPIC}/files/{path}"


def media_of(local: str) -> str:
    suffix = Path(local).suffix.lower()
    return "text/html" if suffix == ".html" else FILE_TYPES.get(suffix, ("application/octet-stream", b""))[0]


def file(args) -> None:
    import mirror_captures  # noqa: E402

    work = Path(args.work)
    found = load_listing(work)
    manifest = read_manifest()
    keys = record_keys(found, manifest)
    rows = capture_index.read_rows()
    by_key = {row["key"]: row for row in rows}
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    lock = threading.Lock()

    def put(row: dict):
        entry = found.get(row["id"], {})
        local = entry.get("local")
        if not local:
            return ("missing-local", row["id"])
        key = storage_key(row["id"], local)
        existing = by_key.get(key)
        if existing and existing["sha256"] != row["sha256"]:
            return ("taken", key)
        path = work / local
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != row["sha256"]:
            return ("changed", row["id"])
        state = mirror_captures.remote_state(s3, bucket, key)
        if state and state != (path.stat().st_size, digest) and not existing:
            return ("taken", key)
        if not mirror_captures.store(s3, bucket, key, digest=digest, content_type=media_of(local), path=path):
            return ("failed", key)
        return ("ok", row["id"], key)

    todo = [row for row in manifest.values() if row["status"] == "done" and (args.again or not row.get("r2_key"))]
    stored = []
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for result in pool.map(put, todo):
            if result[0] != "ok":
                print(result[0], result[1], file=sys.stderr)
                continue
            with lock:
                manifest[result[1]]["r2_key"] = result[2]
                stored.append(result[1])
    write_manifest(manifest)
    today = dt.date.today().isoformat()
    added = updated = 0
    for row in manifest.values():
        if row["status"] != "done" or not row.get("r2_key"):
            continue
        entry = found.get(row["id"], {})
        records = sorted({keys[parent] for parent in entry.get("linked_from", []) if parent in keys} | ({keys[row["id"]]} if row["id"] in keys else set()))
        if row["id"] in keys:
            records = [keys[row["id"]]]
        links = [row["url"]] + ([entry["final"]] if entry.get("final") and entry["final"] != row["url"] else [])
        index_row = {
            "key": row["r2_key"], "bytes": str(row["bytes"]), "sha256": row["sha256"], "media_type": media_of(entry["local"]),
            "topic": TOPIC, "title": title_for(entry, row, work), "nations": "",
            "obtained": f"downloaded from the Indian Health Service's Indian Health Manual site (www.ihs.gov/ihm/) by {SCRIPT}, {row['fetched'] or today}",
            "link": " ".join(links), "captured": row["fetched"] or today, "records": ";".join(records),
            "record_kinds": "source" if records else "", "listed_in": "", "catalog": "", "derived_from": "",
            "rights": RIGHTS_NOTE, "redistribution": "yes", "keep_local": "no", "orphan": "no" if records else "yes"}
        if row["r2_key"] in by_key:
            if by_key[row["r2_key"]] != index_row:
                by_key[row["r2_key"]].update(index_row)
                updated += 1
            continue
        rows.append(index_row)
        by_key[row["r2_key"]] = index_row
        added += 1
    capture_index.write_rows(rows)
    print(f"stored {len(stored)}; capture index rows added {added}, updated {updated}")


# ---------------------------------------------------------------------------
# Records


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def own_key(entry: dict) -> str:
    """The record key a document would have, before two documents sharing one are told apart."""
    kind = entry.get("kind")
    path = entry["id"].split("?")[0].split("/")
    last = path[-1]
    middle = KINDS[kind][2]
    if kind == "chapter":
        numbers = re.match(r"p(\d+)c(\d+[a-z]?)$", last) or None
        part = entry.get("part") or (int(numbers.group(1)) if numbers else int(re.sub(r"\D", "", path[2]) or 0))
        chapter = entry.get("chapter") or (numbers.group(2) if numbers else (re.match(r"chapter-(\d+[a-z]?)", last) or [None, slug(last)])[1])
        return f"indian-health-manual-{part}-{slug(str(chapter))}"
    if kind in ("exhibit", "appendix"):
        numbers = re.match(r"p(\d+)c(\d+[a-z]?)-(?:ex|ap)(?:-(.+))?$", last)
        if numbers:
            return f"indian-health-manual-{numbers.group(1)}-{numbers.group(2)}-{kind}" + (f"-{slug(numbers.group(3))}" if numbers.group(3) else "")
        return f"indian-health-manual-{slug(path[2])}-{slug(last)}"[:110].strip("-")
    if kind in ("circular", "special-general-memorandum", "transmittal-notice"):
        number = re.match(r"\d{2,4}-\d{1,3}[A-Za-z]?\b.*", (entry.get("number") or "").strip())
        if not number and kind == "transmittal-notice":
            number = re.search(r"\d{2}-\d{1,3}[a-z]?$", last)
        if number:
            return f"indian-health-manual-{middle}{slug(number.group(0))}"[:110].rstrip("-")  # "84-02 Amendment 1" stays apart from "84-02"
        return f"indian-health-manual-{middle}{path[2]}-{slug(last)}"[:110].rstrip("-")
    if kind == "general-administration-manual":
        return f"indian-health-manual-{middle}{slug(last.removeprefix('gam-chp-'))}"
    if kind == "delegation":
        series = DELEGATION_LISTS.get(path[2], slug(path[2])) if len(path) > 2 else "other"
        return f"indian-health-manual-{middle}{series}-{slug(last)}"[:110].rstrip("-")
    raise ValueError(kind)


def record_keys(found: dict, manifest: dict) -> dict[str, str]:
    """Each stored document's record key; a second document with the same key gets -2, -3 and so on, in id order."""
    keys: dict[str, str] = {}
    taken: dict[str, int] = {}
    for document in sorted(found):
        entry = found[document]
        row = manifest.get(document)
        if not entry.get("kind") or not row or row["status"] != "done" or not entry.get("local"):
            continue
        key = own_key(entry)
        taken[key] = taken.get(key, 0) + 1
        keys[document] = key if taken[key] == 1 else f"{key}-{taken[key]}"
    return keys


def page_title(entry: dict, work: Path | None = None) -> str:
    if entry.get("title"):
        return entry["title"].rstrip(". ") or entry["title"]
    if work and entry.get("local", "").endswith(".html"):
        content = content_area((work / entry["local"]).read_text(encoding="utf-8", errors="replace"))
        for pattern in (r'<h1[^>]*class="pageTitle"[^>]*>(.*?)</h1>', r"<h1[^>]*>(.*?)</h1>", r"<h2[^>]*>(.*?)</h2>"):
            found = re.search(pattern, content, re.S)
            if found and text_of(found.group(1)):
                heading = text_of(found.group(1))
                if re.search(r"(?:Exhibit|Appendix|Attachment)\s+[\w.-]+$", heading):
                    # A heading that only numbers the exhibit ("Part 1, Chapter 8: Manual Exhibit 1-8-A"): its name is the
                    # first heading or bold line under it.
                    rest = re.sub(r"<!--.*?-->", "", content[found.end():found.end() + 3000], flags=re.S)
                    name = re.search(r"<(h[2-4]|strong|b)\b[^>]*>(.*?)</\1>", rest, re.S)
                    if name and 3 < len(text_of(name.group(2)).strip('"“” ')) < 200:
                        return text_of(name.group(2)).strip('"“” ')
                return heading
    last = entry["id"].split("?")[0].split("/")[-1]
    return re.sub(r"[-_]+", " ", Path(last).stem).strip().capitalize()


PART_NAMES: dict[int, str] = {}  # the manual's parts, by number, from the chapters' listings (records fills it)


def number_label(entry: dict) -> str:
    kind = entry.get("kind")
    if kind == "chapter" and entry.get("part") and entry.get("chapter"):
        return f"IHM {entry['part']}-{entry['chapter']}"
    if kind in ("exhibit", "appendix"):
        numbers = re.match(r"p(\d+)c(\d+[a-z]?)-(?:ex|ap)-([a-z0-9]+)$", entry["id"].split("/")[-1])
        if numbers:
            return f"IHM {numbers.group(1)}-{numbers.group(2)}, {kind.title()} {numbers.group(3).upper()}"
    if kind == "circular" and entry.get("number"):
        return f"IHS Circular No. {entry['number']}"
    if kind == "special-general-memorandum" and entry.get("number"):
        return f"IHS Special General Memorandum No. {entry['number']}"
    if kind == "transmittal-notice" and entry.get("number"):
        return f"IHM Transmittal Notice No. {entry['number']}"
    if kind == "general-administration-manual" and entry.get("number"):
        return f"IHS GAM Chapter {entry['number']}"
    if kind == "delegation" and entry.get("delegation"):
        return f"IHS {entry.get('series', 'Delegations')}, Delegation No. {entry['delegation']}"
    return ""


def title_for(entry: dict, row: dict, work: Path | None = None) -> str:
    if not entry.get("kind"):
        return f"{Path(row['id']).name} (a file the Indian Health Manual links)"
    label, title = number_label(entry), page_title(entry, work)
    if label:
        title = re.sub(r"^Part \d+,? Chapter \d+[A-Za-z]?\s*:\s*", "", title)  # an exhibit's heading repeats its chapter
    if entry.get("kind") == "delegation" and entry.get("delegation_title"):
        title = f"{entry['delegation_title']}: {title}"
    return f"{label}: {title}" if label else title


def section_of(entry: dict) -> str:
    kind = entry["kind"]
    if kind in ("chapter", "exhibit", "appendix") and entry.get("part_name"):
        return f"Part {entry['part']}, {entry['part_name']}"
    if kind in ("chapter", "exhibit", "appendix"):
        part = re.search(r"part-(\d+)", entry["id"])
        if part and int(part.group(1)) in PART_NAMES:
            return f"Part {part.group(1)}, {PART_NAMES[int(part.group(1))]}"
        return f"Part {part.group(1)}" if part else "Parts and Chapters"
    if kind == "delegation" and entry.get("series"):
        return f"Delegations of Authority, {entry['series']}"
    return KINDS[kind][1]


def when_of(iso: str | None) -> str:
    if not iso:
        return ""
    year, month, day = (int(part) for part in iso.split("-"))
    return f"{MONTHS[month - 1]} {day}, {year}"


def page_date(entry: dict, work: Path) -> str | None:
    """For a document no listing dates (an exhibit, a page only the sitemap names): a date the page itself prints near
    its top ("Date: 10/24/2024", "Issue Date: September 9, 1994"), or None."""
    if not entry.get("local", "").endswith(".html"):
        return None
    content = text_of(content_area((work / entry["local"]).read_text(encoding="utf-8", errors="replace")))[:1500]
    found = re.search(r"(?:Date|Dated|Issued?)\s*:?\s*(\d{1,2}/\d{1,2}/\d{2,4})", content)
    if found:
        return date_of(found.group(1))
    found = re.search(r"(?:Date|Dated|Issued?)\s*:?\s*([A-Z][a-z]+\.? \d{1,2}, \d{4})", content)
    if found:
        for form in ("%B %d, %Y", "%b. %d, %Y", "%b %d, %Y"):
            try:
                return dt.datetime.strptime(found.group(1), form).date().isoformat()
            except ValueError:
                continue
    return None


def record_for(entry: dict, row: dict, key: str, work: Path, linked_files: list[dict]) -> dict:
    kind = entry["kind"]
    genre = KINDS[kind][0]
    title = title_for(entry, row, work)
    signed = entry.get("signed") or page_date(entry, work)
    citation = {"type": "report", "title": title, "author": [{"literal": AUTHOR}], "genre": genre}
    label = number_label(entry)
    if label:
        citation["number"] = label
    citation.update({"collection-title": COLLECTION, "section": section_of(entry)})
    if signed:
        year, month, day = (int(part) for part in signed.split("-"))
        citation["issued"] = {"date-parts": [[year, month, day]]}
    retrieved = row["fetched"]
    citation.update({"URL": row["url"], "accessed": {"date-parts": [[int(part) for part in retrieved.split("-")]]}})
    plain = page_title(entry, work)
    if kind == "chapter" and entry.get("part") and entry.get("chapter"):
        cite = f"{SHORT_AUTHOR}, Indian Health Manual pt. {entry['part']}, ch. {entry['chapter']}, {plain}"
    elif kind == "circular" and entry.get("number"):
        cite = f"{SHORT_AUTHOR}, Circular No. {entry['number']}, {plain}"
    elif kind == "special-general-memorandum" and entry.get("number"):
        cite = f"{SHORT_AUTHOR}, Special General Memorandum No. {entry['number']}, {plain}"
    elif kind == "transmittal-notice" and entry.get("number"):
        cite = f"{SHORT_AUTHOR}, Indian Health Manual Transmittal Notice No. {entry['number']}, {plain}"
    else:
        cite = f"{SHORT_AUTHOR}, {title}"
    cite += f" ({when_of(signed)})" if signed else ""
    where = {
        True: f"as listed on the Indian Health Service's manual site ({', '.join(entry.get('listed_on', [MANUAL]))})",
        False: ("not shown on the manual site's listings (" + ("a row the listing keeps in an HTML comment on "
                + ", ".join(entry["listed_on"]) if entry.get("listed_on") and "sitemap" not in entry["listed_on"][0]
                else "named in the site's sitemap" if entry.get("listed_on") else "linked from " + ", ".join(f"{HOST}/{parent}/" for parent in entry.get("linked_from", [])[:3]))
                + ")"),
    }[bool(entry.get("listed"))]
    facts = []
    if entry.get("signed"):
        facts.append(f"date signed {entry['signed']}")
    elif signed:
        facts.append(f"date {signed} as the page itself prints it")
    if entry.get("review"):
        facts.append(f"review date {entry['review']}")
    if entry.get("office"):
        facts.append(f"responsible office {entry['office']}")
    notes = (f"Indigo Book citation: {cite}. {genre[0].upper() + genre[1:]}, {where}"
             + (f"; {', '.join(facts)}" if facts else "") + ". "
             + (f"{entry['note']} " if entry.get("note") else "")
             + (f"Redirects to {entry['final']}. " if entry.get("final") and entry["final"].rstrip("/") != row["url"].rstrip("/") else "")
             + (f"The page links {len(linked_files)} file{'s' if len(linked_files) != 1 else ''} also kept in the bucket: "
                + ", ".join(item["r2_key"] for item in linked_files[:6]) + (" and others" if len(linked_files) > 6 else "") + ". " if linked_files else "")
             + f"Saved as served on {retrieved}. Generated by {SCRIPT}; not yet read by a person (Unverified).")
    record = {"key": key, "kind": "federal-agency-document", "citation": citation, "original_link": row["url"], "retrieved": retrieved,
              "file": {"storage_key": row["r2_key"], "checksum": row["sha256"], "media_type": media_of(entry["local"]), "bytes": int(row["bytes"])},
              "rights": RIGHTS, "jurisdictions": [{"level": "federal"}],
              "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION], "notes": notes,
              "review": {"status": "unverified", "by": SCRIPT, "date": retrieved,
                         "checks": [{"check": "listing", "result": "missing", "detail": f"Only the manual site's listings and the page itself were read: {MANUAL}"}]}}
    return record


def dump(value) -> str:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=float("inf"))


def records(args) -> None:
    work = Path(args.work)
    found = load_listing(work)
    manifest = read_manifest()
    keys = record_keys(found, manifest)
    PART_NAMES.update({entry["part"]: entry["part_name"] for entry in found.values() if entry.get("part") and entry.get("part_name")})
    files_of: dict[str, list[dict]] = {}
    for document, entry in found.items():
        row = manifest.get(document)
        if entry.get("kind") or not row or row["status"] != "done" or not row.get("r2_key"):
            continue
        for parent in entry.get("linked_from", []):
            files_of.setdefault(parent, []).append(row)
    written = skipped = 0
    for document, key in sorted(keys.items(), key=lambda pair: pair[1]):
        row = manifest[document]
        if not row.get("r2_key"):
            print("not stored yet, skipped:", document, file=sys.stderr)
            skipped += 1
            continue
        path = SOURCES / "i" / f"{key}.yaml"
        if path.exists() and SESSION not in path.read_text(encoding="utf-8"):
            print("key taken by another record, skipped:", key, file=sys.stderr)
            skipped += 1
            continue
        record = record_for(found[document], row, key, work, sorted(files_of.get(document, []), key=lambda item: item["id"]))
        if path.exists():
            old = yaml.safe_load(path.read_text(encoding="utf-8"))
            for kept in ("archives", "tribes", "topics", "subjects"):
                if kept in old:
                    record[kept] = old[kept]
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    print(f"wrote {written} records; skipped {skipped}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("certificate", "map", "fetch", "file", "records"):
        sub.add_parser(name).add_argument("--work", required=True)
    sub.choices["fetch"].add_argument("--workers", type=int, default=4, help="parallel streams (at most 4)")
    sub.choices["fetch"].add_argument("--limit", type=int, default=0, help="fetch at most this many rows, one round (a trial)")
    sub.choices["file"].add_argument("--again", action="store_true", help="store rows that already have a key again")
    args = parser.parse_args()
    {"certificate": certificate, "map": map_manual, "fetch": fetch, "file": file, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
