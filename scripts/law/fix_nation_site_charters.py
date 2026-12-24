#!/usr/bin/env python3
"""Give the "charters" found on nations' websites the title, date and kind their own pages show.

The December 2026 sweep of nations' websites (scripts/law/nation_site_documents.py) filed a document as a "Corporate
charter" when its link or file name had the word charter, and took the link text for its title. So a Tribe's charter
of incorporation was titled "PDF" or "HERE", and resolutions about loans from the CharterWest Bank, a charter school
resolution and a federal advisory committee's charter were all called corporate charters. On Dec. 23, 2026 the title
page, the adoption or ratification certificate and, for the short ones, the whole of each document was read; what
they say is in DOCUMENTS below.

    python3 scripts/law/fix_nation_site_charters.py

It changes citation.title, citation.author, citation.genre, citation.issued, the sentence in notes that said nobody
had read the document, and adds a review check. Running it again changes nothing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content" / "sources"
CHARTER, TRIBAL, RESOLUTION = "Corporate charter", "Charter", "Resolution"
RATIFIED, ADOPTED = "the day it was ratified", "the day it was adopted"

# key: (title, genre, date, what the date is)
DOCUMENTS = {
    "cherokee-nation-advising-intent-to-terminate-public-school-charter-7b3fcec1": (
        "Administration Memorandum Advising Council of Intent to Terminate (by non-renewal) ᏧᎾᏕᎶᏆᏍᏗ tsunadeloquasdi Public School Charter with the State of Oklahoma, Directing Action by Chief of Staff",
        "Memorandum", (2026, 5, 6), "the memorandum's own date"),
    "chippewa-cree-indians-of-the-rocky-boys-reservation-charter-0790013b": (
        "Centers for Disease Control and Prevention and Agency for Toxic Substances and Disease Registry Tribal Advisory Committee Charter",
        "Advisory committee charter", (2013, 11, 21), "the revision date it prints"),
    "flandreau-santee-sioux-tribe-of-south-dakota-corporate-charter-c072007a": (
        "Corporate Charter of the Flandreau Santee Sioux Tribe, South Dakota", CHARTER, (1936, 10, 31), RATIFIED),
    "fort-belknap-indian-community-of-the-fort-belknap-reservatio-fbic-corporate-charter-pdf-download-898e94be": (
        "Corporate Charter of the Fort Belknap Indian Community (with later amendments)", CHARTER, (1937, 8, 25), RATIFIED),
    "grand-traverse-band-of-ottawa-and-chippewa-indians-appendix-a-cora-charter-d8595bed": (
        "Charter and Rules of Procedure of the Chippewa Ottawa Resource Authority (CORA Charter), Appendix A to the Proposed Decree",
        TRIBAL, (2023, 8, 24), "the day it was filed in court"),
    "ho-chunk-nation-of-wisconsin-here-0c798e5c": (
        "Federal Charter of Incorporation of the Ho-Chunk Nation for Twelve Clans, Inc., with the Bureau of Indian Affairs' approval letter",
        CHARTER, (2014, 9, 29), "the date of the approval letter"),
    "hoopa-valley-tribe-charter-of-education-department-0818e028": (
        "Charter of the Hoopa Tribal Education Association", TRIBAL, None, None),
    "hoopa-valley-tribe-charter-of-the-hoopa-grocery-enterprise-amended-2-a52b6b5a": (
        "Charter of the Hoopa Grocery Enterprise, November 13, 2017, Amended February 14, 2019", TRIBAL, (2019, 2, 14), "the day it was last amended"),
    "ione-band-of-miwok-indians-of-california-finance-committee-charter-cea3d026": (
        "Ione Band of Miwok Indians Finance Committee Charter", TRIBAL, (2010, 11, 13), ADOPTED),
    "kiowa-tribe-kl-cy-2026-0xx-the-third-amended-kcoa-charter-act-03af1548": (
        "Resolution No. KL-CY-2026-0XX, The Third Amendment to the Kiowa Casino Operations Authority Charter Act of 2026 (proposed)",
        "Proposed resolution", (2026, 11, 12), "the day it was posted; the copy does not show a vote"),
    "omaha-tribe-of-nebraska-re-25-122-23463539": (
        "Resolution No. 25-122, Approval of Execution of Documents with Charter West Bank to Support Agriculture Loan Agreement between Charter West Bank and Against the Current Farms LLC",
        RESOLUTION, (2025, 5, 1), ADOPTED),
    "omaha-tribe-of-nebraska-re-26-113-8fe2328a": (
        "Resolution No. 26-113, A Resolution Approving a Line of Credit from CharterWest Bank for the PeZhitu Project and Establishing Financial Oversight, Internal Control Authority, and Segregation of Funds",
        RESOLUTION, (2026, 6, 25), ADOPTED),
    "omaha-tribe-of-nebraska-re-26-149-63171702": (
        "Resolution No. 26-149, A Resolution Approving an Initial Draw of $573,469.84 from CharterWest Bank Loan No. 81891 for Payment of Pe'Zhitu Village Construction Costs",
        RESOLUTION, (2026, 9, 8), ADOPTED),
    "omaha-tribe-of-nebraska-re-26-150-c1ba65a0": (
        "Resolution No. 26-150, A Resolution Authorizing the CharterWest 'Pe'Zhitu Financing' Account, Initial $50,000 Reserve Funding, Tribal Council Account Signers, and Project Completion Scope for Loan No. 81891",
        RESOLUTION, (2026, 9, 8), ADOPTED),
    "pawnee-nation-of-oklahoma-corporate-charter-of-1938-b4875e99": (
        "Corporate Charter of the Pawnee Indian Tribe of Oklahoma", CHARTER, (1938, 4, 28), RATIFIED),
    "pawnee-nation-of-oklahoma-resolution-19-05-6275db09": (
        "Resolution No. 19-05 (approving the Pawnee Nation's application to charter a school)", RESOLUTION, (2019, 1, 24), ADOPTED),
    "quapaw-nation-cyber-security-incident-response-team-cirt-charter-c8a40ed5": (
        "Cybersecurity Incident Response Team (CIRT) Charter", TRIBAL, (2025, 10, 30), "the day it was last updated"),
    "quapaw-nation-quapaw-nation-cyber-security-planning-committee-ch-9a69a742": (
        "Cyber Security Planning Committee Charter", TRIBAL, (2025, 10, 30), "the day it was last updated"),
    "quapaw-nation-resolution-no-062026-g-bb45c7c3": (
        "Resolution No. 062026-G, A Resolution to Amend the Charter of the Quapaw Casino Authority of the Quapaw Nation (O-Gah-Pah)",
        RESOLUTION, (2026, 6, 20), ADOPTED),
    "quapaw-nation-resolution-no-062026-h-929f8dc8": (
        "Resolution No. 062026-H, A Resolution to Amend the Charter of the Downstream Development Authority of the Quapaw Nation (O-Gah-Pah)",
        RESOLUTION, (2026, 6, 20), ADOPTED),
    "quapaw-nation-resolution-no-111823-bb-075ebdee": (
        "Resolution No. 111823-BB, A Resolution to Amend the Ordinance Chartering the Downstream Development Authority",
        RESOLUTION, (2023, 11, 18), ADOPTED),
    "quapaw-nation-resolution-no-111823-cc-dd03ab3b": (
        "Resolution No. 111823-CC, A Resolution to Amend the Ordinance Chartering the Quapaw Casino Authority",
        RESOLUTION, (2023, 11, 18), ADOPTED),
    "sac-and-fox-nation-federal-cooperate-charter-6dad94cb": (
        "Federal Corporate Charter of the Sac and Fox Nation", CHARTER, (1987,), "the year of the resolution attached; the copy shows no ratification"),
    "sault-ste-marie-tribe-of-chippewa-indians-building-authority-charter-23a898e4": (
        "Tribal Code Chapter 91: Building Authority Charter", TRIBAL, (1995, 7, 5), "the day it was reenacted as part of the Tribal Code"),
    "sault-ste-marie-tribe-of-chippewa-indians-enrollment-committee-charter-pdf-0d5e8042": (
        "Special Needs/Enrollment Committee Charter", TRIBAL, (1994, 1), "the month it prints"),
    "te-moak-tribe-of-western-shoshone-indians-of-nevada-corporate-charter-21409ff6": (
        "Corporate Charter of the Te-Moak Bands of Western Shoshone Indians of the State of Nevada", CHARTER, (1938, 12, 12), RATIFIED),
    "upper-mattaponi-tribe-pdf-2542b609": (
        "Resolution No. 2024-17, Upper Mattaponi Tribe Federal Corporate Charter for UMT Holdings", CHARTER, (2024, 10, 26), "the resolution's own date"),
    "wyandotte-nation-corporate-charter-df76e8e4": (
        "Corporate Charter of the Wyandotte Tribe of Oklahoma", CHARTER, (1937, 10, 30), RATIFIED),
}
AUTHORS = {
    "chippewa-cree-indians-of-the-rocky-boys-reservation-charter-0790013b": [
        "Centers for Disease Control and Prevention", "Agency for Toxic Substances and Disease Registry"],
    "grand-traverse-band-of-ottawa-and-chippewa-indians-appendix-a-cora-charter-d8595bed": ["Chippewa Ottawa Resource Authority"],
}
UNREAD = re.compile(r"the kind \(charter\) and title were taken from the link and the document'{1,2}s opening text by script, and nobody has read the document against the record yet \(Unverified\)\.")


def scalar(value: str) -> str:
    return yaml.safe_dump(value, allow_unicode=True, width=10**6).removesuffix("\n").removesuffix("\n...")


def main() -> int:
    changed = 0
    for key, (title, genre, date, meaning) in DOCUMENTS.items():
        path = SOURCES / key[0] / f"{key}.yaml"
        before = text = path.read_text(encoding="utf-8")
        text = re.sub(r"^  title: .*\n(?:    .*\n)*", lambda _: f"  title: {scalar(title)}\n", text, count=1, flags=re.MULTILINE)
        text = re.sub(r"^  genre: .*\n", f"  genre: {genre}\n", text, count=1, flags=re.MULTILINE)
        if key in AUTHORS:
            names = "".join(f"  - literal: {scalar(name)}\n" for name in AUTHORS[key])
            text = re.sub(r"^  author:\n(?:  - .*\n)+", lambda _: f"  author:\n{names}", text, count=1, flags=re.MULTILINE)
        if date and "\n  issued:\n" not in text:
            parts = f"    - - {date[0]}\n" + "".join(f"      - {part}\n" for part in date[1:])
            text = re.sub(r"^(  genre: .*\n)", lambda m: f"{m.group(1)}  issued:\n    date-parts:\n{parts}", text, count=1, flags=re.MULTILINE)
        note = re.search(r"^notes: .*\n(?:  .*\n)*", text, re.MULTILINE)
        words = yaml.safe_load(note.group(0))["notes"]
        read = "the title, date and kind were read from the document itself on Dec. 23, 2026" + (f" (the date is {meaning})." if meaning else " (it shows no single date of adoption).")
        new_words = UNREAD.sub(lambda _: read, words)
        if new_words != words:
            text = text.replace(note.group(0), f"notes: {scalar(new_words)}\n")
            text = re.sub(r"^(  checks:\n)", lambda m: m.group(1) + "  - check: title-page\n    result: settled\n    detail: Title, date and kind taken from the document's own title page and certificate on Dec. 23, 2026\n", text, count=1, flags=re.MULTILINE)
        if text != before:
            if yaml.safe_load(text)["citation"]["title"] != title:
                print(f"{key}: the title did not come out as written", file=sys.stderr)
                return 1
            path.write_text(text, encoding="utf-8")
            changed += 1
    print(f"{changed} records changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
