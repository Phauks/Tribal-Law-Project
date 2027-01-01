#!/usr/bin/env python3
"""Build the source library: a full-text search index over every document in
the private bucket, for Claude and other writers to find passages with the
page they are on.

The library is one SQLite file with a full-text index (FTS5). It holds the
text of every document page by page, so a search result names the document,
the page to cite and the source records that cite the document. The text is
never committed to git and never served on the website: the file lives in the
private bucket at `_library/library.sqlite.gz`, next to the documents
themselves (decision record 0051). scripts/library/library.py downloads it and
searches it.

The usual command, after files are added to the bucket:

  update    List the bucket, download only the files the published library
            has not read, read them, rebuild and publish. It does nothing
            when there are no new files and none to take out, so it is safe to
            run on a schedule. Files held back from readers (WITHHELD_RIGHTS)
            are left out, and leave the library if an earlier build read them.
            Add --ocr to read scanned pages of the new files. New files are
            read in batches (--batch-gigabytes, default 4): each batch is
            downloaded, read and deleted before the next, so the work folder
            never holds more than one batch. --limit N and --minutes M end a
            run early and publish what was read; the next run reads the rest.
            A long run publishes along the way (--publish-every, default 120
            minutes), so a run that is cut off keeps its work.
            Only one update or publish runs at a time: each holds a lock in
            the bucket, and a run that finds it held does nothing.

The steps it runs, which can also be run one at a time (for a full rebuild):

  sync      Download every text-bearing object in the bucket (PDFs, saved web
            pages, plain text, Word, Excel and PowerPoint files) to a work
            folder. Skips files already there with the same size, so it can
            be re-run.
  extract   Read the text of each downloaded document, page by page, into a
            cache of one gzipped JSON file per SHA-256 (so a duplicate is read
            once). PDF pages without a text layer are read by optical
            character recognition (Tesseract) with --ocr. A document already
            in the published library is not read again (--seed).
  index     Write the SQLite library from the cache, with the capture index's
            metadata (title, nations, topic, rights, citing records) and the
            tribal court opinions index's case names and citations.
  publish   Upload the library to the bucket with a manifest that
            library.py checks to know when its copy is out of date.

For a backlog too large for nightly runs, GitHub's runners read the files
from their public links (the library links workflow):

  plan-links       Write a request of the unread files with a public link and
                   a recorded SHA-256, in shards, under research/library-requests/.
  read-links       Read one shard into cache files (the workflow runs this;
                   no credentials).
  import-extracts  Take the workflow's unpacked artifacts into the cache; the
                   next update then publishes them without downloading.

Credentials come from the environment, never from a file in the repository:
R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, and CLOUDFLARE_ACCOUNT_ID (or
R2_ACCOUNT_ID). Needs boto3, pymupdf and lxml (pip install boto3 pymupdf
lxml) and, for --ocr, the tesseract program.

Usage:
  python3 scripts/library/build_library.py update --ocr [--batch-gigabytes 4] [--limit N] [--minutes M]
  python3 scripts/library/build_library.py sync --work ~/library-work
  python3 scripts/library/build_library.py extract --work ~/library-work [--ocr] [--seed]
  python3 scripts/library/build_library.py index --work ~/library-work
  python3 scripts/library/build_library.py publish --work ~/library-work
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
import urllib.parse
import zipfile
from collections.abc import Iterable
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "captures"))
import capture_index  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import office_files  # noqa: E402

CAPTURE_INDEX = capture_index.INDEX
OPINIONS_INDEX = REPO / "research" / "tribal-court-opinions" / "opinions.csv"
DEFAULT_BUCKET = "tribal-law-project-files"
LIBRARY_PREFIX = "_library/"
LIBRARY_OBJECT = LIBRARY_PREFIX + "library.sqlite.gz"
MANIFEST_OBJECT = LIBRARY_PREFIX + "manifest.json"
LOCK_OBJECT = LIBRARY_PREFIX + "update.lock"
# A lock older than this was left by a run that died (a GitHub job ends at six hours).
LOCK_HOURS = 7
SCHEMA_VERSION = 2

# Objects left out. Some hold no prose to search: map tiles, seals and logos,
# the malware scanner's test files and archives (an archive's files are in
# the bucket on their own as well). The rest are the website's own files,
# which are not sources and some of which are private to the people who sent
# them: proof sent with nations' requests, files people upload, profile
# pictures, essay drafts and their versions, page versions, mail and the
# printed book's own files. The project's private files are left out as well:
# the unredacted originals of the redacted opinions (decision record 0057)
# and the names map, which must never be searchable. So are the scripts'
# working files and progress records, audio and video (argument recordings,
# films), scanned map images and map data. A key with no file extension is
# left out too, since the website names its private files that way.
SKIPPED_PREFIXES = ("map-tiles/", "nation-images/", "scanner-check/", LIBRARY_PREFIX,
                    "requests/", "uploads/", "profile-pictures/", "essays/", "page-versions/", "mail/",
                    "events/", "offline/", "books/current/", "event-recordings/", "sponsors/",
                    "nation-pages/", "private/", "_work/", "_migration/", "watch/", "wayback/")
SKIPPED_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".pbf",
                    ".pmtiles", ".zip", ".epub", ".bin", ".ics", ".raw",
                    ".jp2", ".tif", ".tiff", ".bmp",
                    ".mp3", ".wma", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".oga", ".opus",
                    ".mp4", ".m4v", ".wmv", ".mov", ".avi", ".webm", ".mkv", ".mpg", ".mpeg",
                    ".geojson", ".jsonl", ".gz", ".done")
# A fetch record next to a saved Tribal law page ({"link": ..., "status": ...})
# is metadata, not text.
METADATA_JSON = re.compile(r"^tribal-law/documents/[0-9a-f]+\.json$")

# The rights notes of files held back from readers, as redact_opinions.py and
# withhold_copies.py write them in research/capture-index-overrides.json. The
# library leaves these files out until the note is gone, unlike other private
# copies (redistribution "no"), whose text writers may search.
WITHHELD_RIGHTS = ("Held back for a privacy review", "Not served until a replacement copy is ready.")

# A page with fewer characters than this has no usable text layer.
EMPTY_PAGE_CHARACTERS = 40
# Long pages and pageless texts are split into passages of about this size, so
# a search result points at a short stretch of text.
PASSAGE_CHARACTERS = 3000


# ---------------------------------------------------------------- bucket


def bucket_client():
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        sys.exit("Install boto3 first: pip install boto3")
    account = os.environ.get("R2_ACCOUNT_ID") or os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    key_id = os.environ.get("R2_ACCESS_KEY_ID")
    secret = os.environ.get("R2_SECRET_ACCESS_KEY")
    if not (account and key_id and secret):
        sys.exit("Set R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and CLOUDFLARE_ACCOUNT_ID first.")
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
        region_name="auto",
        config=Config(retries={"max_attempts": 8}, max_pool_connections=32),
    )


def bucket_name() -> str:
    return os.environ.get("R2_BUCKET", DEFAULT_BUCKET)


def lock_owner() -> str:
    run = os.environ.get("GITHUB_RUN_ID")
    return f"GitHub run {run}" if run else f"{os.uname().nodename} process {os.getpid()}"


def take_lock(client) -> str | None:
    """Hold the library for one run: only the holder may update or publish
    it, so two runs cannot publish over each other (on Dec. 3, 2026, three
    overlapping runs published three builds within an hour). The lock is an
    object written only if absent; one older than LOCK_HOURS is taken as
    left behind by a run that died. Returns the owner, or None if another
    run holds it."""
    from botocore.exceptions import ClientError
    owner = lock_owner()
    now = dt.datetime.now(dt.timezone.utc)
    body = json.dumps({"owner": owner, "started": now.isoformat()}).encode()
    try:
        client.put_object(Bucket=bucket_name(), Key=LOCK_OBJECT, Body=body, IfNoneMatch="*",
                          ContentType="application/json")
        return owner
    except ClientError as error:
        if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") not in (409, 412):
            raise
    held = client.get_object(Bucket=bucket_name(), Key=LOCK_OBJECT)
    holder = json.loads(held["Body"].read())
    started = dt.datetime.fromisoformat(holder["started"])
    if now - started < dt.timedelta(hours=LOCK_HOURS):
        print(f"Another run ({holder['owner']}) has been updating the library since {holder['started']}: "
              "this run does nothing.", flush=True)
        return None
    print(f"Taking over a lock left by {holder['owner']} at {holder['started']}.", flush=True)
    client.put_object(Bucket=bucket_name(), Key=LOCK_OBJECT, Body=body, IfMatch=held["ETag"],
                      ContentType="application/json")
    return owner


def release_lock(client, owner: str) -> None:
    try:
        holder = json.loads(client.get_object(Bucket=bucket_name(), Key=LOCK_OBJECT)["Body"].read())
    except client.exceptions.NoSuchKey:
        return
    if holder.get("owner") == owner:
        client.delete_object(Bucket=bucket_name(), Key=LOCK_OBJECT)


def wanted(key: str) -> bool:
    lowered = key.lower()
    if key.startswith(SKIPPED_PREFIXES) or lowered.endswith(SKIPPED_SUFFIXES):
        return False
    if "." not in key.rsplit("/", 1)[-1]:
        return False
    return not METADATA_JSON.match(key)


def list_bucket(client) -> list[dict]:
    objects = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket_name()):
        for item in page.get("Contents", []):
            objects.append({"key": item["Key"], "bytes": item["Size"],
                            "modified": item["LastModified"].isoformat()})
    return objects


def download_objects(client, objects_folder: Path, targets: list[dict], quiet: bool = False) -> dict:
    """Download each target object into the work folder, skipping files
    already there with the same size. A file that cannot be downloaded (gone
    from the bucket since the listing, say) is reported, not fatal: it stays
    unread and the next run tries it again. Returns the bytes fetched, the
    keys fetched this run and the keys that failed."""

    def download(item: dict) -> tuple[str, str]:
        path = objects_folder / item["key"]
        if path.exists() and path.stat().st_size == item["bytes"]:
            return "present", ""
        partial = path.with_name(path.name + ".part")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(bucket_name(), item["key"], str(partial))
            partial.replace(path)
        except OSError:
            # Out of disk space, most likely: stop rather than fail every file.
            partial.unlink(missing_ok=True)
            raise
        except Exception as error:
            partial.unlink(missing_ok=True)
            return "failed", f"{type(error).__name__}: {error}"
        return "fetched", ""

    result = {"bytes": 0, "fetched": [], "failed": []}
    with concurrent.futures.ThreadPoolExecutor(24) as pool:
        for number, (item, (outcome, error)) in enumerate(
                zip(targets, pool.map(download, targets)), 1):
            if outcome == "fetched":
                result["bytes"] += item["bytes"]
                result["fetched"].append(item["key"])
            elif outcome == "failed":
                result["failed"].append({"key": item["key"], "error": error})
            if not quiet and number % 1000 == 0:
                print(f"{number}/{len(targets)} checked, {result['bytes'] / 1e9:.2f} GB fetched", flush=True)
    return result


def save_listing(work: Path, client) -> list[dict]:
    listing = list_bucket(client)
    work.mkdir(parents=True, exist_ok=True)
    (work / "bucket-listing.json").write_text(json.dumps(listing), encoding="utf-8")
    return listing


def command_sync(arguments) -> None:
    work = Path(arguments.work).expanduser()
    client = bucket_client()
    listing = save_listing(work, client)
    targets = [item for item in listing if wanted(item["key"])]
    downloaded = download_objects(client, work / "objects", targets)
    print(f"{len(targets) - len(downloaded['failed'])} documents in the work folder "
          f"({len(listing)} objects in the bucket); {downloaded['bytes'] / 1e9:.2f} GB fetched this run, "
          f"{len(downloaded['failed'])} could not be downloaded.")


# ---------------------------------------------------------------- extraction


def clean(text: str) -> str:
    # A soft hyphen at a line end splits a word across lines (the Supreme
    # Court's own PDFs): join the word, then drop any other soft hyphen.
    text = re.sub("\u00ad[ \t]*\n[ \t]*", "", text)
    # Ligature characters (U+FB00 to U+FB06) as the letters they join, so
    # "afﬁrmed" is found by a search for "affirmed".
    text = re.sub("[\ufb00-\ufb06]", lambda found: unicodedata.normalize("NFKC", found.group()), text)
    text = text.replace("­", "").replace("\x00", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_passages(text: str, size: int = PASSAGE_CHARACTERS) -> list[str]:
    """Split text at paragraph breaks into passages of about `size` characters."""
    text = clean(text)
    if len(text) <= size:
        return [text] if text else []
    passages, current = [], ""
    for paragraph in re.split(r"\n\s*\n|\n(?=[A-Z0-9§(])", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        while len(paragraph) > size:
            cut = paragraph.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            if current:
                passages.append(current)
                current = ""
            passages.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        if current and len(current) + len(paragraph) + 2 > size:
            passages.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        passages.append(current)
    return passages


def ocr_page(page) -> str:
    """Read one PDF page's picture with Tesseract."""
    import pymupdf

    pixmap = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    environment = dict(os.environ, OMP_THREAD_LIMIT="1")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "3"],
        input=pixmap.tobytes("png"), capture_output=True, env=environment, timeout=300,
    )
    return result.stdout.decode("utf-8", "replace")


LIGATURE_LETTERS = {"fi": "00660069", "fl": "0066006C", "ff": "00660066", "ffi": "006600660069", "ffl": "00660066006C"}


def repair_ligatures(document) -> None:
    """Some PDFs, the Supreme Court's own among them, map the fi and fl
    ligatures to a lone "f" in a font's table of characters, so "field" reads
    "feld" and cannot be found. Where the font's encoding names a ligature
    glyph at a code that table maps to "f", map the code to the letters the
    ligature stands for, in the open copy only."""
    seen = set()
    for page in document:
        for font in page.get_fonts():
            xref = font[0]
            if xref in seen or xref <= 0:
                continue
            seen.add(xref)
            encoding = document.xref_get_key(xref, "Encoding")
            to_unicode = document.xref_get_key(xref, "ToUnicode")
            if to_unicode[0] != "xref":
                continue
            if encoding[0] == "xref":
                differences = document.xref_get_key(int(encoding[1].split()[0]), "Differences")[1]
            elif encoding[0] == "dict":
                found = re.search(r"/Differences\s*\[(.*?)\]", encoding[1], re.S)
                differences = found.group(1) if found else ""
            else:
                continue
            codes, code = {}, None
            for item in re.findall(r"/[^\s/\[\]<>()]+|\d+", differences or ""):
                if item.startswith("/"):
                    if code is not None:
                        if item[1:] in LIGATURE_LETTERS:
                            codes[code] = LIGATURE_LETTERS[item[1:]]
                        code += 1
                else:
                    code = int(item)
            if not codes:
                continue
            stream = int(to_unicode[1].split()[0])
            table = document.xref_stream(stream).decode("latin-1")
            repaired = table
            for number, letters in codes.items():
                repaired = re.sub(rf"<{number:02X}>\s*<0066>", f"<{number:02X}> <{letters}>", repaired, flags=re.I)
            if repaired != table:
                document.update_stream(stream, repaired.encode("latin-1"))


def page_label(page) -> str | None:
    """The page's printed label (iv, A-3), or None when the PDF's label tree
    cannot be read: on Dec. 17, 2026, one in GAO-02-193 made PyMuPDF's
    get_label fail with a TypeError while sorting it, which lost the whole
    report, though every page's text reads."""
    try:
        return page.get_label() or None
    except Exception:  # an unreadable label tree should not stop the document
        return None


def extract_pdf(path: Path, use_ocr: bool) -> dict:
    import pymupdf

    pages, ocr_pages, empty_pages = [], 0, 0
    with pymupdf.open(path) as document:
        pdf_title = ((document.metadata or {}).get("title") or "").strip() or None
        if pdf_title and (len(pdf_title) < 4 or re.match(r"(?i)^(untitled|microsoft word|document\d*|\S+\.(docx?|pdf))", pdf_title)):
            pdf_title = None
        repair_ligatures(document)
        for number, page in enumerate(document, 1):
            text = clean(page.get_text("text", sort=True))
            method = "text-layer"
            if len(text) < EMPTY_PAGE_CHARACTERS:
                if use_ocr and page.get_images():
                    try:
                        text = clean(ocr_page(page))
                        method = "ocr"
                        ocr_pages += 1
                    except Exception as error:  # a broken page should not stop the document
                        print(f"  OCR failed on {path} page {number}: {error}", file=sys.stderr)
                if len(text) < EMPTY_PAGE_CHARACTERS:
                    empty_pages += 1
            pages.append({"page": number, "label": page_label(page),
                          "method": method, "text": text})
    return {"pages": pages, "page_count": len(pages), "ocr_pages": ocr_pages,
            "empty_pages": empty_pages, "ocr_done": use_ocr, "pdf_title": pdf_title}


def remove_keeping_tail(element) -> None:
    """Remove an element but keep the text that follows it."""
    parent = element.getparent()
    if parent is None:
        return
    tail, previous = element.tail, element.getprevious()
    parent.remove(element)
    if tail:
        if previous is not None:
            previous.tail = (previous.tail or "") + tail
        else:
            parent.text = (parent.text or "") + tail


def html_text(element) -> str:
    """Text of an HTML element with line breaks at block boundaries."""
    from lxml import etree

    for removed in element.xpath(".//script|.//style|.//noscript|.//nav|.//svg|.//template|.//iframe|.//comment()"):
        remove_keeping_tail(removed)
    blocks = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section",
              "article", "blockquote", "pre", "table", "dd", "dt", "header", "footer", "main"}
    for node in element.iter():
        if isinstance(node.tag, str) and node.tag.lower() in blocks:
            node.tail = "\n" + (node.tail or "")
    return etree.tostring(element, method="text", encoding="unicode")


def extract_html(path: Path, key: str) -> dict:
    import lxml.html

    raw = path.read_bytes()
    try:
        root = lxml.html.document_fromstring(raw)
    except Exception:
        return {"pages": [{"page": None, "label": None, "method": "html", "text": clean(raw.decode("utf-8", "replace"))}]}
    if key.startswith("caselaw-access-project/"):
        return extract_opinion(root)
    title = clean(" ".join(root.xpath("//title//text()")))
    body = root.find("body") if root.find("body") is not None else root
    # Leave out a site's menus, banners and footers, and read its main
    # content when the page marks one with enough text in it.
    for chrome in body.xpath(".//header|.//footer|.//aside|.//nav|.//*[@role='navigation' or @role='banner' or @role='contentinfo']"):
        remove_keeping_tail(chrome)
    for candidate in body.xpath(".//main|.//*[@role='main']|.//article"):
        if len(candidate.text_content().strip()) >= 500:
            body = candidate
            break
    text = clean(html_text(body))
    return {"pages": [{"page": None, "label": None, "method": "html", "text": text}], "html_title": title}


def extract_opinion(root) -> dict:
    """A Caselaw Access Project opinion, split at its star pages (*2, *3) so a
    passage carries the reporter page to cite."""
    from lxml import etree

    body = root.xpath("//section[contains(@class,'casebody')]")
    body = body[0] if body else root
    for label in body.xpath(".//a[contains(@class,'page-label')]"):
        marker = etree.Element("span")
        marker.text = f"\ue000{label.get('data-label') or ''}\ue000"
        marker.tail = label.tail
        label.getparent().replace(label, marker)
    text = html_text(body)
    pieces = text.split("\ue000")
    pages = [{"page": None, "label": "first", "method": "html", "text": clean(pieces[0])}]
    for index in range(1, len(pieces) - 1, 2):
        pages.append({"page": None, "label": pieces[index], "method": "html", "text": clean(pieces[index + 1])})
    return {"pages": [page for page in pages if page["text"]]}


# The parts of a .docx body that are text: text runs, tabs, line breaks and
# paragraph ends, and text a tracked change deletes (proposed amendments show
# the old wording that way). Field codes such as FORMTEXT and the positions
# of drawings are left out.
WORD_TEXT = re.compile(r"<w:(?:t|delText)(?:\s[^>]*)?>([^<]*)</w:(?:t|delText)>|<w:(tab|br|cr)(?:\s[^>]*)?/>|</w:(p)>")
# A drawing or text box saved twice for older Word versions: read once.
WORD_FALLBACK = re.compile(r"<mc:Fallback>.*?</mc:Fallback>", re.DOTALL)


def extract_word(path: Path) -> dict:
    import html

    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", "replace")
    pieces = []
    for match in WORD_TEXT.finditer(WORD_FALLBACK.sub("", xml)):
        text, mark, paragraph_end = match.groups()
        if text is not None:
            pieces.append(html.unescape(text))
        elif mark == "tab":
            pieces.append("\t")
        elif mark or paragraph_end:
            pieces.append("\n")
    return {"pages": [{"page": None, "label": None, "method": "word", "text": clean("".join(pieces))}]}


def extract_plain(path: Path) -> dict:
    raw = path.read_bytes()
    text = raw.decode("utf-8", "replace")
    if path.suffix.lower() == ".json":
        try:
            text = json.dumps(json.loads(text), indent=1, ensure_ascii=False)
        except ValueError:
            pass
    # pdftotext output keeps form feeds between pages.
    if "\f" in text:
        return {"pages": [{"page": number, "label": None, "method": "plain", "text": clean(part)}
                          for number, part in enumerate(text.split("\f"), 1) if clean(part)]}
    return {"pages": [{"page": None, "label": None, "method": "plain", "text": clean(text)}]}


def sniff(path: Path) -> str:
    """What the file is, from its bytes, not its name: a file named .docx can
    be a spreadsheet, slides or a zip of website code, and one named .doc or
    .xls is often the older binary format (office_files.py)."""
    with path.open("rb") as handle:
        head = handle.read(512)
    if head.startswith(b"%PDF") or b"%PDF-" in head[:64]:
        return "pdf"
    office = office_files.kind_of(path)
    if office:
        return office
    lowered = head.lower()
    if b"<html" in lowered or b"<!doctype html" in lowered or b"<head" in lowered or b"<body" in lowered:
        return "html"
    return "plain"


OFFICE_READERS = {
    "spreadsheet": office_files.read_spreadsheet,
    "slides": office_files.read_slides,
    "word-binary": office_files.read_word_binary,
    "spreadsheet-binary": office_files.read_spreadsheet_binary,
}
# The library's format column names the family, old binary or not.
FORMAT_OF_KIND = {"word-binary": "word", "spreadsheet-binary": "spreadsheet"}


def extract_one(job: tuple[str, str, str, bool]) -> tuple[str, str, dict | None, str | None]:
    key, path_text, sha256, use_ocr = job
    path = Path(path_text)
    try:
        kind = sniff(path)
        if kind == "pdf":
            result = extract_pdf(path, use_ocr)
        elif kind == "html":
            result = extract_html(path, key)
        elif kind == "word":
            result = extract_word(path)
        elif kind in OFFICE_READERS:
            result = OFFICE_READERS[kind](path)
            for page in result["pages"]:
                page["text"] = clean(page["text"])
            result["pages"] = [page for page in result["pages"] if page["text"]]
        elif kind == "archive":
            # A zip or OLE file that is no Word, Excel or PowerPoint file
            # (WordPress plugins saved from a nation's site under .docx
            # names): no document, but recorded as read so it is not tried
            # again every night.
            result = {"pages": []}
        else:
            result = extract_plain(path)
        result["format"] = FORMAT_OF_KIND.get(kind, kind)
        result["characters"] = sum(len(page["text"]) for page in result["pages"])
        return key, sha256, result, None
    except Exception as error:
        return key, sha256, None, f"{type(error).__name__}: {error}"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_capture_index() -> dict[str, dict]:
    return {row["key"]: row for row in capture_index.read_rows()}


def name_without_format(key: str) -> str:
    """A bucket key without its format or the date of a scan's reading, so
    FR-1961-04-11.pdf, .txt and .ocr-2026-12-24.txt share one name."""
    return re.sub(r"(\.ocr-\d{4}-\d{2}-\d{2})?\.[A-Za-z0-9]+$", "", key)


def withheld_keys(captures: dict[str, dict], keys: Iterable[str]) -> set[str]:
    """The files the library leaves out: those whose rights note says they
    are held back, the text extracts made from them, and any of the given
    bucket keys that the capture index does not list but that carry a held
    file's name in another format. (On Dec. 31, 2026, four texts of two held
    Federal Register issues stayed in the library because the index did not
    list them.) A file the index lists follows its own row."""
    held = {key for key, row in captures.items() if (row.get("rights") or "").startswith(WITHHELD_RIGHTS)}
    held |= {key for key, row in captures.items() if row.get("derived_from") in held}
    held_names = {name_without_format(key) for key in held}
    return held | {key for key in keys if key not in captures and name_without_format(key) in held_names}


def replaced_texts(captures: dict[str, dict], keys: Iterable[str]) -> dict[str, str]:
    """Older text extracts a corrected one has replaced, each with the key of
    the file both were taken from. A corrected text is stored under a dated
    key (x.ocr-2026-12-24.txt) and takes the older one's row in the capture
    index, while the older file (x.txt) stays in the bucket with no row."""
    sources = {name_without_format(key): row["derived_from"] for key, row in captures.items()
               if row.get("derived_from") and key.endswith(".txt")}
    return {key: sources[name_without_format(key)] for key in keys
            if key.endswith(".txt") and key not in captures and name_without_format(key) in sources}


def known_files(work: Path) -> dict[tuple[str, int], str]:
    """The files an earlier library read, as (key, bytes) -> SHA-256, from
    the copy of the library in the work folder."""
    database = library_path(work)
    if not database.exists():
        return {}
    connection = sqlite3.connect(database)
    try:
        return {(key, size): sha256 for key, size, sha256 in connection.execute(
            "SELECT key, bytes, sha256 FROM bucket_files WHERE sha256 IS NOT NULL")}
    except sqlite3.OperationalError:
        return {}
    finally:
        connection.close()


OFFICE_SUFFIXES = (".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx")


def misread_files(work: Path) -> dict[tuple[str, int], str]:
    """Files the library read as plain text though their names say Word,
    Excel or PowerPoint: until Dec. 17, 2026, the reader took the older
    binary .doc and .xls files for plain text and kept their raw bytes. The
    update reads these again with office_files.py. Once read again they are
    no longer plain text, so each is read again only once."""
    database = library_path(work)
    if not database.exists():
        return {}
    connection = sqlite3.connect(database)
    try:
        rows = connection.execute(
            "SELECT bucket_files.key, bucket_files.bytes, documents.sha256 FROM bucket_files "
            "JOIN documents ON documents.document_id = bucket_files.document_id WHERE documents.format = 'plain'")
        return {(key, size): sha256 for key, size, sha256 in rows if key.lower().endswith(OFFICE_SUFFIXES)}
    except sqlite3.OperationalError:
        return {}
    finally:
        connection.close()


def file_hashes_path(work: Path) -> Path:
    return work / "file-hashes.json"


def read_file_hashes(work: Path) -> dict[tuple[str, int], str]:
    """The SHA-256 of each file read in this work folder and deleted since
    (update reads new files in batches and deletes each batch once it is
    read), as (key, bytes) -> SHA-256."""
    path = file_hashes_path(work)
    if not path.exists():
        return {}
    return {(key, size): sha256 for key, size, sha256 in json.loads(path.read_text(encoding="utf-8"))}


def save_file_hashes(work: Path, hashes: dict[tuple[str, int], str]) -> None:
    path = file_hashes_path(work)
    temporary = path.with_name(path.name + ".part")
    temporary.write_text(json.dumps([[key, size, sha256] for (key, size), sha256 in hashes.items()]),
                         encoding="utf-8")
    temporary.replace(path)


def held_keys(work: Path) -> set[str]:
    """The keys of every file the library in the work folder has read."""
    database = library_path(work)
    if not database.exists():
        return set()
    connection = sqlite3.connect(database)
    try:
        return {key for (key,) in connection.execute("SELECT key FROM bucket_files WHERE status != 'not-read'")}
    except sqlite3.OperationalError:
        return set()
    finally:
        connection.close()


def inventory(work: Path, captures: dict[str, dict]) -> list[dict]:
    """Every text-bearing object in the bucket listing, with its SHA-256 when
    known (from an earlier library, the capture index or the downloaded file)
    and its local path when downloaded. A text extract the capture index
    lists as derived from another file is marked, since the other file is
    read instead, but only once the other file has been read: until then the
    extract is the document's only text, so it stays a document of its own.
    (On Dec. 3, 2026, folding extracts of unread files dropped 1,185
    documents from the library.) Files held back from readers are left out."""
    listing_file = work / "bucket-listing.json"
    if not listing_file.exists():
        sys.exit("No bucket listing in the work folder: run sync or update first.")
    listing = json.loads(listing_file.read_text(encoding="utf-8"))
    derived = {row["key"] for row in captures.values() if row.get("derived_from")}
    known = known_files(work)
    read_earlier = read_file_hashes(work)
    objects_folder = work / "objects"
    withheld = withheld_keys(captures, (item["key"] for item in listing))
    files = []
    for item in listing:
        key, size = item["key"], item["bytes"]
        if not wanted(key) or key in withheld:
            continue
        path = objects_folder / key
        path = path if path.is_file() and path.stat().st_size == size else None
        row = captures.get(key) or {}
        sha256 = known.get((key, size)) or read_earlier.get((key, size))
        if not sha256 and row.get("sha256") and str(size) == row.get("bytes"):
            sha256 = row["sha256"]
        if not sha256 and path:
            sha256 = file_sha256(path)
        files.append({"key": key, "bytes": size, "sha256": sha256, "path": path,
                      "derived": key in derived})
    hash_of = {item["key"]: item["sha256"] for item in files}
    for item in files:
        if item["derived"]:
            source = hash_of.get(captures[item["key"]]["derived_from"])
            item["derived"] = bool(source) and extract_cache_path(work, source).exists()
    return files


def extract_cache_path(work: Path, sha256: str) -> Path:
    return work / "extracts" / sha256[:2] / f"{sha256}.json.gz"


def fetch_published(work: Path, client=None) -> Path | None:
    """Put the published library in the work folder, unless the copy there is
    already the published one. Returns its path, or None if none is published."""
    client = client or bucket_client()
    database = library_path(work)
    stamp = work / "library.manifest.json"
    try:
        manifest = json.loads(client.get_object(Bucket=bucket_name(), Key=MANIFEST_OBJECT)["Body"].read())
    except Exception:
        return database if database.exists() else None
    if database.exists() and stamp.exists():
        if json.loads(stamp.read_text(encoding="utf-8")).get("sha256") == manifest.get("sha256"):
            return database
    work.mkdir(parents=True, exist_ok=True)
    compressed = Path(str(database) + ".download.gz")
    print(f"Downloading the published library (built {manifest.get('built')})...", flush=True)
    client.download_file(bucket_name(), LIBRARY_OBJECT, str(compressed))
    with gzip.open(compressed, "rb") as source, database.open("wb") as target:
        shutil.copyfileobj(source, target, 1 << 22)
    compressed.unlink()
    stamp.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return database


def seed_from_library(work: Path) -> int:
    """Write cache files from the library in the work folder (fetching the
    published one first), so documents read in an earlier build, including
    their OCR, are not read again."""
    database = fetch_published(work)
    if database is None:
        print("No published library to seed from.")
        return 0
    connection = sqlite3.connect(database)
    seeded = 0
    for document_id, sha256, extraction, page_count, characters in connection.execute(
            "SELECT document_id, sha256, extraction, page_count, characters FROM documents"):
        cache = extract_cache_path(work, sha256)
        if cache.exists():
            continue
        result = json.loads(extraction)
        # Counted from whole pages when the file was read; the passages below
        # would count differently.
        result["page_count"] = result.get("page_count") or page_count
        result["characters"] = characters
        # The library holds passages, not whole pages: a long page is split
        # into parts. Each passage keeps its part, so the next index uses it as
        # it is instead of splitting it again, and the document's text digest,
        # and with it the document's and passages' numbers, stays the same.
        result["pages"] = [
            {"page": page, "label": label, "part": part, "method": method, "text": text}
            for page, label, part, method, text in connection.execute(
                "SELECT page, label, part, method, text FROM pages WHERE document_id = ? ORDER BY sequence",
                (document_id,))
        ]
        cache.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(cache, "wt", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False)
        seeded += 1
    connection.close()
    return seeded


def command_extract(arguments) -> list[dict]:
    """Read the downloaded documents not yet in the cache. Returns the
    documents that could not be read."""
    work = Path(arguments.work).expanduser()
    if arguments.seed:
        print(f"Seeded {seed_from_library(work)} documents from the published library.")
    captures = load_capture_index()
    jobs, seen = [], set()
    for item in inventory(work, captures):
        key, path, sha256 = item["key"], item["path"], item["sha256"]
        if item["derived"] or path is None or sha256 in seen:
            continue
        seen.add(sha256)
        cache = extract_cache_path(work, sha256)
        if cache.exists():
            if not arguments.ocr:
                continue
            with gzip.open(cache, "rt", encoding="utf-8") as handle:
                previous = json.load(handle)
            # Read again only a PDF with empty pages that has not had OCR yet.
            if previous.get("format") != "pdf" or previous.get("ocr_done") or not previous.get("empty_pages"):
                continue
        jobs.append((key, str(path), sha256, arguments.ocr))
    if arguments.limit:
        jobs = jobs[: arguments.limit]
    # Small files first, so most of the library is ready early.
    jobs.sort(key=lambda job: Path(job[1]).stat().st_size)
    print(f"{len(jobs)} documents to read ({len(seen)} distinct files).", flush=True)
    failures = []
    with concurrent.futures.ProcessPoolExecutor(arguments.workers) as pool:
        for number, (key, sha256, result, error) in enumerate(
                pool.map(extract_one, jobs, chunksize=4), 1):
            if error:
                failures.append({"key": key, "error": error})
            else:
                cache = extract_cache_path(work, sha256)
                cache.parent.mkdir(parents=True, exist_ok=True)
                with gzip.open(cache, "wt", encoding="utf-8") as handle:
                    json.dump(result, handle, ensure_ascii=False)
            if number % 250 == 0:
                print(f"{number}/{len(jobs)} read, {len(failures)} failed", flush=True)
    (work / "extract-failures.json").write_text(json.dumps(failures, indent=1), encoding="utf-8")
    print(f"Done: {len(jobs) - len(failures)} read, {len(failures)} failed (extract-failures.json).")
    return failures


# ---------------------------------------------------------------- index


SCHEMA = """
CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE documents (
  document_id INTEGER PRIMARY KEY,
  key TEXT NOT NULL UNIQUE,          -- the object key in the bucket (first of its copies)
  other_keys TEXT,                   -- JSON list of other keys with the same bytes
  sha256 TEXT NOT NULL UNIQUE,
  bytes INTEGER,
  format TEXT,                       -- pdf, html, word, plain
  media_type TEXT,
  topic TEXT,
  title TEXT,
  citation TEXT,                     -- a case citation, for court opinions
  court TEXT,
  decided TEXT,
  nations TEXT,                      -- semicolon-separated nation record ids
  records TEXT,                      -- semicolon-separated records that cite the document
  record_kinds TEXT,
  link TEXT,                         -- where the document was published
  captured TEXT,
  obtained TEXT,
  rights TEXT,
  redistribution TEXT,
  served INTEGER NOT NULL DEFAULT 0, -- 1 when the website serves it at /copies/<key>
  page_count INTEGER,
  characters INTEGER,
  ocr_pages INTEGER NOT NULL DEFAULT 0,
  empty_pages INTEGER NOT NULL DEFAULT 0,
  text_status TEXT,                  -- full, partial, none
  text_digest TEXT,                  -- changes when the passages change (OCR, a new reader)
  metadata_digest TEXT,              -- changes when the title, nations, records or rights change
  extraction TEXT                    -- JSON: the extraction summary, without the text
);
CREATE TABLE pages (
  passage_id INTEGER PRIMARY KEY,
  document_id INTEGER NOT NULL REFERENCES documents(document_id),
  sequence INTEGER NOT NULL,         -- order within the document
  page INTEGER,                      -- the PDF page number, from 1; null for pageless text
  label TEXT,                        -- printed page label or reporter star page, when known
  part INTEGER NOT NULL DEFAULT 1,   -- passage number within a long page
  method TEXT,                       -- text-layer, ocr, html, plain, word
  text TEXT NOT NULL
);
CREATE INDEX pages_by_document ON pages(document_id, sequence);
CREATE TABLE citing_records (record TEXT NOT NULL, document_id INTEGER NOT NULL);
CREATE INDEX citing_records_by_record ON citing_records(record);
CREATE TABLE bucket_files (
  key TEXT PRIMARY KEY,
  bytes INTEGER,
  sha256 TEXT,
  document_id INTEGER,               -- the document holding this file's text
  status TEXT                        -- document, same-file-as-document, text-extract-of-another-file, not-a-document, not-read
);
CREATE TABLE document_nations (nation TEXT NOT NULL, document_id INTEGER NOT NULL);
CREATE INDEX document_nations_by_nation ON document_nations(nation);
CREATE VIRTUAL TABLE pages_search USING fts5(
  text, content='pages', content_rowid='passage_id',
  tokenize='porter unicode61 remove_diacritics 2'
);
CREATE VIRTUAL TABLE documents_search USING fts5(
  title, citation, nations, key, content='documents', content_rowid='document_id',
  tokenize='porter unicode61 remove_diacritics 2'
);
"""


TRIBAL_LAW_CATALOG = REPO / "research" / "tribal-law" / "documents.json"


def load_catalog_titles() -> dict[str, str]:
    """Titles for the Tribal law captures, by SHA-256, from the collection's
    catalog: the title a profile cites the document by, else the page's own."""
    if not TRIBAL_LAW_CATALOG.exists():
        return {}
    titles = {}
    for entry in json.loads(TRIBAL_LAW_CATALOG.read_text(encoding="utf-8")):
        cited = []
        for citation in entry.get("cited_by") or []:
            if citation.get("title") and citation["title"] not in cited:
                cited.append(citation["title"])
        title = "; ".join(cited[:2]) or (entry.get("page_title") or "").strip()
        if entry.get("sha256") and title:
            titles[entry["sha256"]] = title
    return titles


def title_from_link(link: str | None) -> str | None:
    """A readable name from the last part of an address, such as
    titles-1---23.pdf -> "titles 1 23"."""
    if not link:
        return None
    name = urllib.parse.unquote(link.rstrip("/").rsplit("/", 1)[-1])
    name = re.sub(r"\.(pdf|html?|aspx?|php|docx?)$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"[-_+]+", " ", name).strip()
    return name if len(name) >= 4 and not re.fullmatch(r"[0-9a-f ]+", name) else None


def load_opinions() -> dict[str, dict]:
    if not OPINIONS_INDEX.exists():
        return {}
    with OPINIONS_INDEX.open(encoding="utf-8", newline="") as handle:
        return {row["copy_key"]: row for row in csv.DictReader(handle) if row.get("copy_key")}


def library_path(work: Path) -> Path:
    return work / "library.sqlite"


def guess_topic(key: str) -> str:
    return key.split("/", 1)[0]


def previous_identities(database: Path) -> tuple[dict, int, int]:
    """The document and passage numbers an earlier library gave each version
    of a document, so a rebuild keeps them: (sha256, text digest) ->
    (document_id, [passage_id, ...]), with the highest numbers used."""
    if not database.exists():
        return {}, 0, 0
    connection = sqlite3.connect(database)
    try:
        identities = {}
        for document_id, sha256, text_digest in connection.execute(
                "SELECT document_id, sha256, text_digest FROM documents"):
            passages = [row[0] for row in connection.execute(
                "SELECT passage_id FROM pages WHERE document_id = ? ORDER BY sequence", (document_id,))]
            identities[(sha256, text_digest)] = (document_id, passages)
        highest_document = connection.execute("SELECT COALESCE(MAX(document_id), 0) FROM documents").fetchone()[0]
        highest_passage = connection.execute("SELECT COALESCE(MAX(passage_id), 0) FROM pages").fetchone()[0]
        return identities, highest_document, highest_passage
    except sqlite3.OperationalError:  # a library from before stable numbers
        return {}, 0, 0
    finally:
        connection.close()


DOCUMENT_COLUMNS = ("document_id", "key", "other_keys", "sha256", "bytes", "format", "media_type", "topic",
                    "title", "citation", "court", "decided", "nations", "records", "record_kinds", "link",
                    "captured", "obtained", "rights", "redistribution", "served", "page_count", "characters",
                    "ocr_pages", "empty_pages", "text_status", "text_digest", "metadata_digest", "extraction")


def extracts_standing_in(work: Path, files: list[dict], captures: dict[str, dict]) -> set[str]:
    """The text extracts whose source file has not been read (or is not
    read at all, such as an image) but whose own text is in the cache: the
    library keeps these as documents until the source file is read."""
    by_key = {item["key"]: item for item in files}
    stand_ins = set()
    for item in files:
        if not item["derived"] or not item["sha256"]:
            continue
        source = by_key.get(captures[item["key"]]["derived_from"])
        if source and source["sha256"] and extract_cache_path(work, source["sha256"]).exists():
            continue
        if extract_cache_path(work, item["sha256"]).exists():
            stand_ins.add(item["key"])
    return stand_ins


# An older text stays when more than this share of its words is missing from
# the library's reading of the file it was taken from. On Jan. 1, 2027, the
# library read 289 scans from a poor text layer inside the PDF while an older
# text in the bucket read at least a tenth more real words (a Port Gamble
# compact: 3,205 against 11,172). A share of 0.1 keeps 304 of those 308 older
# texts; 0.2 would keep 276.
MISSING_WORDS_ALLOWED = 0.1


def cached_words(cache: Path) -> collections.Counter:
    with gzip.open(cache, "rt", encoding="utf-8") as handle:
        pages = json.load(handle)["pages"]
    return collections.Counter(word.lower() for page in pages for word in re.findall(r"[^\W\d_]{3,}", page["text"]))


def source_reads_as_well(caches: tuple[Path, Path]) -> bool:
    """Whether the source file's text holds nearly all of the older text's words."""
    older, source = map(cached_words, caches)
    return (older - source).total() <= MISSING_WORDS_ALLOWED * older.total()


def replaced_texts_to_leave_out(work: Path, files: list[dict], captures: dict[str, dict],
                                workers: int | None) -> tuple[set[str], int]:
    """The replaced texts (see replaced_texts) whose source file the library
    has read at least as well, and how many others it keeps. On Jan. 1,
    2027, 5,526 replaced texts were documents of their own, so a search
    found the older text beside the file's own."""
    by_key = {item["key"]: item for item in files}
    known = known_files(work)
    leave_out, compare = set(), {}
    for key, source_key in replaced_texts(captures, by_key).items():
        item, source = by_key[key], by_key.get(source_key)
        if not source or not source["sha256"] or not extract_cache_path(work, source["sha256"]).exists():
            continue
        if item["sha256"] and extract_cache_path(work, item["sha256"]).exists():
            compare[key] = (extract_cache_path(work, item["sha256"]), extract_cache_path(work, source["sha256"]))
        elif (key, item["bytes"]) in known:
            leave_out.add(key)  # compared and left out by an earlier build
    with concurrent.futures.ProcessPoolExecutor(workers) as pool:
        as_well = dict(zip(compare, pool.map(source_reads_as_well, compare.values(), chunksize=16)))
    leave_out |= {key for key, reads_as_well in as_well.items() if reads_as_well}
    return leave_out, len(compare) - sum(as_well.values())


def command_index(arguments) -> None:
    work = Path(arguments.work).expanduser()
    captures = load_capture_index()
    opinions = load_opinions()
    catalog_titles = load_catalog_titles()
    files = inventory(work, captures)
    # A text extract stands in for the file it was taken from until that
    # file is read, so its text stays in the library while the other file
    # waits its turn in a long update.
    stand_ins = extracts_standing_in(work, files, captures)
    for item in files:
        if item["key"] in stand_ins:
            item["derived"] = False
    if stand_ins:
        print(f"{len(stand_ins)} text extracts stand in for files not yet read.", flush=True)
    leave_out, kept_texts = replaced_texts_to_leave_out(work, files, captures, getattr(arguments, "workers", None))
    for item in files:
        if item["key"] in leave_out:
            item["derived"] = True
    if leave_out or kept_texts:
        print(f"{len(leave_out)} replaced texts left out; {kept_texts} kept, since the library reads "
              "their source file less well.", flush=True)
    by_hash: dict[str, list[str]] = {}
    for item in files:
        if item["sha256"] and not item["derived"]:
            by_hash.setdefault(item["sha256"], []).append(item["key"])

    database = library_path(work)
    identities, highest_document, highest_passage = previous_identities(database)
    previous_build = None
    if database.exists():
        try:
            previous_connection = sqlite3.connect(database)
            previous_build = dict(previous_connection.execute("SELECT name, value FROM meta")).get("built")
            previous_connection.close()
        except sqlite3.OperationalError:
            previous_build = None
    # The last build's numbers and date are in memory now and every
    # document's text is in the cache, so the old library file goes before
    # the new one is written: the work folder holds one library at a time,
    # not two (the nightly run's disk was 55 of 69 GB full on Dec. 17, 2026).
    # A run that stops before the new file is written fetches the published
    # one again next time.
    database.unlink(missing_ok=True)
    (work / "library.previous.sqlite").unlink(missing_ok=True)
    temporary = database.with_suffix(".building")
    temporary.unlink(missing_ok=True)
    connection = sqlite3.connect(temporary)
    connection.execute("PRAGMA journal_mode = OFF")
    connection.execute("PRAGMA synchronous = OFF")
    connection.executescript(SCHEMA)

    sizes = {item["key"]: item["bytes"] for item in files}
    document_of_hash: dict[str, int] = {}
    # Files read and found to be no document (a zip of website code under a
    # .docx name): recorded in bucket_files so no update reads them again.
    not_documents: set[str] = set()
    documents = pages_written = missing = kept = 0
    for sha256, keys in sorted(by_hash.items(), key=lambda item: item[1][0]):
        # Prefer the copy a record cites, then the shortest key.
        keys.sort(key=lambda key: (not (captures.get(key) or {}).get("records"), len(key), key))
        key = keys[0]
        cache = extract_cache_path(work, sha256)
        if not cache.exists():
            missing += 1
            continue
        with gzip.open(cache, "rt", encoding="utf-8") as handle:
            result = json.load(handle)
        if result.get("format") == "archive":
            not_documents.add(sha256)
            continue
        row = {}
        for candidate in keys:  # merge metadata across copies
            for field, value in (captures.get(candidate) or {}).items():
                if value and not row.get(field):
                    row[field] = value
        records = sorted({record for candidate in keys
                          for record in (captures.get(candidate) or {}).get("records", "").split(";") if record})
        nations = sorted({nation for candidate in keys
                          for nation in (captures.get(candidate) or {}).get("nations", "").split(";") if nation})
        opinion = opinions.get(key, {})
        if opinion.get("nations"):
            nations = sorted(set(nations) | set(opinion["nations"].split(";")))
        title = (opinion.get("name") or row.get("title") or catalog_titles.get(sha256) or result.get("html_title")
                 or result.get("pdf_title") or title_from_link(row.get("link")) or key.rsplit("/", 1)[-1])
        page_list = result["pages"]
        characters = result.get("characters", sum(len(page["text"]) for page in page_list))
        empty = result.get("empty_pages", 0)
        page_count = result.get("page_count") or len(page_list)
        if characters < EMPTY_PAGE_CHARACTERS:
            status = "none"
        elif result.get("format") == "pdf" and empty and empty / max(page_count, 1) > 0.1:
            status = "partial"
        else:
            status = "full"
        media_type = row.get("media_type") or {"pdf": "application/pdf", "html": "text/html"}.get(result.get("format"), "")
        served = int(row.get("redistribution") == "yes" and media_type in ("application/pdf", "text/html"))
        summary = {name: value for name, value in result.items() if name != "pages"}

        first_page = None
        if opinion.get("citation"):
            match = re.search(r"(\d+)\s*$", opinion["citation"])
            first_page = match.group(1) if match else None
        passages = []
        for page in page_list:
            label = page.get("label")
            if label == "first":
                label = first_page
            if "part" in page:  # a passage seeded from the published library
                passages.append((page.get("page"), label, page["part"], page.get("method"), page["text"]))
                continue
            for part, text in enumerate(split_passages(page["text"]), 1):
                passages.append((page.get("page"), label, part, page.get("method"), text))
        text_digest = hashlib.sha256(json.dumps(passages, ensure_ascii=False).encode()).hexdigest()[:32]

        previous = identities.get((sha256, text_digest))
        if previous and len(previous[1]) == len(passages):
            document_id, passage_ids = previous
            kept += 1
        else:
            highest_document += 1
            document_id = highest_document
            passage_ids = list(range(highest_passage + 1, highest_passage + 1 + len(passages)))
            highest_passage += len(passages)

        values = {
            "document_id": document_id, "key": key,
            "other_keys": json.dumps(keys[1:]) if len(keys) > 1 else None, "sha256": sha256,
            "bytes": sizes.get(key), "format": result.get("format"), "media_type": media_type,
            "topic": row.get("topic") or guess_topic(key), "title": title,
            "citation": opinion.get("citation") or None, "court": opinion.get("court") or None,
            "decided": opinion.get("decision_date") or None, "nations": ";".join(nations),
            "records": ";".join(records), "record_kinds": row.get("record_kinds"),
            "link": row.get("link") or opinion.get("link"), "captured": row.get("captured"),
            "obtained": row.get("obtained"), "rights": row.get("rights"),
            "redistribution": row.get("redistribution"), "served": served, "page_count": page_count,
            "characters": characters, "ocr_pages": result.get("ocr_pages", 0), "empty_pages": empty,
            "text_status": status, "text_digest": text_digest, "extraction": json.dumps(summary),
        }
        values["metadata_digest"] = hashlib.sha256(json.dumps(
            [values[column] for column in DOCUMENT_COLUMNS if column not in ("metadata_digest", "extraction")],
            ensure_ascii=False).encode()).hexdigest()[:32]
        connection.execute(
            f"INSERT INTO documents ({', '.join(DOCUMENT_COLUMNS)}) VALUES ({', '.join('?' for _ in DOCUMENT_COLUMNS)})",
            [values[column] for column in DOCUMENT_COLUMNS])
        document_of_hash[sha256] = document_id
        documents += 1
        for record in records:
            connection.execute("INSERT INTO citing_records VALUES (?, ?)", (record, document_id))
        for nation in nations:
            connection.execute("INSERT INTO document_nations VALUES (?, ?)", (nation, document_id))
        connection.executemany(
            "INSERT INTO pages (passage_id, document_id, sequence, page, label, part, method, text) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(passage_id, document_id, sequence, *passage)
             for sequence, (passage_id, passage) in enumerate(zip(passage_ids, passages), 1)])
        pages_written += len(passages)
        if documents % 2000 == 0:
            print(f"{documents} documents, {pages_written} passages", flush=True)

    # Every text-bearing file in the bucket and what became of it, so an
    # update can tell new files from ones already read.
    primary_keys = dict(connection.execute("SELECT document_id, key FROM documents"))
    for item in files:
        document_id = document_of_hash.get(item["sha256"])
        if item["derived"]:
            status = "text-extract-of-another-file"
        elif item["sha256"] in not_documents:
            status = "not-a-document"
        elif document_id is None:
            status = "not-read"
        else:
            status = "document" if primary_keys[document_id] == item["key"] else "same-file-as-document"
        connection.execute("INSERT INTO bucket_files VALUES (?, ?, ?, ?, ?)",
                           (item["key"], item["bytes"], item["sha256"] if status != "not-read" else None,
                            document_id, status))
    connection.execute("INSERT INTO pages_search(pages_search) VALUES ('rebuild')")
    connection.execute("INSERT INTO documents_search(documents_search) VALUES ('rebuild')")
    built = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    for name, value in {"schema_version": SCHEMA_VERSION, "built": built, "previous_build": previous_build or "",
                        "documents": documents, "passages": pages_written, "files": len(files),
                        "not_yet_read": missing}.items():
        connection.execute("INSERT INTO meta VALUES (?, ?)", (name, str(value)))
    connection.commit()
    connection.execute("INSERT INTO pages_search(pages_search) VALUES ('optimize')")
    connection.commit()
    connection.execute("VACUUM")
    connection.close()
    temporary.replace(database)
    print(f"Wrote {database}: {documents} documents ({kept} unchanged from the last build), "
          f"{pages_written} passages, {missing} documents not yet read, {database.stat().st_size / 1e9:.2f} GB.")


# ---------------------------------------------------------------- the website's copy (D1)
#
# The workspace's library search (site/src/routes/workspace/library) reads a
# copy of the library split across several D1 databases ("sections"), since
# one D1 database holds at most 10 GB: site/src/lib/source-library-sections.json
# lists them and says which bucket folders go to which. Each publish writes,
# for each section, the changes since the build that section's change files
# last led to, as SQL files in the bucket under _library/d1/<section>/; the
# website's hourly run applies them in order (site/src/lib/server/source-library.ts).
# What each section holds as of its last change files is kept next to them
# (documents.json.gz), so the changes are worked out from the section itself,
# not from the build before: a run that skipped publishing for a section, or
# an older copy of this script that published without sections, leaves no gap.
#
# A section is loaded whole once, with D1's import: `d1-sql --section NAME`
# writes the section as SQL files of at most a gigabyte or so, which are
# imported into its empty database (scripts/README.md, "Source library"), and
# `d1-loaded --section NAME` then records that the section holds this build.
# Until then a publish leaves the section alone. `publish --d1-whole` instead
# writes every section whole as change files from an empty database, which the
# hourly runs load over many hours.

D1_PREFIX = LIBRARY_PREFIX + "d1/"
SECTIONS_FILE = REPO / "site" / "src" / "lib" / "source-library-sections.json"
SERIAL_NUMBER = re.compile(r"SERIALSET-(\d{5})")
KEY_YEAR = re.compile(r"CRECB?-(\d{4})")
D1_PART_BYTES = 1_000_000
D1_STATEMENT_BYTES = 90_000
D1_TABLES = """
CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS documents (
  document_id INTEGER PRIMARY KEY, key TEXT NOT NULL, other_keys TEXT, sha256 TEXT NOT NULL, bytes INTEGER,
  format TEXT, media_type TEXT, topic TEXT, title TEXT, citation TEXT, court TEXT, decided TEXT, nations TEXT,
  records TEXT, record_kinds TEXT, link TEXT, captured TEXT, obtained TEXT, rights TEXT, redistribution TEXT,
  served INTEGER NOT NULL DEFAULT 0, page_count INTEGER, characters INTEGER, ocr_pages INTEGER NOT NULL DEFAULT 0,
  empty_pages INTEGER NOT NULL DEFAULT 0, text_status TEXT, text_digest TEXT, metadata_digest TEXT);
CREATE INDEX IF NOT EXISTS documents_by_key ON documents(key);
CREATE INDEX IF NOT EXISTS documents_by_topic ON documents(topic);
CREATE TABLE IF NOT EXISTS pages (
  passage_id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL, sequence INTEGER NOT NULL, page INTEGER,
  label TEXT, part INTEGER NOT NULL DEFAULT 1, method TEXT, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS pages_by_document ON pages(document_id, sequence);
CREATE TABLE IF NOT EXISTS citing_records (record TEXT NOT NULL, document_id INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS citing_records_by_record ON citing_records(record);
CREATE INDEX IF NOT EXISTS citing_records_by_document ON citing_records(document_id);
CREATE TABLE IF NOT EXISTS document_nations (nation TEXT NOT NULL, document_id INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS document_nations_by_nation ON document_nations(nation);
CREATE INDEX IF NOT EXISTS document_nations_by_document ON document_nations(document_id);
CREATE VIRTUAL TABLE IF NOT EXISTS pages_search USING fts5(
  text, content='pages', content_rowid='passage_id', tokenize='porter unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS documents_search USING fts5(
  title, citation, nations, key, content='documents', content_rowid='document_id',
  tokenize='porter unicode61 remove_diacritics 2');
"""
D1_DOCUMENT_COLUMNS = tuple(column for column in DOCUMENT_COLUMNS if column != "extraction")


# Control characters other than tab and line break, which OCR and old
# files leave in some text. D1's import stops on a file with them (Dec. 17,
# 2026: every 250 MB piece holding them failed, every other one loaded), so
# the website's copy leaves them out; they carry no words.
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def sql_literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + CONTROL_CHARACTERS.sub("", str(value).replace("\r\n", "\n").replace("\r", "\n")).replace("'", "''") + "'"


def d1_remove(document_id: int, keep_pages: bool = False) -> list[str]:
    """Statements that take a document out of the D1 copy (safe to repeat)."""
    statements = [
        "INSERT INTO documents_search(documents_search, rowid, title, citation, nations, key) "
        f"SELECT 'delete', document_id, title, citation, nations, key FROM documents WHERE document_id = {document_id};",
        f"DELETE FROM document_nations WHERE document_id = {document_id};",
        f"DELETE FROM citing_records WHERE document_id = {document_id};",
        f"DELETE FROM documents WHERE document_id = {document_id};",
    ]
    if not keep_pages:
        statements[1:1] = [
            "INSERT INTO pages_search(pages_search, rowid, text) "
            f"SELECT 'delete', passage_id, text FROM pages WHERE document_id = {document_id};",
            f"DELETE FROM pages WHERE document_id = {document_id};",
        ]
    return statements


def d1_add(connection: sqlite3.Connection, document_id: int, with_pages: bool = True) -> list[str]:
    """Statements that put a document from the library into the D1 copy."""
    row = connection.execute(
        f"SELECT {', '.join(D1_DOCUMENT_COLUMNS)} FROM documents WHERE document_id = ?", (document_id,)).fetchone()
    statements = [f"INSERT INTO documents ({', '.join(D1_DOCUMENT_COLUMNS)}) VALUES "
                  f"({', '.join(sql_literal(value) for value in row)});"]
    for (nation,) in connection.execute("SELECT nation FROM document_nations WHERE document_id = ?", (document_id,)):
        statements.append(f"INSERT INTO document_nations VALUES ({sql_literal(nation)}, {document_id});")
    for (record,) in connection.execute("SELECT record FROM citing_records WHERE document_id = ?", (document_id,)):
        statements.append(f"INSERT INTO citing_records VALUES ({sql_literal(record)}, {document_id});")
    statements.append("INSERT INTO documents_search(rowid, title, citation, nations, key) "
                      f"SELECT document_id, title, citation, nations, key FROM documents WHERE document_id = {document_id};")
    if with_pages:
        head = "INSERT INTO pages (passage_id, document_id, sequence, page, label, part, method, text) VALUES "
        values: list[str] = []
        size = len(head)
        for page_row in connection.execute(
                "SELECT passage_id, document_id, sequence, page, label, part, method, text FROM pages "
                "WHERE document_id = ? ORDER BY sequence", (document_id,)):
            value = "(" + ", ".join(sql_literal(item) for item in page_row) + ")"
            if values and size + len(value.encode()) + 2 > D1_STATEMENT_BYTES:
                statements.append(head + ", ".join(values) + ";")
                values, size = [], len(head)
            values.append(value)
            size += len(value.encode()) + 2
        if values:
            statements.append(head + ", ".join(values) + ";")
        statements.append("INSERT INTO pages_search(rowid, text) "
                          f"SELECT passage_id, text FROM pages WHERE document_id = {document_id};")
    return statements


def load_sections() -> list[dict]:
    return json.loads(SECTIONS_FILE.read_text(encoding="utf-8"))["sections"]


def section_of(key: str, sections: list[dict]) -> str:
    """The section a document goes to, by its bucket key: the first section
    that names the key's first folder and whose limits the key meets. A key
    with no serial number counts as before a serialsBefore limit; a key with
    no year does not count as before a yearsBefore limit."""
    folder = key.split("/", 1)[0]
    for section in sections:
        if folder not in section["folders"]:
            continue
        if "serialsBefore" in section:
            match = SERIAL_NUMBER.search(key)
            if match and int(match.group(1)) >= section["serialsBefore"]:
                continue
        if "yearsBefore" in section:
            match = KEY_YEAR.search(key)
            if not match or int(match.group(1)) >= section["yearsBefore"]:
                continue
        return section["name"]
    return next(section["name"] for section in sections if section.get("default"))


def section_prefix(name: str) -> str:
    return f"{D1_PREFIX}{name}/"


def read_section_state(client, name: str) -> dict | None:
    """What a section holds as of its last change files: {"build": ...,
    "documents": [[document_id, text_digest, metadata_digest, characters], ...]},
    or None before the section is loaded."""
    try:
        body = client.get_object(Bucket=bucket_name(), Key=section_prefix(name) + "documents.json.gz")["Body"].read()
    except client.exceptions.NoSuchKey:
        return None
    return json.loads(gzip.decompress(body))


def write_section_state(client, name: str, build: str, documents: dict[int, tuple]) -> None:
    rows = [[document_id, text_digest, metadata_digest, characters]
            for document_id, (text_digest, metadata_digest, characters, _key) in sorted(documents.items())]
    client.put_object(Bucket=bucket_name(), Key=section_prefix(name) + "documents.json.gz",
                      Body=gzip.compress(json.dumps({"build": build, "documents": rows}).encode()),
                      ContentType="application/gzip")


def library_documents(connection: sqlite3.Connection, sections: list[dict]) -> dict[str, dict[int, tuple]]:
    """Each section's documents in the library: document_id -> (text_digest,
    metadata_digest, characters, key)."""
    by_section: dict[str, dict[int, tuple]] = {section["name"]: {} for section in sections}
    for document_id, text_digest, metadata_digest, characters, key in connection.execute(
            "SELECT document_id, text_digest, metadata_digest, characters, key FROM documents"):
        by_section[section_of(key, sections)][document_id] = (text_digest, metadata_digest, characters or 0, key)
    return by_section


def d1_change_statements(connection: sqlite3.Connection, before: dict[int, tuple],
                         now: dict[int, tuple]) -> list[tuple[list[str], int]]:
    """Groups of statements (one group per document) that turn a section
    holding the documents in before into one holding those in now (both
    document_id -> (text_digest, metadata_digest, characters, ...)), each with
    the characters of text it takes out of the D1 copy. Taking a document out
    costs the full-text index as much work as putting its text in, though the
    statements are short: on Dec. 3, 2026, a 1 MB part that took out about
    1,600 documents ran past D1's time limit every hour, and the copy stopped
    loading."""
    groups: list[tuple[list[str], int]] = [([part.strip() + ";" for part in D1_TABLES.split(";") if part.strip()], 0)]
    for document_id in sorted(set(before) - set(now)):
        groups.append((d1_remove(document_id), before[document_id][2]))
    for document_id in sorted(now):
        if document_id not in before:
            groups.append((d1_remove(document_id) + d1_add(connection, document_id), 0))
        elif before[document_id][0] != now[document_id][0]:
            groups.append((d1_remove(document_id) + d1_add(connection, document_id), before[document_id][2]))
        elif before[document_id][1] != now[document_id][1]:
            groups.append((d1_remove(document_id, keep_pages=True) + d1_add(connection, document_id, with_pages=False), 0))
    return groups


def d1_parts(groups: list[tuple[list[str], int]], build: str) -> list[str]:
    """Pack statement groups into parts of about D1_PART_BYTES of work (the
    statements' bytes plus the characters of text they take out), never
    splitting a document's group, and end with the build marker."""
    parts, current, size = [], [], 0
    for group, removed in groups:
        text = "\n".join(group) + "\n"
        work = len(text.encode()) + removed
        if current and size + work > D1_PART_BYTES:
            parts.append("".join(current))
            current, size = [], 0
        current.append(text)
        size += work
    current.append(f"INSERT OR REPLACE INTO meta VALUES ('build', {sql_literal(build)});\n")
    parts.append("".join(current))
    return parts


def library_build(connection: sqlite3.Connection) -> str:
    return dict(connection.execute("SELECT name, value FROM meta"))["built"]


def publish_d1_changes(client, current: Path, whole: bool = False) -> dict:
    """Write each loaded section's change files since its last ones, and its
    new state. With whole, every section is written from an empty database."""
    sections = load_sections()
    connection = sqlite3.connect(current)
    build = library_build(connection)
    stamp = build.replace(":", "").replace("+", "Z")
    by_section = library_documents(connection, sections)
    results = {}
    for section in sections:
        name = section["name"]
        state = None if whole else read_section_state(client, name)
        if state is None and not whole:
            results[name] = "not loaded yet: load it with d1-sql and D1's import, then d1-loaded"
            continue
        if state is not None and state["build"] == build:
            results[name] = "up to date"
            continue
        before = {row[0]: tuple(row[1:]) for row in state["documents"]} if state else {}
        parts = d1_parts(d1_change_statements(connection, before, by_section[name]), build)
        keys = []
        for number, text in enumerate(parts, 1):
            key = f"{section_prefix(name)}changes/{stamp}/part-{number:05d}.sql"
            client.put_object(Bucket=bucket_name(), Key=key, Body=text.encode("utf-8"), ContentType="application/sql")
            keys.append(key)
        change_set = {"from": state["build"] if state else "", "to": build, "parts": keys,
                      "bytes": sum(len(text.encode()) for text in parts)}
        try:
            latest = json.loads(client.get_object(Bucket=bucket_name(), Key=section_prefix(name) + "latest.json")["Body"].read())
        except client.exceptions.NoSuchKey:
            latest = {"chain": []}
        chain = [link for link in latest.get("chain", []) if link["to"] != build] + [change_set]
        client.put_object(Bucket=bucket_name(), Key=section_prefix(name) + "latest.json",
                          Body=json.dumps({"build": build, "chain": chain[-60:]}, indent=1).encode(),
                          ContentType="application/json")
        write_section_state(client, name, build, by_section[name])
        results[name] = {"from": change_set["from"], "parts": len(keys), "bytes": change_set["bytes"],
                         "documents": len(by_section[name])}
    connection.close()
    return {"build": build, "sections": results}


def command_d1_sql(arguments) -> None:
    """Write one section of the library as SQL files for D1's import, each
    at most --part-gigabytes, into --out. Import them in order into the
    section's empty database, then run d1-loaded."""
    work = Path(arguments.work).expanduser()
    sections = load_sections()
    if arguments.section not in {section["name"] for section in sections}:
        sys.exit(f"No section named {arguments.section} in {SECTIONS_FILE}.")
    connection = sqlite3.connect(library_path(work))
    build = library_build(connection)
    documents = library_documents(connection, sections)[arguments.section]
    out = Path(arguments.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    limit = int(arguments.part_gigabytes * 1e9)
    number, handle, size, written = 0, None, 0, []

    def start_file():
        nonlocal number, handle, size
        if handle:
            handle.close()
        number += 1
        path = out / f"{arguments.section}-{number:03d}.sql"
        written.append(path)
        handle, size = path.open("w", encoding="utf-8"), 0

    start_file()
    handle.write("\n".join(part.strip() + ";" for part in D1_TABLES.split(";") if part.strip()) + "\n")
    for document_id in sorted(documents):
        text = "\n".join(d1_add(connection, document_id)) + "\n"
        if size and size + len(text.encode()) > limit:
            start_file()
        handle.write(text)
        size += len(text.encode())
    handle.write(f"INSERT OR REPLACE INTO meta VALUES ('build', {sql_literal(build)});\n")
    handle.close()
    connection.close()
    print(json.dumps({"section": arguments.section, "build": build, "documents": len(documents),
                      "files": [{"file": str(path), "bytes": path.stat().st_size} for path in written]}, indent=1))


def command_d1_loaded(arguments) -> None:
    """Record that a section's database now holds the library in the work
    folder (after importing what d1-sql wrote), so publishes from now on
    write its changes."""
    work = Path(arguments.work).expanduser()
    sections = load_sections()
    connection = sqlite3.connect(library_path(work))
    build = library_build(connection)
    documents = library_documents(connection, sections)[arguments.section]
    connection.close()
    client = bucket_client()
    write_section_state(client, arguments.section, build, documents)
    client.put_object(Bucket=bucket_name(), Key=section_prefix(arguments.section) + "latest.json",
                      Body=json.dumps({"build": build, "chain": []}, indent=1).encode(), ContentType="application/json")
    print(f"Section {arguments.section} holds build {build}: {len(documents)} documents.")


def command_publish(arguments) -> None:
    work = Path(arguments.work).expanduser()
    database = library_path(work)
    compressed = Path(str(database) + ".gz")
    with database.open("rb") as source, gzip.open(compressed, "wb", compresslevel=6) as target:
        shutil.copyfileobj(source, target, 1 << 22)
    connection = sqlite3.connect(database)
    meta = dict(connection.execute("SELECT name, value FROM meta"))
    connection.close()
    manifest = {**meta, "object": LIBRARY_OBJECT, "bytes": database.stat().st_size,
                "compressed_bytes": compressed.stat().st_size, "sha256": file_sha256(compressed)}
    client = bucket_client()
    client.upload_file(str(compressed), bucket_name(), LIBRARY_OBJECT,
                       ExtraArgs={"ContentType": "application/gzip",
                                  "Metadata": {"sha256": manifest["sha256"]}})
    # The compressed copy is in the bucket now; the work folder needs only the library.
    compressed.unlink()
    client.put_object(Bucket=bucket_name(), Key=MANIFEST_OBJECT, Body=json.dumps(manifest, indent=1).encode(),
                      ContentType="application/json")
    (work / "library.manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    manifest["d1_changes"] = publish_d1_changes(client, database, whole=getattr(arguments, "d1_whole", False))
    print(json.dumps(manifest, indent=1))


def update_batches(items: list[dict], batch_bytes: int) -> list[list[dict]]:
    """Group files, in the order given, into batches of about batch_bytes
    each (a file larger than that gets a batch of its own), so no batch holds
    more than the work folder can spare."""
    batches, current, size = [], [], 0
    for item in items:
        if current and size + item["bytes"] > batch_bytes:
            batches.append(current)
            current, size = [], 0
        current.append(item)
        size += item["bytes"]
    if current:
        batches.append(current)
    return batches


def remove_downloads(objects_folder: Path, keys: list[str]) -> None:
    """Delete downloaded files, and the folders they leave empty."""
    folders = set()
    for key in keys:
        path = objects_folder / key
        path.unlink(missing_ok=True)
        folders.add(path.parent)
    for folder in sorted(folders, key=lambda folder: len(folder.parts), reverse=True):
        while folder != objects_folder and folder.is_relative_to(objects_folder):
            try:
                folder.rmdir()
            except OSError:  # not empty
                break
            folder = folder.parent


def rebuild_and_publish(arguments) -> None:
    command_index(arguments)
    command_publish(arguments)


def command_update(arguments) -> None:
    """List the bucket, read only the files no published library has read,
    rebuild and publish. Does nothing when the bucket has no new files and
    the published library holds no file held back from readers since.

    New files are read in batches of about --batch-gigabytes: each batch is
    downloaded, read into the cache and deleted before the next, so the work
    folder never holds more than one batch of documents. --limit reads at
    most that many new files and --minutes stops starting batches after that
    long; the library is then published with what was read, and the next run
    reads the rest (the published library records which files it holds). A
    long run also publishes along the way, every --publish-every minutes, so
    a run that is cut off keeps what it had read by the last publish."""
    started = dt.datetime.now(dt.timezone.utc)
    work = Path(arguments.work).expanduser()
    objects_folder = work / "objects"
    client = bucket_client()
    listing = save_listing(work, client)
    fetch_published(work, client)
    known = known_files(work)
    misread = misread_files(work)
    for file in misread:
        known.pop(file, None)
    captures = load_capture_index()
    derived = {item["key"] for item in inventory(work, captures) if item["derived"]}
    withheld = withheld_keys(captures, (item["key"] for item in listing))
    new = [item for item in listing if wanted(item["key"]) and item["key"] not in derived
           and item["key"] not in withheld and (item["key"], item["bytes"]) not in known]
    to_remove = withheld & held_keys(work)
    if to_remove:
        print(f"{len(to_remove)} files in the published library are held back now and leave it.", flush=True)
    if not new and not to_remove and not arguments.force:
        print(f"The library is up to date: no new files among {len(listing)} objects in the bucket.")
        return
    print(f"{len(new)} new or changed files ({sum(item['bytes'] for item in new) / 1e9:.2f} GB).", flush=True)
    print(f"Seeded {seed_from_library(work)} documents from the published library.", flush=True)
    if misread:
        # Their text in the cache is the raw bytes taken for plain text.
        for sha256 in set(misread.values()):
            extract_cache_path(work, sha256).unlink(missing_ok=True)
        print(f"{len(misread)} of them are Word or Excel files read as plain text before, read again now.",
              flush=True)

    # A new key holding the same bytes as a document already read (the
    # capture index gives its SHA-256) needs no download: the index finds
    # its text in the cache.
    to_read = []
    for item in new:
        row = captures.get(item["key"]) or {}
        if (row.get("sha256") and row.get("bytes") == str(item["bytes"])
                and extract_cache_path(work, row["sha256"]).exists()):
            continue
        to_read.append(item)
    if len(to_read) < len(new):
        print(f"{len(new) - len(to_read)} of them are copies of documents already read.", flush=True)
    # Changed files first: until a changed file is read again, the library
    # leaves out its document, so a run cut short should not leave it out
    # for long. Then the smallest files, so most files are read early.
    held = held_keys(work)
    to_read.sort(key=lambda item: (item["key"] not in held, item["bytes"], item["key"]))
    left_for_later = 0
    if arguments.limit and len(to_read) > arguments.limit:
        left_for_later = len(to_read) - arguments.limit
        to_read = to_read[: arguments.limit]
    batches = update_batches(to_read, int(arguments.batch_gigabytes * 1e9))

    batch_arguments = argparse.Namespace(**vars(arguments))
    batch_arguments.seed = False
    batch_arguments.limit = 0
    hashes = read_file_hashes(work)
    download_failures, read_failures = [], []
    last_publish = started
    attempted = 0
    for number, batch in enumerate(batches, 1):
        elapsed = (dt.datetime.now(dt.timezone.utc) - started).total_seconds() / 60
        if arguments.minutes and elapsed >= arguments.minutes:
            left_for_later += sum(len(rest) for rest in batches[number - 1:])
            print(f"Stopped after {elapsed:.0f} minutes (--minutes {arguments.minutes}).", flush=True)
            break
        print(f"Batch {number}/{len(batches)}: {len(batch)} files, "
              f"{sum(item['bytes'] for item in batch) / 1e9:.2f} GB.", flush=True)
        downloaded = download_objects(client, objects_folder, batch, quiet=True)
        attempted += len(batch)
        download_failures.extend(downloaded["failed"])
        failed_keys = {failure["key"] for failure in downloaded["failed"]}
        for item in batch:
            if item["key"] not in failed_keys:
                hashes[(item["key"], item["bytes"])] = file_sha256(objects_folder / item["key"])
        save_file_hashes(work, hashes)
        read_failures.extend(command_extract(batch_arguments))
        # Only the files this run downloaded: a file already in the work
        # folder (from a full sync) stays.
        remove_downloads(objects_folder, downloaded["fetched"])
        if (arguments.publish_every and number < len(batches)
                and (dt.datetime.now(dt.timezone.utc) - last_publish).total_seconds() / 60 >= arguments.publish_every):
            print("Publishing what has been read so far.", flush=True)
            rebuild_and_publish(arguments)
            last_publish = dt.datetime.now(dt.timezone.utc)

    (work / "download-failures.json").write_text(json.dumps(download_failures, indent=1), encoding="utf-8")
    (work / "extract-failures.json").write_text(json.dumps(read_failures, indent=1), encoding="utf-8")
    # Always, even when every new file was a copy of one already read, so
    # the published library records the new keys and the next run skips them.
    rebuild_and_publish(arguments)
    print(f"Update done in {(dt.datetime.now(dt.timezone.utc) - started).total_seconds() / 60:.0f} minutes: "
          f"{attempted - len(download_failures)} files downloaded and read "
          f"({len(read_failures)} could not be read, extract-failures.json; {len(download_failures)} could not "
          f"be downloaded, download-failures.json); {left_for_later} left for the next run.")


# ---------------------------------------------------------------- reading from public links


def command_plan_links(arguments) -> None:
    """Write a request for the library-links workflow: the new files the
    library has not read whose capture index row gives a public link and the
    file's SHA-256, in shards of about --shard-gigabytes. A GitHub runner
    reads them from those links, with no access to the bucket, and the update
    then takes their text as read (import-extracts). Needs the bucket
    credentials, to list the bucket and fetch the published library."""
    work = Path(arguments.work).expanduser()
    client = bucket_client()
    listing = save_listing(work, client)
    fetch_published(work, client)
    known = known_files(work)
    captures = load_capture_index()
    withheld = withheld_keys(captures, (item["key"] for item in listing))
    derived = {item["key"] for item in inventory(work, captures) if item["derived"]}
    items, seen = [], set()
    for item in listing:
        key, size = item["key"], item["bytes"]
        row = captures.get(key) or {}
        if (not wanted(key) or key in derived or key in withheld or (key, size) in known or not row.get("link")
                or not row.get("sha256") or row.get("bytes") != str(size) or row["sha256"] in seen):
            continue
        if extract_cache_path(work, row["sha256"]).exists():
            continue
        seen.add(row["sha256"])
        items.append({"key": key, "link": row["link"].split()[0], "sha256": row["sha256"], "bytes": size})
    items.sort(key=lambda item: (item["bytes"], item["key"]))
    shards = update_batches(items, int(arguments.shard_gigabytes * 1e9))
    output = Path(arguments.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"made": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                                  "shards": shards}, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {output}: {len(items)} files ({sum(item['bytes'] for item in items) / 1e9:.1f} GB) "
          f"in {len(shards)} shards.")


def read_link(job: tuple[dict, str, bool]) -> tuple[dict, dict | None, str | None]:
    """Download one file from its public link, check it is the bucket's file
    (same size and SHA-256), read it and delete the download."""
    item, folder, use_ocr = job
    path = Path(folder) / item["sha256"]
    try:
        import urllib.request
        # Some capture index rows give two links, the file's and its catalog page's.
        link = item["link"].split()[0]
        request = urllib.request.Request(link, headers={"User-Agent": "library-reader/1.0"})
        with urllib.request.urlopen(request, timeout=300) as response, path.open("wb") as handle:
            shutil.copyfileobj(response, handle, 1 << 20)
        if path.stat().st_size != item["bytes"] or file_sha256(path) != item["sha256"]:
            return item, None, (f"The file at the link is not the bucket's file "
                                f"({path.stat().st_size} bytes, expected {item['bytes']}).")
        _, _, result, error = extract_one((item["key"], str(path), item["sha256"], use_ocr))
        return item, result, error
    except Exception as error:
        return item, None, f"{type(error).__name__}: {error}"
    finally:
        path.unlink(missing_ok=True)


def command_read_links(arguments) -> None:
    """Read one shard of a library-links request into --out/extracts, the
    same cache files the update writes. Needs no credentials. Stops starting
    files after --minutes, so the job uploads what it read before its time
    runs out; the next request leaves out what was read."""
    started = dt.datetime.now(dt.timezone.utc)
    request = json.loads(Path(arguments.request).read_text(encoding="utf-8"))
    items = request["shards"][arguments.shard]
    output = Path(arguments.out)
    downloads = output / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    failures, read, waiting = [], 0, list(items)
    with concurrent.futures.ProcessPoolExecutor(arguments.workers) as pool:
        running = set()
        while waiting or running:
            elapsed = (dt.datetime.now(dt.timezone.utc) - started).total_seconds() / 60
            while waiting and len(running) < arguments.workers and not (arguments.minutes and elapsed >= arguments.minutes):
                running.add(pool.submit(read_link, (waiting.pop(0), str(downloads), arguments.ocr)))
            if not running:
                break
            finished, running = concurrent.futures.wait(running, return_when=concurrent.futures.FIRST_COMPLETED)
            for future in finished:
                item, result, error = future.result()
                if error:
                    failures.append({"key": item["key"], "link": item["link"], "error": error})
                    continue
                cache = extract_cache_path(output, item["sha256"])
                cache.parent.mkdir(parents=True, exist_ok=True)
                with gzip.open(cache, "wt", encoding="utf-8") as handle:
                    json.dump(result, handle, ensure_ascii=False)
                read += 1
                print(f"{read + len(failures)}/{len(items)} done: {item['key']}", flush=True)
    shutil.rmtree(downloads, ignore_errors=True)
    (output / f"failures-{arguments.shard}.json").write_text(json.dumps(failures, indent=1), encoding="utf-8")
    print(f"Shard {arguments.shard}: {read} read, {len(failures)} failed, {len(waiting)} not started.")


def command_import_extracts(arguments) -> None:
    """Copy text read elsewhere (the library-links workflow's artifacts,
    unpacked into --source) into the work folder's cache. Only files named
    for a SHA-256 the capture index lists are taken. The next update then
    finds those files already read and does not download them."""
    work = Path(arguments.work).expanduser()
    hashes = {row["sha256"] for row in load_capture_index().values() if row.get("sha256")}
    copied = skipped = 0
    for path in Path(arguments.source).rglob("*.json.gz"):
        sha256 = path.name[: -len(".json.gz")]
        if sha256 not in hashes:
            skipped += 1
            continue
        try:
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                result = json.load(handle)
            if not isinstance(result.get("pages"), list):
                raise ValueError("no pages")
        except Exception as error:
            print(f"Left out {path}: {type(error).__name__}: {error}")
            skipped += 1
            continue
        target = extract_cache_path(work, sha256)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        copied += 1
    print(f"Imported {copied} documents' text into {work / 'extracts'} ({skipped} files left out).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    d1_command = commands.add_parser("d1-sql")
    d1_command.add_argument("--work", default="~/library-work")
    d1_command.add_argument("--section", required=True, help="a section named in site/src/lib/source-library-sections.json")
    d1_command.add_argument("--out", required=True, help="the folder to write the SQL files in")
    d1_command.add_argument("--part-gigabytes", type=float, default=1, help="the largest SQL file to write (default 1)")
    loaded_command = commands.add_parser("d1-loaded")
    loaded_command.add_argument("--work", default="~/library-work")
    loaded_command.add_argument("--section", required=True)
    plan_command = commands.add_parser("plan-links")
    plan_command.add_argument("--work", default="~/library-work")
    plan_command.add_argument("--out", required=True, help="the request file to write, under research/library-requests/")
    plan_command.add_argument("--shard-gigabytes", type=float, default=8)
    read_command = commands.add_parser("read-links")
    read_command.add_argument("--request", required=True)
    read_command.add_argument("--shard", type=int, required=True)
    read_command.add_argument("--out", required=True, help="folder for the cache files (uploaded as the artifact)")
    read_command.add_argument("--ocr", action="store_true")
    read_command.add_argument("--minutes", type=float, default=0, help="stop starting files after this many minutes")
    read_command.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    import_command = commands.add_parser("import-extracts")
    import_command.add_argument("--work", default="~/library-work")
    import_command.add_argument("--source", required=True, help="the unpacked artifacts")
    for name in ("update", "sync", "extract", "index", "publish"):
        command = commands.add_parser(name)
        command.add_argument("--work", default="~/library-work", help="work folder (outside the repository)")
        if name == "update":
            command.add_argument("--force", action="store_true", help="rebuild even with no new files")
        if name == "publish":
            command.add_argument("--d1-whole", action="store_true",
                                 help="write the whole library as change files from an empty database")
        if name in ("extract", "update"):
            command.add_argument("--ocr", action="store_true", help="read pages without a text layer with Tesseract")
            command.add_argument("--seed", action="store_true", help="reuse text from the published library")
            command.add_argument("--workers", type=int, default=os.cpu_count() or 2)
        if name == "extract":
            command.add_argument("--limit", type=int, default=0, help="read at most this many documents")
        if name == "update":
            command.add_argument("--limit", type=int, default=0,
                                 help="read at most this many new files this run; the next run reads the rest")
            command.add_argument("--batch-gigabytes", type=float, default=4,
                                 help="download and read new files in batches of about this size (default 4)")
            command.add_argument("--minutes", type=float, default=60,
                                 help="stop starting new batches after this many minutes, then publish "
                                      "(default 60, so a run finishes inside the 2-hour limit on cloud "
                                      "background commands; 0 means no limit)")
            command.add_argument("--publish-every", type=float, default=120,
                                 help="publish what has been read every this many minutes of a long run "
                                      "(default 120; 0 publishes only at the end)")
    arguments = parser.parse_args()
    run = {"d1-sql": command_d1_sql, "update": command_update, "sync": command_sync, "extract": command_extract,
           "index": command_index, "publish": command_publish, "read-links": command_read_links,
           "plan-links": command_plan_links, "import-extracts": command_import_extracts, "d1-loaded": command_d1_loaded}[arguments.command]
    if arguments.command not in ("update", "publish", "d1-loaded"):
        run(arguments)
        return
    client = bucket_client()
    owner = take_lock(client)
    if owner is None:
        return
    try:
        run(arguments)
    finally:
        release_lock(client, owner)


if __name__ == "__main__":
    main()
