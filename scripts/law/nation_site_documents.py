#!/usr/bin/env python3
"""Native nations' codes and constitutions from the nations' own websites (corpus gaps ranks 6 and 7, Dec. 13, 2026).

The gap analysis (research/analyses/2026-12-13-corpus-gaps.md) counted 279 federally recognized nations with no code
linked from their profile and 256 with no constitution. Many nations publish both on their own sites. This script
visits each nation's website named in its profile, reads what the site allows, and keeps the files its pages link to
that look like the nation's governing documents: constitutions, bylaws, charters, codes, ordinances, statutes and court
rules.

How it behaves on each site (research/acquisition/playbook.md, Trevor's rules of Dec. 13, 2026):

- It identifies itself honestly (USER_AGENT), reads robots.txt first, and fetches nothing robots.txt disallows. It
  waits at least one second between requests to a host, longer when robots.txt sets a Crawl-delay.
- It reads the home page, then any terms of use, legal notice or copyright page the home page links to. When those
  terms forbid automated access (robots, spiders, scraping, crawling, data mining), it stops there and fetches nothing
  more. When they forbid copying or redistributing the site's content, it lists what it finds but downloads none of it.
  Both cases are recorded in sites.jsonl for a person to read.
- It never answers a bot challenge or a sign-in page. A Cloudflare check, a 401 or a 403 ends the visit (refused).
- A website shared by several nations (a consortium or a regional corporation) is not a nation's own site and is
  skipped; so are social media pages.

Steps:
  targets  Read the profiles and write research/acquisition/nation-sites/sites.csv (one row per website).
  crawl    Visit the sites (or one shard of them) and download the candidate files. Writes, under --out:
           sites.jsonl (one line per site: status, pages read, terms found), candidates.csv (every candidate file,
           with the page that links to it and the link text), and files/<sha256>.<ext>. Safe to stop and re-run: a site
           already in sites.jsonl is skipped.
  merge    Combine the crawl outputs of several shards (GitHub artifacts) into one folder.
  classify Read each downloaded file's opening text and decide its kind (constitution, code, ordinance, other) and
           title. Writes --out/classified.csv and research/acquisition/nation-sites/manifest.csv.
  file     Store the new files in the bucket and add them to the capture index (through capture_index.write_rows).
  records  Write a source record for each filed document, Unverified, and add each nation's new documents to its
           profile's governing_documents.

Usage:
  python3 scripts/law/nation_site_documents.py targets
  python3 scripts/law/nation_site_documents.py crawl --out DIR [--shard I --shards N] [--sites a.org,b.org]
  python3 scripts/law/nation_site_documents.py merge --out DIR SHARD_DIR...
  python3 scripts/law/nation_site_documents.py classify --out DIR
  python3 scripts/law/nation_site_documents.py file --out DIR
  python3 scripts/law/nation_site_documents.py records --out DIR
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
import urllib.parse
import urllib.robotparser
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TRIBES = ROOT / "content" / "tribes"
SOURCES = ROOT / "content" / "sources"
WORK = ROOT / "research" / "acquisition" / "nation-sites"
SITES_CSV = WORK / "sites.csv"
MANIFEST = WORK / "manifest.csv"
SCRIPT = "scripts/law/nation_site_documents.py"
USER_AGENT = "TribalLawProject/1.0 (research archive)"
TODAY = dt.date.today().isoformat()

PAGE_LIMIT = 150          # pages read on one site
DEPTH_LIMIT = 4           # links followed from the home page
FILE_LIMIT = 400          # candidate files downloaded from one site
FILE_BYTES_LIMIT = 80_000_000
MIN_DELAY = 1.0           # seconds between requests to one host
SITE_MINUTES = 40         # time to read one site's pages before downloading what it found

# Hosts of files a nation's page links to that belong to someone else: a government, a library, another organization.
# A file there is that publisher's copy, not the nation's, and is not kept from this crawl.
THIRD_PARTY_FILE_HOSTS = ("narf.org", "archive.org", "tribalselfgov.org", "cct-cbc.com", "supremecourt.gov", "justia.com")


def third_party_file(url: str, site: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    domain = registered_domain(host)
    if domain == site.split("/")[0]:
        return False
    if any(domain.endswith(other) for other in THIRD_PARTY_FILE_HOSTS):
        return True
    # A state or federal government's file (but not a nation's own .gov or -nsn.gov site).
    return (host.endswith(".gov") or ".state." in host or host.endswith((".us",))) and "nsn" not in host and "tribe" not in host and "nation" not in host


# Addresses a profile lists that are not the nation's own site (a state's tribal relations office).
NOT_NATION_SITES = {"sd.gov"}
SKIPPED_DOMAINS = {"facebook.com", "m.facebook.com", "instagram.com", "twitter.com", "x.com", "linkedin.com", "youtube.com"}
CODE_PUBLISHERS = ("ecode360.com", "municode.com", "codepublishing.com", "amlegal.com", "codelibrary.amlegal.com",
                   "library.municode.com", "law.justia.com", "lexisnexis.com", "westlaw.com")
DOCUMENT_SUFFIXES = (".pdf", ".doc", ".docx", ".rtf", ".odt")

# What a governing document's link, link text or file name says.
DOCUMENT_WORDS = re.compile(
    r"constitution|by-?laws|charter|\bcodes?\b|codified|ordinance|statute|\blaws?\b|law[ _-]?and[ _-]?order|"
    r"\btitle[ _-]?\d|\bchapter[ _-]?\d|\bch\.?[ _-]?\d|court[ _-]?rules|rules[ _-]?of[ _-]?(civil|criminal|court|procedure|evidence|appellate)|"
    r"\bact\b|tribal[ _-]?code|election[ _-]?(code|ordinance|board[ _-]?rules)|enrollment[ _-]?(ordinance|act|code)|"
    r"\bwaiver[ _-]?ordinance|gaming[ _-]?ordinance|amendment", re.I)
# Words that make a document something else, even when a document word is also there.
NOT_DOCUMENT_WORDS = re.compile(
    r"newsletter|minutes|agenda|application|job[ _-]?(description|posting|announcement)|employment|menu|flyer|brochure|"
    r"calendar|annual[ _-]?report|budget|invoice|\brfp\b|request[ _-]?for[ _-]?proposals?|bid|press[ _-]?release|"
    r"scholarship|registration|form\b|\bforms\b|coloring|recipe|bingo|obituar|census[ _-]?count|pow[ _-]?wow|"
    r"health[ _-]?fair|vaccin|covid|eviction[ _-]?notice|public[ _-]?notice", re.I)
# Pages worth reading first: where nations put their laws.
PAGE_WORDS = re.compile(
    r"constitution|by-?laws|\bcodes?\b|ordinance|\blaws?\b|legal|statute|legislat|council|government|governance|"
    r"court|judicial|justice|resolution|document|library|publication|policies|rules|charter|enrollment|election", re.I)
TERMS_LINK = re.compile(r"terms|conditions|legal[ _-]?notice|disclaimer|copyright|site[ _-]?policy|acceptable[ _-]?use", re.I)
# Terms that forbid what this script does.
AUTOMATED = re.compile(
    r"(robot|spider|scraper|scraping|crawler|crawling|data[ -]mining|harvest(ing)?|automated (means|access|systems?|programs?|tools?|devices?|queries))", re.I)
COPYING = re.compile(
    r"(may not|must not|shall not|will not|cannot|can ?not|prohibited|not permitted|forbidden|without (the )?(prior |express |advance )*(written )?(permission|consent|authori[sz]ation))"
    r"[^.]{0,160}(cop(y|ied|ying)|reproduc|redistribut|republish|retransmit|distribut|download)", re.I)
CHALLENGE = re.compile(r"(just a moment|checking your browser|cf-chl|challenge-platform|attention required|captcha|are you a robot|access denied)", re.I)

_print_lock = threading.Lock()


def say(*parts) -> None:
    with _print_lock:
        print(*parts, flush=True)


def dump(value) -> str:
    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=110)


def registered_domain(host: str) -> str:
    """The host without www., and for most hosts the last two labels (the last three under a two-letter country code
    such as .co.us or an .nsn.us style name)."""
    host = host.lower().split(":")[0].removeprefix("www.")
    labels = host.split(".")
    if len(labels) >= 3 and (len(labels[-1]) == 2 or labels[-2] in {"nsn", "co", "com", "org", "gov", "k12", "net"}):
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


# ---------------------------------------------------------------- targets

def recognition_of(profile: dict) -> str:
    kinds = {entry.get("type") for entry in profile.get("recognition") or []}
    if "federal" in kinds:
        return "federal"
    if "state" in kinds:
        return "state"
    return "none"


def targets(args) -> None:
    by_site: dict[str, dict] = {}
    for path in sorted(TRIBES.glob("*/*.yaml")):
        profile = yaml.safe_load(path.read_text(encoding="utf-8"))
        if profile.get("entity_type") != "native-nation":
            continue
        documents = profile.get("governing_documents") or []
        codes = sum(1 for d in documents if d.get("kind") == "law-code")
        constitutions = sum(1 for d in documents if d.get("kind") == "constitution")
        for contact in profile.get("contacts") or []:
            if contact.get("kind") != "website" or not contact.get("value"):
                continue
            link = contact["value"].strip()
            parsed = urllib.parse.urlparse(link if "://" in link else "https://" + link)
            host = parsed.netloc.lower()
            domain = registered_domain(host)
            # A Google Sites page belongs to whoever owns the path, not to the host.
            site = f"{host}{parsed.path.rstrip('/')}" if domain in {"google.com", "wixsite.com", "weebly.com"} else domain
            row = by_site.setdefault(site, {"site": site, "start": parsed._replace(fragment="").geturl(), "nations": [],
                                            "recognition": [], "codes_linked": 0, "constitutions_linked": 0})
            if profile["id"] not in row["nations"]:
                row["nations"].append(profile["id"])
                row["recognition"].append(recognition_of(profile))
                row["codes_linked"] += codes
                row["constitutions_linked"] += constitutions
    rows = []
    for site, row in sorted(by_site.items()):
        skip = ""
        if registered_domain(site.split("/")[0]) in SKIPPED_DOMAINS:
            skip = "social media page"
        elif site in NOT_NATION_SITES:
            skip = "a state government's site, not the nation's own"
        elif len(row["nations"]) > 1 and "/" not in site:
            skip = f"shared by {len(row['nations'])} nations (not one nation's own site)"
        rows.append({"site": site, "start": row["start"], "nations": ";".join(row["nations"]),
                     "recognition": ";".join(row["recognition"]), "codes_linked": row["codes_linked"],
                     "constitutions_linked": row["constitutions_linked"], "skip": skip})
    WORK.mkdir(parents=True, exist_ok=True)
    with SITES_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} sites, {sum(1 for r in rows if not r['skip'])} to visit -> {SITES_CSV.relative_to(ROOT)}")


# ---------------------------------------------------------------- crawl

class Visit:
    """One visit to one nation's site."""

    def __init__(self, row: dict, out: Path):
        import requests
        self.row = row
        self.out = out
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.delay = MIN_DELAY
        self.last: dict[str, float] = {}
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.result = {"site": row["site"], "nations": row["nations"], "start": row["start"], "status": "", "note": "",
                       "pages": 0, "terms": [], "terms_automated": [], "terms_copying": [], "candidates": 0,
                       "downloaded": 0, "visited": TODAY}
        self.candidates: list[dict] = []

    # -- requests

    def robots_for(self, url: str):
        parts = urllib.parse.urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.robots:
            parser = urllib.robotparser.RobotFileParser()
            try:
                response = self.get(origin + "/robots.txt", check_robots=False, timeout=20)
                if response is not None and response.status_code == 200 and "html" not in response.headers.get("content-type", ""):
                    parser.parse(response.text.splitlines())
                    delay = parser.crawl_delay(USER_AGENT)
                    if delay:
                        self.delay = max(self.delay, min(float(delay), 30.0))
                    self.result.setdefault("sitemaps", []).extend(parser.site_maps() or [])
                elif response is not None and response.status_code in (401, 403):
                    parser.disallow_all = True
                else:
                    parser.allow_all = True
            except Exception:  # noqa: BLE001 - an unreadable robots.txt allows everything (RFC 9309, 2.3.1.3)
                parser.allow_all = True
            self.robots[origin] = parser
        return self.robots[origin]

    def allowed(self, url: str) -> bool:
        return self.robots_for(url).can_fetch(USER_AGENT, url)

    def get(self, url: str, *, check_robots: bool = True, timeout: int = 40, stream: bool = False):
        if check_robots and not self.allowed(url):
            return None
        host = urllib.parse.urlparse(url).netloc
        wait = self.last.get(host, 0) + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        for attempt in range(4 if stream else 2):
            try:
                response = self.session.get(url, timeout=timeout, stream=stream, allow_redirects=True)
            except Exception:  # noqa: BLE001 - network trouble: retry, then give up on this address
                self.last[host] = time.monotonic()
                time.sleep(2 ** (attempt + 1))
                continue
            self.last[host] = time.monotonic()
            if response.status_code == 429 or response.status_code >= 500:
                time.sleep(min(60, 2 ** (attempt + 2)))
                continue
            return response
        return None

    # -- pages

    def own(self, url: str) -> bool:
        parts = urllib.parse.urlparse(url)
        if parts.scheme not in ("http", "https"):
            return False
        site = self.row["site"]
        if "/" in site:
            return (parts.netloc.lower() + parts.path).startswith(site)
        return registered_domain(parts.netloc) == site

    def links_in(self, base: str, body: str):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(body, "html.parser")
        title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:200]
        found = []
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"].strip()
            if href.startswith(("mailto:", "tel:", "javascript:", "#")):
                continue
            url = urllib.parse.urljoin(base, href).split("#")[0]
            text = " ".join(anchor.get_text(" ", strip=True).split())[:200]
            found.append((url, text))
        return title, found, soup

    def visit(self) -> dict:
        start = self.row["start"]
        try:
            return self._visit(start)
        except Exception as error:  # noqa: BLE001 - one bad site must not stop the shard; recorded in sites.jsonl
            self.result["status"] = "failed"
            self.result["note"] = f"{type(error).__name__}: {error}"[:300]
            return self.result

    def _visit(self, start: str) -> dict:
        if not self.allowed(start):
            self.result.update(status="skipped", note="robots.txt disallows the home page")
            return self.result
        home = self.get(start)
        if home is None:
            self.result.update(status="failed", note="home page did not answer")
            return self.result
        if home.status_code in (401, 403) or CHALLENGE.search(home.text[:4000] if "html" in home.headers.get("content-type", "") else ""):
            self.result.update(status="refused", note=f"home page answered {home.status_code}" + (" with a browser check" if home.status_code < 400 else ""))
            return self.result
        if home.status_code >= 400:
            self.result.update(status="missing", note=f"home page answered {home.status_code}")
            return self.result
        final = home.url
        if not self.own(final):
            # The site moved to another address: follow it if it is still one site.
            self.row = {**self.row, "site": registered_domain(urllib.parse.urlparse(final).netloc)}
            self.result["moved_to"] = final
        title, links, _ = self.links_in(final, home.text)

        # Terms first: read any terms page the home page links to before reading further.
        terms_links = [(u, t) for u, t in links if TERMS_LINK.search(t) or TERMS_LINK.search(urllib.parse.urlparse(u).path)]
        texts = [("home page", home.text)]
        for url in list(dict.fromkeys(u for u, _t in terms_links))[:3]:
            if not self.own(url) or url.lower().endswith(DOCUMENT_SUFFIXES):
                continue
            response = self.get(url)
            if response is not None and response.status_code == 200:
                self.result["terms"].append(url)
                texts.append((url, response.text))
        for where, body in texts:
            plain = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", body))
            plain = " ".join(plain.split())
            for sentence in re.split(r"(?<=[.;])\s+", plain):
                # A run of menu words with no full stop is not a term of use.
                if len(sentence) > 500:
                    continue
                if AUTOMATED.search(sentence) and re.search(r"(?i)\b(not|prohibit|forbid|without)", sentence):
                    self.result["terms_automated"].append(f"{where}: {sentence[:300]}")
                elif COPYING.search(sentence):
                    # A limit on commercial use leaves a noncommercial archive free to keep a copy.
                    bucket = "terms_commercial" if re.search(r"(?i)commercial", sentence) and not re.search(r"(?i)non-?commercial use only|personal use only", sentence) else "terms_copying"
                    entry = f"{where}: {sentence[:300]}"
                    if entry not in self.result.setdefault(bucket, []):
                        self.result[bucket].append(entry)
        if self.result["terms_automated"]:
            self.result.update(status="skipped", note="terms forbid automated access; read by a person before anything more")
            return self.result
        no_download = bool(self.result["terms_copying"])

        # Breadth first, best-scoring pages first.
        seen_pages = {final}
        seen_files: set[str] = set()
        queue: list[tuple[int, int, str, str]] = []

        def push(url: str, text: str, depth: int) -> None:
            if url in seen_pages or depth > DEPTH_LIMIT or not self.own(url):
                return
            lowered = url.lower()
            if lowered.endswith((".jpg", ".jpeg", ".png", ".gif", ".svg", ".mp3", ".mp4", ".zip", ".xls", ".xlsx", ".ppt", ".pptx", ".css", ".js", ".ics")):
                return
            if re.search(r"(?i)/(wp-login|login|signin|sign-in|account|cart|checkout|feed|tag|author|calendar|events?)/", lowered):
                return
            seen_pages.add(url)
            score = (0 if PAGE_WORDS.search(text) or PAGE_WORDS.search(urllib.parse.urlparse(url).path) else 1)
            queue.append((score, depth, url, text))

        def consider(url: str, text: str, page: str, page_title: str) -> None:
            lowered = urllib.parse.unquote(url).lower()
            path = urllib.parse.urlparse(lowered).path
            is_file = path.endswith(DOCUMENT_SUFFIXES) or re.search(r"(?i)(download|getfile|showpublisheddocument|documentcenter/view|/file/|attachment)", lowered)
            if not is_file or url in seen_files:
                return
            words = f"{text} {Path(path).name}"
            if not DOCUMENT_WORDS.search(words) and not (DOCUMENT_WORDS.search(page_title) and not NOT_DOCUMENT_WORDS.search(page_title) and len(text) < 40):
                return
            if NOT_DOCUMENT_WORDS.search(words) and not re.search(r"(?i)constitution|\bcode\b|ordinance", words):
                return
            seen_files.add(url)
            self.candidates.append({"site": self.row["site"], "nations": self.row["nations"], "url": url, "link_text": text,
                                    "found_on": page, "page_title": page_title, "publisher": next((p for p in CODE_PUBLISHERS if p in lowered), "")})

        for url, text in links:
            consider(url, text, final, title)
            push(url, text, 1)
        for sitemap in (self.result.get("sitemaps") or [])[:3]:
            for url in self.sitemap_urls(sitemap):
                if url.lower().endswith(DOCUMENT_SUFFIXES):
                    consider(url, "", sitemap, "sitemap")
                else:
                    push(url, url, 2)

        pages = 1
        stop_reading = time.monotonic() + SITE_MINUTES * 60
        while queue and pages < PAGE_LIMIT and time.monotonic() < stop_reading:
            queue.sort(key=lambda item: (item[0], item[1]))
            _score, depth, url, _text = queue.pop(0)
            response = self.get(url)
            if response is None or response.status_code != 200:
                continue
            kind = response.headers.get("content-type", "")
            if "html" not in kind:
                continue
            pages += 1
            page_title, page_links, _ = self.links_in(response.url, response.text)
            for link, text in page_links:
                consider(link, text, response.url, page_title)
                push(link, text, depth + 1)
        self.result["pages"] = pages

        # Code publishers keep their own terms: list those links, never fetch them.
        for item in self.candidates:
            if item["publisher"]:
                item.update(status="skipped", note=f"{item['publisher']}: a code publisher's terms govern its copy")
        self.result["candidates"] = len(self.candidates)
        if no_download:
            for item in self.candidates:
                item.setdefault("status", "skipped")
                item.setdefault("note", "the site's terms limit copying; read by a person before downloading")
            self.result.update(status="listed", note="terms limit copying: candidates listed, nothing downloaded")
            return self.result
        for item in self.candidates[:FILE_LIMIT]:
            if item.get("status"):
                continue
            self.download(item)
        self.result["downloaded"] = sum(1 for item in self.candidates if item.get("status") == "done")
        self.result["status"] = "done"
        return self.result

    def sitemap_urls(self, sitemap: str, depth: int = 0) -> list[str]:
        response = self.get(sitemap, timeout=30)
        if response is None or response.status_code != 200:
            return []
        urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", response.text)
        out = []
        for url in urls[:2000]:
            if url.endswith(".xml") and depth < 1:
                out += self.sitemap_urls(url, depth + 1)
            else:
                out.append(url)
        return out

    def download(self, item: dict) -> None:
        url = item["url"]
        if not self.allowed(url):
            item.update(status="skipped", note="robots.txt disallows the file")
            return
        response = self.get(url, stream=True, timeout=120)
        if response is None:
            item.update(status="failed", note="no answer")
            return
        item["http_status"] = response.status_code
        if response.status_code in (401, 403):
            item.update(status="refused", note=f"answered {response.status_code}")
            return
        if response.status_code >= 400:
            item.update(status="missing", note=f"answered {response.status_code}")
            return
        digest = hashlib.sha256()
        chunks = []
        size = 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > FILE_BYTES_LIMIT:
                item.update(status="skipped", note="larger than 80 MB")
                return
            digest.update(chunk)
            chunks.append(chunk)
        data = b"".join(chunks)
        kind = sniff(data, response.headers.get("content-type", ""))
        if kind is None:
            note = "a browser check, not the document" if CHALLENGE.search(data[:4000].decode("utf-8", "ignore")) else "not a document (an HTML page or empty)"
            item.update(status="refused" if "browser" in note else "missing", note=note)
            return
        sha = digest.hexdigest()
        target = self.out / "files" / f"{sha}.{kind}"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        item.update(status="done", bytes=size, sha256=sha, extension=kind, final_url=response.url,
                    last_modified=response.headers.get("last-modified", ""))


def sniff(data: bytes, content_type: str) -> str | None:
    """The file's real kind from its first bytes, or None when it is not a document."""
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        return "doc"
    if data.startswith(b"PK\x03\x04"):
        # A zip is a document only when it is a Word or OpenDocument text package. On Dec. 18, 2026 eleven "Download"
        # links on one nation's WordPress.com site turned out to be WordPress plugin packages, kept here as .docx.
        import io
        import zipfile
        try:
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except zipfile.BadZipFile:
            return None
        if "[Content_Types].xml" in names and "word/document.xml" in names:
            return "docx"
        if "mimetype" in names and "content.xml" in names and b"opendocument.text" in data[:200]:
            return "odt"
        return None
    if data.startswith(b"{\\rtf"):
        return "rtf"
    return None


def read_done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["site"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


CANDIDATE_FIELDS = ["site", "nations", "url", "link_text", "found_on", "page_title", "publisher", "status", "note",
                    "http_status", "bytes", "sha256", "extension", "final_url", "last_modified"]


def crawl(args) -> None:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [row for row in csv.DictReader(SITES_CSV.open(encoding="utf-8")) if not row["skip"]]
    if args.sites:
        wanted = set(args.sites.split(","))
        rows = [row for row in rows if row["site"] in wanted]
    rows = [row for index, row in enumerate(rows) if index % args.shards == args.shard]
    done = read_done(out / "sites.jsonl")
    rows = [row for row in rows if row["site"] not in done]
    say(f"{len(rows)} sites to visit in shard {args.shard} of {args.shards}")
    lock = threading.Lock()
    candidates_path = out / "candidates.csv"
    if not candidates_path.exists():
        with candidates_path.open("w", encoding="utf-8", newline="") as handle:
            csv.DictWriter(handle, fieldnames=CANDIDATE_FIELDS, lineterminator="\n").writeheader()
    deadline = time.monotonic() + args.minutes * 60

    def one(row: dict) -> None:
        if time.monotonic() > deadline:
            return
        visit = Visit(row, out)
        result = visit.visit()
        with lock:
            with candidates_path.open("a", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=CANDIDATE_FIELDS, extrasaction="ignore", lineterminator="\n")
                for item in visit.candidates:
                    writer.writerow(item)
            with (out / "sites.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(result) + "\n")
        say(f"{result['status']:8} {row['site']}: {result['pages']} pages, {result['candidates']} candidates, "
            f"{result['downloaded']} downloaded {result['note']}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, rows))


def merge(args) -> None:
    out = Path(args.out)
    (out / "files").mkdir(parents=True, exist_ok=True)
    sites: dict[str, str] = {}
    candidates: list[dict] = []
    for folder in map(Path, args.folders):
        for line in (folder / "sites.jsonl").read_text(encoding="utf-8").splitlines() if (folder / "sites.jsonl").exists() else []:
            if line.strip():
                sites[json.loads(line)["site"]] = line
        if (folder / "candidates.csv").exists():
            candidates += list(csv.DictReader((folder / "candidates.csv").open(encoding="utf-8")))
        for file in (folder / "files").glob("*") if (folder / "files").exists() else []:
            target = out / "files" / file.name
            if not target.exists():
                target.write_bytes(file.read_bytes())
    (out / "sites.jsonl").write_text("".join(line + "\n" for _, line in sorted(sites.items())), encoding="utf-8")
    with (out / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CANDIDATE_FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(candidates)
    print(f"{len(sites)} sites, {len(candidates)} candidates merged into {out}")


# ---------------------------------------------------------------- classify

def opening_text(path: Path) -> str:
    """The first pages' text of a downloaded file."""
    try:
        if path.suffix == ".pdf":
            return subprocess.run(["pdftotext", "-l", "3", "-layout", str(path), "-"], capture_output=True, timeout=60,
                                  text=True, errors="ignore").stdout
        if path.suffix in (".docx", ".odt"):
            import zipfile
            with zipfile.ZipFile(path) as archive:
                name = "word/document.xml" if path.suffix == ".docx" else "content.xml"
                xml = archive.read(name).decode("utf-8", "ignore")
            return re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n").replace("</text:p>", "\n"))[:20000]
        if path.suffix == ".rtf":
            return re.sub(r"\\[a-z]+-?\d* ?|[{}]", " ", path.read_text(encoding="latin-1"))[:20000]
        if path.suffix == ".doc":
            return re.sub(r"[^\x20-\x7e\n]+", " ", path.read_bytes()[:400000].decode("latin-1"))[:20000]
    except Exception:  # noqa: BLE001 - an unreadable file is classified from its link alone
        return ""
    return ""


LINK_KINDS = [
    ("constitution", re.compile(r"\bconstitution", re.I)),
    ("court-rules", re.compile(r"rules of (civil|criminal|appellate|court|evidence|procedure)|court rules|rules of the court", re.I)),
    ("ordinance", re.compile(r"\bordinance", re.I)),
    ("code", re.compile(r"\bcodes?\b|\btitle[ _-]*[0-9ivx]+\b|\bchapter[ _-]*[0-9]+|\bch\.?[ _-]*[0-9]+|codified|law[ _-]and[ _-]order", re.I)),
    ("bylaws", re.compile(r"\bby-?\s?laws\b", re.I)),
    # Not a loan from the CharterWest Bank, a charter school, or a committee's charter: none is a charter of incorporation.
    ("charter", re.compile(r"\bcharter\b(?!\W*(west|schools?|bank)\b)(?<!committee.charter)(?<!team.charter)(?<!school.charter)", re.I)),
    ("statute", re.compile(r"\b(act|statute|laws?)\b", re.I)),
]
TEXT_KINDS = [
    ("constitution", re.compile(r"^\W*(the\s+)?(revised\s+|amended\s+)?constitution\b|\bconstitution and by-?\s?laws\b", re.I | re.M)),
    ("charter", re.compile(r"corporate charter", re.I)),
    ("court-rules", re.compile(r"rules of (civil|criminal|appellate|court|evidence|procedure)", re.I)),
    ("ordinance", re.compile(r"\bordinance\b", re.I)),
    ("code", re.compile(r"\bcode\b|\btitle\s+[0-9ivx]+\b|\bchapter\s+[0-9]+\b|\bcodified\b", re.I)),
    ("bylaws", re.compile(r"\bby-?\s?laws\b", re.I)),
]
# A file whose own name says it is something else: a report, a form, a letter, election results, an agreement.
NOT_LAW_NAME = re.compile(
    r"report|results|letter|newsletter|minutes|agenda|\bforms?\b|application|request|guide|brochure|flyer|handbook|"
    r"benefits|budget|memorandum|\bmoa\b|\bmou\b|agreement|compact|release of information|notice|presentation|"
    r"testimony|comments|plan\b|grant|policy|policies|procedures? manual|job|employment|calendar|schedule|directory|"
    r"officer|position|vacanc|syllabus|opinion|decision|bill\b|senate|house of representatives|\bh\.\s?r\.|\bs\.\s?\d", re.I)
# Words that make a file something other than an adopted law, whatever law it is about: news, explanations, drafts.
NOT_ADOPTED_LAW = re.compile(
    r"press[ _-]?release|handbook|newsletter|\bfaq\b|frequently asked|what is|election results|\bresults\b|\bnotice\b|flyer|"
    r"brochure|presentation|progress|your voice|survey|questionnaire|town[ _-]?hall|meeting|minutes|agenda|\bletter\b|"
    r"comments|testimony|\breport\b|draft|proposed|red-?lined?|summary|explained|overview|guide\b|starts this week|input", re.I)
# A resolution that supports, requests or authorizes something is not a law, whatever words follow.
NOT_LAW_RESOLUTION = re.compile(r"(?i)resolution|\bres\b|\bcllr\b|ecres", re.I)
NOT_LAW_RESOLUTION_WORDS = re.compile(r"(?i)support|request|authoriz|apply|application|appoint|approv(e|al|ing) (of )?(the )?(contract|budget|grant|lease|agreement)|honor|recogniz|oppos", re.I)
STRONG_LAW_NAME = re.compile(r"constitution|\bcode\b|ordinance|statute|\bact\b|\btitle[ _-]*[0-9ivx]+\b|\bchapter[ _-]*[0-9]+|\bch\.?[ _-]*[0-9]+|by-?laws|charter|rules of", re.I)
NOT_LAW = re.compile(r"newsletter|meeting minutes|agenda|job (description|announcement)|application for|annual report|"
                     r"request for proposals|invitation to bid|press release|budget|audit report|employment opportunit", re.I)


def classify_one(path: Path, link_text: str, url: str) -> tuple[str, str, str]:
    """(kind, title, why): the nation's own label for the file first (its link text and file name), then the file's
    opening text. The crawl kept only files whose link, name or page names a governing document, so a file that says
    nothing more is counted as part of a code."""
    text = opening_text(path) if path.exists() else ""
    head = " ".join(text[:2500].split())
    words = f"{link_text} {urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)}"
    kind, why = "", ""
    for name, pattern in LINK_KINDS:
        if pattern.search(words):
            kind, why = name, "link text or file name"
            break
    if not kind:
        for name, pattern in TEXT_KINDS:
            if pattern.search(text[:1500]):
                kind, why = name, "opening text"
                break
    if not kind:
        kind, why = "code", "listed with the nation's laws; nothing more in its name"
    if NOT_ADOPTED_LAW.search(words):
        kind, why = "other", "its name says it is news, an explanation or a draft, not an adopted law"
    elif NOT_LAW_RESOLUTION.search(words) and NOT_LAW_RESOLUTION_WORDS.search(words):
        kind, why = "other", "a resolution that supports, requests or authorizes something"
    elif re.search(r"(?i)\bbill\b|senate|\bh\.\s?r\.\s?\d|\bs\.\s?\d{2,}", words):
        kind, why = "other", "a bill in Congress, not the nation's law"
    elif NOT_LAW_NAME.search(words) and not STRONG_LAW_NAME.search(words):
        kind, why = "other", "its name says it is another kind of document"
    elif re.search(r"(?i)resolution", words) and not STRONG_LAW_NAME.search(words) and not re.search(r"(?i)amend|adopt|enact", words):
        kind, why = "other", "a resolution that names no law"
    if NOT_LAW.search(head[:600]) and kind not in ("constitution", "code", "ordinance"):
        kind, why = "other", "opening text names another kind of document"
    if not head.strip():
        why += "; no text layer (scan or unreadable)"
    lines = [" ".join(line.split()) for line in text.splitlines() if len(line.strip()) > 3][:12]
    heading = next((line for line in lines if re.search(r"(?i)constitution|by-?laws|code|ordinance|title|chapter|act|law|charter|rules", line)), "")
    # "HERE" or "PDF" is a link, not a title: the file's own name says more.
    label = visible_text(link_text)
    label = "" if GENERIC_LINK_TEXT.match(label.strip()) else label
    title = heading[:200] or label[:200] or Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).stem.replace("_", " ")[:200]
    return kind, title, why


def classify(args) -> None:
    out = Path(args.out)
    rows = list(csv.DictReader((out / "candidates.csv").open(encoding="utf-8")))
    classified = []
    for row in rows:
        if row.get("status") == "done":
            path = out / "files" / f"{row['sha256']}.{row['extension']}"
            row["kind"], row["title"], row["why"] = classify_one(path, row["link_text"], row["url"])
        classified.append(row)
    fields = CANDIDATE_FIELDS + ["kind", "title", "why"]
    with (out / "classified.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(classified)
    write_manifest(out, classified)
    print(Counter(row.get("kind", row.get("status")) for row in classified))


def write_manifest(out: Path, rows: list[dict]) -> None:
    """research/acquisition/nation-sites/manifest.csv in the playbook's columns, one row per address."""
    sites = {json.loads(line)["site"]: json.loads(line) for line in (out / "sites.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    manifest = []
    for row in rows:
        manifest.append({
            "id": hashlib.sha256(row["url"].encode()).hexdigest()[:16], "url": row["url"], "expected_bytes": "",
            "status": row.get("status") or "todo", "http_status": row.get("http_status", ""), "bytes": row.get("bytes", ""),
            "sha256": row.get("sha256", ""), "r2_key": row.get("r2_key", ""), "fetched": sites.get(row["site"], {}).get("visited", ""),
            "note": "; ".join(part for part in (row.get("note"), row.get("kind") and f"kind {row['kind']}", f"nations {row['nations']}") if part),
        })
    by_id = {}
    for item in manifest:
        by_id.setdefault(item["id"], item)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256",
                                                    "r2_key", "fetched", "note"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(by_id.values(), key=lambda item: item["id"]))
    print(f"{len(by_id)} manifest rows -> {MANIFEST.relative_to(ROOT)}")


# ---------------------------------------------------------------- file and records (shared with the Library of Congress script)

PROFILE_KIND = {"constitution": "constitution", "bylaws": "constitution", "charter": "corporate-charter",
                "court-rules": "court-rules", "code": "law-code", "ordinance": "law-code", "statute": "law-code"}
SOURCE_KIND = {"constitution": "tribal-constitution", "bylaws": "tribal-constitution", "charter": "other",
               "court-rules": "tribal-court-rule", "code": "tribal-code", "ordinance": "tribal-code", "statute": "tribal-code"}
MEDIA = {"pdf": "application/pdf", "doc": "application/msword", "rtf": "application/rtf",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "odt": "application/vnd.oasis.opendocument.text"}
GENERIC_LINK_TEXT = re.compile(r"^(view|download|open|click|here|read|pdf|doc|link|file|more|view pdf|view doc|download pdf|read more|click here)\b.{0,12}$", re.I)
SESSION = "2026-12-13-nation-sites"


def slug(value: str, limit: int = 60) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value[:limit].rstrip("-") or "document"


def encoded(url: str) -> str:
    return re.sub(r" ", "%20", url.strip())


def mirror():
    sys.path.insert(0, str(ROOT / "scripts" / "captures"))
    import capture_index  # noqa: E402
    import mirror_captures  # noqa: E402
    return capture_index, mirror_captures


def file_documents(documents: list[dict]) -> dict[str, str]:
    """Store each document's file in the bucket and add its capture index row. Each document gives path, sha256, key,
    topic, title, nations, links, obtained, record and, optionally, rights. A file the index already holds (same SHA-256)
    is not stored again. Gives back each SHA-256's key in the index."""
    capture_index, mirror_captures = mirror()
    rows = capture_index.read_rows()
    by_sha = {row["sha256"]: row["key"] for row in rows}
    keys = {row["key"] for row in rows}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    added = 0
    for document in documents:
        if document["sha256"] in by_sha:
            continue
        key = document["key"]
        if key in keys:
            sys.exit(f"{key} is already in the capture index for another file")
        media = MEDIA.get(Path(key).suffix.lstrip("."), "application/octet-stream")
        if not mirror_captures.store(s3, bucket, key, digest=document["sha256"], content_type=media, path=document["path"]):
            sys.exit(f"the bucket's copy of {key} does not match its SHA-256")
        rows.append(mirror_captures.index_row(
            key=key, size=Path(document["path"]).stat().st_size, digest=document["sha256"], media=media, topic=document["topic"],
            title=document["title"], nations=";".join(document["nations"]), obtained=document["obtained"],
            links=[encoded(link) for link in document["links"]], record=document["record"], redistribution="unknown",
            rights=document.get("rights"), existing_keys=keys))
        keys.add(key)
        by_sha[document["sha256"]] = key
        added += 1
    capture_index.write_rows(rows)
    print(f"{added} files stored and indexed")
    return by_sha


def write_source(record: dict) -> None:
    path = SOURCES / record["key"][0] / f"{record['key']}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(record), encoding="utf-8")


def profile_path(nation: str) -> Path:
    found = list(TRIBES.glob(f"*/{nation}.yaml"))
    if not found:
        raise SystemExit(f"no profile for {nation}")
    return found[0]


def add_profile_documents(nation: str, entries: list[dict]) -> int:
    """Add governing_documents entries to a profile, leaving the rest of the file as it is. An entry whose link the
    profile already gives is left out. Gives back how many were added."""
    path = profile_path(nation)
    text = path.read_text(encoding="utf-8")
    profile = yaml.safe_load(text)
    have = {document.get("link") for document in profile.get("governing_documents") or []}
    have |= {document.get("source") for document in profile.get("governing_documents") or []}
    new = [entry for entry in entries if entry.get("link") not in have and entry["source"] not in have]
    if not new:
        return 0
    block = yaml.safe_dump(new, sort_keys=False, allow_unicode=True, width=110)
    lines = text.splitlines(keepends=True)
    start = next((index for index, line in enumerate(lines) if line.rstrip() == "governing_documents:"), None)
    if start is None:
        text = text.rstrip("\n") + "\ngoverning_documents:\n" + block
    else:
        end = start + 1
        while end < len(lines) and (lines[end].startswith((" ", "-")) or not lines[end].strip()):
            end += 1
        text = "".join(lines[:end]) + block + "".join(lines[end:])
    if yaml.safe_load(text).get("governing_documents") is None:
        raise SystemExit(f"could not add governing documents to {path}")
    path.write_text(text, encoding="utf-8")
    return len(new)


def log_search(nation: str, search: dict, status: str, next_steps: str = "") -> None:
    """Add one search to the nation's governing-documents search log (decision record 0025)."""
    path = ROOT / "research" / "search-logs" / "governing-documents" / nation[0] / f"{nation}.yaml"
    log = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {
        "profile": str(profile_path(nation).relative_to(ROOT)), "topic": "governing-documents", "status": "not-searched", "searches": []}
    if search not in log["searches"]:
        log["searches"].append(search)
    order = ["not-searched", "none-found", "partly-searched", "found"]
    if order.index(status) > order.index(log["status"]):
        log["status"] = status
    log["last_searched"] = search["date"]
    if next_steps:
        log["next_steps"] = next_steps
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump({key: log[key] for key in ("profile", "topic", "status", "last_searched", "searches", "next_steps") if key in log}), encoding="utf-8")


def official_name(nation: str) -> str:
    return yaml.safe_load(profile_path(nation).read_text(encoding="utf-8"))["names"]["official"]


def visible_text(text: str) -> str:
    """Link text without icon-font glyphs (private-use characters) or zero-width spaces, which show as nothing; empty when no letter or digit is left."""
    text = " ".join(re.sub(r"[\ue000-\uf8ff\u200b-\u200f\u2060\ufeff]", " ", text or "").split())
    return text if re.search(r"\w", text) else ""


def document_title(row: dict) -> str:
    text = visible_text(row.get("link_text") or "")
    if len(text.split()) >= 2 and not GENERIC_LINK_TEXT.match(text):
        return text[:200]
    return (row.get("title") or text or "Untitled document")[:200]


def file_step(args) -> None:
    out = Path(args.out)
    rows = [row for row in csv.DictReader((out / "classified.csv").open(encoding="utf-8")) if row.get("status") == "done"]
    keep = [row for row in rows if row.get("kind") in PROFILE_KIND and row["site"] not in NOT_NATION_SITES
            and not third_party_file(row["url"], row["site"])]
    by_sha: dict[str, dict] = {}
    for row in keep:
        item = by_sha.setdefault(row["sha256"], {**row, "links": []})
        if row["url"] not in item["links"]:
            item["links"].append(row["url"])
    documents = []
    for sha, row in by_sha.items():
        nation = row["nations"].split(";")[0]
        folder = "constitutions" if row["kind"] in ("constitution", "bylaws", "charter") else "tribal-law"
        key = f"{folder}/{nation}/{sha[:16]}.{row['extension']}" if folder == "constitutions" else f"tribal-law/nation-sites/{nation}/{sha[:16]}.{row['extension']}"
        documents.append({"path": out / "files" / f"{sha}.{row['extension']}", "sha256": sha, "key": key, "topic": folder,
                          "title": document_title(row), "nations": row["nations"].split(";"), "links": row["links"],
                          "obtained": f"downloaded from the nation's own website by {SCRIPT}, {TODAY}",
                          "record": record_key(row)})
    stored = file_documents(documents)
    (out / "stored.json").write_text(json.dumps(stored, indent=0), encoding="utf-8")


def record_key(row: dict) -> str:
    nation = row["nations"].split(";")[0]
    return f"{nation[:60].rstrip('-')}-{slug(document_title(row), 50)}-{row['sha256'][:8]}"


def records_step(args) -> None:
    out = Path(args.out)
    stored = json.loads((out / "stored.json").read_text(encoding="utf-8"))
    index = {row["key"]: row for row in mirror()[0].read_rows()}
    rows = [row for row in csv.DictReader((out / "classified.csv").open(encoding="utf-8"))]
    sites = {json.loads(line)["site"]: json.loads(line) for line in (out / "sites.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    written: dict[str, dict] = {}
    # A document another record already cites by the same address is that record's, not a new one.
    def bare(link: str) -> str:
        return re.sub(r"^https?://(www\.)?", "", (link or "").replace("%20", " ")).rstrip("/")
    cited = set()
    for path in SOURCES.glob("*/*.yaml"):
        text = path.read_text(encoding="utf-8")
        if "nation-website-documents" in text:
            continue
        found = re.search(r"(?m)^original_link: (.+)$", text)
        if found:
            cited.add(bare(found.group(1).strip("'\"")))
    profile_entries: dict[str, list[dict]] = defaultdict(list)
    found_by_nation: dict[str, list[str]] = defaultdict(list)
    already_by_nation: Counter = Counter()
    written_links: set[str] = set()  # one record per address, even when two sites (or http and https) link it
    for row in rows:
        if row.get("status") != "done" or row.get("kind") not in PROFILE_KIND or row["sha256"] not in stored or row["site"] in NOT_NATION_SITES \
                or third_party_file(row["url"], row["site"]):
            continue
        key = record_key(row)
        if key in written or bare(row["url"]) in written_links:
            continue
        if bare(row["url"]) in cited:
            for nation in row["nations"].split(";"):
                already_by_nation[nation] += 1
            continue
        stored_row = index.get(stored[row["sha256"]], {})
        nations = row["nations"].split(";")
        title = document_title(row)
        kind = row["kind"]
        record = {
            "key": key, "kind": SOURCE_KIND[kind],
            "citation": {"type": "legislation", "title": title, "author": [{"literal": official_name(nations[0])}],
                         **({"genre": "Corporate charter"} if kind == "charter" else {}),
                         "URL": encoded(row["url"]), "accessed": {"date-parts": [[int(part) for part in TODAY.split("-")]]}},
            "original_link": encoded(row["url"]), "retrieved": TODAY,
            "file": {"storage_key": stored_row.get("key", stored[row["sha256"]]), "checksum": row["sha256"],
                     "media_type": stored_row.get("media_type") or MEDIA.get(row["extension"], "application/octet-stream"),
                     "bytes": int(stored_row.get("bytes") or row.get("bytes") or 0)},
            "rights": ({"status": "no-permission-needed", "basis": "fact-only",
                        "basis_note": "A Native nation's own law, published on its website. Facts are recorded from it, and the copy is served on this site (decision record 0031); the nation can ask to have it taken down.",
                        "redistribution": True} if stored_row.get("redistribution") == "yes" else
                       {"status": "no-permission-needed", "basis": "fact-only",
                        "basis_note": f"A Native nation's own law, published on its website. The same file was already kept from another publisher ({stored_row.get('key', '')}), whose rights note governs the stored copy; facts are recorded from it and the nation's own link is given.",
                        "redistribution": False}),
            "tribes": nations, "jurisdictions": [{"level": "tribal"}], "topics": ["nation-website-documents"],
            "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
            "notes": (f"Found on the nation's own website: the page {encoded(row['found_on'])} links to it as \"{' '.join(row['link_text'].split())[:150]}\". "
                      f"Generated by {SCRIPT}; the kind ({kind}) and title were taken from the link and the document's opening text by script, "
                      "and nobody has read the document against the record yet (Unverified)."),
            "review": {"status": "unverified", "by": SCRIPT, "date": TODAY,
                       "checks": [{"check": "listing", "result": "missing", "detail": f"Kind and title read by script ({row.get('why', '')}); the document was not read"}]},
        }
        write_source(record)
        written[key] = record
        written_links.add(bare(row["url"]))
        for nation in nations:
            found_by_nation[nation].append(key)
            profile_entries[nation].append({
                "kind": PROFILE_KIND[kind], "title": title, "link": encoded(row["url"]), "source": key,
                "confidence": "medium", "verification": "title-only", "as_of": TODAY, "locator": "link text on the nation's website",
                "note": "Found on the nation's own website by script (Unverified)." + (" The site serves our copy (decision record 0031)." if record["rights"]["redistribution"] else "")})
    added = 0
    for nation, entries in sorted(profile_entries.items()):
        # A nation that publishes its whole code as many files gets one entry per file only for constitutions,
        # charters and court rules; its code files are listed as records, and the profile links the page that lists them.
        laws = [entry for entry in entries if entry["kind"] == "law-code"]
        others = []
        for kind in ("constitution", "corporate-charter", "court-rules"):
            group = [entry for entry in entries if entry["kind"] == kind]
            if len(group) > 3:
                page = Counter(next(r["found_on"] for r in rows if r.get("status") == "done" and encoded(r["url"]) == entry["link"]) for entry in group).most_common(1)[0][0]
                label = {"constitution": "Constitution documents", "corporate-charter": "Charter documents", "court-rules": "Court rules"}[kind]
                group = [{**group[0], "title": f"{label} ({len(group)} files on the nation's website)", "link": encoded(page),
                          "locator": "page of the nation's website that lists them",
                          "note": f"The page links {len(group)} files of this kind, each kept as its own record (found by script, Unverified)."}]
            others += group
        if len(laws) > 3:
            pages = Counter(next(r["found_on"] for r in rows if r.get("status") == "done" and encoded(r["url"]) == entry["link"]) for entry in laws)
            page = pages.most_common(1)[0][0]
            laws = [{**laws[0], "title": f"Tribal code ({len(laws)} titles and ordinances on the nation's website)", "link": encoded(page),
                     "locator": "page of the nation's website that lists the code",
                     "note": f"The page links {len(laws)} code titles and ordinances, each kept as its own record (found by script, Unverified); the site serves our copies (decision record 0031)."}]
        added += add_profile_documents(nation, others + laws)
    for site, result in sorted(sites.items()):
        for nation in [n for n in result["nations"].split(";") if n]:
            outcome = {"done": "found" if found_by_nation.get(nation) or already_by_nation[nation] else "not-found", "listed": "not-public",
                       "refused": "blocked", "missing": "dead-link", "failed": "error", "skipped": "blocked"}.get(result["status"], "error")
            reason = {
                "found": (f"Read {result['pages']} pages; kept {len(set(found_by_nation[nation]))} governing "
                          f"document{'' if len(set(found_by_nation[nation])) == 1 else 's'} the site links to." if found_by_nation.get(nation)
                          else f"Read {result['pages']} pages; every governing document the site links to was already on file under another record."),
                "not-found": f"Read {result['pages']} pages; the site links no constitution, code or ordinance file the script could see.",
                "not-public": "The site's terms limit copying, so the files it links were listed, not downloaded; a person should read the terms.",
                "blocked": f"Not read: {result['note'] or 'the site refused the script'}.",
                "dead-link": f"Not read: {result['note']}.", "error": f"Not read: {result['note'] or 'the site did not answer'}; worth trying again.",
            }[outcome]
            search = {"date": result.get("visited", TODAY), "searched_by": "Claude (AI assistant)", "method": "script",
                      "place_kind": "nation-website", "address": result.get("moved_to") or result["start"],
                      "query": f"Links to constitutions, bylaws, charters, codes, ordinances and court rules, up to {PAGE_LIMIT} pages ({SCRIPT})",
                      "outcome": outcome, "reason": reason}
            if found_by_nation.get(nation):
                search["records"] = sorted(set(found_by_nation[nation]))
            status = "found" if outcome == "found" else "partly-searched" if outcome in ("blocked", "error", "not-public") else "none-found"
            log_search(nation, search, status, "" if status != "partly-searched" else "Open the site in a browser, with Trevor's permission, or read its terms.")
    print(f"{len(written)} records, {added} profile entries, {len(found_by_nation)} nations")


# ---------------------------------------------------------------- main

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    steps.add_parser("targets")
    step = steps.add_parser("crawl")
    step.add_argument("--out", required=True)
    step.add_argument("--shard", type=int, default=0)
    step.add_argument("--shards", type=int, default=1)
    step.add_argument("--sites", default="")
    step.add_argument("--workers", type=int, default=8)
    step.add_argument("--minutes", type=float, default=330, help="start no new site after this many minutes")
    step = steps.add_parser("merge")
    step.add_argument("--out", required=True)
    step.add_argument("folders", nargs="+")
    for name in ("classify", "file", "records"):
        step = steps.add_parser(name)
        step.add_argument("--out", required=True)
    args = parser.parse_args()
    {"targets": targets, "crawl": crawl, "merge": merge, "classify": classify, "file": file_step, "records": records_step}[args.step](args)


if __name__ == "__main__":
    main()
