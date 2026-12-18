#!/usr/bin/env python3
"""Mark each opinion in the served court opinion copies that were built without marks.

A case's page shows the text of its opinions only when the copy that holds them
marks each one as <article class="opinion" data-type="..."> with its writer's
line (scripts/caselaw/case_opinion_texts.py index, site/src/lib/opinion-text.ts).
Until Dec. 18, 2026, scripts/caselaw/state_court_opinions.py built the lower
federal courts' copies from the Caselaw Access Project's JSON text, and every
CourtListener copy from CourtListener's text, as plain <section> blocks with no
type or writer. The site served those copies, but the opinion list found no
opinions in them, so their case pages said the text was "None Identified"
(Trevor Goldsmith asked why on Dec. 18, 2026, about Carruthers v. Flaum, 365 F.
Supp. 2d 448 (S.D.N.Y. 2005)).

This script rebuilds the main part of each such copy and keeps its header:

  * A copy built from the Caselaw Access Project (its link is on static.case.law)
    takes the opinions from the Project's HTML of the case, as the state copies
    always have: each opinion marked with its type and writer's line, with the
    report's page numbers, footnotes and citation links (copy_links.CitationLinks).
  * A CourtListener copy keeps its text. Each block becomes an opinion: the
    first is the court's opinion unless its opening says it is a concurrence or
    dissent, and a later one is named from its opening the same way. A block
    whose text repeats one before it (CourtListener often keeps the same opinion
    in more than one form), or that only says CourtListener could not read the
    filing, is left out, so the opinion is not shown twice.

Subcommands:

  build   Write the rebuilt copies to --out, reading the old ones from --pages (a
          folder laid out by key) or the bucket. Fetched Project pages are kept in
          --cache. Writes --out/report.csv: key, how it was rebuilt, opinions before
          and after, blocks left out as repeats or unread.
  upload  Put the rebuilt copies in the bucket and set their size and SHA-256 in
          research/capture-index/. With --index-only, only the index is changed, so
          the copies can go in the bucket when the change that indexes them lands
          (until then the site checks the old copies against the old hashes).
  files   Give a `file` entry to each case record whose page shows no text although
          the site serves a scan of that case alone with a text layer (a Library of
          Congress print of the United States Reports, a court's own filing from
          GovInfo): the case's page shows a stored file's text only when the
          record names it, so that a whole reporter volume is never shown as one
          case's text. A record with no such scan, or with more than one, is listed
          and left as it is.

Then run scripts/caselaw/case_opinion_texts.py index to list the opinions.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import hashlib
import html
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "captures"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_index  # noqa: E402
from state_court_opinions import opinions_html, same_text, shingles  # noqa: E402

TOPICS = {"federal-court-opinions", "state-court-opinions"}
MARKED = re.compile(r'<article class="opinion" data-type="')
MAIN = re.compile(r"(<main>\n?)(.*?)(\n?</main>)", re.S)
SECTION = re.compile(r"<section>\n?(.*?)\n?</section>", re.S)
PARAGRAPH = re.compile(r"<p>(.*?)</p>", re.S)
TAG = re.compile(r"<[^>]+>")
# A writer's line in CourtListener's text: "ROWLAND, JUDGE:", "McMAHON, District Judge.", "Before SMITH, Circuit Judge".
WRITER_LINE = re.compile(
    r"^(?:Opinion by |Per )?(?:[A-Z][A-Za-z.'’\- ]{1,60}?),\s*(?:(?:Chief|Senior|Presiding|Vice Chief|Associate|Acting|U\.\s?S\.)\s+)*"
    r"(?:(?:District|Circuit|Magistrate|Bankruptcy|Appellate|Trial|Special)\s+)?(?:Judge|Justice|J\.|C\.\s?J\.|P\.\s?J\.)"
    r"(?:,?\s*(?:delivered the opinion of the [Cc]ourt|for the [Cc]ourt|concurring|dissenting|specially concurring)[^:.]*)?[.:]?$",
    re.I,
)
USER_AGENT = "Tribal Law Project opinion copies (scripts/caselaw/mark_opinion_copies.py)"


def plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", fragment))).strip()


def kind_from_opening(text: str, first: bool) -> str:
    """The opinion's type, in the Caselaw Access Project's words. CourtListener puts the court's opinion (or the
    whole filing) first, and its opening often names the concurring and dissenting judges, so the first block is the
    court's opinion; a later one is named from its first words."""
    if first:
        return "majority"
    opening = text[:600]
    dissent = re.search(r"\bdissent(?:ing|s)?\b", opening, re.I)
    concur = re.search(r"\bconcur(?:ring|s|rence)?\b", opening, re.I)
    if dissent and concur:
        return "concurring-in-part-and-dissenting-in-part"
    if dissent:
        return "dissent"
    if concur:
        return "concurrence"
    return "majority" if first else "opinion"


def mark_courtlistener(main: str) -> tuple[str, int, int]:
    """Each CourtListener block as a marked opinion; repeats of an earlier block left out."""
    blocks = SECTION.findall(main)
    kept: list[tuple[str, set[int]]] = []
    repeats = 0
    for block in blocks:
        text = plain(block)
        # CourtListener's stand-in for a filing it could not read.
        if text == "Unable to extract document content" or not text:
            repeats += 1
            continue
        marks = shingles(text)
        if any(same_text(marks, other) for _, other in kept):
            repeats += 1
            continue
        kept.append((block, marks))
    articles = []
    for position, (block, _) in enumerate(kept):
        paragraphs = PARAGRAPH.findall(block)
        # The writer's line, where one of the first paragraphs is only that.
        writer_at = next((at for at, paragraph in enumerate(paragraphs[:12]) if WRITER_LINE.match(plain(paragraph))), None)
        kind = kind_from_opening(plain(block), position == 0)
        lines = [
            f'<p class="author">{paragraph}</p>' if at == writer_at else f"<p>{paragraph}</p>"
            for at, paragraph in enumerate(paragraphs)
        ]
        articles.append(f'<article class="opinion" data-type="{kind}">\n' + "\n".join(lines) + "\n</article>")
    return "\n".join(articles), len(blocks), repeats


def fetch(url: str, cache: Path, attempts: int = 5) -> str | None:
    path = cache / re.sub(r"^https?://", "", url)
    if path.exists():
        return path.read_text(encoding="utf-8")
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as response:
                text = response.read().decode("utf-8")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return text
        except urllib.error.HTTPError as problem:
            if problem.code == 404:
                return None
            time.sleep(3 * (attempt + 1))
        except OSError:
            time.sleep(3 * (attempt + 1))
    return None


def unmarked_rows() -> list[dict]:
    """The index rows of the state and federal courts' HTML opinion copies; a copy already marked is left as it is."""
    return [row for row in capture_index.read_rows() if row["topic"] in TOPICS and row["media_type"] == "text/html"]


def bucket_reader():
    import mirror_captures  # noqa: PLC0415
    s3 = mirror_captures.client()
    bucket = os.environ.get("R2_BUCKET", mirror_captures.DEFAULT_BUCKET)
    return lambda key: s3.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8")


def build(args: argparse.Namespace) -> int:
    pages, out, cache = Path(args.pages) if args.pages else None, Path(args.out), Path(args.cache)
    remote = None if pages else bucket_reader()
    from copy_links import CitationLinks  # noqa: PLC0415
    links = CitationLinks()

    def one(row: dict) -> dict:
        key = row["key"]
        local = pages / key if pages else None
        page = local.read_text(encoding="utf-8") if local and local.exists() else (remote(key) if remote else None)
        if page is None:
            return {"key": key, "how": "copy not found"}
        if MARKED.search(page):
            return {"key": key, "how": "already marked"}
        found = MAIN.search(page)
        if not found:
            return {"key": key, "how": "no main part"}
        main = found.group(2)
        before = len(SECTION.findall(main))
        link = row["link"].split()[0] if row["link"] else ""
        repeats = 0
        how = ""
        new_main = None
        if "static.case.law/" in link:
            fragment = fetch(link, cache)
            parts = opinions_html(fragment) if fragment else []
            if parts:
                new_main = "\n".join(links.rewrite(part, key) for part in parts)
                how = "project pages"
            else:
                how = "project page not found" if fragment is None else "project page has no opinions"
        if new_main is None and before:
            new_main, _, repeats = mark_courtlistener(main)
            how = how + "; text marked" if how else "text marked"
        if new_main is None:
            return {"key": key, "how": how or "no text"}
        rebuilt = page[: found.start(2)] + new_main + page[found.end(2):]
        target = out / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rebuilt, encoding="utf-8")
        return {"key": key, "how": how, "blocks_before": before, "opinions_after": len(MARKED.findall(new_main)), "blocks_left_out": repeats}

    rows = unmarked_rows()
    if args.limit:
        rows = rows[: args.limit]
    report = []
    with cf.ThreadPoolExecutor(args.workers) as pool:
        for number, result in enumerate(pool.map(one, rows), 1):
            report.append(result)
            if number % 500 == 0:
                print(f"{number} of {len(rows)}", file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "report.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, ["key", "how", "blocks_before", "opinions_after", "blocks_left_out"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(report, key=lambda item: item["key"]))
    counts: dict[str, int] = {}
    for item in report:
        counts[item["how"]] = counts.get(item["how"], 0) + 1
    print(counts, file=sys.stderr)
    return 0


def upload(args: argparse.Namespace) -> int:
    import mirror_captures  # noqa: PLC0415
    out = Path(args.out)
    s3 = None if args.index_only else mirror_captures.client()
    bucket = os.environ.get("R2_BUCKET", mirror_captures.DEFAULT_BUCKET)
    rows = capture_index.read_rows()
    fieldnames = capture_index.read_fieldnames()
    by_key = {row["key"]: row for row in rows}
    with open(out / "report.csv", newline="", encoding="utf-8") as handle:
        rebuilt = [item["key"] for item in csv.DictReader(handle) if item.get("opinions_after")]

    def put(key: str) -> tuple[str, int, str]:
        data = (out / key).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if args.index_only:
            return key, len(data), digest
        if not mirror_captures.store(s3, bucket, key, digest=digest, content_type="text/html; charset=utf-8", data=data,
                                     metadata={"captured": by_key[key]["captured"]}):
            raise SystemExit(f"verification failed for {key}")
        return key, len(data), digest

    with cf.ThreadPoolExecutor(args.workers) as pool:
        for key, size, digest in pool.map(put, rebuilt):
            by_key[key].update(bytes=str(size), sha256=digest)
    capture_index.write_rows(rows, fieldnames)
    print(f"{len(rebuilt)} copies {'indexed' if args.index_only else 'uploaded and indexed'}", file=sys.stderr)
    return 0


def files(args: argparse.Namespace) -> int:
    import yaml  # noqa: PLC0415
    rows = capture_index.read_rows()
    listed = {line.split(",", 1)[0] for line in (ROOT / "research" / "case-opinions" / "opinions.csv").read_text(encoding="utf-8").splitlines()[1:]}
    scanned = {row["derived_from"] for row in rows if row["derived_from"]}
    by_record: dict[str, list[tuple[dict, int]]] = {}
    for row in rows:
        keys = [key.strip() for key in row["records"].split(";") if key.strip()]
        for key in keys:
            by_record.setdefault(key, []).append((row, len(keys)))
    given, left = 0, []
    for path in sorted((ROOT / "content" / "sources").rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        if "type: legal_case" not in text or re.search(r"^file:", text, re.M) or path.stem in listed:
            continue
        served = [(row, shared) for row, shared in by_record.get(path.stem, []) if row["redistribution"] == "yes"]
        if not served or any(row["key"].split("/", 1)[0] in TOPICS and row["media_type"] == "text/html" for row, _ in served):
            continue
        scans = [row for row, shared in served if row["media_type"] == "application/pdf" and shared == 1
                 and row["topic"] not in ("supreme-court-transcripts", "solicitor-general-briefs") and row["key"] in scanned]
        if len(scans) != 1:
            left.append((path.stem, len(scans)))
            continue
        scan = scans[0]
        record = yaml.safe_load(text)
        if not (record.get("rights") or {}).get("redistribution"):
            left.append((path.stem, -1))
            continue
        entry = (f"file:\n  storage_key: {scan['key']}\n  checksum: {scan['sha256']}\n  media_type: application/pdf\n"
                 f"  bytes: {int(scan['bytes'])}\n")
        at = re.search(r"^rights:", text, re.M)
        text = text[: at.start()] + entry + text[at.start():] if at else text.rstrip("\n") + "\n" + entry
        path.write_text(text, encoding="utf-8")
        given += 1
    print(f"{given} records given their scan; {len(left)} left as they are", file=sys.stderr)
    for key, count in left:
        print(f"  {key}: {'not shared' if count < 0 else f'{count} scans of the case alone'}", file=sys.stderr)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("build")
    first.add_argument("--pages", help="folder of the current copies, laid out by key (else read from the bucket)")
    first.add_argument("--out", required=True)
    first.add_argument("--cache", required=True)
    first.add_argument("--workers", type=int, default=16)
    first.add_argument("--limit", type=int, default=0)
    first.set_defaults(run=build)
    second = commands.add_parser("upload")
    second.add_argument("--out", required=True)
    second.add_argument("--workers", type=int, default=16)
    second.add_argument("--index-only", action="store_true",
                        help="set the sizes and SHA-256s in the index without putting the copies in the bucket (put them when the change lands)")
    second.set_defaults(run=upload)
    third = commands.add_parser("files")
    third.set_defaults(run=files)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
