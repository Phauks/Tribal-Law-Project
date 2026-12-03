#!/usr/bin/env python3
"""Lists the areas on the 1978 map of land the Indian Claims Commission found each nation held, with the nations today.

The U.S. Geological Survey's map "Indian Land Areas Judicially Established, 1978" draws and numbers each area the Indian Claims Commission (and the Court of Claims) found a people held by aboriginal title. The National Park Service traced it (feature service Indian_Land_Areas_Judicially_Established_1978, layer 5); each shape carries the map's area number (CATNUM) and the people or peoples it names (Affiliatio). Both are works of the United States government. The shapes are drawn from the homelands map tiles (site/tools/build-historic-maps.mjs); this script writes their facts to site/geography/claims-commission-areas.json for the Indian Claims Commission Homelands page.

The map names peoples as the Commission did, not the nations of today. PEOPLES below gives, for each name the map uses, the nation records that descend from that people, matched by a Claude (AI assistant) from the names and each nation's history, not from a source that names the successors; every match is Unverified until checked. A people with no federally recognized successor, or one this table cannot match with confidence, has none, and the page says None Identified. NOTES gives a short line where a list would mislead.

Usage, from the repository root:
  python3 scripts/maps/claims_commission_areas.py
"""
from __future__ import annotations

import datetime
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LAYER = "https://services1.arcgis.com/fBc8EJBxQRMcHlei/ArcGIS/rest/services/Indian_Land_Areas_Judicially_Established_1978/FeatureServer/5"
OUTPUT = ROOT / "site" / "geography" / "claims-commission-areas.json"

POTAWATOMI = ["citizen-potawatomi-nation", "prairie-band-potawatomi-nation", "forest-county-potawatomi-community", "hannahville-indian-community", "pokagon-band-of-potawatomi-indians", "match-e-be-nash-she-wish-band-of-pottawatomi", "nottawaseppi-huron-band-of-the-potawatomi"]
OTTAWA = ["ottawa-tribe-of-oklahoma", "little-river-band-of-ottawa-indians", "little-traverse-bay-bands-of-odawa-indians", "grand-traverse-band-of-ottawa-and-chippewa-indians"]
CHIPPEWA_MICHIGAN = ["saginaw-chippewa-indian-tribe-of-michigan", "sault-ste-marie-tribe-of-chippewa-indians", "bay-mills-indian-community", "keweenaw-bay-indian-community", "lac-vieux-desert-band-of-lake-superior-chippewa-indians-of-michigan", "grand-traverse-band-of-ottawa-and-chippewa-indians"]
LAKE_SUPERIOR = ["bad-river-band-of-the-lake-superior-tribe-of-chippewa-indians-of-the-bad-river-reservation", "lac-courte-oreilles-band-of-lake-superior-chippewa-indians-of-wisconsin", "lac-du-flambeau-band-of-lake-superior-chippewa-indians-of-the-lac-du-flambeau-reservation-of-wisconsin", "red-cliff-band-of-lake-superior-chippewa-indians-of-wisconsin", "sokaogon-chippewa-community", "st-croix-chippewa-indians-of-wisconsin", "keweenaw-bay-indian-community", "lac-vieux-desert-band-of-lake-superior-chippewa-indians-of-michigan", "fond-du-lac-band", "grand-portage-band", "bois-forte-band"]
MISSISSIPPI_CHIPPEWA = ["mille-lacs-band", "white-earth-band", "leech-lake-band", "minnesota-chippewa-tribe"]
DAKOTA = ["santee-sioux-nation", "flandreau-santee-sioux-tribe-of-south-dakota", "lower-sioux-indian-community-in-the-state-of-minnesota", "upper-sioux-community", "prairie-island-indian-community-in-the-state-of-minnesota", "shakopee-mdewakanton-sioux-community-of-minnesota", "sisseton-wahpeton-oyate-of-the-lake-traverse-reservation", "spirit-lake-tribe"]
LAKOTA = ["oglala-sioux-tribe", "rosebud-sioux-tribe-of-the-rosebud-indian-reservation", "cheyenne-river-sioux-tribe-of-the-cheyenne-river-reservation", "standing-rock-sioux-tribe-of-north-and-south-dakota", "lower-brule-sioux-tribe-of-the-lower-brule-reservation", "crow-creek-sioux-tribe-of-the-crow-creek-reservation", "assiniboine-and-sioux-tribes-of-the-fort-peck-indian-reservation"]
PEORIA = ["peoria-tribe-of-indians-of-oklahoma"]
NORTHERN_PAIUTE = ["pyramid-lake-paiute-tribe-of-the-pyramid-lake-reservation", "walker-river-paiute-tribe-of-the-walker-river-reservation", "summit-lake-paiute-tribe-of-nevada", "fort-mcdermitt-paiute-and-shoshone-tribes-of-the-fort-mcdermitt-indian-reservation", "reno-sparks-indian-colony", "yerington-paiute-tribe-of-the-yerington-colony-and-campbell-ranch", "lovelock-paiute-tribe-of-the-lovelock-indian-colony", "winnemucca-indian-colony-of-nevada", "paiute-shoshone-tribe-of-the-fallon-reservation-and-colony", "burns-paiute-tribe", "fort-bidwell-indian-community-of-the-fort-bidwell-reservation-of-california", "cedarville-rancheria", "susanville-indian-rancheria", "bridgeport-indian-colony", "utu-utu-gwaitu-paiute-tribe-of-the-benton-paiute-reservation", "bishop-paiute-tribe", "big-pine-paiute-tribe-of-the-owens-valley", "lone-pine-paiute-shoshone-tribe", "fort-independence-indian-community-of-paiute-indians-of-the-fort-independence-reservation"]
SOUTHERN_PAIUTE = ["kaibab-band-of-paiute-indians-of-the-kaibab-indian-reservation", "moapa-band-of-paiute-indians-of-the-moapa-river-indian-reservation", "las-vegas-tribe-of-paiute-indians-of-the-las-vegas-indian-colony", "paiute-indian-tribe-of-utah", "san-juan-southern-paiute-tribe-of-arizona"]
WESTERN_SHOSHONE = ["te-moak-tribe-of-western-shoshone-indians-of-nevada", "duckwater-shoshone-tribe", "ely-shoshone-tribe-of-nevada", "yomba-shoshone-tribe-of-the-yomba-reservation", "timbisha-shoshone-tribe"]
COLVILLE = ["confederated-tribes-of-the-colville-reservation"]
TULALIP = ["tulalip-tribes-of-washington"]

PEOPLES: dict[str, list[str]] = {
    "Acoma": ["pueblo-of-acoma"],
    "Arikara": ["three-affiliated-tribes-of-the-fort-berthold-reservation"],
    "Assiniboine": ["assiniboine-and-sioux-tribes-of-the-fort-peck-indian-reservation", "fort-belknap-indian-community-of-the-fort-belknap-reservation-of-montana"],
    "Blackfeet & Gros Ventre": ["blackfeet-tribe-of-the-blackfeet-indian-reservation-of-montana", "fort-belknap-indian-community-of-the-fort-belknap-reservation-of-montana"],
    "Bois Forte Band": ["bois-forte-band"],
    "Caddo": ["caddo-nation-of-oklahoma"],
    "Cayuse": ["confederated-tribes-of-the-umatilla-indian-reservation"],
    "Chemehuevi": ["chemehuevi-indian-tribe-of-the-chemehuevi-reservation", "colorado-river-indian-tribes-of-the-colorado-river-indian-reservation"],
    "Cherokee": ["cherokee-nation", "eastern-band-of-cherokee-indians", "united-keetoowah-band-of-cherokee-indians-in-oklahoma"],
    "Chetco": ["confederated-tribes-of-siletz-indians-of-oregon"],
    "Cheyenne & Arapaho": ["cheyenne-and-arapaho-tribes", "northern-cheyenne-tribe-of-the-northern-cheyenne-indian-reservation", "northern-arapaho-tribe-of-the-wind-river-reservation"],
    "Chinook": [],
    "Chippewa": CHIPPEWA_MICHIGAN,
    "Chiricahua Apache": ["fort-sill-chiricahua-warm-springs-apache-tribe", "mescalero-apache-tribe-of-the-mescalero-reservation"],
    "Clatsop": [],
    "Coeur D'Alene": ["coeur-dalene-tribe"],
    "Colville": COLVILLE,
    "Comanche & Apache": ["comanche-nation", "apache-tribe-of-oklahoma"],
    "Coquille": ["coquille-indian-tribe"],
    "Cowlitz": ["cowlitz-indian-tribe"],
    "Creek": ["the-muscogee-nation", "poarch-band-of-creek-indians"],
    "Crow": ["crow-tribe-of-montana"],
    "Delaware": ["delaware-nation", "delaware-tribe-of-indians"],
    "Duwamish": ["muckleshoot-indian-tribe", "suquamish-indian-tribe-of-the-port-madison-reservation"],
    "Eastern or Mississippi Sioux": DAKOTA,
    "Eel River": ["miami-tribe-of-oklahoma"],
    "Flathead": ["confederated-salish-and-kootenai-tribes-of-the-flathead-reservation"],
    "Goshute": ["confederated-tribes-of-the-goshute-reservation", "skull-valley-band-of-goshute-indians-of-utah"],
    "Grand River Band": ["little-river-band-of-ottawa-indians"],
    "Havasupai": ["havasupai-tribe-of-the-havasupai-reservation"],
    "Hidatsa": ["three-affiliated-tribes-of-the-fort-berthold-reservation"],
    "Hopi": ["hopi-tribe-of-arizona"],
    "Hualapai": ["hualapai-indian-tribe-of-the-hualapai-indian-reservation"],
    "Indians of California": [],
    "Iowa": ["iowa-tribe-of-oklahoma", "iowa-tribe-of-kansas-and-nebraska"],
    "Jemez": ["pueblo-of-jemez"],
    "Jicarilla Apache": ["jicarilla-apache-nation"],
    "Kalispel": ["kalispel-indian-community-of-the-kalispel-reservation"],
    "Kaskaskia": PEORIA,
    "Kickapoo": ["kickapoo-tribe-of-oklahoma", "kickapoo-tribe-of-indians-of-the-kickapoo-reservation-in-kansas", "kickapoo-traditional-tribe-of-texas"],
    "Kikiallus": ["swinomish-indian-tribal-community"],
    "Kiowa": ["kiowa-tribe"],
    "Klamath": ["klamath-tribes"],
    "Kootenai": ["kootenai-tribe-of-idaho", "confederated-salish-and-kootenai-tribes-of-the-flathead-reservation"],
    "Laguna": ["pueblo-of-laguna"],
    "Lake Superior Bands": LAKE_SUPERIOR,
    "Lake Tribe": COLVILLE,
    "Lemhi": ["shoshone-bannock-tribes-of-the-fort-hall-reservation"],
    "Lipan Apache": ["mescalero-apache-tribe-of-the-mescalero-reservation"],
    "Lower Chehalis": ["confederated-tribes-of-the-chehalis-reservation", "shoalwater-bay-indian-tribe-of-the-shoalwater-bay-indian-reservation"],
    "Lower Skagit": ["swinomish-indian-tribal-community"],
    "Lummi": ["lummi-tribe-of-the-lummi-reservation"],
    "Makah": ["makah-indian-tribe-of-the-makah-indian-reservation"],
    "Mandan": ["three-affiliated-tribes-of-the-fort-berthold-reservation"],
    "Medawakanton Band": ["shakopee-mdewakanton-sioux-community-of-minnesota", "prairie-island-indian-community-in-the-state-of-minnesota", "lower-sioux-indian-community-in-the-state-of-minnesota", "santee-sioux-nation"],
    "Mescalero Apache": ["mescalero-apache-tribe-of-the-mescalero-reservation"],
    "Methow": COLVILLE,
    "Miami": ["miami-tribe-of-oklahoma"],
    "Mississippi Bands": MISSISSIPPI_CHIPPEWA,
    "Modoc": ["klamath-tribes", "modoc-nation"],
    "Mohave": ["fort-mojave-indian-tribe", "colorado-river-indian-tribes-of-the-colorado-river-indian-reservation"],
    "Muckleshoot": ["muckleshoot-indian-tribe"],
    "Nambe": ["pueblo-of-nambe"],
    "Navajo": ["navajo-nation"],
    "Nez Perce": ["nez-perce-tribe", "confederated-tribes-of-the-colville-reservation"],
    "Nisqually": ["nisqually-indian-tribe"],
    "Nooksack": ["nooksack-indian-tribe"],
    "Northern Arapaho": ["northern-arapaho-tribe-of-the-wind-river-reservation"],
    "Northern Cheyenne": ["northern-cheyenne-tribe-of-the-northern-cheyenne-indian-reservation"],
    "Northern Paiute": NORTHERN_PAIUTE,
    "Okanogan": COLVILLE,
    "Omaha": ["omaha-tribe-of-nebraska"],
    "Osage": ["the-osage-nation"],
    "Otoe & Missouria": ["otoe-missouria-tribe-of-indians"],
    "Ottawa": OTTAWA,
    "Palus": COLVILLE + ["confederated-tribes-and-bands-of-the-yakama-nation"],
    "Papago": ["tohono-oodham-nation-of-arizona"],
    "Pawnee": ["pawnee-nation-of-oklahoma"],
    "Pembina Band": ["turtle-mountain-band-of-chippewa-indians-of-north-dakota", "little-shell-tribe-of-chippewa-indians-of-montana"],
    "Piankeshaw": PEORIA,
    "Pillager & Lake Winnibigoshish Bands": ["leech-lake-band"],
    "Pillager Band": ["leech-lake-band"],
    "Pima-Maricopa": ["gila-river-indian-community-of-the-gila-river-indian-reservation", "salt-river-pima-maricopa-indian-community-of-the-salt-river-reservation"],
    "Pitt River": ["pit-river-tribe"],
    "Ponca": ["ponca-tribe-of-indians-of-oklahoma", "ponca-tribe-of-nebraska"],
    "Potawatomi": POTAWATOMI,
    "Puyallup": ["puyallup-tribe-of-the-puyallup-reservation"],
    "Quapaw": ["quapaw-nation"],
    "Quechan": ["quechan-tribe-of-the-fort-yuma-indian-reservation"],
    "Quileute": ["quileute-tribe-of-the-quileute-reservation"],
    "Quinaielt": ["quinault-indian-nation"],
    "Red Lake Band": ["red-lake-band-of-chippewa-indians"],
    "S'Klallam": ["jamestown-sklallam-tribe", "port-gamble-sklallam-tribe", "lower-elwha-tribal-community"],
    "Sac & Fox": ["sac-and-fox-nation", "sac-and-fox-tribe-of-the-mississippi-in-iowa", "sac-and-fox-nation-of-missouri-in-kansas-and-nebraska"],
    "Saginaw Chippewa": ["saginaw-chippewa-indian-tribe-of-michigan"],
    "Samish": ["samish-indian-nation"],
    "San Ildefonso": ["pueblo-of-san-ildefonso"],
    "Sanpoil-Nespelem": COLVILLE,
    "Santa Ana": ["pueblo-of-santa-ana"],
    "Santa Clara": ["pueblo-of-santa-clara"],
    "Santo Domingo": ["santo-domingo-pueblo"],
    "Sault Ste. Marie Band": ["sault-ste-marie-tribe-of-chippewa-indians", "bay-mills-indian-community"],
    "Seminole": ["the-seminole-nation-of-oklahoma", "seminole-tribe-of-florida"],
    "Seneca": ["seneca-nation-of-indians", "tonawanda-band-of-seneca", "seneca-cayuga-nation"],
    "Shawnee": ["shawnee-tribe", "absentee-shawnee-tribe-of-indians-of-oklahoma", "eastern-shawnee-tribe-of-oklahoma"],
    "Shoshone": ["eastern-shoshone-tribe-of-the-wind-river-reservation", "shoshone-bannock-tribes-of-the-fort-hall-reservation", "northwestern-band-of-the-shoshone-nation"],
    "Sioux (Dahcotah) Nation": LAKOTA + DAKOTA,
    "Sisseton": ["sisseton-wahpeton-oyate-of-the-lake-traverse-reservation"],
    "Sisseton & Wahpeton": ["sisseton-wahpeton-oyate-of-the-lake-traverse-reservation", "spirit-lake-tribe"],
    "Skokomish": ["skokomish-indian-tribe"],
    "Skykomish": TULALIP,
    "Snake": [],
    "Snohomish": TULALIP,
    "Snoqualmie": ["snoqualmie-indian-tribe", "tulalip-tribes-of-washington"],
    "Southern Paiute": SOUTHERN_PAIUTE,
    "Spokane": ["spokane-tribe-of-the-spokane-reservation"],
    "Squaxin": ["squaxin-island-tribe-of-the-squaxin-island-reservation"],
    "Steilacoom": [],
    "Stillaguamish": ["stillaguamish-tribe-of-indians-of-washington"],
    "Suquamish": ["suquamish-indian-tribe-of-the-port-madison-reservation"],
    "Swinomish": ["swinomish-indian-tribal-community"],
    "Taos": ["pueblo-of-taos"],
    "Teton & Yanktonai": LAKOTA + ["standing-rock-sioux-tribe-of-north-and-south-dakota"],
    "Tillamook": ["confederated-tribes-of-siletz-indians-of-oregon", "confederated-tribes-of-the-grand-ronde-community-of-oregon"],
    "Tonto Apache": ["tonto-apache-tribe-of-arizona", "yavapai-apache-nation-of-the-camp-verde-indian-reservation", "san-carlos-apache-tribe-of-the-san-carlos-reservation"],
    "Too-too-to-ney": ["confederated-tribes-of-siletz-indians-of-oregon"],
    "Uintah Ute": ["ute-indian-tribe-of-the-uintah-and-ouray-reservation"],
    "Umatilla": ["confederated-tribes-of-the-umatilla-indian-reservation"],
    "Upper Chehalis": ["confederated-tribes-of-the-chehalis-reservation"],
    "Upper Pend D'Oreille": ["confederated-salish-and-kootenai-tribes-of-the-flathead-reservation"],
    "Upper Skagit": ["upper-skagit-indian-tribe"],
    "Walla Walla": ["confederated-tribes-of-the-umatilla-indian-reservation"],
    "Warm Springs": ["confederated-tribes-of-the-warm-springs-reservation-of-oregon"],
    "Washoe": ["washoe-tribe-of-nevada-and-california"],
    "Wea": PEORIA,
    "Western Apache": ["white-mountain-apache-tribe-of-the-fort-apache-reservation", "san-carlos-apache-tribe-of-the-san-carlos-reservation", "tonto-apache-tribe-of-arizona", "yavapai-apache-nation-of-the-camp-verde-indian-reservation"],
    "Western Shoshone": WESTERN_SHOSHONE,
    "Winnebago": ["ho-chunk-nation-of-wisconsin", "winnebago-tribe-of-nebraska"],
    "Wyandot": ["wyandotte-nation"],
    "Yakima": ["confederated-tribes-and-bands-of-the-yakama-nation"],
    "Yankton": ["yankton-sioux-tribe-of-south-dakota"],
    "Yavapai": ["fort-mcdowell-yavapai-nation", "yavapai-prescott-indian-tribe", "yavapai-apache-nation-of-the-camp-verde-indian-reservation"],
    "Zia": ["pueblo-of-zia"],
}

# A line in place of a list where a list would mislead.
NOTES = {
    "Indians of California": "The claim was brought for all the Native peoples of California",
}

# How the 1978 map's names read on the page, where the traced file split or shortened them.
SHOWN = {"Sault Ste; Marie Band": "Sault Ste. Marie Band"}

# The traced file leaves area 89 unnamed and writes "Upper Pend D'Oreille 89" on area 88's shapes; on the 1978 map area 89 is the Upper Pend d'Oreille's.
NAMED = {89: "Upper Pend D'Oreille"}


def fetch_rows() -> list[dict]:
    """Each traced shape's area number and names, with the box around it in degrees (the page's search goes to an area by it)."""
    query = urllib.parse.urlencode({"where": "1=1", "outFields": "CATNUM,Affiliatio", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 3, "resultRecordCount": 2000, "f": "json"})
    with urllib.request.urlopen(f"{LAYER}/query?{query}", timeout=120) as response:
        body = json.load(response)
    rows = []
    for feature in body["features"]:
        points = [point for ring in (feature.get("geometry") or {}).get("rings", []) for point in ring]
        box = [min(x for x, _ in points), min(y for _, y in points), max(x for x, _ in points), max(y for _, y in points)] if points else None
        rows.append({**feature["attributes"], "box": box})
    return rows


def main() -> int:
    known = {}
    for path in (ROOT / "content" / "tribes").glob("*/*.yaml"):
        record = yaml.safe_load(path.read_text())
        known[record["id"]] = record
    missing = sorted({nation for nations in PEOPLES.values() for nation in nations if nation not in known})
    if missing:
        print("No nation record for:", ", ".join(missing), file=sys.stderr)
        return 1
    areas: dict[int, set[str]] = {}
    boxes: dict[int, list[float]] = {}
    for row in fetch_rows():
        named = (row.get("Affiliatio") or "").strip()
        number = int(row["CATNUM"])
        areas.setdefault(number, set()).add(SHOWN.get(named, named))
        if row["box"]:
            old = boxes.get(number)
            boxes[number] = [round(value, 3) for value in (row["box"] if old is None else [min(old[0], row["box"][0]), min(old[1], row["box"][1]), max(old[2], row["box"][2]), max(old[3], row["box"][3])])]
    unmatched = set()
    out = []
    for number in sorted(areas):
        named = sorted(name for name in areas[number] if name) or ([NAMED[number]] if number in NAMED else [])
        peoples = []
        for name in named:
            for people in name.split(";"):
                people = re.sub(r"\s+\d+$", "", people.strip())
                if people and people not in peoples:
                    peoples.append(people)
        nations: list[str] = []
        notes = []
        for people in peoples:
            key = next((candidate for candidate in PEOPLES if candidate.lower() == people.lower() or SHOWN.get(candidate, "").lower() == people.lower()), None)
            if key is None:
                unmatched.add(people)
                continue
            nations += [nation for nation in PEOPLES[key] if nation not in nations]
            if key in NOTES:
                notes.append(NOTES[key])
        out.append({"area": number, "named": "; ".join(peoples), "nations": nations, **({"note": "; ".join(notes)} if notes else {}), **({"bounds": boxes[number]} if number in boxes else {})})
    if unmatched:
        print("Names not in PEOPLES:", ", ".join(sorted(unmatched)), file=sys.stderr)
        return 1
    OUTPUT.write_text(
        json.dumps(
            {
                "description": "The areas on the U.S. Geological Survey's 1978 map Indian Land Areas Judicially Established, as the National Park Service traced it: the map's area number, the people or peoples it names, the box around it (west, south, east, north, in degrees), and the nation records that descend from them. Written by scripts/maps/claims_commission_areas.py; the nations were matched by a Claude (AI assistant) from the names and are Unverified.",
                "source": LAYER,
                "retrieved": datetime.date.today().isoformat(),
                "areas": out,
            },
            indent="\t",
            ensure_ascii=False,
        )
        + "\n"
    )
    print(f"{len(out)} areas, {sum(1 for area in out if area['nations'])} with nations today")
    return 0


if __name__ == "__main__":
    sys.exit(main())
