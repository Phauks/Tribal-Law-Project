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
- A nation profile also gains a treaty when two things agree: the reading matches the nation to a party, and the
  successor list of the Oklahoma State University Tribal Treaties Database names it
  (research/raw/2026-11-23/treaty-successor-lists.json). A match the reader was less sure of goes in at low confidence,
  and DOUBTED holds the matches the reader's own words speak against.
- Two profiles that gave the wrong party for the Treaty of Point Elliott now say how the nation was covered (REWORDED).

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
TREATIES = ROOT / "research/raw/2026-11-23/treaties.json"
SUCCESSORS = ROOT / "research/raw/2026-11-23/treaty-successor-lists.json"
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
    ("treaty-with-the-piankashaw-1815", "miami-tribe-of-oklahoma"):
        "The only party is the Piankashaw, whose people joined the Confederated Peoria in the treaty of May 30, 1854, today the Peoria Tribe of Indians of Oklahoma.",
}

POINT_ELLIOTT = "treaty-with-the-dwamish-suquamish-etc-1855"

# Links whose treaty is right and whose stated party is wrong: the party and the note that replace them.
REWORDED = {
    (POINT_ELLIOTT, "nooksack-indian-tribe"): (
        "Lummi and other tribes",
        "The treaty doesn't name the Nooksack. A federal court found that the United States meant to include them and that its secretary "
        "counted 256 Nooksack at the treaty camp, and the court upheld their fishing rights under article 5 (united-states-v-washington-1978-w-d-wash, 459 F. Supp. 1020, findings 261 to 263 "
        "and conclusion 52). In 1955 the Indian Claims Commission decided, on a claim for land, that the Nooksack were not a party "
        "(nooksack-tribe-of-indians-v-united-states-3-ind-cl-comm-492). The Noo-wha-ha named in the treaty were another people, of the Skagit and Samish country.",
    ),
    (POINT_ELLIOTT, "samish-indian-nation"): (
        "Lummi and other tribes",
        "The treaty doesn't name the Samish. In 1979 a federal court found that the Samish of 1855 were a party: they were assigned to the Lummi signer "
        "Chow-its-hoot, who signed for the Lummi and the other northern bands (united-states-v-washington-1979, 476 F. Supp. 1101, finding 22). The same court "
        "found that the Samish organization before it did not descend from a signatory tribe (finding 29). The Sam-ahmish named in the treaty are the Sammamish, another people.",
    ),
}

# The same mistake in the Nooksack profile's earliest record of recognition.
RECOGNITION_NOTE = (
    "The treaty names the Noo-wha-ah; the nation's profile links it to the treaty by name, and the link has not yet been checked against a second source.",
    "The treaty doesn't name the Nooksack; a federal court found that the United States meant to include them (united-states-v-washington-1978-w-d-wash, 459 F. Supp. 1020, finding 261).",
)

# Matches the successor list supports and the reading speaks against, with what the reader saw.
DOUBTED = {
    ("treaty-with-the-shawnee-etc-1832", "delaware-nation"): "The text doesn't name the bands that went to Texas and Anadarko.",
    ("treaty-with-the-kickapoo-1819-aug-30", "kickapoo-traditional-tribe-of-texas"): "The party is the Kickapoo of the Vermilion, a separate band that mainly joined the Kickapoo Tribe in Kansas.",
    ("treaty-with-the-kickapoo-of-the-vermilion-1820", "kickapoo-traditional-tribe-of-texas"): "The party is the Kickapoo of the Vermilion, a separate band that mainly joined the Kickapoo Tribe in Kansas.",
    ("treaty-with-the-new-york-indians-1838", "onondaga-nation"): "One man signed for Onondagas living on the Seneca reservations. The people at Onondaga did not sign.",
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


def rewordings() -> list[dict]:
    found = []
    for (key, nation), (signatory, note) in REWORDED.items():
        for fact in profile(nation).get("treaties") or []:
            if treaty_key(fact) == key and fact["signatory"] != signatory:
                after = {**fact, "signatory": signatory, "note": f"{note} No person has checked this."}
                found.append({"profiles": [nation], "key": "treaties", "before": fact, "after": after, "reason": f"{READER} found that the treaty names neither the Nooksack nor the Samish. Court opinions say how each was covered."})
    named, covered = RECOGNITION_NOTE
    for fact in profile("nooksack-indian-tribe").get("recognition") or []:
        if named in (fact.get("note") or ""):
            found.append({"profiles": ["nooksack-indian-tribe"], "key": "recognition", "before": fact, "after": {**fact, "note": fact["note"].replace(named, covered)}, "reason": f"{READER} found that the treaty doesn't name the Nooksack."})
    return found


def address(fact: dict) -> str:
    return fact["kappler"]["link"].rsplit("/", 1)[1]


def supported_by_list(readings: dict[str, dict]) -> list[dict]:
    """Parties the reading and the database's successor list both match to a nation whose profile lacks the treaty."""
    successors = json.loads(SUCCESSORS.read_text(encoding="utf-8"))["treaties"]
    treaties = {treaty["treaty_key"]: treaty for treaty in json.loads(TREATIES.read_text(encoding="utf-8"))["treaties"]}
    listed: dict[str, set[str]] = {}
    result = []
    for key, reading in readings.items():
        path = ROOT / "content/sources" / key[0] / f"{key}.yaml"
        match = re.search(r"treaties\.okstate\.edu/treaties/([a-z0-9-]+)", path.read_text(encoding="utf-8")) if path.exists() else None
        if not match or match[1] not in successors:
            continue
        treaty = treaties[match[1]]
        for nation in successors[match[1]].get("successor_roster_ids") or []:
            parties = [party for party in reading["parties"] if nation in party["ids"] and party["confidence"] in ("high", "medium")]
            if not parties or (key, nation) in DOUBTED or (key, nation) in A_PARTY or (key, nation) in NOT_A_PARTY:
                continue
            if nation not in listed:
                listed[nation] = {address(fact) for fact in profile(nation).get("treaties") or []}
            if treaty["treaty_key"] in listed[nation]:
                continue
            sure = any(party["confidence"] == "high" for party in parties)
            notes = " ".join(dict.fromkeys(re.sub(r"\s*\((?:this is )?general knowledge(?:, not in the text)?\)|; this is general knowledge, not in the text|\s*General knowledge\.", "", party["note"]).strip() for party in parties if party.get("note")))
            header = f'; Kappler header "{treaty["kappler_header"]}"' if treaty.get("kappler_header") else ""
            result.append({"profile": nation, "key": "treaties", "fact": {
                "title": treaty["title"], "signed": treaty["date_signed"], "statutes_at_large": treaty["statutes_at_large"],
                "kappler": {"volume": treaty["kappler_volume"], "page": treaty["kappler_page"], "link": treaty["osu_url"]},
                "signatory": "; ".join(dict.fromkeys(party["named_as"] for party in parties)),
                "source": "kappler-indian-affairs-laws-and-treaties-vol-2-1904",
                "confidence": "medium" if sure else "low", "verification": "inferred",
                "locator": f"p. {treaty['kappler_page']} ({treaty['title']}{header})",
                "note": " ".join(filter(None, [f"{READER} matched this party to the nation, and the successor list of the Oklahoma State University Tribal Treaties Database names the nation. The database no longer displays the list while it reviews it.", notes, "No person has checked the match."])),
            }})
    return result


def main() -> None:
    readings = {}
    for line in READINGS.read_text(encoding="utf-8").splitlines():
        reading = json.loads(line)
        readings[reading["key"]] = reading
    print(f"{add_dates(readings)} records given a full date")
    print(f"{add_notes()} records given a note")
    corrections = json.loads(CORRECTIONS.read_text(encoding="utf-8"))
    new = [entry for entry in removals() + rewordings() if entry not in corrections]
    if new:
        CORRECTIONS.write_text(json.dumps(corrections + new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(new)} corrections added to {CORRECTIONS.relative_to(ROOT)}")
    batch = json.loads(BATCH.read_text(encoding="utf-8")) if BATCH.exists() else {"session": "2026-12-23-records-against-sources", "facts": [], "searches": []}
    known = {(address(entry["fact"]), entry["profile"]) for entry in batch["facts"]}
    added = [entry for entry in additions(readings, corrections + new) + supported_by_list(readings) if (address(entry["fact"]), entry["profile"]) not in known]
    if added:
        batch["facts"] += added
        BATCH.write_text(json.dumps(batch, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(added)} additions written to {BATCH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
