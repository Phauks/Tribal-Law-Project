#!/usr/bin/env python3
"""Give web-page records the title of the page they cite.

Some web-page records carried a title that is not the page's: the title of another page of the same court (the
individual-courts script gave a court of appeals page the title of the trial court page it was found from), "Home
page" where the page has a title once its scripts run, a web address or a file name for a PDF, the nation's name for a
page of a village corporation, or words the review made up ("Alaska state courts: Superior Court"). Each title below
was read from the saved page itself (its title element, or a PDF's first page) on Dec. 23, 2026. A few pages are
titled only "Home"; those are described as the site's home page, the wording other records already use.

    python3 scripts/captures/fix_page_titles.py

It changes citation.title, the author of the village corporations' pages, and the note that said a page gave no title.
Running it again changes nothing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content" / "sources"
NO_TITLE_NOTE = "The page gave no title when it was read; 'Home page' stands in for one."

TITLES = {
    # A court of appeals or constitutional court page that carried the trial court page's title.
    "bay-mills-tribal-court-home": "Appellate Court - Bay Mills Tribal Court",
    "choctaw-nation-of-oklahoma-court-appeals-ok-appeals-court": "Choctaw Nation Constitutional Court | Oklahoma Constitutional Court",
    "choctaw-nation-of-oklahoma-ok-district-court-judicial-branch-2": "Choctaw Nation Oklahoma Court of Appeals | Choctaw OK Appeals Court",
    "confederated-salish-and-kootenai-tribes-tribal-court-2": "Appellate Court | Confederated Salish & Kootenai Tribes",
    "little-river-band-of-ottawa-indians-tribal-court-2": "Court of Appeals | Little River Band of Ottawa Indians",
    "northern-cheyenne-tribal-court-nctribalcourts-com-trial": "Appellate Court | Northern Cheyenne Tribal Court",
    "oneida-nation-trial-court": "Oneida Nation | Court of Appeals",
    "pueblo-of-isleta-isletapueblo-com-tribal-court-2": "Appellate Court - Isleta Pueblo",
    "rincon-band-of-luiseno-indians-2": "Rincon Court of Appeals – Rincon Band of Luiseno Indians",
    # "Home page" where the page has a title.
    "baymills-home-page": "Tribal Organization | Bay Mills Indian Community | Brimley",
    "bigsandyrancheria-home-page": "Big Sandy Rancheria home page",
    "clarkspointvillagecouncil-home-page": "Tribal | Clarks Point Village Council | Clark's Point",
    "coyotevalleytribe-home-page": "Coyote Valley Tribe | Preserving Pomo Culture & Community | Redwood Valley, CA",
    "hoonahindianassociation-home-page": "Hoonah Indian Association home page",
    "kniktribe-home-page": "Knik Tribe | Alaska's Mat-Su Valley",
    "ktik-nsn-home-page": "Kickapoo Tribe in Kansas home page",
    "patawomeckindiantribeofvirginia-home-page": "Patawomeck Indian Tribe of Virginia",
    "patawomeckindiantribeofvirginia-policies-terms-and-conditions": "Policies Terms and Conditions | Patawomeck",
    "piatribal-home-page": "Petersburg Indian Association",
    "summitlaketribe-home-page": "Home | Summit Lake Paiute Tribe",
    "tachi-yokut-nsn-home-page": "Home | Santa Rosa Rancheria | Tachi Yokut Tribe",
    "villageofiliamna-home-page": "Village of Iliamna | Non-Profit Tribal Office | Alaska",
    "wcatribe-home-page": "Wrangell Tribe | Wrangell Cooperative Association (WCA) | Wrangell",
    "klutikaah-home-page": "Native Village of Kluti Kaah home page",
    "pottervalleytribe-home-page": "Potter Valley Tribe – Providing for the health, safety, and welfare of our people",
    # Pages titled only "Home" or "index", or with the site's address.
    "alabama-coushatta-directory": "Alabama-Coushatta Tribe of Texas directory page",
    "cherokee-nation-judicial-branch-home": "Cherokee Nation Judicial Branch home page",
    "costanoanrumsen-home-page": "Costanoan Rumsen Carmel Tribe home page",
    "fsst-nsn-home-page": "Flandreau Santee Sioux Tribe home page",
    "ohlonecostanoanesselennation-home-page": "Ohlone Costanoan Esselen Nation home page",
    "ottawa-tribe-of-oklahoma-home": "Ottawa Tribe of Oklahoma home page",
    "paiutetribelovelock-home": "Lovelock Paiute Tribe home page",
    "ponca-tribe-of-indians-of-oklahoma-home": "Ponca Tribe of Indians of Oklahoma home page",
    "ute-mountain-ute-tribe-home": "Ute Mountain Ute Tribe home page",
    # A web address or a file name for a document's title.
    "fort-independence-indian-community-of-paiute-indians-of-the-fort-indep-website-wp-content-uploads-2020-10-october-general-council-meeting-i": "October 2020 General Council Meeting (calendar file)",
    "hopi-tribe-of-arizona-website-wp-content-uploads-2022-07-hopi-election-survey-2022-pdf": "Hopi Election Survey",
    "kiowa-tribe-website-sites-default-files-inline-files-kic-cy-0007-2025-kic-20cons": "Kiowa Indian Council Resolution No. KIC-CY-0007-2025, Amendment to Article XIV-Amendments, Section 2. Requirements for Passage",
    "navajo-nation-website-portals-0-press-20releases-2026-may-ohnir-nhlc-pdf": "Navajo-Hopi Land Commission receives update on OHNIR transition efforts, relocation progress, and grazing permit discussions",
    "occaneechi-band-of-the-saponi-nation-of-north-carolina-website-wp-content-uploads-2026-09-obsn-2026-elected-tribal-council": "2026 Tribal Council Election: Certified Candidates Elected",
    "pascua-yaqui-tribe-of-arizona-wp-content-uploads-2023-10-membership-st": "Membership Study, October 2023",
    "seneca-cayuga-nation-website-sites-default-files-townhall3presentationfeb32024-pdf": "Winter Town Hall, Presented by the Seneca-Cayuga Nation's (SCN) Constitution Advisory Committee (CAC)",
    "the-chickasaw-nation-reports-progress-reports-view-2024-2024": "The Chickasaw Nation 2024 Progress Report",
    "walker-river-paiute-tribe-of-the-walker-river-reservation-website-wp-content-uploads-boe-constitutionbylaws-resolutions-pdf": "The Constitution and Bylaws of the Walker River Paiute Tribe Board of Education",
    # The nation's name, or another heading, for the page's own title.
    "aki-kodiak-home-page": "Home | Akhiok-Kaguyak, Inc.",
    "salamatof-home-page": "Salamatof Native Association",
    "barona-nsn-home-page": "Barona Band of Mission Indians",
    "esselentribe-about": "Esselen Tribe of Monterey County | HOME",
    "puyalluptribe-nsn-directory-faqs": "Help & Directory | Puyallup Tribe",
    "indian-health-service-great-plains-cheyenne-river-service-unit": "Great Plains Area - Cheyenne River Health Center",
    "indian-health-service-phoenix-whiteriver-service-unit": "Phoenix Area - Whiteriver Indian Hospital",
    "census-2020-detailed-dhc-a-nhpi-story": "Chuukese and Papua New Guinean Populations Fastest Growing Pacific Islander Groups in 2020",
    "census-2020-island-areas-american-samoa-profile-release": "2020 Island Areas Censuses Data on Demographic, Social, Economic and Housing Characteristics Now Available for American Samoa",
    "census-2020-island-areas-cnmi-profile-release": "2020 Island Areas Censuses Data on Demographic, Social, Economic and Housing Characteristics Now Available for the Commonwealth of the Northern Mariana Islands",
    "census-2020-island-areas-guam-profile-release": "2020 Island Areas Censuses Data on Demographic, Social, Economic and Housing Characteristics Now Available for Guam",
    "census-aian-geography-definitions": "Definitions of the American Indian and Alaska Native Geographic Areas",
    "library-of-congress-presidents-chronological-list": "Chronological List of Presidents, First Spouses, and Vice Presidents of the United States",
    "mcconnell-valdes-2024-new-arbitration-act-puerto-rico": "Puerto Rico's New Arbitration Act",
    # The state courts' own directory pages. The seven a bot check blocked keep the words of the review.
    "state-trial-court-directory-ak": "Court Directory - Alaska Court System",
    "state-trial-court-directory-al": "Alabama Judicial System",
    "state-trial-court-directory-az": "AZ Courts",
    "state-trial-court-directory-ca": "Find my court | Judicial Branch of California",
    "state-trial-court-directory-co": "Trial Courts by County | Colorado Judicial Branch",
    "state-trial-court-directory-ct": "Judicial District Courts Staff - CT Judicial Branch",
    "state-trial-court-directory-fl": "Trial Courts - Circuit / Court Structure / Courts System - Florida Courts",
    "state-trial-court-directory-ia": "District Court | Iowa Judicial Branch",
    "state-trial-court-directory-id": "Idaho District Courts | Idaho Courts | Idaho Supreme Court",
    "state-trial-court-directory-in": "Indiana Judicial Branch: Local Courts",
    "state-trial-court-directory-la": "2025 Guide to Louisiana Courts",
    "state-trial-court-directory-me": "Superior Court: State of Maine Judicial Branch",
    "state-trial-court-directory-ms": "Circuit Courts - State of Mississippi Judiciary",
    "state-trial-court-directory-mt": "Montana District Courts",
    "state-trial-court-directory-nd": "North Dakota Court System - Court Locations",
    "state-trial-court-directory-ne": "District Court Contacts | Nebraska Judicial Branch",
    "state-trial-court-directory-or": "Oregon Judicial Department : Find a Court : Oregon State Courts : State of Oregon",
    "state-trial-court-directory-ri": "Superior Court",
    "state-trial-court-directory-sc": "Courthouse Search - South Carolina Judicial Branch",
    "state-trial-court-directory-sd": "Court Finder | SD Unified Judicial System",
    "state-trial-court-directory-tx": "TJB | About Texas Courts | Trial Courts",
    "state-trial-court-directory-va": "Circuit Court | Virginia Court System",
    "state-trial-court-directory-wa": "Washington State Courts - Court Directory",
    "state-trial-court-directory-wi": "Wisconsin Court System - Circuit courts",
    "state-trial-court-directory-wy": "District Courts - Wyoming Judicial Branch",
    "national-indian-law-library-code-codes-apache-ok": "Apache Tribe of Oklahoma - Tribal Code - Table of Contents",
}

# Pages of corporations formed under the Alaska Native Claims Settlement Act, which were credited to the village's
# federally recognized Tribe because a federal directory gives their address as its website.
AUTHORS = {
    "aki-kodiak-home-page": "Akhiok-Kaguyak, Inc.",
    "aki-kodiak-contact": "Akhiok-Kaguyak, Inc.",
    "pedrobaycorp-contact": "Pedro Bay Corporation",
    "salamatof-home-page": "Salamatof Native Association, Inc.",
    "salamatof-contactus": "Salamatof Native Association, Inc.",
    "tyonek-contact-us": "Tyonek Native Corporation",
}
# The National Indian Law Library's page heading already ends "Table of Contents".
REPEATED = re.compile(r"(Table of Contents) - Table of Contents$")


def quoted(value: str) -> str:
    """The value as a one-line YAML scalar, quoted only when it has to be."""
    return yaml.safe_dump(value, allow_unicode=True, width=10**6).removesuffix("\n").removesuffix("\n...")


def replace_title(text: str, title: str) -> str:
    found = re.search(r"^  title: .*\n(?:    .*\n)*", text, re.MULTILINE)
    if not found:
        raise ValueError("no citation title")
    return text[: found.start()] + f"  title: {quoted(title)}\n" + text[found.end():]


def main() -> int:
    changed = 0
    keys = set(TITLES) | set(AUTHORS)
    keys |= {path.stem for path in (SOURCES / "n").glob("national-indian-law-library-*.yaml")}
    for key in sorted(keys):
        path = SOURCES / key[0] / f"{key}.yaml"
        before = text = path.read_text(encoding="utf-8")
        record = yaml.safe_load(text)
        title = TITLES.get(key) or REPEATED.sub(r"\1", record["citation"]["title"])
        if title != record["citation"]["title"]:
            text = replace_title(text, title)
        if key in AUTHORS:
            text = re.sub(r"(  author:\n  - literal: ).*\n", lambda m: f"{m.group(1)}{quoted(AUTHORS[key])}\n", text, count=1)
        if key in TITLES and NO_TITLE_NOTE in text:
            text = re.sub(r"^notes: .*\n(?:  .*\n)*", "", text, flags=re.MULTILINE) if record["notes"].strip() == NO_TITLE_NOTE else text
        if text != before:
            again = yaml.safe_load(text)
            if again["citation"]["title"] != title:
                print(f"{key}: the title did not come out as written", file=sys.stderr)
                return 1
            path.write_text(text, encoding="utf-8")
            changed += 1
            print(f"{key}: {record['citation']['title']} -> {title}")
    print(f"{changed} records changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
