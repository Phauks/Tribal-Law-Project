#!/usr/bin/env python3
"""Put what reading each treaty found into the records and the nation profiles.

On December 23, 2026, AI readers read the whole text of the treaties and agreements the project holds and wrote
down when each was signed and which nations were parties (research/treaty-readings/2026-12-23-readings.jsonl).

This does four things:

- A record dated by its year alone gets the full date, when the reader found one day of that same year.
- Three records get a note where the title and the text disagree, and two of them the day they were signed.
- A nation profile loses a treaty whose text shows that the nation's people were not a party (NOT_A_PARTY). Each
  removal goes into research/jurisdiction/corrections.json, for scripts/jurisdiction/correct_facts.py.
- A nation profile gains a treaty that names it, or the band it is today, as a party (A_PARTY). These go into the batch
  research/jurisdiction/treaty-readings.json, for scripts/jurisdiction/apply.py.

The readings disagree with other links too. Those rest on which nations descend from a historic one, which the
treaties do not settle, so they stay in the readings for a person to decide. Running this twice changes nothing.

    python3 scripts/law/apply_treaty_readings.py
    python3 scripts/jurisdiction/correct_facts.py
    python3 scripts/jurisdiction/apply.py research/jurisdiction/treaty-readings.json
"""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
READINGS = ROOT / "research/treaty-readings/2026-12-23-readings.jsonl"
CORRECTIONS = ROOT / "research/jurisdiction/corrections.json"
BATCH = ROOT / "research/jurisdiction/treaty-readings.json"
READER = "An AI reader who read the whole treaty on Dec. 23, 2026"

NOT_A_PARTY = {
    ("treaty-with-the-blackfeet-sioux-1865", "blackfeet-tribe-of-the-blackfeet-indian-reservation-of-montana"):
        'The party is the "Blackfeet band of Dakota or Sioux Indians", a Lakota band, not the Blackfeet Tribe of Montana.',
    ("treaty-with-the-sioux-brule-oglala-miniconjou-yanktonai-hunkpapa-blackfeet-cuthead-two-kettle-sans-arcs-and-santee-and-arapaho-1868",
     "blackfeet-tribe-of-the-blackfeet-indian-reservation-of-montana"):
        'The party is the "Blackfeet band of Sioux", a Lakota band, not the Blackfeet Tribe of Montana.',
    ("treaty-with-the-delawares-1804", "miami-tribe-of-oklahoma"):
        "Article 4 names the Miami only as having acknowledged the Delaware title in 1803. No Miami signed.",
    ("treaty-with-the-delawares-1804", "peoria-tribe-of-indians-of-oklahoma"):
        "Article 5 names the Piankashaw only as refusing to recognize the Delaware title. None signed.",
    ("treaty-with-the-wea-1809", "miami-tribe-of-oklahoma"):
        "The convention is with the Wea alone. The Miami and Eel River are named only as parties to the treaty of Sept. 30, 1809.",
    ("treaty-with-the-kickapoo-1809", "peoria-tribe-of-indians-of-oklahoma"):
        "The treaty is with the Kickapoo alone. No Wea signed.",
    ("treaty-with-the-seneca-tonawanda-band-1857", "seneca-nation-of-indians"):
        "The delegates acted for the Tonawanda Band alone, and the money and land are for that band.",
    ("treaty-with-the-oneida-1838", "oneida-indian-nation"):
        "The parties are the First Christian and Orchard parties of the Oneida living at Green Bay, today the Oneida Nation in Wisconsin.",
}

# Records whose title or year follows a later act or a printed heading: the year to replace, the day signed and a note.
SIGNED_EARLIER = {
    "agreement-with-the-sac-and-fox-1891": (1891, "1890-06-12", "The agreement was signed on June 12, 1890. The title's 1891 is the year of the act of Feb. 13, 1891, that ratified it."),
    "treaty-with-sweeden-and-norway": (1855, "1852-07-01", "The treaty was signed on July 1, 1852. The title's 1855 is the year the King ratified it."),
}

NOTES = {
    "treaty-with-the-cherokee-western-creek-and-osage-1831": "The title names the Cherokee, but the text is between the Western Creek Nation and the bands of the Osage Nation and never names the Cherokee.",
}

A_PARTY = {
    ("treaty-with-the-menominee-1832", "stockbridge-munsee-community"): "Stockbridges and Munsees",
    ("treaty-with-the-menominee-1832", "brothertown-indians-of-wisconsin"): "Brothertowns",
    ("treaty-with-the-comanche-etc-1835", "the-muscogee-nation"): "Muscogee nation",
    ("treaty-with-the-chippewa-1854", "bois-forte-band"): "Bois Forte Band",
    ("treaty-with-the-seneca-mixed-seneca-and-shawnee-quapaw-etc-1867", "wyandotte-nation"): "Certain Wyandottes",
    ("treaty-with-the-wyandot-etc-1795", "wyandotte-nation"): "Wyandots",
    ("treaty-with-the-wyandot-etc-1817", "shawnee-tribe"): "Shawanese at Wapaghkonetta and on Hog Creek",
    ("treaty-with-the-wyandot-etc-1817", "eastern-shawnee-tribe-of-oklahoma"): "Shawanese at Lewistown",
    ("treaty-with-the-new-york-indians-1838", "tuscarora-nation"): "Tuscaroras",
    ("treaty-with-the-blackfeet-sioux-1865", "cheyenne-river-sioux-tribe-of-the-cheyenne-river-reservation"): "Blackfeet band of Dakota or Sioux Indians",
    ("treaty-with-the-blackfeet-sioux-1865", "standing-rock-sioux-tribe-of-north-and-south-dakota"): "Blackfeet band of Dakota or Sioux Indians",
}

# What names a band as part of a nation today, where the treaty's own words don't.
BAND_TODAY = {
    ("treaty-with-the-blackfeet-sioux-1865", "cheyenne-river-sioux-tribe-of-the-cheyenne-river-reservation"):
        "The Tribe's own history page names the Siha Sapa (Blackfeet) among its bands (cheyenneriversioux-history).",
    ("treaty-with-the-blackfeet-sioux-1865", "standing-rock-sioux-tribe-of-north-and-south-dakota"):
        "Reginald Bird Horse of the Black Hills Sioux Nation Treaty Council told the Senate in 1986 that the Sihasapa (Blackfeet) reside on the Standing Rock Reservation (senate-hearing-99-844, p. 228).",
}


def profile(nation: str) -> dict:
    return yaml.load((ROOT / "content/tribes" / nation[0] / f"{nation}.yaml").read_text(encoding="utf-8"), Loader=yaml.CSafeLoader)


def treaty_key(fact: dict) -> str:
    return re.sub(r"-\d+[a-z]?$", "", fact["kappler"]["link"].rsplit("/", 1)[1])


def add_dates(readings: dict[str, dict]) -> int:
    changed = 0
    for key, reading in readings.items():
        signed = str(reading.get("signed") or "")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", signed):
            continue
        day = datetime.date.fromisoformat(signed)
        path = ROOT / "content/sources" / key[0] / f"{key}.yaml"
        text = path.read_text(encoding="utf-8")
        year_only = re.compile(rf"(\n  issued:\n    date-parts:\n    - - {day.year}\n)(?!      - )")
        new, count = year_only.subn(rf"\g<1>      - {day.month}\n      - {day.day}\n", text)
        if count:
            path.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def add_notes() -> int:
    changed = 0
    for key in [*SIGNED_EARLIER, *NOTES]:
        path = ROOT / "content/sources" / key[0] / f"{key}.yaml"
        text = path.read_text(encoding="utf-8")
        year, signed, note = SIGNED_EARLIER.get(key) or (None, None, NOTES.get(key))
        if note.replace("'", "''") in text:
            continue
        if signed:
            day = datetime.date.fromisoformat(signed)
            text = text.replace(f"\n  issued:\n    date-parts:\n    - - {year}\n", f"\n  issued:\n    date-parts:\n    - - {day.year}\n      - {day.month}\n      - {day.day}\n", 1)
        text, count = re.subn(r"(?m)^(notes: '.*)'$", lambda m: f"{m.group(1)} {note.replace(chr(39), chr(39) * 2)}'", text)
        assert count == 1, key
        path.write_text(text, encoding="utf-8")
        changed += 1
    return changed


def removals() -> list[dict]:
    found = []
    for (key, nation), reason in NOT_A_PARTY.items():
        for fact in profile(nation).get("treaties") or []:
            if treaty_key(fact) == key:
                found.append({"profiles": [nation], "key": "treaties", "before": fact, "after": None, "reason": f"{READER} found that this nation was not a party. {reason}"})
    return found


def additions(readings: dict[str, dict], corrections: list[dict]) -> list[dict]:
    # A treaty taken off the only profile that listed it keeps its citation in the correction.
    facts = {treaty_key(entry["before"]): entry["before"] for entry in corrections if entry["key"] == "treaties" and "kappler" in (entry["before"] or {})}
    for path in sorted((ROOT / "content/tribes").glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        if "\ntreaties:\n" in text:
            for fact in yaml.load(text, Loader=yaml.CSafeLoader)["treaties"]:
                facts[treaty_key(fact)] = fact
    result = []
    for (key, nation), named_as in A_PARTY.items():
        party = next(p for p in readings[key]["parties"] if nation in p["ids"])
        shared = {name: value for name, value in facts[key].items() if name not in ("signatory", "confidence", "verification", "note")}
        after = {}
        for name, value in shared.items():
            if name == "source":
                after["signatory"] = named_as
            after[name] = value
            if name == "source":
                after["confidence"] = "medium"
                after["verification"] = "inferred"
        after["note"] = f"{READER} matched this party to the nation. {party.get('note') or ''}".strip() + f" {BAND_TODAY.get((key, nation), '')}".rstrip() + " No person has checked the match."
        result.append({"profile": nation, "key": "treaties", "fact": after})
    return result


def main() -> None:
    readings = {}
    for line in READINGS.read_text(encoding="utf-8").splitlines():
        reading = json.loads(line)
        readings[reading["key"]] = reading
    print(f"{add_dates(readings)} records given a full date")
    print(f"{add_notes()} records given a note")
    corrections = json.loads(CORRECTIONS.read_text(encoding="utf-8"))
    new = [entry for entry in removals() if entry not in corrections]
    if new:
        CORRECTIONS.write_text(json.dumps(corrections + new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(new)} removals added to {CORRECTIONS.relative_to(ROOT)}")
    batch = json.loads(BATCH.read_text(encoding="utf-8")) if BATCH.exists() else {"session": "2026-12-23-records-against-sources", "facts": [], "searches": []}
    known = {(treaty_key(entry["fact"]), entry["profile"]) for entry in batch["facts"]}
    added = [entry for entry in additions(readings, corrections + new) if (treaty_key(entry["fact"]), entry["profile"]) not in known]
    if added:
        batch["facts"] += added
        BATCH.write_text(json.dumps(batch, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(added)} additions written to {BATCH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
