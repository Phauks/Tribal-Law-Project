#!/usr/bin/env python3
"""Build, check and file the redacted Tribal court opinions.

The opinions held back for a privacy review (research/capture-index-overrides.json,
PR #472) are shown again only as redacted pages, under the policy in
research/analyses/2026-11-24-redaction-practices-for-opinions.md. The names map
that drives the redaction is private (scripts/caselaw/redaction.py): it is kept in
the R2 bucket and the project's private files, never in git.

    merge   Join the name finders' files (one JSON per opinion) and any hand
            corrections into the names map. Adds each protected person's first
            name and surname on their own, unless the opinion also uses the word
            in lower case (an ordinary word, left for a person to check).
    check   Build every redacted page from the Caselaw Access Project volumes and
            check that no protected full name, listed form of a name or listed
            detail remains. Writes a private report for spot checks.
    file    For the opinions that pass: upload the redacted page under its own
            key, update the capture index and opinions.csv with the initials
            caption, lift the privacy hold, and record the opinion in
            research/tribal-court-opinions/redacted.csv. Also uploads the names
            map to the bucket's private key.
    served  Rebuild the opinions that are already shown, and keep each page whose
            words change: one that cites a redacted opinion by its parties' names,
            or whose entry in the names map was corrected. Writes the new pages and
            the changed words to a private folder. With --index, records them in the
            capture index, opinions.csv and redacted.csv. The website serves a page
            only when the bucket agrees with the index, so upload them as the site
            deploys: relink_copies.py file --out FOLDER --upload.

Run from the repository root, for example:

    python3 scripts/caselaw/redact_opinions.py merge --found FOLDER --map MAP.json [--fixes FIXES.json]
    python3 scripts/caselaw/redact_opinions.py check --map MAP.json --cache ~/caselaw-cache --report REPORT.json
    python3 scripts/caselaw/redact_opinions.py file --map MAP.json --cache ~/caselaw-cache --report REPORT.json [--keys K ...]
    python3 scripts/caselaw/redact_opinions.py served --map MAP.json --cache ~/caselaw-cache --out FOLDER [--index]

A nation's own restriction (Show, Cite only, Hide) is applied on top by the
website and the stricter rule wins; filing a redacted page never loosens it.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime
import difflib
import functools
import hashlib
import json
import multiprocessing
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from caselaw_sources import cap_case_link, cap_volume_zip  # noqa: E402
from copy_links import CitationLinks  # noqa: E402
from cited_captions import CitedCaptions, cited_case  # noqa: E402
from redaction import NAMES_MAP_KEY, Redactor, broken_markup, leftovers, name_words, normalize, remaining_words, unlisted_words, visible_text  # noqa: E402
import tribal_court_opinions as opinions_script  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OVERRIDES = ROOT / "research" / "capture-index-overrides.json"
OPINIONS = ROOT / "research" / "tribal-court-opinions" / "opinions.csv"
REDACTED = ROOT / "research" / "tribal-court-opinions" / "redacted.csv"
REDACTED_FIELDS = ["key", "case_id", "status", "replaced", "checked"]
HOLD_RIGHTS = opinions_script.HOLD_RIGHTS
ORIGINALS_PREFIX = "private/redaction/originals/"
SETTINGS: tuple = ()  # the names map, links, cited captions and volume folder, for the worker processes


def held_keys() -> list[str]:
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8"))
    return sorted(k for k, v in overrides.items() if HOLD_RIGHTS in v.get("rights", ""))


# Each volume is checked against the publisher's copy once in a run.
volume_zip = functools.lru_cache(maxsize=None)(cap_volume_zip)


def opinion_source(key: str, cache: Path) -> tuple[dict, str, str]:
    """The case JSON, its HTML fragment and its case.law link, from the cached volume zip."""
    _, reporter, volume, file_name = key.split("/")
    stem = file_name.removesuffix(".html")
    with zipfile.ZipFile(volume_zip(reporter, volume, cache)) as archive:
        case = json.loads(archive.read(f"json/{stem}.json"))
        fragment = archive.read(f"html/{stem}.html").decode("utf-8")
    return case, fragment, cap_case_link(reporter, volume, stem)


def cited_captions(names: dict, cache: Path) -> CitedCaptions:
    """The captions of every opinion in the names map, to replace where other opinions cite it."""
    found = []
    for key, entry in sorted(names.items()):
        if any(person.get("full_name") for person in entry.get("people", [])):
            found.append(cited_case(key, entry, opinion_source(key, cache)[0]))
    return CitedCaptions([case for case in found if case], {key: entry["cited_names"] for key, entry in names.items() if entry.get("cited_names")})


# ------------------------------------------------------------------ merge

def merge(args) -> None:
    names = {}
    texts = Path(args.texts) if args.texts else None
    for path in sorted(Path(args.found).glob("*.json")):
        found = json.loads(path.read_text(encoding="utf-8"))
        key = found["key"]
        text = (texts / f"{path.stem}.txt").read_text(encoding="utf-8") if texts else ""
        for person in found.get("people", []):
            listed = {normalize(v) for v in person.get("variants", [])}
            words = name_words(person.get("full_name") or "")
            if len(words) >= 2:
                for word in (words[0], words[-1]):
                    bare = word.strip(".,")
                    if len(bare) < 3 or bare in listed or not text:
                        continue
                    # The word used in lower case too ("little") is left for a person to check.
                    if re.search(r"(?<![\w])" + re.escape(bare.lower()) + r"(?![\w])", text):
                        continue
                    person.setdefault("variants", []).append(bare)
                    if bare.upper() != bare:
                        person["variants"].append(bare.upper())
        names[key] = {"people": found.get("people", []), "keep": found.get("keep", []),
                      "details": found.get("details", []), "child_centered": found.get("child_centered"),
                      "reviewed": datetime.date.today().isoformat()}
    if args.fixes:
        for key, fix in json.loads(Path(args.fixes).read_text(encoding="utf-8")).items():
            entry = names.setdefault(key, {"people": [], "keep": [], "details": []})
            for field in ("people", "keep", "details"):
                entry[field] = entry.get(field, []) + fix.get(f"add_{field}", [])
            for person in fix.get("add_variants", []):
                for existing in entry["people"]:
                    if existing.get("full_name") == person["full_name"] or existing.get("court_initials") == person.get("court_initials"):
                        existing["variants"] = existing.get("variants", []) + person["variants"]
            if "replace" in fix:
                entry.update(fix["replace"])
    Path(args.map).write_text(json.dumps(names, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(names)} opinions in the names map", file=sys.stderr)


# ------------------------------------------------------------------ check

KIN = re.compile(r"\b(child(?:ren)?|minor|son|daughter|mother|father|grand(?:mother|father|son|daughter|child(?:ren)?|parents?)|aunt|uncle|niece|nephew|sister|brother|sibling|baby|infant|juvenile|youth|ward|born|step(?:mother|father|son|daughter)|guardian|custod\w+|paternity|victim|protected)\b", re.I)
PERSON = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+(?:-[A-Z][a-z]+)?)\b")
NOT_PEOPLE = re.compile(r"\b(Nation|Tribe|Tribal|Court|Courts|Code|Rules?|Department|Division|Services|Office|Council|Supreme|District|Family|Appeals?|Chapter|County|State|United|States|Act|Law|Indian|Navajo|Hopi|Children|Child|Trust|Fund|Justice|Judge|Section|Title|Social|Health|Program|Reservation|Agency|Bureau|Affairs|Center|School|Police|Peacemaking|Ordinance|Resolution|Constitution|Article|American|Window|Rock|Juvenile|Mental|Mr|Ms|Mrs|Dr|The|In|See|Id|But|And|On|At|For|If|When|After|Before|This|That|Under|While|Because)\b")


def suspects(text: str, entry: dict) -> list[str]:
    """Two-word capitalized names near a family or child word that the map does not mention: for a person to check."""
    known = {normalize(k).lower() for k in entry.get("keep", [])}
    for person in entry.get("people", []):
        known |= {normalize(v).lower() for v in person.get("variants", [])}
    found = set()
    for hit in KIN.finditer(text):
        window = text[max(0, hit.start() - 90):hit.end() + 90]
        for name in PERSON.findall(window):
            if NOT_PEOPLE.search(name) or normalize(name).lower() in known:
                continue
            found.add(normalize(name))
    return sorted(found)


ADJACENT = re.compile(r"(?:\b[A-Z][a-z]{2,}\s+\[[^\]]+\]|\[[^\]]+\]\s+[A-Z][a-z]{2,}\b)")


def built_page(key: str) -> tuple[dict, str, Redactor, bytes]:
    """One opinion's page as the site would show it, with its case, case.law link and redactor."""
    names, links, cited, cache = SETTINGS
    entry = names.get(key, {"people": [], "keep": [], "details": []})
    case, fragment, link = opinion_source(key, cache)
    redactor = Redactor(entry)
    return case, link, redactor, opinions_script.opinion_page(case, fragment, key, link, redactor, links, cited)


def in_parallel(work, items: list, names: dict, cache: str, lifted: set[str]) -> list:
    """work for each item, in one process for each core; the processes start with a copy of SETTINGS."""
    global SETTINGS  # noqa: PLW0603
    SETTINGS = (names, CitationLinks(lifted=lifted), cited_captions(names, Path(cache)), Path(cache))
    with cf.ProcessPoolExecutor(mp_context=multiprocessing.get_context("fork")) as pool:
        return list(pool.map(work, items, chunksize=8))


def page_problems(page: str, entry: dict) -> list[str]:
    return leftovers(visible_text(page), entry) + (["broken markup"] if broken_markup(page) else [])


def checked_page(key: str) -> tuple[str, dict, bytes]:
    names, _, cited, cache = SETTINGS
    entry = names[key]
    case, _, redactor, data = built_page(key)
    page = data.decode("utf-8")
    text = visible_text(page)
    problems = page_problems(page, entry)
    return key, {
        "status": "pass" if not problems else "fail",
        "problems": problems,
        "replaced": redactor.count,
        "people": len(entry.get("people", [])),
        "unlisted": unlisted_words(text, entry),
        "remaining": remaining_words(page, entry),
        "cited": cited.rewrite(redactor.html(opinion_source(key, cache)[1], links=True), key)[1:],
        # A bracket next to a capitalized word can mean a first name of someone who keeps their name was replaced.
        "adjacent": sorted({m.group(0) for m in ADJACENT.finditer(text)})[:40],
        "skipped": sorted(set(redactor.skipped))[:40],
        "suspects": suspects(text, entry)[:40],
        "caption": Redactor(entry).caption(case.get("name_abbreviation") or case.get("name") or "", case.get("name") or ""),
    }, data


def check(args) -> None:
    names = json.loads(Path(args.map).read_text(encoding="utf-8"))
    held = held_keys()
    known = [key for key in held if key in names]
    report = {key: {"status": "not in map"} for key in held if key not in names}
    for key, entry, data in in_parallel(checked_page, known, names, args.cache, set(known)):
        report[key] = entry
        if args.pages:
            out = Path(args.pages) / (key.replace("/", "__"))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
    Path(args.report).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{sum(entry['status'] == 'pass' for entry in report.values())} of {len(report)} pass", file=sys.stderr)


# ------------------------------------------------------------------ file

def filed_page(key: str) -> tuple[str, dict, str, str, bytes]:
    case, link, _, data = built_page(key)
    return key, case, link, Redactor(SETTINGS[0][key]).caption(case.get("name_abbreviation") or case.get("name") or "", case.get("name") or ""), data


def keep_original(filer, key: str) -> None:
    """A redacted page replaces the original under the same key, so the original is first kept under a private key that the site never serves."""
    original = ORIGINALS_PREFIX + key
    try:
        filer.s3.head_object(Bucket=filer.bucket, Key=original)
    except filer.s3.exceptions.ClientError:
        filer.s3.copy_object(Bucket=filer.bucket, Key=original, CopySource={"Bucket": filer.bucket, "Key": key})


def file(args) -> None:
    names = json.loads(Path(args.map).read_text(encoding="utf-8"))
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    wanted = set(args.keys) if args.keys else None
    filer = opinions_script.CaptureFiler()
    filer.s3.put_object(Bucket=filer.bucket, Key=NAMES_MAP_KEY, ContentType="application/json",
                        Body=json.dumps(names, ensure_ascii=False).encode("utf-8"))
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8"))
    with OPINIONS.open(encoding="utf-8", newline="") as handle:
        opinion_rows = list(csv.DictReader(handle))
    by_key = {row["copy_key"]: row for row in opinion_rows}
    done = {}
    if REDACTED.exists():
        with REDACTED.open(encoding="utf-8", newline="") as handle:
            done = {row["key"]: row for row in csv.DictReader(handle)}
    today = datetime.date.today().isoformat()
    passing = [key for key in held_keys() if (wanted is None or key in wanted) and report.get(key, {}).get("status") == "pass"]
    built = in_parallel(filed_page, passing, names, args.cache, set(passing))

    def store(page: tuple[str, dict, str, str, bytes]) -> bool:
        key, case, link, caption, data = page
        if page_problems(data.decode("utf-8"), names[key]):  # checked again on the exact bytes that are filed
            print(f"not filed, still fails: {key}", file=sys.stderr)
            return False
        redacted = b'<p class="notice">' in data
        citations = [c["cite"] for c in case.get("citations", [])]
        row = by_key[key]
        title = f"{caption}, {citations[0] if citations else ''} ({case['court']['name']}, {case.get('decision_date', '')[:4]})"
        keep_original(filer, key)
        # The filer copies the override's hold into the row; the hold is lifted first.
        overrides.pop(key, None)
        filer.overrides.pop(key, None)
        filer.file(key, data, {"topic": opinions_script.CAPTURE_TOPIC, "title": title[:300], "nations": row["nations"].replace("; ", ";"),
                               "link": "" if redacted else link,
                               "catalog": f"research/tribal-court-opinions/opinions.csv#{case['id']}",
                               "rights": opinions_script.OPINION_RIGHTS, "redistribution": "yes"})
        # A page that is the same as before is not filed again, so its hold is lifted in the index here.
        filer.by_key[key].update(rights=opinions_script.OPINION_RIGHTS, redistribution="yes")
        row["name"] = caption
        # A page with names replaced has no link to the original (decision record 0057); a hold cleared the others'.
        row["link"] = "" if redacted else link
        done[key] = {"key": key, "case_id": str(case["id"]), "status": "redacted" if redacted else "nothing to replace",
                     "replaced": str(report[key]["replaced"]), "checked": today}
        return True

    with cf.ThreadPoolExecutor(16) as pool:
        filed = sum(pool.map(store, built))
    filer.added = max(filer.added, filed)
    filer.close()
    OVERRIDES.write_text(json.dumps(overrides, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_opinions(opinion_rows, done)
    print(f"filed {filed} redacted opinions", file=sys.stderr)


# ------------------------------------------------------------------ served

def served_page(work: tuple[str, bytes]) -> tuple[str, dict | None]:
    """One opinion as it would be built now, or None when its words are the same as the page now shown."""
    from relink_copies import words  # noqa: PLC0415
    key, page = work
    names = SETTINGS[0]
    entry = names.get(key, {"people": [], "keep": [], "details": []})
    case, link, redactor, data = built_page(key)
    text = data.decode("utf-8")
    before, after = words(page.decode("utf-8")), words(text)
    if before == after:
        return key, None
    steps = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
    return key, {
        "data": data, "link": link, "replaced": redactor.count, "case_id": str(case["id"]),
        "problems": page_problems(text, entry),
        "name": Redactor(entry).caption(case.get("name_abbreviation") or case.get("name") or "", case.get("name") or "") if key in names else None,
        "changes": [[" ".join(before[max(0, a - 6):b + 4]), " ".join(after[max(0, c - 6):d + 4])] for step, a, b, c, d in steps if step != "equal"],
    }


def served(args) -> None:
    names = json.loads(Path(args.map).read_text(encoding="utf-8"))
    out = Path(args.out)
    filer = opinions_script.CaptureFiler()
    with OPINIONS.open(encoding="utf-8", newline="") as handle:
        opinion_rows = list(csv.DictReader(handle))
    with REDACTED.open(encoding="utf-8", newline="") as handle:
        done = {row["key"]: row for row in csv.DictReader(handle)}
    today = datetime.date.today().isoformat()
    shown = {row["copy_key"]: row for row in opinion_rows if filer.by_key.get(row["copy_key"], {}).get("redistribution") == "yes"}
    with cf.ThreadPoolExecutor(16) as pool:
        pages = list(pool.map(lambda key: (key, filer.s3.get_object(Bucket=filer.bucket, Key=key)["Body"].read()), shown))
    built = {key: page for key, page in in_parallel(served_page, pages, names, args.cache, set()) if page is not None}
    failing = [key for key, page in built.items() if page["problems"]]
    report, changes = {}, {}
    for key, page in built.items():
        if key in failing:
            continue
        data = page["data"]
        changes[key] = page["changes"]
        report[key] = {"status": "changed", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        path = out / "pages" / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if not args.index:
            continue
        keep_original(filer, key)
        redacted = b'<p class="notice">' in data
        row, index_row = shown[key], filer.by_key[key]
        if page["name"] is not None:
            row["name"] = page["name"]
            index_row["title"] = f"{row['name']}, {row['citation']} ({row['court']}, {row['decision_date'][:4]})"[:300]
        row["link"] = index_row["link"] = "" if redacted else page["link"]
        index_row.update(bytes=len(data), sha256=report[key]["sha256"], captured=today,
                         obtained=f"built from the Caselaw Access Project's files, {today}")
        done[key] = {"key": key, "case_id": page["case_id"], "status": "redacted" if redacted else "nothing to replace",
                     "replaced": str(page["replaced"]), "checked": today}
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps({"pages": report}, indent=1) + "\n", encoding="utf-8")
    (out / "changes.json").write_text(json.dumps(changes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.index:
        filer.mirror.write_index(filer.rows)
        write_opinions(opinion_rows, done)
    print(f"{len(report)} served opinions change; {len(failing)} fail the check and stay as they are: {' '.join(failing)}", file=sys.stderr)


def write_opinions(opinion_rows: list[dict], done: dict[str, dict]) -> None:
    for path, fields, rows in ((OPINIONS, opinions_script.OPINION_FIELDS, opinion_rows),
                               (REDACTED, REDACTED_FIELDS, sorted(done.values(), key=lambda r: r["key"]))):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("merge")
    m.add_argument("--found", required=True, help="folder of the name finders' JSON files (private)")
    m.add_argument("--texts", help="folder of the opinions' plain text, <stem>.txt (private)")
    m.add_argument("--fixes", help="hand corrections, keyed by copy key (private)")
    m.add_argument("--map", required=True, help="where to write the names map (private)")
    c = sub.add_parser("check")
    c.add_argument("--map", required=True)
    c.add_argument("--cache", required=True)
    c.add_argument("--report", required=True, help="private report for spot checks")
    c.add_argument("--pages", help="folder to write the redacted pages to, for reading (private)")
    f = sub.add_parser("file")
    f.add_argument("--map", required=True)
    f.add_argument("--cache", required=True)
    f.add_argument("--report", required=True)
    f.add_argument("--keys", nargs="*", help="only these copy keys")
    v = sub.add_parser("served")
    v.add_argument("--map", required=True)
    v.add_argument("--cache", required=True)
    v.add_argument("--out", required=True, help="private folder for the new pages and the words that change")
    v.add_argument("--index", action="store_true", help="record the new pages in the capture index, opinions.csv and redacted.csv")
    args = parser.parse_args()
    {"merge": merge, "check": check, "file": file, "served": served}[args.command](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
