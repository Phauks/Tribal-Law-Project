#!/usr/bin/env python3
"""Store a copy of each government document whose page still has no copy (thread "Host the remaining government
documents", Nov. 28, 2026; Trevor: "for the no copy now, want to verify that we cannot host anything else of these
types. Would prefer to get down to 0 for a lot, which should be possible for regulations orders, treaties, etc.").

Which records. The records scripts/review/text_coverage.py counts as "none" (the site has no copy to show), whose
link is a public document this script knows how to fetch, and whose record says it may be shared, or is a work of the
United States government whose record still carries an old "facts only" label (Federal Register notices and Statutes
at Large pages; `apply` corrects those labels). Third-party works, nations' documents, the gaming compacts (waiting on
Trevor's decision) and anything else are left alone.

Where each copy comes from (all public addresses, no keys, no model):

  GovInfo details pages           the package's or granule's own PDF (www.govinfo.gov/content/pkg/...)
  Federal Register document pages the official PDF the Federal Register API names (GovInfo)
  Library of Congress U.S. Reports the scan on tile.loc.gov (www.loc.gov refuses cloud sessions; tile.loc.gov does not)
  Cornell's Supreme Court pages   the Library of Congress scan of the same volume and page, when it has one
  Internet Archive items          the item's PDF, from the archive's metadata
  Other government files          the file itself, when the link is a PDF, ZIP or CSV on a .gov site

Every file is checked to be what it claims (a PDF starts "%PDF", a ZIP "PK"), hashed with SHA-256, uploaded to the
project's bucket, read back (size and the SHA-256 recorded with it) and only then given a capture index row, written
through scripts/captures/capture_index.write_rows. The row lists the fetched address and each record's own links, so
the site matches the copy to the record the way it matches every copy (src/lib/public-copies.ts). A file already in
the index (same SHA-256) is not stored twice: the records' links are added to its row. The originals are never
changed. The text of each new PDF is then taken from its text layer by scripts/law/scan_texts.py.

Steps:
  plan     Write <work>/plan.csv: one row per record, with the address to fetch or why it is left.
  fetch    Download, check, upload and verify each planned file (resumable: <work>/stored.jsonl).
  index    Add the stored files to research/capture-index.csv.
  apply    Correct the old "facts only" label on the Federal Register and Statutes at Large records given a copy.
  compacts Serve the gaming compacts already kept privately and relabel their records (decision record 0069).

Usage:
  python3 scripts/law/host_no_copy.py plan --work DIR
  python3 scripts/law/host_no_copy.py fetch --work DIR [--workers 8] [--only HOST]
  python3 scripts/law/host_no_copy.py index --work DIR
  python3 scripts/law/host_no_copy.py apply --work DIR
  python3 scripts/law/scan_texts.py extract --topics congress,govinfo,... --work DIR2 && ... index --work DIR2

The Indian Health Service's site sends its certificate without the intermediate that signs it (HydrantID Server CA
O1, published by IdenTrust at validation.identrust.com/certs/hydrantidcaO1.p7c). To fetch it, add that intermediate to
the trusted bundle and point SSL_CERT_FILE at the result; certificates are still checked.

Credentials: R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and CLOUDFLARE_ACCOUNT_ID, as scripts/captures/mirror_captures.py
reads them; boto3.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "review"))
sys.path.insert(0, str(REPO / "scripts" / "captures"))
import capture_index  # noqa: E402
import text_coverage  # noqa: E402

LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
AGENT = "model-tribal-adr-code research copy (public documents)"
SCRIPT = "scripts/law/host_no_copy.py"
BUCKET = os.environ.get("R2_BUCKET", "tribal-law-project-files")
TODAY = dt.date.today().isoformat()
GOVERNMENT_WORK = "A work of the United States government, not subject to copyright (17 U.S.C. § 105)."
SHAREABLE = {"us-government-work", "government-edict", "public-domain"}
# Kinds whose "facts only" label is wrong when the document is the government's own publication: the label was set when
# only the record's facts were taken, before Trevor asked for every shareable file to be hosted (Nov. 28, 2026).
RELABEL = {"federal-register-notice", "federal-statute", "federal-regulation", "executive-order"}
# State and territorial laws, court rules and court opinions are government edicts, which have no copyright (Georgia v.
# Public.Resource.Org, Inc., 590 U.S. 255 (2020)); Trevor chose on Nov. 28, 2026 to store the text of state statutes on
# that ground. A record of one of these kinds whose label says "government-edict" but "not to be shared" is given its
# copy when the link is the government's own publication (a court's or legislature's site), never a publisher's
# compilation, and `apply` corrects the label (thread "Get copies of records with no copy", Dec. 4, 2026).
EDICT_KINDS = {"court-rule", "territorial-statute", "territorial-case", "state-statute", "state-case"}
EDICT_HOSTS = re.compile(r"(\.gov|\.pr|(?:^|\.)vicourts\.org|^visuperiorcourt\.hosted\.civiclive\.com|^cdnsm5-hosted\.civiclive\.com)$")
EDICT_NOTE = ("A government edict, which has no copyright (Georgia v. Public.Resource.Org, Inc., 590 U.S. 255 (2020)); the copy is "
              "the government's own publication, without a publisher's annotations.")
GOVINFO_DETAILS = re.compile(r"^https://www\.govinfo\.gov/app/details/([A-Za-z0-9_.-]+)(?:/([A-Za-z0-9_.-]+))?")
GOVINFO_CONTENT = re.compile(r"^https://www\.govinfo\.gov/content/pkg/([A-Za-z0-9_.-]+)/(?:pdf|html)/([A-Za-z0-9_.-]+)\.(pdf|htm)")
FEDERAL_REGISTER = re.compile(r"^https://www\.federalregister\.gov/(?:documents/\d{4}/\d{2}/\d{2}/|d/)([0-9A-Za-z-]+?)(?:/|$)")
LOC_ITEM = re.compile(r"^https://www\.loc\.gov/item/usrep(\d{3})(\d{3,4}[a-z]?)/?$")
CORNELL_US = re.compile(r"^https://www\.law\.cornell\.edu/supremecourt/text/(\d{1,3})/(\d{1,4})/?$")
CORNELL_DOCKET = re.compile(r"^https://www\.law\.cornell\.edu/supremecourt/text/(\d{2}-\d{1,5})/?$")
ARCHIVE_ITEM = re.compile(r"^https://archive\.org/details/([A-Za-z0-9_.-]+)")
FILE_LINK = re.compile(r"\.(pdf|zip|csv)(?:$|\?)", re.I)


def get(link: str, timeout: int = 60) -> bytes:
    request = urllib.request.Request(link, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def get_json(link: str) -> dict:
    for attempt in range(4):
        try:
            return json.loads(get(link))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return {}


def https(link: str) -> str:
    return "https://" + re.sub(r"^https?://", "", link.strip()).split("#")[0] if link else ""


SLIP_OPINIONS: dict[str, str] = {}


def supreme_court_opinion(docket: str, year: int) -> str | None:
    """The Court's own PDF of a decision named by its docket number, from the term's opinion list on supremecourt.gov
    (www.supremecourt.gov/opinions/slipopinion/<term>): the slip opinion, or the preliminary print once the list links
    one. A decision of year Y was announced in October Term Y - 1 or, from October on, Term Y."""
    for term in (year - 1, year):
        name = f"{term % 100:02d}"
        if name not in SLIP_OPINIONS:
            try:
                SLIP_OPINIONS[name] = get(f"https://www.supremecourt.gov/opinions/slipopinion/{name}").decode("utf-8", "replace")
            except (urllib.error.URLError, TimeoutError):
                SLIP_OPINIONS[name] = ""
        found = re.search(rf">\s*{re.escape(docket)}\s*</td>\s*<td><a href='(/opinions/[^']+\.pdf)'", SLIP_OPINIONS[name])
        if found:
            return "https://www.supremecourt.gov" + found[1]
    return None


def usrep(volume: str, page: str) -> str:
    name = f"usrep{int(volume):03d}{page}"
    return f"https://tile.loc.gov/storage-services/service/ll/usrep/usrep{int(volume):03d}/{name}/{name}.pdf"


def storage_key(fetch: str) -> str:
    """Where the file goes in the bucket, beside the files of the same kind the project already keeps."""
    found = GOVINFO_CONTENT.match(fetch)
    if found:
        package, name = found[1], found[2]
        if package.startswith("USCOURTS-"):
            return f"federal-court-opinions/govinfo/{name}.pdf"
        if package.startswith(("CHRG-", "CRPT-", "CPRT-", "CDOC-", "SERIALSET-")):
            return f"congress/{name}.pdf"
        return f"govinfo/{package}/{name}.{found[3].replace('htm', 'html')}"
    address = urllib.parse.urlsplit(fetch)
    path = urllib.parse.unquote(address.path).lstrip("/")
    path = re.sub(r"[^A-Za-z0-9._/-]+", "_", path)
    return f"{address.hostname}/{path}"


def federal_register_file(number: str) -> str | None:
    """The notice's official PDF on GovInfo; for the 1994 notices, which GovInfo keeps as text only, its text page."""
    data = get_json(f"https://www.federalregister.gov/api/v1/documents/{urllib.parse.quote(number)}.json?fields[]=pdf_url&fields[]=publication_date")
    if data.get("pdf_url"):
        return data["pdf_url"]
    if data.get("publication_date"):
        return f"https://www.govinfo.gov/content/pkg/FR-{data['publication_date']}/html/{number}.htm"
    return None


def govinfo_link_target(link: str) -> str | None:
    """Where a GovInfo link-service address (www.govinfo.gov/link/...) sends a reader: the document's own PDF."""
    class Stop(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return None
    opener = urllib.request.build_opener(Stop)
    try:
        opener.open(urllib.request.Request(link, headers={"User-Agent": AGENT}), timeout=60)
    except urllib.error.HTTPError as error:
        target = error.headers.get("Location")
        return target.split("#")[0] if target and GOVINFO_CONTENT.match(target) else None
    return None


def archive_pdf(identifier: str) -> str | None:
    data = get_json(f"https://archive.org/metadata/{urllib.parse.quote(identifier)}")
    files = data.get("files") or []
    pdfs = [f for f in files if f.get("name", "").lower().endswith(".pdf")]
    if not pdfs:
        return None
    # The uploaded original first, then the archive's own derived PDF.
    pdfs.sort(key=lambda f: (f.get("source") != "original", "_text" in f.get("name", ""), f.get("name")))
    return f"https://archive.org/download/{identifier}/{urllib.parse.quote(pdfs[0]['name'])}"


def resolve(record: dict) -> tuple[str, str]:
    """The address of the document's own file, or "" and why none is fetched."""
    citation = record.get("citation") or {}
    links = [https(record.get("original_link") or ""), https(citation.get("URL") or "")]
    for entry in ((record.get("reading_links") or {}).get("links") or []):
        if entry.get("site") == "library-of-congress":
            links.append(https(entry.get("link", "")))
    for link in [link for link in links if link]:
        if found := GOVINFO_CONTENT.match(link):
            return link.split("#")[0], "GovInfo file"
        if found := GOVINFO_DETAILS.match(link):
            package, granule = found[1], found[2]
            return f"https://www.govinfo.gov/content/pkg/{package}/pdf/{granule or package}.pdf", "GovInfo package"
        if found := FEDERAL_REGISTER.match(link):
            try:
                file = federal_register_file(found[1])
            except Exception as error:  # noqa: BLE001 — a failed lookup is reported in the plan, not hidden
                return "", f"Federal Register API failed: {error}"
            return (file, "Federal Register official copy (GovInfo)") if file else ("", "Federal Register API names no copy")
        if link.startswith("https://www.govinfo.gov/link/"):
            target = govinfo_link_target(link)
            return (target, "GovInfo file") if target else ("", "GovInfo link service names no file")
        if found := LOC_ITEM.match(link):
            return usrep(found[1], found[2]), "Library of Congress U.S. Reports scan"
        if found := CORNELL_US.match(link):
            if int(found[1]) <= 569:
                return usrep(found[1], f"{int(found[2]):03d}"), "Library of Congress U.S. Reports scan"
            return "", "volume after the Library of Congress's U.S. Reports scans"
        if found := CORNELL_DOCKET.match(link):
            year = ((citation.get("issued") or {}).get("date-parts") or [[0]])[0][0]
            pdf = supreme_court_opinion(found[1], int(year)) if year else None
            return (pdf, "Supreme Court opinion (supremecourt.gov)") if pdf else ("", "no opinion PDF on the Court's term lists")
        if found := ARCHIVE_ITEM.match(link):
            try:
                pdf = archive_pdf(found[1])
            except Exception as error:  # noqa: BLE001
                return "", f"Internet Archive metadata failed: {error}"
            return (pdf, "Internet Archive PDF") if pdf else ("", "Internet Archive item has no PDF")
        host = urllib.parse.urlsplit(link).hostname or ""
        if FILE_LINK.search(link) and host.endswith(".gov"):
            return link, "government file"
        if host.endswith(".gov") and record.get("kind") in ("web-page", "report") and host != "catalog.archives.gov":
            return link, "government web page"
        if record.get("kind") in EDICT_KINDS and EDICT_HOSTS.search(host):
            return (link, "government edict file") if re.search(r"\.pdf(?:$|\?)", link, re.I) else (link, "government web page")
        if host == "static.case.law" and re.search(r"\.(html|json)$", link):
            return link.replace(" ", "%20"), "Caselaw Access Project file (public domain)"
    return "", "no fetchable file address"


def rights_basis(record: dict) -> str:
    rights = record.get("rights") or {}
    return rights.get("basis", "") if isinstance(rights, dict) else ""


def eligible(record: dict, link_host: str) -> tuple[bool, str]:
    basis = rights_basis(record)
    rights = record.get("rights") or {}
    if basis in SHAREABLE and (not isinstance(rights, dict) or rights.get("redistribution") is not False):
        return True, "record says it may be shared"
    if record.get("kind") in RELABEL and basis == "fact-only" and (link_host.endswith("govinfo.gov") or link_host.endswith("federalregister.gov")):
        return True, "government publication with an old facts-only label"
    if record.get("kind") in EDICT_KINDS and basis == "government-edict" and EDICT_HOSTS.search(link_host):
        return True, "government edict on the government's own site"
    return False, f"rights basis {basis or 'none'}"


def plan(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    by_link, by_digest, scan_texts = text_coverage.served_copies()
    rows = []
    for path in sorted((REPO / "content" / "sources").rglob("*.yaml")):
        try:
            record = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER)
        except yaml.YAMLError:
            continue
        if not isinstance(record, dict) or "kind" not in record:
            continue
        if text_coverage.record_state(record, by_link, by_digest, scan_texts) != "none":
            continue
        citation = record.get("citation") or {}
        link = https(record.get("original_link") or citation.get("URL") or "")
        host = urllib.parse.urlsplit(link).hostname or ""
        ok, why = eligible(record, host)
        fetch, how = resolve(record) if ok else ("", why)
        rows.append({"key": record.get("key") or path.stem, "path": str(path.relative_to(REPO)), "kind": text_coverage.group_of(record),
                     "link_host": host, "link": link, "fetch": fetch, "how": how,
                     "storage_key": (f"cited-pages/{(record.get('key') or path.stem)[0]}/{record.get('key') or path.stem}.html" if how == "government web page"
                                     else storage_key(fetch) if fetch else "")})
    with (work / "plan.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    planned = [row for row in rows if row["fetch"]]
    print(f"{len(rows)} records with no copy; {len(planned)} to fetch ({len({row['fetch'] for row in planned})} files)")


def client():
    import boto3
    from botocore.config import Config
    account = os.environ.get("R2_ACCOUNT_ID") or os.environ["CLOUDFLARE_ACCOUNT_ID"]
    return boto3.client("s3", endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
                        region_name="auto", config=Config(retries={"max_attempts": 6, "mode": "standard"}))


MAGIC = {".pdf": b"%PDF", ".zip": b"PK", ".json": b"{"}
MEDIA = {".pdf": "application/pdf", ".zip": "application/zip", ".csv": "text/csv", ".html": "text/html", ".htm": "text/html",
         ".json": "application/json"}


def download(link: str, target: Path, page: bool = False) -> str:
    """Stream the file to target; return its SHA-256, or raise."""
    digest = hashlib.sha256()
    for attempt in range(4):
        try:
            request = urllib.request.Request(link, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=300) as response, target.open("wb") as out:
                digest = hashlib.sha256()
                while block := response.read(1 << 20):
                    digest.update(block)
                    out.write(block)
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code in (403, 404, 410):
                raise
            if attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))
    head = target.open("rb").read(1024)
    expected = MAGIC.get(Path(urllib.parse.urlsplit(link).path).suffix.lower())
    if expected and not head.startswith(expected):
        raise ValueError(f"not a {Path(link).suffix} file (starts {head[:20]!r})")
    is_page = Path(urllib.parse.urlsplit(link).path).suffix.lower() in (".html", ".htm") or page
    if not expected and not is_page and (b"<html" in head.lower() or b"<!doctype" in head.lower()):
        raise ValueError("a web page, not the file")
    if is_page and (b"just a moment" in head.lower() or target.stat().st_size < 500):
        raise ValueError("an error or challenge page, not the document")
    return digest.hexdigest()


def fetch(args) -> None:
    work = Path(args.work)
    planned = [row for row in csv.DictReader((work / "plan.csv").open(encoding="utf-8")) if row["fetch"]]
    if args.only:
        planned = [row for row in planned if args.only in (urllib.parse.urlsplit(row["fetch"]).hostname or "")]
    log = work / "stored.jsonl"
    done = {json.loads(line)["fetch"] for line in log.open(encoding="utf-8")} if log.exists() else set()
    failed_log = work / "failed.jsonl"
    known = {row["sha256"]: row["key"] for row in capture_index.read_rows()}
    files = {}
    for row in planned:
        files.setdefault(row["fetch"], row["storage_key"])
    todo = [(link, key) for link, key in files.items() if link not in done]
    print(f"{len(files)} files planned, {len(todo)} to fetch")
    s3 = client()
    lock = threading.Lock()
    temp = Path(args.temp or tempfile.gettempdir()) / "host-no-copy"
    temp.mkdir(parents=True, exist_ok=True)

    def store(link: str, source: str, key: str, part: int = 0) -> dict:
        """Download source, check it, store it at key (unless the index already has the same file) and log it."""
        target = temp / hashlib.sha1(source.encode()).hexdigest()
        try:
            digest = download(source, target, page=key.endswith(".html"))
            size = target.stat().st_size
            if digest in known:
                entry = {"fetch": link, "source": source, "key": known[digest], "sha256": digest, "bytes": size, "existing": True}
            else:
                media = MEDIA.get(Path(key).suffix.lower(), "application/octet-stream")
                s3.upload_file(str(target), BUCKET, key, ExtraArgs={"ContentType": media, "Metadata": {"sha256": digest, "captured": TODAY}})
                head = s3.head_object(Bucket=BUCKET, Key=key)
                if head["ContentLength"] != size or head.get("Metadata", {}).get("sha256") != digest:
                    raise ValueError("the stored copy does not match what was downloaded")
                entry = {"fetch": link, "source": source, "key": key, "sha256": digest, "bytes": size, "media_type": media}
            if part:
                entry["part"] = part
            with lock, log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
            print(f"stored {entry['key']} ({size:,} bytes){' (already kept)' if entry.get('existing') else ''}", flush=True)
            return entry
        finally:
            target.unlink(missing_ok=True)

    def one(item: tuple[str, str]) -> None:
        link, key = item
        try:
            try:
                store(link, link, key)
            except ValueError:
                # GovInfo keeps some reports only in parts (<package>-pt1.pdf, -pt2.pdf ...): store every part, the first
                # under the record's links.
                if not (GOVINFO_CONTENT.match(link) and link.endswith(".pdf")):
                    raise
                part = 1
                while True:
                    source = link[:-4] + f"-pt{part}.pdf"
                    try:
                        store(link, source, key[:-4] + f"-pt{part}.pdf", part)
                    except (ValueError, urllib.error.HTTPError):
                        if part == 1:
                            raise
                        break
                    part += 1
        except Exception as error:  # noqa: BLE001 — every failure is written to failed.jsonl and counted
            with lock, failed_log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"fetch": link, "error": str(error)[:300]}) + "\n")
            print(f"FAILED {link}: {error}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, todo))


def record_facts(path: Path) -> dict:
    return yaml.load((REPO / path).read_text(encoding="utf-8"), Loader=LOADER)


def index(args) -> None:
    work = Path(args.work)
    planned = [row for row in csv.DictReader((work / "plan.csv").open(encoding="utf-8")) if row["fetch"]]
    stored = {}
    for line in (work / "stored.jsonl").open(encoding="utf-8"):
        entry = json.loads(line)
        stored[entry["key"]] = entry
    rows = capture_index.read_rows()
    by_key = {row["key"]: row for row in rows}
    added = extended = opened = 0
    for entry in stored.values():
        link = entry["fetch"]
        records = [row for row in planned if row["fetch"] == link]
        facts = [record_facts(Path(row["path"])) for row in records]
        record_links = []
        for record in facts:
            citation = record.get("citation") or {}
            for candidate in (record.get("original_link"), citation.get("URL")):
                if candidate and https(candidate) not in record_links:
                    record_links.append(https(candidate))
        keys = [record.get("key") for record in facts]
        row = by_key.get(entry["key"])
        own = entry.get("source", link)
        if entry.get("part", 1) > 1:
            record_links = []  # a later part is found from the first part's page, not by the record's links
        if row:
            links = row["link"].split()
            new = [candidate for candidate in record_links if candidate not in links]
            if new:
                row["link"] = " ".join(links + new)
                extended += 1
            have = [part for part in row["records"].split(";") if part]
            row["records"] = ";".join(have + [key for key in keys if key not in have])
            row["record_kinds"] = row["record_kinds"] or "source"
            row["orphan"] = "no"
            if row["redistribution"] != "yes" and row["topic"] not in ("westlaw", "articles"):
                # The project already kept this file privately; it is the same government publication the record cites,
                # which the record says may be shared (or which `apply` relabels as a government work).
                rights = facts[0].get("rights") or {}
                note = rights.get("basis_note") if isinstance(rights, dict) and rights.get("basis") in SHAREABLE else GOVERNMENT_WORK
                row["redistribution"], row["rights"] = "yes", " ".join(str(note).split())
                opened += 1
            continue
        first = facts[0]
        citation = first.get("citation") or {}
        rights = first.get("rights") or {}
        note = rights.get("basis_note") if isinstance(rights, dict) and rights.get("basis") in SHAREABLE else GOVERNMENT_WORK
        nations = sorted({nation for record in facts for nation in (record.get("tribes") or []) if isinstance(nation, str)})
        host = urllib.parse.urlsplit(own).hostname
        part = f" (part {entry['part']})" if entry.get("part") else ""
        row = {
            "key": entry["key"], "bytes": str(entry["bytes"]), "sha256": entry["sha256"], "media_type": entry["media_type"],
            "topic": entry["key"].split("/")[0], "title": str(citation.get("title") or first.get("key")) + part, "nations": ";".join(nations),
            "obtained": f"downloaded from {host} by {SCRIPT}, {TODAY}", "link": " ".join([own] + [candidate for candidate in record_links if candidate != own]),
            "captured": TODAY, "records": ";".join(keys), "record_kinds": "source", "listed_in": "", "catalog": "", "derived_from": "",
            "rights": " ".join(str(note or GOVERNMENT_WORK).split()), "redistribution": "yes", "keep_local": "no", "orphan": "no",
        }
        rows.append(row)
        by_key[row["key"]] = row
        added += 1
    capture_index.write_rows(rows)
    print(f"{added} rows added, {extended} rows given the records' links, {opened} kept files now served")


RIGHTS_BLOCK = re.compile(r"^rights:\n(?:  .*\n|    .*\n)+", re.M)


def apply(args) -> None:
    """Give the Federal Register and Statutes at Large records that now have a copy the rights their documents carry."""
    work = Path(args.work)
    stored = {json.loads(line)["fetch"] for line in (work / "stored.jsonl").open(encoding="utf-8")}
    changed = 0
    for row in csv.DictReader((work / "plan.csv").open(encoding="utf-8")):
        if row["fetch"] not in stored or row["how"] == "" or row["kind"] not in RELABEL | EDICT_KINDS:
            continue
        path = REPO / row["path"]
        text = path.read_text(encoding="utf-8")
        record = yaml.load(text, Loader=LOADER)
        if row["kind"] in EDICT_KINDS:
            if rights_basis(record) != "government-edict" or (record.get("rights") or {}).get("redistribution") is not False:
                continue
            block = ("rights:\n  status: no-permission-needed\n  basis: government-edict\n"
                     f'  basis_note: "{EDICT_NOTE}"\n' f"  redistribution: true\n")
        elif rights_basis(record) != "fact-only":
            continue
        else:
            block = ("rights:\n  status: no-permission-needed\n  basis: us-government-work\n"
                     f'  basis_note: "{GOVERNMENT_WORK}"\n' f"  redistribution: true\n")
        text, count = RIGHTS_BLOCK.subn(block, text, count=1)
        if count:
            path.write_text(text, encoding="utf-8")
            changed += 1
    print(f"{changed} records relabeled as works of the United States government or shareable government edicts")


COMPACT_RIGHTS = ("A tribal-state gaming compact, amendment or extension, as the Bureau of Indian Affairs publishes it after the "
                  "Secretary of the Interior's approval under the Indian Gaming Regulatory Act (25 U.S.C. § 2710(d)). Served on the "
                  "same terms as the nations' governing documents (decision record 0069): a nation can ask "
                  "for the copy to be taken down.")
COMPACT_LINK = re.compile(r"^https://www\.bia\.gov/sites/default/files/(?:dup/assets/as-ia/oig/|media_document/)")


def compacts(args) -> None:
    """Serve the gaming compacts the project already keeps privately (gaming/compacts/ in the bucket), and give each
    compact record its copy and the rights it now has (Trevor chose "Host them, removable on request", Nov. 28, 2026)."""
    rows = capture_index.read_rows()
    stored = {}
    for row in rows:
        if row["key"].startswith("gaming/compacts/"):
            row["redistribution"] = "yes"
            row["rights"] = COMPACT_RIGHTS
            for link in row["link"].split():
                if not row["derived_from"]:
                    stored[https(link)] = row
    relabeled = matched = 0
    unmatched = []
    block = ("rights:\n  status: no-permission-needed\n  basis: government-edict\n"
             f'  basis_note: "{COMPACT_RIGHTS}"\n' f"  redistribution: true\n")
    for path in sorted((REPO / "content" / "sources").rglob("compact-*.yaml")):
        text = path.read_text(encoding="utf-8")
        record = yaml.load(text, Loader=LOADER)
        citation = record.get("citation") or {}
        links = [https(link) for link in (record.get("original_link"), citation.get("URL")) if link]
        if not any(COMPACT_LINK.match(link) for link in links) or rights_basis(record) not in ("fact-only", "link-only"):
            continue
        text, count = RIGHTS_BLOCK.subn(block, text, count=1)
        if count:
            path.write_text(text, encoding="utf-8")
            relabeled += 1
        row = next((stored[link] for link in links if link in stored), None)
        if row:
            have = [part for part in row["records"].split(";") if part]
            if record["key"] not in have:
                row["records"] = ";".join(have + [record["key"]])
            row["record_kinds"], row["orphan"] = row["record_kinds"] or "source", "no"
            matched += 1
        else:
            unmatched.append(record["key"])
    capture_index.write_rows(rows)
    print(f"{relabeled} compact records relabeled; {matched} matched a kept copy; {len(unmatched)} have none yet "
          f"(the next plan and fetch store them): {', '.join(unmatched[:10])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "fetch", "index", "apply", "compacts"):
        step = sub.add_parser(name)
        step.add_argument("--work", required=True)
        if name == "fetch":
            step.add_argument("--workers", type=int, default=8)
            step.add_argument("--only", help="fetch only files from hosts containing this text")
            step.add_argument("--temp", help="folder for the downloads while they are checked and uploaded")
    args = parser.parse_args()
    {"plan": plan, "fetch": fetch, "index": index, "apply": apply, "compacts": compacts}[args.command](args)


if __name__ == "__main__":
    main()
