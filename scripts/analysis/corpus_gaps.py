"""Measure the corpus against what exists: the counts behind the corpus gap list.

Writes research/data-roadmap/2026-12-13-corpus-gaps/counts.json, plus two
lists of documents GovInfo holds that no source record cites:

- statutes-at-large-not-held.csv: Statutes at Large granules whose titles name
  Indians, tribes, pueblos, rancherias, Alaska Natives, Native Hawaiians or one
  of a few large nations, and whose granule no record links to.
- serial-set-not-held.csv: Serial Set and Congressional Documents packages with
  "Indian" in the title (place names such as Indian River left out) that no
  record carries in legislative.govinfo_package.

It also counts Federal Register issues before 1994 that mention "Indian
Affairs" (GovInfo holds those years as whole issues, not documents), bound and
daily Congressional Record sections that mention Indian tribes, hearings with
"Indian" in the title, and the source records by kind. Titles are a narrow
test: a document about one nation whose title does not say so is missed, and a
few false matches remain, so every count is a floor to be checked by hand.

Nothing in content/ is changed. Run from the repository root with the free
api.data.gov key in DATA_GOV_API_KEY:
    python3 scripts/analysis/corpus_gaps.py
Requires the packages in scripts/requirements.txt.
"""

import collections
import csv
import json
import os
import pathlib
import re
import sys
import urllib.request

import yaml

ROOT = pathlib.Path(".")
OUT = ROOT / "research/data-roadmap/2026-12-13-corpus-gaps"
SEARCH = "https://api.govinfo.gov/search?api_key="

STATUTE_QUERY = (
    "collection:STATUTE AND (title:Indian OR title:Indians OR title:tribe OR title:tribes OR title:Nation"
    ' OR title:reservation OR title:Pueblo OR title:Rancheria OR title:"Alaska Native" OR title:"Native Hawaiian")'
)
STATUTE_KEEP = re.compile(
    r"Indian|Indians|\btribes?\b|Pueblo|Rancheria|Alaska Native|Native Hawaiian|Cherokee|Choctaw|Chickasaw"
    r"|Seminole|Creek Nation|Navajo|Sioux|Osage|Menominee|Klamath",
    re.I,
)
PLACE_NAMES = re.compile(
    r"military reservation|naval reservation|forest reservation|West Indian|East Indian|British Indian"
    r"|Indian (River|Ocean|Peaks|Creek|Head|Bend|Lake|Harbor|Key|Hill|Island|Wells|Rock|Valley|Springs|Point|Trail|food|nuclear)",
    re.I,
)
SERIAL_SET_QUERIES = [
    "collection:SERIALSET AND publishdate:range(1900-01-01,2030-12-31) AND title:Indian",
    "collection:CDOC AND title:Indian",
]
COUNT_QUERIES = {
    "federal_register_issues_1936_1993": "collection:FR AND publishdate:range(1936-01-01,1993-12-31)",
    "federal_register_issues_1936_1993_indian_affairs": 'collection:FR AND publishdate:range(1936-01-01,1993-12-31) AND "Indian Affairs"',
    "bound_congressional_record_sections_indian_tribe": 'collection:CRECB AND "Indian tribe"',
    "daily_congressional_record_sections_indian_tribes": 'collection:CREC AND "Indian tribes"',
    "hearings_indian_in_title": "collection:CHRG AND title:Indian",
    "hearings_indian_in_title_before_1995": "collection:CHRG AND publishdate:range(1900-01-01,1994-12-31) AND title:Indian",
    "accountability_office_reports_indian_tribal_in_title": '(collection:GAOREPORTS AND (title:Indian OR title:tribal OR title:tribes OR title:"Alaska Native"))',
}


def search(key, query, everything=True):
    """Every result of a GovInfo search (or only the count), following offsetMark."""
    results, mark = [], "*"
    while True:
        body = json.dumps({"query": query, "pageSize": 1000 if everything else 1, "offsetMark": mark}).encode()
        request = urllib.request.Request(SEARCH + key, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as response:
            page = json.load(response)
        if not everything:
            return page.get("count", 0), []
        results += page.get("results", [])
        if not page.get("results") or page.get("offsetMark") in (None, mark):
            return len(results), results
        mark = page["offsetMark"]


def held_identifiers():
    """GovInfo package and granule identifiers that source records already carry, and records by kind."""
    packages, granules, kinds = set(), set(), collections.Counter()
    for path in sorted((ROOT / "content/sources").glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        granules.update(re.findall(r"STATUTE-\d+-Pg[0-9A-Z]+(?:-\d+)?", text))
        record = yaml.load(text, Loader=yaml.CSafeLoader) or {}
        kinds[record.get("kind", "")] += 1
        package = (record.get("legislative") or {}).get("govinfo_package")
        if package:
            packages.add(package)
    return packages, granules, kinds


def write(name, header, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def main():
    key = os.environ.get("DATA_GOV_API_KEY")
    if not key:
        sys.exit("Set DATA_GOV_API_KEY (the free api.data.gov key) first.")
    OUT.mkdir(parents=True, exist_ok=True)
    packages, granules, kinds = held_identifiers()
    counts = {"source_records_by_kind": dict(kinds.most_common())}

    _, statutes = search(key, STATUTE_QUERY)
    statutes = [r for r in statutes if STATUTE_KEEP.search(r["title"]) and not PLACE_NAMES.search(r["title"])]
    missing = sorted((r for r in statutes if r["granuleId"] not in granules), key=lambda r: (r.get("dateIssued", ""), r["granuleId"]))
    counts["statutes_at_large_titled"] = len(statutes)
    counts["statutes_at_large_not_held"] = len(missing)
    write("statutes-at-large-not-held.csv", ["granule", "date_issued", "title"], [[r["granuleId"], r.get("dateIssued", ""), r["title"]] for r in missing])

    found = {}
    for query in SERIAL_SET_QUERIES:
        for result in search(key, query)[1]:
            found[result["packageId"]] = result
    missing = sorted(
        (r for r in found.values() if r["packageId"] not in packages and not PLACE_NAMES.search(r["title"])),
        key=lambda r: (r.get("dateIssued", ""), r["packageId"]),
    )
    counts["serial_set_titled_not_held"] = len(missing)
    counts["serial_set_titled_not_held_before_1900"] = sum(r.get("dateIssued", "") < "1900" for r in missing)
    write("serial-set-not-held.csv", ["package", "date_issued", "title"], [[r["packageId"], r.get("dateIssued", ""), r["title"]] for r in missing])

    for name, query in COUNT_QUERIES.items():
        counts[name] = search(key, query, everything=False)[0]
    (OUT / "counts.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
