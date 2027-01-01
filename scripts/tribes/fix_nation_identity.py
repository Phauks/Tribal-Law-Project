#!/usr/bin/env python3
"""Correct the identity facts of nation profiles after the December 2026 check against their sources.

Every correction below was read in the source it names. The groups are:

- official names that lost a part when the federal list was imported (the import
  dropped every parenthesis, so "The Muscogee (Creek) Nation" became
  "The Muscogee Nation"); scripts/tribes/federal_facts.py now keeps them;
- Alaska place names imported with the table's own remarks inside the name;
- enrollment figures of 0, which in the housing table mean "not reported";
- offices and enrollment of the six Minnesota Chippewa bands and the two
  Passamaquoddy reservations, which have their own rows in the sources.

Usage: python3 scripts/tribes/fix_nation_identity.py [--check]
Running it twice changes nothing the second time. With --check it only counts.
"""

import argparse
import sys

sys.path.insert(0, "scripts/tribes")
from profile_edits import Profile  # noqa: E402

LIST = "bia-recognized-entities-2026"
DIRECTORY = "bia-tribal-leaders-directory-2026"
HOUSING = "hud-indian-housing-block-grant-fy2025-final-allocation"
PLACE_NAMES = "alaska-dcra-native-place-names"
CHECKED = "2026-12-23"

# nation: (name exactly as the 2026 list prints it, words to drop from the recognition note)
OFFICIAL_NAMES = {
    "the-muscogee-nation": ("The Muscogee (Creek) Nation", "Creek"),
    "wichita-and-affiliated-tribes": (
        "Wichita and Affiliated Tribes (Wichita, Keechi, Waco, & Tawakonie), Oklahoma",
        "Wichita, Keechi, Waco, & Tawakonie"),
    "shingle-springs-band-of-miwok-indians-shingle-springs-rancheria": (
        "Shingle Springs Band of Miwok Indians, Shingle Springs Rancheria (Verona Tract), California",
        "Verona Tract"),
    "wampanoag-tribe-of-gay-head": ("Wampanoag Tribe of Gay Head (Aquinnah)", "Aquinnah"),
    "algaaciq-native-village": ("Algaaciq Native Village (St. Mary's)", "St. Mary's"),
    "chilkat-indian-village": ("Chilkat Indian Village (Klukwan)", "Klukwan"),
    "chilkoot-indian-association": ("Chilkoot Indian Association (Haines)", "Haines"),
    "chinik-eskimo-community": ("Chinik Eskimo Community (Golovin)", "Golovin"),
    "native-village-of-chuathbaluk": (
        "Native Village of Chuathbaluk (Russian Mission, Kuskokwim)", "Russian Mission, Kuskokwim"),
    "native-village-of-eyak": ("Native Village of Eyak (Cordova)", "Cordova"),
    "barona-group-of-capitan-grande-band-of-mission-indians": (
        "Barona Group of Capitan Grande Band of Mission Indians of the Barona Reservation, California", None),
    "viejas-baron-long-group-of-capitan-grande-band-of-mission-indians": (
        "Viejas (Baron Long) Group of Capitan Grande Band of Mission Indians of the Viejas Reservation, California",
        None),
    "chickahominy-indian-tribe-eastern-division": ("Chickahominy Indian Tribe\u2014Eastern Division", None),
    "fort-sill-chiricahua-warm-springs-apache-tribe": (
        "Fort Sill\u2014Chiricahua\u2014Warm Springs\u2014Apache Tribe", None),
}

# nation: (name as imported, names the table row gives, sentence to add to the note)
PLACE_NAME_ROWS = {
    "yakutat-tlingit-tribe": ("Yaakwdáat (Tlingit); xxx (Eyak)", ["Yaakwdáat"],
                              ("Tlingit [and Eyak]", "Tlingit"), ""),
    "chinik-eskimo-community": ("Cingik or Siŋik ;Yugtun (Yup'ik) or Inupiatun (Inupiaq)", ["Cingik", "Siŋik"], None,
                                " The row gives two names, Cingik (Yugtun) and Siŋik (Inupiatun)."),
    "chickaloon-native-village": ("Dena'ina= Nuk'din'itnu", ["Nuk'din'itnu"],
                                  ("Atnakenaege’ (Ahtna) / Dena'ina", "Dena'ina"), ""),
    "native-village-of-noatak": ("Nuataaq [the name of the river]Nunataaq = Mountain Tops", ["Nunataaq"], None,
                                 ' The row reads "Nuataaq [the name of the river]Nunataaq = Mountain Tops".'),
    "native-village-of-minto": ("Menhti Xwghotthit [Old Minto]", ["Menhti Xwghotthit"], None,
                                " The row adds that this is the name of Old Minto."),
    "village-of-dot-lake": ("Kelt’aaddh Menn’   [the actual lake]", ["Kelt’aaddh Menn’"], None,
                            " The row adds that this is the name of the lake itself."),
    "native-village-of-kobuk": ("Laugviik (formerly Isiŋnaq)", ["Laugviik"], None,
                                " The row adds that the place was formerly Isiŋnaq."),
    "holy-cross-tribe": ("Ingirraller; Deloy Chet", ["Ingirraller", "Deloy Chet"], None, ""),
    "hoonah-indian-association": ("Xunaa, Gaaw Yat’aḵ Aan", ["Xunaa", "Gaaw Yat’aḵ Aan"], None, ""),
    "levelock-village": ("Liivlek ~ Elivelek", ["Liivlek", "Elivelek"], None, ""),
    "nome-eskimo-community": ("Sitŋasuaq / Sitnasuaq", ["Sitŋasuaq", "Sitnasuaq"], None, ""),
    "native-village-of-selawik": ("Siiḷivik; Akuliġaq", ["Siiḷivik", "Akuliġaq"], None, ""),
    "native-village-of-shungnak": ("Isiŋnaq; Nuurviuraq", ["Isiŋnaq", "Nuurviuraq"], None, ""),
    "native-village-of-unalakleet": ("Uŋalaqłiit; Ungalaqliit", ["Uŋalaqłiit", "Ungalaqliit"], None, ""),
    "village-of-anaktuvuk-pass": ("Naqsraq; Anaqtuuvak", ["Naqsraq", "Anaqtuuvak"], None, ""),
    "eklutna-native-village": ("Idlughet/Eydlughet", ["Idlughet", "Eydlughet"], None, ""),
    # The table types the Aleut letter x-circumflex as x followed by a loose circumflex.
    "agdaagux-tribe-of-king-cove": ("Agdaaĝuxˆ", ["Agdaaĝux\u0302"], None, ""),
    "native-village-of-atka": ("Atxˆaxˆ", ["Atx\u0302ax\u0302"], None, ""),
    "native-village-of-belkofski": ("Taxtamaxˆ", ["Taxtamax\u0302"], None, ""),
    "native-village-of-nikolski": ("Chalukaxˆ", ["Chalukax\u0302"], None, ""),
    "native-village-of-unga": ("Uĝnaasaqaxˆ", ["Uĝnaasaqax\u0302"], None, ""),
    "qawalangin-tribe-of-unalaska": ("Iluuluxˆ", ["Iluulux\u0302"], None, ""),
    "asacarsarmiut-tribe": ("Asaacaryaraq / Asaucaryaraq", ["Asaacaryaraq", "Asaucaryaraq"], None, ""),
}

# Alternates that repeat the official name or name no one nation ("the Tribes").
NOT_ANOTHER_NAME = {
    "confederated-salish-and-kootenai-tribes-of-the-flathead-reservation": {"name": "the Tribes"},
    "burt-lake-band-of-ottawa-and-chippewa-indians": {"name": "Burt Lake Band of Ottawa and Chippewa Indians, Inc."},
    "four-winds-cherokee-tribe": {"name": "Four Winds Cherokee"},
    "grand-caillou-dulac-band-of-biloxi-chitimacha-choctaw": {
        "name": "Grand Caillou/Dulac Band of Biloxi Chitimacha Choctaw"},
    "lower-muscogee-creek-tribe": {"name": "Lower Muskogee Creek Tribe"},
    "pointe-au-chien-indian-tribe": {"name": "Pointe-au Chien-Indian Tribe"},
}

ZERO_ENROLLMENT = [
    "onondaga-nation", "tuscarora-nation", "tonawanda-band-of-seneca", "koi-nation-of-northern-california",
]

ENROLLMENT_NOTE = (
    "Enrollment figure used in the FY 2025 Indian Housing Block Grant formula (as reported to HUD), "
    "not a count published by the nation.")
# nation: rows as (office section, row name, PDF page, enrollment, words added to the note)
ENROLLMENT_ROWS = {
    "bois-forte-band": [("Chicago", "Bois Forte Band, Minnesota Chippewa Tribe", 4, 2988, "")],
    "fond-du-lac-band": [("Chicago", "Fond Du Lac Band, Minnesota Chippewa Tribe", 4, 3902, "")],
    "grand-portage-band": [("Chicago", "Grand Portage Band, Minnesota Chippewa Tribe", 4, 1107, "")],
    "leech-lake-band": [("Chicago", "Leech Lake Band, Minnesota Chippewa Tribe", 4, 8937, "")],
    "mille-lacs-band": [("Chicago", "Mille Lacs Band, Minnesota Chippewa Tribe", 4, 3800, "")],
    "white-earth-band": [("Chicago", "White Earth Band, Minnesota Chippewa Tribe", 5, 19506, "")],
    "passamaquoddy-tribe": [
        ("Chicago", "Passamaquoddy Tribe", 5, 1364,
         " The table has two rows for the nation; this one is Indian Township (the nation's own count for that "
         "reservation is the same number)."),
        ("Chicago", "Pleasant Point", 5, 2014, " The table has two rows for the nation; this one is Pleasant Point (Sipayik)."),
    ],
    "mowa-band-of-choctaw-indians": [("Chicago", "MOWA Band of Choctaw Indians", 4, 7699, "")],
    "haliwa-saponi-indian-tribe": [("Chicago", "Haliwa-Saponi Indian Tribe", 4, 3719, "")],
    "coharie-tribe-of-north-carolina": [("Chicago", "Coharie Tribe", 4, 1600, "")],
    "waccamaw-siouan-tribe-of-north-carolina": [("Chicago", "Waccamaw Siouan Tribe", 5, 1450, "")],
}

BAND = "Minnesota Chippewa Tribe, Minnesota ({})"
# nation: list of (directory row, label, office state, {kind: value})
DIRECTORY_OFFICES = {
    "bois-forte-band": [(BAND.format("Bois Forte Band (Nett Lake)"), "Tribal government office", "MN", {
        "physical-address": "5344 Lakeshore Drive, Nett Lake, MN 55772",
        "mailing-address": "5344 Lakeshore Drive, Nett Lake, MN 55772",
        "phone": "(218) 757-3261", "fax": "(218) 757-3607"})],
    "fond-du-lac-band": [(BAND.format("Fond du Lac Band"), "Tribal government office", "MN", {
        "physical-address": "Fond du Lac Center 1720 Big Lake Road, Cloquet, MN 55720",
        "mailing-address": "1720 Big Lake Road, Cloquet, MN 55720",
        "phone": "(218) 879-4593", "fax": "(218) 879-4146"})],
    "grand-portage-band": [(BAND.format("Grand Portage Band"), "Tribal government office", "MN", {
        "physical-address": "83 Steven Road, Grand Portage, MN 55605",
        "mailing-address": "P.O. Box 428, Grand Portage, MN 55605",
        "phone": "(218) 475-2277", "fax": "(218) 475-2284"})],
    "leech-lake-band": [(BAND.format("Leech Lake Band"), "Tribal government office", "MN", {
        "physical-address": "190 Sailstar Drive NW, Cass Lake, MN 56633",
        "mailing-address": "190 Sailstar Drive, Cass Lake, MN 56633",
        "phone": "(218) 335-8200", "fax": "(218) 335-3611"})],
    "mille-lacs-band": [(BAND.format("Mille Lacs Band"), "Tribal government office", "MN", {
        "physical-address": "43408 Oodena Drive, Onamia, MN 56359",
        "mailing-address": "43408 Oodena Drive, Onamia, MN 56359",
        "phone": "(320) 532-4181", "fax": "(320) 532-5800"})],
    "white-earth-band": [(BAND.format("White Earth Band"), "Tribal government office", "MN", {
        "physical-address": "35500 Eagle View Road, Ogema, MN 56591",
        "mailing-address": "P.O. Box 418 (Hwy 224), White Earth, MN 56591",
        "phone": "(218) 983-3285", "fax": "(218) 983-3641"})],
    "passamaquoddy-tribe": [
        ("Passamaquoddy Tribe - Indian Township", "Indian Township tribal office", "ME", {
            "physical-address": "Tribal Office 8 Kennebsis, Princeton, ME 04668",
            "mailing-address": "P.O. Box 301, Princeton, ME 04668",
            "phone": "(207) 796-2301", "fax": "(207) 796-2420"}),
        ("Passamaquoddy Tribe - Pleasant Point", "Pleasant Point (Sipayik) tribal office", "ME", {
            "physical-address": "22 Bayview Dr, Perry, ME 04667",
            "mailing-address": "P.O. Box 343, Perry, ME 04667",
            "phone": "(207) 853-2600", "fax": "(207) 853-6039"}),
    ],
    "pribilof-islands-aleut-communities-of-st-paul-and-st-george-islands": [
        ("Aleut Community of St. Paul Island (See Pribilof Islands Aleut Communities of St. Paul & St. George "
         "Islands)", "St. Paul Island tribal office", "AK", {
             "physical-address": "2050 Venia Minor Road, St. Paul Island, AK 99660",
             "mailing-address": "P.O. Box 86, St. Paul Island, AK 99660",
             "phone": "907-615-5300", "fax": "907-546-3254"}),
        ("St. George Island (See Pribilof Islands Aleut Communities of St. Paul & St. George Islands)",
         "St. George Island tribal office", "AK", {
             "mailing-address": "P.O. Box 940, St. George Island, AK 99591",
             "phone": "(907) 859-2205/2206", "fax": "(907) 859-2242"}),
    ],
}


def directory_fact(kind, value, label, row):
    return {"kind": kind, "value": value, "label": label, "source": DIRECTORY, "confidence": "high",
            "verification": "bulk-import", "as_of": CHECKED, "locator": row}


def official_names(profile, nation):
    name, dropped = OFFICIAL_NAMES[nation]
    profile.set_text("names.official", name)
    if dropped:
        for fact in profile.find("recognition", {"source": LIST}):
            if fact[2].get("note") == f"The notice adds in parentheses: {dropped}.":
                profile.set("recognition", {"source": LIST}, note=None)


def place_names(profile, nation):
    imported, names, languages, remark = PLACE_NAME_ROWS[nation]
    if not profile.find("names.alternate", {"name": imported, "source": PLACE_NAMES}):
        return
    fact = profile.find("names.alternate", {"name": imported, "source": PLACE_NAMES})[0][2]
    note = fact["note"].replace(*languages) if languages else fact["note"]
    note = note + remark
    profile.set("names.alternate", {"name": imported, "source": PLACE_NAMES}, name=names[0], note=note)
    for name in names[1:]:
        profile.add("names.alternate", {**fact, "name": name, "note": note})


def enrollment(profile, nation):
    for office, row, page, count, words in ENROLLMENT_ROWS[nation]:
        profile.add("population", {
            "count": count, "kind": "citizens", "source": HOUSING, "confidence": "medium",
            "verification": "bulk-import", "as_of": "2025",
            "locator": f"HUD office section {office}, row '{row}', PDF page {page}, Enrollment column",
            "note": ENROLLMENT_NOTE + words})


def offices(profile, nation):
    for row, label, state, values in DIRECTORY_OFFICES[nation]:
        for kind, value in values.items():
            profile.add("contacts", directory_fact(kind, value, label, row))
        if not profile.find("states", {"state": state, "presence": "government-office"}):
            profile.add("states", {"state": state, "presence": "government-office", "source": DIRECTORY,
                                   "confidence": "high", "verification": "bulk-import", "as_of": CHECKED,
                                   "locator": row}, same=("state", "presence", "source"))


def names_that_say_nothing(profile, nation):
    profile.remove("names.alternate", NOT_ANOTHER_NAME[nation])


PAMUNKEY_NOTE = (
    "The notice of July 8, 2015 said the determination would take effect on October 6, 2015 unless "
    "reconsideration was requested. A request was filed and the Interior Board of Indian Appeals dismissed it on "
    "January 28, 2016 (62 IBIA 122); the Indian Health Service gives that day as the effective date of recognition "
    "(FR Doc. 2023-16275). The petition number and stage are from ofa-petitions-resolved.")


def other_corrections(profile, nation):
    if nation == "wampanoag-tribe-of-gay-head":
        profile.remove("names.alternate", {"name": "Wampanoag Tribe of Gay Head (Aquinnah)"})
    if nation == "yupiit-of-andreafski":
        # The table row holds a remark, not a name.
        profile.remove("names.alternate", {"name": "[Russian name]"})
    if nation in ZERO_ENROLLMENT:
        profile.remove("population", {"count": 0, "source": HOUSING})
    if nation == "shingle-springs-band-of-miwok-indians-shingle-springs-rancheria":
        profile.replace_text("recognition", {"earliest_record": "constitution"}, "legal_basis",
                             "Rancheria , California", "Rancheria, California")
    if nation == "pamunkey-indian-tribe":
        # The determination was to take effect on October 6, 2015 unless reconsideration was asked for.
        # It was, and the Board of Indian Appeals dismissed the request on January 28, 2016.
        profile.set("recognition", {"source": "federal-register-2015-16711"}, since="2016-01-28",
                    locator="80 Fed. Reg. 39144", note=PAMUNKEY_NOTE)
    if nation == "lime-village":
        profile.set("contacts", {"kind": "phone", "source": DIRECTORY}, value="(907) 717-3859", as_of=CHECKED)
        profile.add("contacts", directory_fact("physical-address", "1 Main Road, Lime Village, AK 99627-8999",
                                               "Tribal government office", "Lime Village"))
    if nation == "three-affiliated-tribes-of-the-fort-berthold-reservation":
        profile.set("contacts", {"kind": "phone", "source": DIRECTORY}, value="701-627-8118", as_of=CHECKED)
    if nation.endswith("-band") and nation in DIRECTORY_OFFICES:
        # The directory has a row for each band; the profiles said it listed only the Tribe.
        profile.set_text("federal_administration.verification", "bulk-import")
        profile.set_text("federal_administration.as_of", CHECKED)
        profile.set_text("federal_administration.locator", DIRECTORY_OFFICES[nation][0][0])
        profile.set_text("federal_administration.note", None)


OTHER = ["pamunkey-indian-tribe", "wampanoag-tribe-of-gay-head", "yupiit-of-andreafski", "lime-village",
         "shingle-springs-band-of-miwok-indians-shingle-springs-rancheria",
         "three-affiliated-tribes-of-the-fort-berthold-reservation",
         *ZERO_ENROLLMENT, *[nation for nation in DIRECTORY_OFFICES if nation.endswith("-band")]]

STEPS = [(OFFICIAL_NAMES, official_names), (PLACE_NAME_ROWS, place_names), (ENROLLMENT_ROWS, enrollment),
         (DIRECTORY_OFFICES, offices), (NOT_ANOTHER_NAME, names_that_say_nothing), (OTHER, other_corrections)]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    parser.add_argument("--check", action="store_true", help="count the changes without writing them")
    options = parser.parse_args()
    nations = sorted({nation for table, _ in STEPS for nation in table})
    changed = facts = 0
    for nation in nations:
        profile = Profile(nation)
        for table, step in STEPS:
            if nation in table:
                step(profile, nation)
        if profile.changes:
            changed += 1
            facts += profile.changes
            if not options.check:
                profile.save()
    print(f"{facts} changes in {changed} of {len(nations)} profiles")


if __name__ == "__main__":
    main()
