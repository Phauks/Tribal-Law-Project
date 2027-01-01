#!/usr/bin/env python3
"""Find the Native nations a court's opinion concerns, from its caption and its whole text.

The first scripts read only the caption, so a prosecution of "United States v. Smith" for a crime on the Crow
Reservation linked no nation, and some 18,000 lower court cases named none. This reads the opinion itself:

* research/nation-names/names-in-opinions.csv gives the words opinions use for each nation of today ("Devils Lake
  Sioux Tribe" for the Spirit Lake Tribe), and, where nations share a name, the state whose courts settle which one
  is meant. A name with no such rule that several nations share is left alone.
* Names of other cases ("Santa Clara Pueblo v. Martinez, 436 U.S. 49") are set aside before counting: a case that
  cites Santa Clara Pueblo is not about Santa Clara Pueblo. A nation those case names hold must be named far more
  often in the opinion's own words to count, because opinions go on to call the case "Santa Clara Pueblo".
* A nation the caption names is a party. A nation the opinion names near its start, at least twice, at least half as
  often as the nation it names most, and at least once in every 10,000 characters, is a subject. One named only
  through an agency ("Pawnee Agency"), which serves several nations, is left alone.

Tested on December 24, 2026 on 60 of the cases it matched, drawn at random and read whole by an AI reader that did not
see the matches: 59 had every nation right (61 of the 62 nations linked), and the reader found 6 more. On the 160 cases
the rules were chosen with, 95% were right and it found 61% of the nations the reader found: it misses many on purpose
rather than guess. Everything it adds says a script matched it, and the site shows it as Unverified.

    python3 scripts/caselaw/nations_in_opinions.py match     read every case that names no nation; write the matches
    python3 scripts/caselaw/nations_in_opinions.py apply [--skip KEYS.txt]    put the matches into the records

`match` needs the source library (scripts/library/library.py fetch).
"""
from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import sys
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "library"))

ROOT = Path(__file__).resolve().parents[2]
NAMES = ROOT / "research/nation-names/names-in-opinions.csv"
MATCHES = ROOT / "research/nation-names/2026-12-24-matches.csv"
CHECKED = "2026-12-24"
# Folders of the bucket that hold briefs, transcripts and licensed prints, not the opinion.
NOT_OPINIONS = ("supreme-court-briefs", "supreme-court-transcripts", "solicitor-general-briefs", "westlaw")
FIRST_CHOICE = ["caselaw-access-project", "federal-court-opinions", "state-court-opinions", "court-decisions", "cited-pages", "govinfo"]
KINDS = (r"(?:(?:'s)? ?(?:Indian |Tribal |Sioux |Apache |Chippewa |Paiute )*(?:Tribes?|Tribal|Nations?|Bands?|Indians?|Reservations?|Pueblos?|Community|"
         r"Rancheria|Colony|Agency|Council|Allot\w+|Allottees?|Lands?|Treaty|Freedmen|Reserve|tribes?|tribal|nations?|bands?|reservations?|pueblos?|indians?|allot\w+|agency|chiefs?|people|treaty)\b)")
# " v. Smith, 123 F.3d 456": the end of another case's name, with its citation.
CITED = re.compile(r"[^;()\[\]]{2,130}?,\s*(?:No\. ?[\w-]+|\d+\s+[A-Z][\w.' ]{0,18}?\s?(?:_+|\d+))")
# Where the name before " v. " starts: after the last sentence end, bracket, semicolon or signal word.
STARTS = re.compile(r".*(?:[;:()\[\]\"]|[a-z]{2}\. |\b(?:[Ss]ee|[Cc]f\.|[Cc]iting|[Qq]uoting|also|[Ii]n|[Uu]nder|[Aa]ccord|[Uu]nlike|[Ll]ike|e\.g\.),? )", re.S)
IN_RE = re.compile(r"\b(?:In re|Ex parte|Matter of) [A-Z][^;()\[\]]{1,90}?,\s*\d+\s+[A-Z][\w. ']{0,16}\s\d+")
PLACED = re.compile(r"(?:within|on|upon|inside|near|of|from|in) (?:the )?(?:exterior |external |outer )?(?:boundaries of |limits of |confines of )?(?:the )?$|"
                    r"(?:enrolled|registered|full-blood(?:ed)?|recognized|tribal)? ?(?:members?|citizens?|allottees?|descendants?|Indians?|chiefs?) (?:of|in|with) (?:the )?$", re.I)


def state_of(record: dict) -> str:
    """The state whose law or land the court sits over, from the court's name ("D. Mont." and "Supreme Court of Montana": MT)."""
    from_states = {j.get("state") for j in record.get("jurisdictions") or [] if j.get("state")}
    if len(from_states) == 1:
        return from_states.pop()
    name = record["citation"].get("authority") or ""
    for state, code in sorted(STATE_CODES.items(), key=lambda item: -len(item[0])):
        if re.search(rf"\b{state}\b", name):
            return code
    if re.search(r"Indian Territory|Cherokee|Creek Nation", name):
        return "OK"
    return "DC" if re.search(r"District of Columbia|Court of (?:Federal )?Claims|Federal Circuit|Claims Court|Customs", name) else ""


STATE_CODES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
               "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY",
               "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
               "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
               "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
               "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
               "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY"}
STATE_WORDS = {code: name for name, code in STATE_CODES.items()}


def split_alternatives(names: str) -> list[str]:
    """The names between the bars that stand outside parentheses."""
    parts, depth, part = [], 0, ""
    for letter in names:
        depth += (letter == "(") - (letter == ")")
        if letter == "|" and not depth:
            parts.append(part)
            part = ""
        else:
            part += letter
    return parts + [part]


def literal(part: str) -> str:
    """The longest run of letters an alternative always needs ("Cheyenne River" for "Cheyenne River(?: Sioux)?~")."""
    bare = part
    while re.search(r"\([^()]*\)", bare):
        bare = re.sub(r"\([^()]*\)[?*]?", "\x01", bare)
    bare = re.sub(r"\[[^\]]*\][?*]?|\\.\??|~\??|\w\?|.\?", "\x01", bare)
    return max(re.findall(r"[A-Za-z' &]+", bare) or [""], key=len)


class Rule:
    def __init__(self, row: dict) -> None:
        words = row["names"].replace("\\,", ",").replace("~?", KINDS + "?").replace("~", KINDS)
        self.pattern = re.compile(rf"(?<![\w-])(?:{words})(?![\w])")
        # Plain letters every match must hold, one per alternative, so that most rules never run their pattern on a text.
        self.plain = [literal(part) for part in split_alternatives(row["names"])]
        self.nations = [part for part in row["nations"].split(";") if part]
        self.historical = row["historical"] == "yes"
        self.note = row["note"]
        self.when = dict(part.split("=", 1) for part in row["when"].split(" & ") if "=" in part) if row["when"] else {}


@lru_cache(maxsize=1)
def rules() -> list[Rule]:
    with NAMES.open(encoding="utf-8", newline="") as file:
        return [Rule(row) for row in csv.DictReader(line.replace("\\,", "\\\x00") for line in file)]


def own_and_cited(text: str) -> tuple[str, str]:
    """The opinion's own words, and the names of the other cases it cites, taken out of them."""
    text = re.sub(r"\s+", " ", text.replace("’", "'").replace("‘", "'"))
    text = re.sub(r"(?<=[a-z])- (?=[a-z])", "", text)
    own, cited, last = [], [], 0
    for match in re.finditer(r" v\. ", text):
        if match.start() < last:
            continue
        citation = CITED.match(text, match.end())
        if not citation:
            continue
        before = text[max(last, match.start() - 140):match.start()]
        start = STARTS.match(before)
        first = match.start() - len(before) + (start.end() if start else 0)
        own.append(text[last:first])
        cited.append(text[first:citation.end()])
        last = citation.end()
    own.append(text[last:])
    return IN_RE.sub(" ; ", " ; ".join(own)), " ; ".join(cited + IN_RE.findall(text))


def fits(rule: Rule, state: str, year: int, text: str) -> bool:
    when = rule.when
    if "state" in when:
        states = when["state"].split("|")
        if state:
            if state not in states and not (state == "DC" and "DC" in states):
                # A court of appeals or the Court of Claims hears cases from many states.
                return False
        else:
            counts = {code: len(re.findall(rf"\b{name}\b", text)) for code, name in STATE_WORDS.items()}
            best = max(counts, key=counts.get)
            if not counts[best] or best not in states:
                return False
    if "notstate" in when and state in when["notstate"].split("|"):
        return False
    if "before" in when and not (year and year < int(when["before"])):
        return False
    if "after" in when and not (year and year > int(when["after"])):
        return False
    return not ("notext" in when and re.search(when["notext"], text))


def mentions(text: str, state: str = "", year: int = 0) -> dict[str, dict]:
    """Every nation the text names: how often, how early, and whether the text places people or land there."""
    found: dict[str, dict] = {}
    taken = bytearray(len(text))
    for rule in rules():
        if not any(words in text for words in rule.plain):
            continue
        spans = [m for m in rule.pattern.finditer(text) if not taken[m.start()]]
        if not spans or not fits(rule, state, year, text):
            continue
        for match in spans:
            taken[match.start():match.end()] = b"\1" * (match.end() - match.start())
        for nation in rule.nations:
            entry = found.setdefault(nation, {"count": 0, "first": spans[0].start(), "placed": 0, "names": {}, "rule": rule})
            entry["count"] += len(spans)
            entry["first"] = min(entry["first"], spans[0].start())
            for match in spans:
                words = match.group(0).strip()
                entry["names"][words] = entry["names"].get(words, 0) + 1
                if PLACED.search(text[max(0, match.start() - 60):match.start()]):
                    entry["placed"] += 1
    return found


def concerned(caption: str, text: str, state: str = "", year: int = 0) -> list[dict]:
    """The nations the case concerns, those the caption names first."""
    own, cited = own_and_cited(text)
    found = mentions(own, state, year)
    in_caption = mentions(own_and_cited(caption)[0], state, year)
    in_cited = mentions(cited, state, year)
    most = max((entry["count"] for entry in found.values()), default=0)
    result = []
    for nation, entry in in_caption.items():
        # An agency serves several nations ("Superintendent, Pawnee Agency"), so its name alone does not say which one the case concerns.
        if all("Agency" in name for name in entry["names"]):
            continue
        result.append({"nation": nation, "role": "party", "count": found.get(nation, entry)["count"], **told(entry)})
    for nation, entry in sorted(found.items(), key=lambda item: -item[1]["count"]):
        if nation in in_caption:
            continue
        if nation in in_cited and not (entry["count"] >= 8 * in_cited[nation]["count"] and entry["placed"] >= 4):
            continue
        # Opinions tell whose land or people a case is about near their start; a nation first named later is mostly an example or a quotation.
        start = entry["first"] / max(1, len(own))
        if all("Agency" in name for name in entry["names"]) or not (start < 0.05 or (start < 0.2 and entry["placed"] and entry["count"] * 10_000 >= len(own))):
            continue
        only_one = len(found) == 1 and nation not in in_cited and (len(own) < 12_000 or (len(own) < 30_000 and entry["placed"]))
        if only_one or (entry["count"] >= 2 and entry["count"] >= most / 2 and entry["count"] * 10_000 >= len(own)):
            result.append({"nation": nation, "role": "subject", "count": entry["count"], **told(entry)})
    return result


def told(entry: dict) -> dict:
    return {"named_as": max(entry["names"], key=lambda name: (entry["names"][name], len(name))), "historical": entry["rule"].historical, "note": entry["rule"].note}


def opinion_text(library: sqlite3.Connection, key: str) -> str:
    documents = library.execute("SELECT d.document_id, d.key, d.characters FROM citing_records r JOIN documents d USING (document_id) WHERE r.record = ?", (key,)).fetchall()
    folders = [(document[0], document[1].split("/")[0], document[2] or 0) for document in documents]
    choices = sorted((FIRST_CHOICE.index(folder) if folder in FIRST_CHOICE else len(FIRST_CHOICE), -characters, number)
                     for number, folder, characters in folders if folder not in NOT_OPINIONS)
    if not choices:
        return ""
    return " ".join(text or "" for (text,) in library.execute("SELECT text FROM pages WHERE document_id = ? ORDER BY sequence", (choices[0][2],)))


def match_one(path: str) -> list[dict]:
    text = Path(path).read_text(encoding="utf-8")
    if not re.search(r"(?m)^  named: \[\]$", text):
        return []
    record = yaml.load(text, Loader=yaml.CSafeLoader)
    if (record.get("nations_in_case") or {}).get("named"):
        return []
    from library import library_file
    library = sqlite3.connect(f"file:{library_file()}?mode=ro", uri=True)
    opinion = opinion_text(library, record["key"])
    library.close()
    if not opinion or len(opinion) > 900_000:  # a bound volume, not one opinion
        return []
    parts = ((record["citation"].get("issued") or {}).get("date-parts") or [[0]])[0]
    caption = (record.get("caption") or {}).get("printed") or record["citation"]["title"]
    return [{"key": record["key"], **found} for found in concerned(caption, opinion, state_of(record), int(parts[0] or 0))]


FIELDS = ["key", "nation", "role", "named_as", "count", "historical", "note"]


def match() -> None:
    paths = [str(path) for path in sorted((ROOT / "content/sources").glob("*/*.yaml"))]
    read_in_full = set()
    for readings in (ROOT / "research/supreme-court-readings").glob("*.jsonl"):
        read_in_full |= set(re.findall(r'(?m)^\{"key": "([^"]+)"', readings.read_text(encoding="utf-8")))
    for readings in (ROOT / "research/interior-readings").glob("*-readings.jsonl"):
        read_in_full |= set(re.findall(r'(?m)^\{"key": "([^"]+)"', readings.read_text(encoding="utf-8")))
    paths = [path for path in paths if Path(path).stem not in read_in_full]
    with Pool(3) as pool:
        rows = [row for found in pool.imap(match_one, paths, chunksize=200) for row in found]
    with MATCHES.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows({**row, "historical": "yes" if row["historical"] else ""} for row in rows)
    print(f"{len(rows)} nations matched in {len({row['key'] for row in rows})} cases")


def quoted(text: str) -> str:
    return yaml.safe_dump(text, allow_unicode=True, width=10**9).strip().removesuffix("\n...").strip()


def apply(skip: set[str]) -> None:
    cases: dict[str, list[dict]] = {}
    with MATCHES.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            cases.setdefault(row["key"], []).append(row)
    changed = 0
    for key, rows in cases.items():
        path = ROOT / "content/sources" / (key[0] if key[0].isalpha() else "_other") / f"{key}.yaml"
        text = path.read_text(encoding="utf-8")
        if key in skip or not re.search(r"(?m)^nations_in_case:\n  checked: .*\n  named: \[\]\n", text) or re.search(r"(?m)^tribes:", text):
            continue
        entries = []
        for row in rows:
            times = {"1": "once", "2": "twice"}.get(row["count"], f"{row['count']} times")
            where = "caption" if row["role"] == "party" else "whole opinion"
            entries += [f"  - nation: {row['nation']}", f"    named_as: {quoted(row['named_as'])}", f"    role: {row['role']}"]
            entries += ["    historical: true"] if row["historical"] else []
            entries.append("    note: " + quoted(f"Matched by the script from the {where}, which names it {times}; not yet checked." if row["role"] == "subject"
                                                 else f"Matched by the script from the {where}; not yet checked."))
        text = re.sub(r"(?m)^nations_in_case:\n  checked: .*\n  named: \[\]\n",
                      lambda _: "tribes:\n" + "".join(f"- {row['nation']}\n" for row in rows) + f"nations_in_case:\n  checked: '{CHECKED}'\n  named:\n" + "\n".join(entries) + "\n", text, count=1)
        path.write_text(text, encoding="utf-8")
        changed += 1
    print(f"{changed} of {len(cases)} matched cases changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["match", "apply"])
    parser.add_argument("--skip", type=Path, help="a file of record keys to leave alone, one per line")
    arguments = parser.parse_args()
    if arguments.command == "match":
        match()
    else:
        apply(set(arguments.skip.read_text(encoding="utf-8").split()) if arguments.skip else set())


if __name__ == "__main__":
    main()
