"""List the rulemaking dockets of the federal Indian agencies on Regulations.gov, and the comments whose titles name a Native nation.

Usage: rule_comment_listing.py list --private DIR [--agencies BIA,NIGC,IHS]

`list` asks the Regulations.gov API (v4, with DATA_GOV_API_KEY) for every docket of each agency and for the title of every comment on them. It writes research/acquisition/rule-comments/dockets.csv (docket, title, kind, number of comments, number whose titles name a nation, link). The comments that name a nation go to --private/rule-comments-by-nations.csv, a folder outside the repository: a nation's comment is its own writing, so the project links to it only after a person decides. Titles that name anyone else are counted and not written anywhere. No comment's text or attachment is fetched: the attachment host refuses scripts.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "research" / "acquisition" / "rule-comments"
API = "https://api.regulations.gov/v4/"
SITE = "https://www.regulations.gov/"
DOCKET_FIELDS = ["docket", "agency", "kind", "title", "modified", "comments", "comments_naming_nations", "url"]
COMMENT_FIELDS = ["comment", "docket", "agency", "posted", "title", "url"]
NATION = re.compile(r"\b(tribes?|tribal|nation|band of|pueblo|rancheria|indian (?:community|reservation|council|association)|native village|inter-?tribal)\b", re.I)
# The agencies' own names and document titles also hold the words above.
NOT_A_NATION = re.compile(r"national indian gaming|indian health service|bureau of indian affairs|indian child welfare|\bnationwide\b", re.I)


def ask(path: str, query: dict) -> dict:
    request = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(query)}", headers={"X-Api-Key": os.environ["DATA_GOV_API_KEY"], "User-Agent": "TribalLawProject/1.0 (research archive)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500 or attempt == 3:
                raise
            time.sleep(20 * (attempt + 1))
    raise AssertionError("unreachable")


def every(path: str, query: dict, sort: str) -> list[dict]:
    """All rows of a listing. The API stops at 20 pages of 250, so a longer listing goes on from the last row's date."""
    found: dict[str, dict] = {}
    after = None
    while True:
        extra = {"filter[lastModifiedDate][ge]": after} if after else {}
        for page in range(1, 21):
            answer = ask(path, query | extra | {"page[size]": 250, "page[number]": page, "sort": sort})
            for row in answer["data"]:
                found[row["id"]] = row
            if not answer["meta"]["hasNextPage"]:
                return list(found.values())
        newest = max(row["attributes"]["lastModifiedDate"] for row in answer["data"])
        following = newest.replace("T", " ").rstrip("Z")
        if following == after:
            raise SystemExit(f"{path}: more than 5,000 rows changed at {newest}")
        after = following


def docket_of(comment: str) -> str:
    return comment.rsplit("-", 1)[0]


def write(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def listing(args) -> None:
    dockets, named = [], []
    for agency in args.agencies.split(","):
        comments = every("comments", {"filter[agencyId]": agency}, "lastModifiedDate")
        total = Counter(docket_of(row["id"]) for row in comments)
        nations = [row for row in comments if NATION.search(NOT_A_NATION.sub("", row["attributes"]["title"] or ""))]
        by_nations = Counter(docket_of(row["id"]) for row in nations)
        named += [{"comment": row["id"], "docket": docket_of(row["id"]), "agency": agency, "posted": (row["attributes"]["postedDate"] or "")[:10], "title": row["attributes"]["title"], "url": f"{SITE}comment/{row['id']}"} for row in nations]
        for row in every("dockets", {"filter[agencyId]": agency}, "docketId"):
            attributes = row["attributes"]
            dockets.append({"docket": row["id"], "agency": agency, "kind": attributes["docketType"], "title": attributes["title"], "modified": attributes["lastModifiedDate"][:10],
                            "comments": total[row["id"]], "comments_naming_nations": by_nations[row["id"]], "url": f"{SITE}docket/{row['id']}"})
        print(f"{agency}: {len(comments)} comments, {len(nations)} whose titles name a nation", file=sys.stderr)
    write(FOLDER / "dockets.csv", DOCKET_FIELDS, sorted(dockets, key=lambda row: row["docket"]))
    write(args.private / "rule-comments-by-nations.csv", COMMENT_FIELDS, sorted(named, key=lambda row: row["comment"]))
    print(f"{len(dockets)} dockets, {len(named)} comments whose titles name a nation")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["list"])
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--agencies", default="BIA,NIGC,IHS")
    listing(parser.parse_args())


if __name__ == "__main__":
    main()
