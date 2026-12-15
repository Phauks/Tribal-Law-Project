#!/usr/bin/env python3
"""Records and stored copies for the laws on the Indigenous peoples of the five inhabited U.S. territories (corpus
gap rank 22, docs/data-roadmap.md "Gaps to a full corpus"; Trevor approved starting it on Dec. 15, 2026).

The roadmap row names the subject: the territories' Indigenous land and self-government laws (Guam's Chamorro Land
Trust, the Northern Mariana Islands' Article XII, American Samoa's communal land, Puerto Rico and the U.S. Virgin
Islands), 20 to 40 primary documents, served when federal and linked when territorial. The list below was chosen by
hand from each territory's official code and GovInfo on Dec. 15, 2026; each item says why it is on the list.

Where each comes from:

- Federal documents (treaties of cession, organic acts, the trusteeship, Acts of Congress, a proclamation and two
  executive orders): GovInfo's Statutes at Large slips, and the Federal Register issue of July 3, 1951, from which
  the pages of Executive Orders 10264 and 10265 are cut unchanged. Served (17 U.S.C. § 105).
- Guam: the Compiler of Laws' chapter PDFs of the Guam Code Annotated (col.guamcourts.gov, the official
  compilation; robots.txt allows them). Territorial law is link only on the site, so the copies are private.
- Northern Mariana Islands: the Law Revision Commission's Commonwealth Code (cnmilaw.gov). Linked by chapter; no copy.
- American Samoa: the American Samoa Bar Association's Code Annotated pages (asbar.org). Linked by chapter; no copy.
- Puerto Rico: the Office of Management and Budget's law library (bvirtualogp.pr.gov), which does not answer cloud
  sessions; the three laws were read through a web reader on Dec. 15, 2026. Linked; no copy.
- U.S. Virgin Islands: its code is published only through LexisNexis, whose terms forbid scripts, so only the federal
  documents are here.

Records already held are not written again (the Covenant, the Manu'a and Tutuila instruments of cession, 48 U.S.C.
§§ 1421a and 1661, the CNMI and American Samoa constitutions, and Guam's chapters 1-21, 5-88 and 21-75); the
Covenant record gets the stored GovInfo copy the bucket already holds.

Steps:
  fetch    Download the files and check the links; writes research/acquisition/territories/manifest.csv.
  file     Store the files in the bucket and add them to the capture index.
  records  Write the source records and research/territories-laws/items.csv.

Usage:
  python3 scripts/law/territories_laws.py fetch --work DIR
  python3 scripts/law/territories_laws.py file --work DIR
  python3 scripts/law/territories_laws.py records --work DIR
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content/sources"
MANIFEST = ROOT / "research/acquisition/territories/manifest.csv"
ITEMS_CSV = ROOT / "research/territories-laws/items.csv"
sys.path.insert(0, str(ROOT / "scripts/captures"))
import capture_index  # noqa: E402

SCRIPT = "scripts/law/territories_laws.py"
SESSION = "2026-12-15-territories-laws"
TODAY = "2026-12-15"
AGENT = "TribalLawProject/1.0 (research archive)"
FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]

GUAM, NMI, SAMOA, PR, VI = "GU", "MP", "AS", "PR", "VI"
CHAMORU, CAROLINIAN, SAMOAN = "chamoru-people", "carolinian-people-of-the-northern-mariana-islands", "samoan-people-of-american-samoa"
TERRITORY_NAMES = {GUAM: "Guam", NMI: "the Northern Mariana Islands", SAMOA: "American Samoa", PR: "Puerto Rico", VI: "the U.S. Virgin Islands"}
FR_ISSUE = "FR-1951-07-03"


def statute(granule: str) -> str:
    package = granule.split("-Pg")[0]
    return f"https://www.govinfo.gov/content/pkg/{package}/pdf/{granule}.pdf"


def guam(name: str) -> str:
    return f"https://col.guamcourts.gov/sites/default/files/{name}.pdf"


# Each item: key, kind, territories, nations, title, date (issued), cite (Indigo Book), link (where to read it),
# download (file to store, or ""), store (bucket key, or ""), served, extra citation fields, subjects, why.
FEDERAL = [
    dict(key="treaty-of-paris-1898", kind="intergovernmental-agreement", places=[GUAM, PR], nations=[CHAMORU],
         title="Treaty of Peace between the United States of America and the Kingdom of Spain", date="1898-12-10",
         cite="Treaty of Peace, U.S.-Spain, Dec. 10, 1898, 30 Stat. 1754", granule="STATUTE-30-Pg1754",
         volume="30", page="1754", type="treaty", subjects=["land", "government"],
         why="Spain ceded Puerto Rico and Guam to the United States (art. II); article IX left the civil rights and political status of the native inhabitants of the ceded territories to Congress. Proclaimed Apr. 11, 1899."),
    dict(key="tripartite-convention-samoa-1899", kind="intergovernmental-agreement", places=[SAMOA], nations=[SAMOAN],
         title="Convention between the United States, Germany, and Great Britain to adjust amicably the questions between the three Governments in respect to the Samoan group of islands", date="1899-12-02",
         cite="Convention Relating to the Samoan Islands, U.S.-Ger.-U.K., Dec. 2, 1899, 31 Stat. 1878", granule="STATUTE-31-Pg1878",
         volume="31", page="1878", type="treaty", subjects=["land", "government"],
         why="Divided the Samoan islands between Germany and the United States, which took Tutuila and the islands east of longitude 171 degrees west. Proclaimed Feb. 16, 1900."),
    dict(key="convention-cession-danish-west-indies-1916", kind="intergovernmental-agreement", places=[VI], nations=[],
         title="Convention between the United States and Denmark for cession of the Danish West Indies", date="1916-08-04",
         cite="Convention for the Cession of the Danish West Indies, U.S.-Den., Aug. 4, 1916, 39 Stat. 1706", granule="STATUTE-39-Pg1706",
         volume="39", page="1706", type="treaty", subjects=["land", "government"],
         why="Denmark's cession of St. Thomas, St. John and St. Croix; article 6 governs the citizenship of the islands' inhabitants. Proclaimed Jan. 25, 1917."),
    dict(key="trusteeship-agreement-pacific-islands-1947", kind="intergovernmental-agreement", places=[NMI], nations=[CHAMORU, CAROLINIAN],
         title="Trusteeship Agreement for the Former Japanese Mandated Islands", date="1947-07-18",
         cite="Trusteeship Agreement for the Former Japanese Mandated Islands, approved by S.C. Res. 21 (Apr. 2, 1947), 61 Stat. 3301", granule="STATUTE-61-Pg3301",
         volume="61", page="3301", type="treaty", subjects=["land", "government"],
         why="Placed the Northern Mariana Islands, with the Caroline and Marshall Islands, under United States administration as a strategic trust; article 6 binds the administering authority to promote self-government, give due recognition to the inhabitants' customs in providing a system of law, and protect the inhabitants against the loss of their lands. In force July 18, 1947."),
    dict(key="swains-island-joint-resolution-1925", kind="federal-statute", places=[SAMOA], nations=[SAMOAN],
         title="Joint Resolution Extending the sovereignty of the United States over Swains Island and making the island a part of American Samoa", date="1925-03-04",
         cite="Joint Resolution of Mar. 4, 1925, ch. 563, 43 Stat. 1357", granule="STATUTE-43-Pg1357",
         volume="43", page="1357", number="ch. 563", subjects=["land", "government"],
         why="Made Swains Island part of American Samoa (48 U.S.C. § 1662)."),
    dict(key="samoan-cessions-joint-resolution-1929", kind="federal-statute", places=[SAMOA], nations=[SAMOAN],
         title="Joint Resolution To provide for accepting, ratifying, and confirming the cessions of certain islands of the Samoan group to the United States, and for other purposes", date="1929-02-20",
         cite="Joint Resolution of Feb. 20, 1929, ch. 281, 45 Stat. 1253", granule="STATUTE-45-Pg1253",
         volume="45", page="1253", number="ch. 281", subjects=["land", "government"],
         why="Congress accepted, ratified and confirmed the 1900 Tutuila and 1904 Manu'a cessions by their chiefs (48 U.S.C. § 1661) and left civil government with the President until Congress provides otherwise."),
    dict(key="guam-organic-act-1950", kind="federal-statute", places=[GUAM], nations=[CHAMORU],
         title="An Act To provide a civil government for Guam, and for other purposes (Organic Act of Guam)", date="1950-08-01",
         cite="Organic Act of Guam, ch. 512, 64 Stat. 384 (1950)", granule="STATUTE-64-Pg384", number="Pub. L. No. 81-630",
         volume="64", page="384", subjects=["government", "land"],
         why="Guam's civil government and bill of rights, and United States citizenship for the people of Guam (48 U.S.C. §§ 1421-1428)."),
    dict(key="revised-organic-act-virgin-islands-1954", kind="federal-statute", places=[VI], nations=[],
         title="An Act to revise the Organic Act of the Virgin Islands of the United States", date="1954-07-22",
         cite="Revised Organic Act of the Virgin Islands, ch. 558, 68 Stat. 497 (1954)", granule="STATUTE-68-Pg497", number="Pub. L. No. 83-517",
         volume="68", page="497", subjects=["government"],
         why="The Virgin Islands' government and bill of rights (48 U.S.C. §§ 1541-1645)."),
    dict(key="public-law-94-584", kind="federal-statute", places=[GUAM, VI], nations=[CHAMORU],
         title="An act to provide for the establishment of constitutions for the Virgin Islands and Guam", date="1976-10-21",
         cite="Act of Oct. 21, 1976, Pub. L. No. 94-584, 90 Stat. 2899", granule="STATUTE-90-Pg2899", number="Pub. L. No. 94-584",
         volume="90", page="2899", subjects=["government"],
         why="Authorized the people of Guam and of the Virgin Islands to draft their own constitutions and set Congress's review of them."),
    dict(key="public-law-98-213", kind="federal-statute", places=[SAMOA, GUAM, NMI], nations=[SAMOAN],
         title="An act to authorize $15,500,000 for capital improvement projects on Guam, and for other purposes", date="1983-12-08",
         cite="Act of Dec. 8, 1983, Pub. L. No. 98-213, § 12, 97 Stat. 1459, 1462", granule="STATUTE-97-Pg1459", number="Pub. L. No. 98-213",
         volume="97", page="1459", subjects=["government"],
         why="Section 12 (48 U.S.C. § 1662a) allows the constitution of American Samoa, approved by the Secretary of the Interior under Executive Order 10264, to be amended only by Act of Congress."),
    dict(key="proclamation-5564", kind="executive-order", places=[NMI], nations=[CHAMORU, CAROLINIAN],
         title="Proclamation 5564: Placing Into Full Force and Effect the Covenant With the Commonwealth of the Northern Mariana Islands, and the Compacts of Free Association With the Federated States of Micronesia and the Republic of the Marshall Islands", date="1986-11-03",
         cite="Proclamation No. 5564, 51 Fed. Reg. 40,399 (Nov. 7, 1986), reprinted in 101 Stat. 2027", granule="STATUTE-101-Pg2027", number="Proclamation 5564",
         volume="101", page="2027", subjects=["government"],
         why="Brought the whole Covenant into force and ended the trusteeship as to the Northern Mariana Islands, effective Nov. 3, 1986. GovInfo's slip begins with the end of the proclamation printed before it."),
    dict(key="guam-excess-lands-act-1994", kind="federal-statute", places=[GUAM], nations=[CHAMORU],
         title="Guam Excess Lands Act", date="1994-10-06",
         cite="Guam Excess Lands Act, Pub. L. No. 103-339, 108 Stat. 3116 (1994)", granule="STATUTE-108-Pg3116", number="Pub. L. No. 103-339",
         volume="108", page="3116", subjects=["land"],
         why="Transferred listed federal parcels on Guam, excess to federal needs, to the Government of Guam for public benefit use."),
    dict(key="public-law-111-194", kind="federal-statute", places=[VI], nations=[],
         title="Joint resolution to provide for the reconsideration and revision of the proposed constitution of the United States Virgin Islands to correct provisions inconsistent with the Constitution and Federal law", date="2010-06-30",
         cite="Act of June 30, 2010, Pub. L. No. 111-194, 124 Stat. 1309", granule="STATUTE-124-Pg1309", number="Pub. L. No. 111-194",
         volume="124", page="1309", subjects=["government"],
         why="Urged the Fifth Constitutional Convention to reconsider its proposed constitution; among the features the Justice Department questioned, and Congress shared its concern over, were provisions conferring legal advantages on groups defined by place and timing of birth, timing of residency, or ancestry (recital (3))."),
    dict(key="executive-order-10264", kind="executive-order", places=[SAMOA], nations=[SAMOAN],
         title="Executive Order 10264: Transfer of the Administration of American Samoa From the Secretary of the Navy to the Secretary of the Interior", date="1951-06-29",
         cite="Exec. Order No. 10264, 16 Fed. Reg. 6417 (July 3, 1951)", pages=(1, 3), store="federal-register/1951/executive-order-10264.pdf",
         volume="16", page="6417-6419", number="Executive Order 10264", subjects=["government"],
         why="Moved American Samoa's administration to the Secretary of the Interior from July 1, 1951; the Secretary's authority under it is the basis on which American Samoa's constitution was approved (48 U.S.C. § 1662a)."),
    dict(key="executive-order-10265", kind="executive-order", places=[NMI], nations=[CHAMORU, CAROLINIAN],
         title="Executive Order 10265: Transfer of the Administration of the Trust Territory of the Pacific Islands From the Secretary of the Navy to the Secretary of the Interior", date="1951-06-29",
         cite="Exec. Order No. 10265, 16 Fed. Reg. 6419 (July 3, 1951)", pages=(3, 4), store="federal-register/1951/executive-order-10265.pdf",
         volume="16", page="6419-6420", number="Executive Order 10265", subjects=["government"],
         why="Moved the civil administration of the Trust Territory of the Pacific Islands, the Northern Mariana Islands among them, to the Secretary of the Interior."),
]

GUAM_CODE = [
    ("1gc017", "1", "17", "Commission on Self-Determination for the People of Guam", "P.L. 15-128 (1980)", ["government"],
     "Created the commission to draft and put to the voters a political status proposal for Guam (the commonwealth draft)."),
    ("1gc020", "1", "20", "Guam Land Repatriation Commission", "P.L. 23-23 (1995)", ["land"],
     "A commission to press for the return of lands the federal government took after World War II, with a policy toward the original landowners."),
    ("3gc018", "3", "18", "The Chamorro Registry", "", ["government"],
     "The permanent registry of Chamorros, kept at the Guam Election Commission, from which rolls for elections or plebiscites are prepared."),
    ("3gc021", "3", "21", "Guam Decolonization Registry", "", ["government"],
     "The registry of the \"native inhabitants of Guam\" eligible to vote in the political status plebiscite (the vote held unlawful in Davis v. Guam, 932 F.3d 822 (9th Cir. 2019))."),
    ("5gc087", "5", "87", "Dipattamenton I Kaohao Guinahan Chamorro (Department of Chamorro Affairs)", "", ["government", "culture"],
     "The Department of Chamorro Affairs, a public corporation that took in Guam's cultural agencies (P.L. 25-069, 1999)."),
    ("17gc008", "17", "8", "Chamorro Language and Cultural Education", "", ["culture"],
     "Chamorro language and culture instruction in Guam's public schools: curriculum, teacher training and classrooms set aside for it."),
    ("21gc075A", "21", "75A", "Chamorro Land Trust Commission (effective January 1, 2021)", "", ["land"],
     "The Chamorro Land Trust Act as reenacted by P.L. 35-112 (2020), effective Jan. 1, 2021: it mirrors chapter 75 but makes eligible any person, regardless of race, color or national origin, whose land the United States acquired between 1898 and 1968, or who occupied, farmed or ranched such land, and their descendants."),
    ("21gc076", "21", "76", "Historical Objects and Sites", "", ["land", "culture"],
     "Guam's historic preservation law, including the treatment of human remains found in the ground (§ 76504)."),
    ("21gc080_2026-10-26", "21", "80", "Guam Ancestral Lands Commission", "", ["land"],
     "The commission that returns lands the federal government took, and later gave back to Guam, to their original landowners, their heirs and descendants, and keeps the original landowners registry."),
]

# Commonwealth Code chapters (cnmilaw.gov node id, title, chapter heading, first and last section, subjects, why).
NMI_CODE = [
    (959, "1", "Northern Marianas Descent Registry", "6921", "6924", ["government", "land"],
     "The registry of persons of Northern Marianas descent, the class the Constitution's article XII (land) and the descent-based votes rest on, and its identification card."),
    (1503, "1", "Second Marianas Political Status Commission", "11100", "11110", ["government"],
     "The commission to study and recommend the Commonwealth's future political relationship with the United States."),
    (580, "1", "Department of Public Lands", "2801", "2810", ["land"],
     "The department that manages the public lands the Constitution's article XI holds for the people of Northern Marianas descent."),
    (1831, "2", "Public Land", "4111", "4152", ["land"],
     "The definition of public lands (submerged and surface) and the Marianas Public Land Corporation."),
    (1893, "2", "Homesteads", "4301", "43108", ["land"],
     "Agricultural and village homesteads granted from public land."),
    (2196, "2", "Actions Concerning N. M. I. Const. art. XII", "4941", "4992", ["land"],
     "Suits to enforce article XII's limit on long-term interests in land to persons of Northern Marianas descent: fees, equitable adjustment, disregard of corporate entities and time limits."),
    (2573, "3", "Chamorro-Carolinian Language Policy Commission", "1201", "1209", ["culture"],
     "The commission on the Chamorro and Carolinian languages, including certification of translators."),
    (8372, "3", "Chamorro and Carolinian Language Education Act of 2025", "13101", "13103", ["culture"],
     "Chamorro and Carolinian language requirements and certificates in the schools."),
]

# American Samoa Code Annotated chapters (asbar.org path, title number, chapter, heading, first, last, subjects, why).
SAMOA_CODE = [
    ("title-01-general-laws-and-customs/chapter-04-matai-title", "1", "04", "Matai Title", "1.0401", "1.0414", ["government", "culture"],
     "Registration of matai (chief) titles, who may succeed to one, claims and objections, and removal."),
    ("title-02-legislative/chapter-14-future-political-status-study-commission", "2", "14", "Future Political Status Study Commission", "2.1401", "2.1403", ["government"],
     "The commission to study American Samoa's future political status."),
    ("title-05-district-and-local-government/chapter-03-village-government", "5", "03", "Village Government", "5.0301", "5.0308", ["government", "culture"],
     "Village government: appointment and duties of the pulenu'u, the village council, village regulations, police and boundaries."),
    ("title-05-district-and-local-government/chapter-04-swains-island", "5", "04", "Swains Island", "5.0401", "5.0403", ["government"],
     "The government of Swains Island."),
    ("title-37-property/chapter-01-title-to-land", "37", "01", "Title to Land", "37.0101", "37.0120", ["land"],
     "Registration of title to land: survey, notice, adverse claims and their adjudication, and adverse possession."),
    ("title-37-property/chapter-02-alienation-of-land", "37", "02", "Alienation of Land", "37.0201", "37.0230", ["land"],
     "Restrictions on alienating land to persons who are not native Samoans (§ 37.0204), the Land Commission, and leases of native land."),
    ("title-37-property/chapter-15-separation-of-structures-from-communal-land", "37", "15", "Separation of Structures from Communal Land", "37.1501", "37.1506", ["land"],
     "Separating ownership of a building from the communal land it stands on."),
    ("title-43-civil-remedies-and-procedure/chapter-03-procedure-in-lands-and-titles-division", "43", "03", "Procedure in Lands and Titles Division", "43.0301", "43.0305", ["land", "dispute-resolution"],
     "Procedure in the High Court's Land and Titles Division: judges and assessors, the certificate of irreconcilable dispute required before a case is heard (§ 43.0302), and orders."),
]

PR_LAWS = [
    ("pr-ley-112-1988-patrimonio-arqueologico-terrestre", "112", "1988", "1988-07-20",
     "Ley del Consejo para la Protección del Patrimonio Arqueológico Terrestre de Puerto Rico",
     "https://bvirtualogp.pr.gov/ogp/BVirtual/LeyesOrganicas/pdf/112-1988.pdf", ["land", "culture"],
     "Makes archaeological sites and objects public patrimony and creates the council whose approval is needed before building where they are known or likely; the statement of motives names the island's Indigenous societies and the Caguana ceremonial park."),
    ("pr-ley-162-2015-centro-ceremonial-indigena-caguana", "162", "2015", "2015-10-02",
     "Ley Especial para la Promoción, Fortalecimiento y Desarrollo del Centro Ceremonial Indígena de Caguana en Utuado, Puerto Rico",
     "https://bvirtualogp.pr.gov/ogp/Bvirtual/leyesreferencia/PDF/Arte%20y%20Cultura/162-2015/162-2015.pdf", ["land", "culture"],
     "Orders the Institute of Puerto Rican Culture to plan the protection, research and care of the Taíno ceremonial center at Caguana."),
    ("pr-ley-26-2016-yacimiento-jacanas", "26", "2016", "2016-04-08",
     "Ley para Declarar Zona Histórica el Yacimiento de Jácanas Rodríguez Soler/PO-29 en el Municipio Autónomo de Ponce",
     "https://bvirtualogp.pr.gov/ogp/Bvirtual/leyesreferencia/PDF/26-2016.pdf", ["land", "culture"],
     "Declares the Jácanas site in Ponce, where Taíno burials and a ball court were found, a historic zone."),
]


def dump(value) -> str:
    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=float("inf"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def items() -> list[dict]:
    """Every item as one dict: federal, then each territory's code."""
    out = []
    for item in FEDERAL:
        entry = dict(item)
        if "granule" in entry:
            entry["download"] = statute(entry["granule"])
            entry["store"] = f"govinfo/{entry['granule'].split('-Pg')[0]}/{entry['granule']}.pdf"
            entry["link"] = entry["download"]
        else:
            entry["download"] = f"https://www.govinfo.gov/content/pkg/{FR_ISSUE}/pdf/{FR_ISSUE}.pdf"
            entry["link"] = entry["download"]
        entry["served"] = True
        out.append(entry)
    for name, title_number, chapter, heading, law, subjects, why in GUAM_CODE:
        out.append(dict(
            key=f"guam-code-{title_number}-chapter-{chapter.lower()}", kind="territorial-statute", places=[GUAM], nations=[CHAMORU],
            title=f"{title_number} GCA Chapter {chapter}, {heading}", heading=heading, date="",
            cite=f"{title_number} Guam Code Ann. ch. {chapter} (2026)", volume=title_number, chapter=chapter,
            link=guam(name), download=guam(name), store=f"territories/guam/{name}.pdf", served=False, subjects=subjects,
            why=why + (f" Enacted by {law}." if law else ""), container="Guam Code Annotated", short="GCA",
            source="the Guam Compiler of Laws' chapter PDF (the official compilation; this copy's file name and the Compiler's page carry its revision date)"))
    for node, title_number, heading, first, last, subjects, why in NMI_CODE:
        out.append(dict(
            key=f"cmc-{title_number}-{first}-{re.sub(r'[^a-z0-9]+', '-', heading.lower()).strip('-')}"[:90].rstrip("-"),
            kind="territorial-statute", places=[NMI], nations=[CHAMORU, CAROLINIAN],
            title=f"{heading}, {title_number} CMC §§ {first}-{last}", heading=heading, date="",
            cite=f"{title_number} N. Mar. I. Code §§ {first}-{last} (2026)", volume=title_number, section=f"{first}-{last}",
            link=f"https://cnmilaw.gov/commonwealth-code/{node}", download="", store="", served=False, subjects=subjects, why=why,
            container="Commonwealth Code (Northern Mariana Islands)", short="CMC",
            source="the Commonwealth Law Revision Commission's Commonwealth Code (cnmilaw.gov); the chapter's section list was read"))
    for path, title_number, chapter, heading, first, last, subjects, why in SAMOA_CODE:
        out.append(dict(
            key=f"asca-{title_number}-chapter-{chapter}-{re.sub(r'[^a-z0-9]+', '-', heading.lower()).strip('-')}",
            kind="territorial-statute", places=[SAMOA], nations=[SAMOAN],
            title=f"A.S.C.A. Title {title_number}, Chapter {chapter}, {heading}", heading=heading, date="",
            cite=f"Am. Samoa Code Ann. §§ {first}-{last} (2026)", volume=title_number, section=f"{first}-{last}",
            link=f"https://asbar.org/section/{path}/", download="", store="", served=False, subjects=subjects, why=why,
            container="American Samoa Code Annotated", short="A.S.C.A.",
            source="the American Samoa Bar Association's Code Annotated pages (an unofficial reproduction); the chapter's section list was read"))
    for key, number, year, date, title, link, subjects, why in PR_LAWS:
        out.append(dict(
            key=key, kind="territorial-statute", places=[PR], nations=[], title=title, date=date,
            cite=f"Ley Núm. {number} de {year}", number=f"Ley Núm. {number}-{year}", link=link, download="", store="",
            served=False, subjects=subjects, why=why, container="Leyes de Puerto Rico", short="",
            source="the Office of Management and Budget's law library (bvirtualogp.pr.gov), an unofficial compilation; the law was read through a web reader on Dec. 15, 2026, because the site does not answer cloud sessions"))
    return out


# ---------------------------------------------------------------- fetch

def curl(url: str, path: Path | None) -> tuple[int, int]:
    command = ["curl", "-sL", "-m", "300", "-A", AGENT, "-o", str(path) if path else "/dev/null", "-w", "%{http_code} %{size_download}", url]
    for attempt in range(5):
        result = subprocess.run(command, capture_output=True, text=True)
        try:
            code, size = (int(float(part)) for part in result.stdout.split())
        except ValueError:
            code, size = 0, 0
        if code == 200 or code in (403, 404, 410):
            return code, size
        time.sleep(2 ** (attempt + 1))
    return code, size


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    return {row["id"]: row for row in csv.DictReader(MANIFEST.open(encoding="utf-8"))}


def write_manifest(rows: dict[str, dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
        writer.writeheader()
        for key in sorted(rows):
            writer.writerow(rows[key])


def fetch(args) -> None:
    work = Path(args.work)
    (work / "files").mkdir(parents=True, exist_ok=True)
    rows = read_manifest()
    issue = work / f"{FR_ISSUE}.pdf"
    for item in items():
        row = rows.get(item["key"], {field: "" for field in FIELDS} | {"id": item["key"], "status": "todo"})
        if row["status"] == "done" and (not item["download"] or (work / "files" / Path(item["store"]).name).exists()):
            continue
        row["url"] = item["download"] or item["link"]
        if not item["download"]:
            if item["places"] == [PR]:
                # The law library refuses cloud sessions; the web reader's reading on Dec. 15, 2026 is the check.
                row.update(status="skipped", note="link only; bvirtualogp.pr.gov refuses cloud sessions, read through a web reader 2026-12-15")
            else:
                code, _ = curl(item["link"], None)
                row.update(status="skipped" if code == 200 else "missing", http_status=str(code), note="link only (territorial law)")
            row["fetched"] = TODAY
            rows[item["key"]] = row
            continue
        target = work / "files" / Path(item["store"]).name
        if "pages" in item:
            if not issue.exists():
                code, _ = curl(item["download"], issue)
                if code != 200:
                    row.update(status="failed", http_status=str(code))
                    rows[item["key"]] = row
                    continue
            first, last = item["pages"]
            subprocess.run(["pdfseparate", "-f", str(first), "-l", str(last), str(issue), str(work / "page-%d.pdf")], check=True)
            subprocess.run(["pdfunite", *[str(work / f"page-{n}.pdf") for n in range(first, last + 1)], str(target)], check=True)
            code = 200
            row["note"] = f"pages {first}-{last} of the issue {FR_ISSUE}, kept unchanged"
        else:
            code, _ = curl(item["download"], target)
            time.sleep(1)
        ok = code == 200 and target.exists() and target.read_bytes()[:4] == b"%PDF"
        row.update(status="done" if ok else ("refused" if code == 403 else "missing" if code == 404 else "failed"),
                   http_status=str(code), fetched=TODAY, r2_key=item["store"] if ok else "")
        if ok:
            row.update(bytes=str(target.stat().st_size), sha256=sha256(target))
        rows[item["key"]] = row
        print(item["key"], row["status"], flush=True)
    write_manifest(rows)
    print(f"{sum(1 for row in rows.values() if row['status'] == 'done')} files, {len(rows)} items")


# ---------------------------------------------------------------- file

def file(args) -> None:
    import mirror_captures  # noqa: E402

    work = Path(args.work)
    rows = read_manifest()
    index = mirror_captures.load_index()
    known_keys = {row["key"] for row in index}
    known_digests = {row["sha256"]: row["key"] for row in index}
    bucket = os.environ.get("R2_BUCKET", mirror_captures.DEFAULT_BUCKET)
    s3 = mirror_captures.client()
    tree = work / "tree"
    added = []
    for item in items():
        row = rows.get(item["key"])
        if not item["download"] or not row or row["status"] != "done":
            continue
        local = work / "files" / Path(item["store"]).name
        digest = sha256(local)
        if item["store"] in known_keys or digest in known_digests:
            print(f"already filed: {known_digests.get(digest, item['store'])}")
            continue
        s3.upload_file(str(local), bucket, item["store"], ExtraArgs={"ContentType": "application/pdf", "Metadata": {"sha256": digest, "captured": TODAY}})
        if mirror_captures.remote_state(s3, bucket, item["store"]) != (local.stat().st_size, digest):
            raise SystemExit(f"verification failed for {item['store']}")
        staged = tree / item["store"]
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local, staged)
        if item["served"]:
            rights = "Work of the United States government; no copyright (17 U.S.C. § 105). Served on the website (decision record 0031)."
            obtained = (f"pages {item['pages'][0]}-{item['pages'][1]} of the issue {FR_ISSUE} downloaded from GovInfo, kept unchanged by {SCRIPT}, {TODAY}"
                        if "pages" in item else f"downloaded from GovInfo (United States Statutes at Large) by {SCRIPT}, {TODAY}")
        else:
            rights = ("Territorial law, a government edict with no copyright, but territorial law is link only on the site "
                      "(docs/data-roadmap.md, hosting rules): private research copy, not served.")
            obtained = f"downloaded from the Guam Compiler of Laws by {SCRIPT}, {TODAY}"
        index.append(mirror_captures.index_row(
            key=item["store"], size=local.stat().st_size, digest=digest, media="application/pdf", topic=item["store"].split("/")[0],
            title=item["title"], nations=";".join(item["nations"]), obtained=obtained, links=[item["download"]], record=item["key"],
            redistribution="yes" if item["served"] else "no", rights=rights, existing_keys=known_keys))
        known_keys.add(item["store"])
        added.append(item["store"])
        print(f"filed {item['store']}", flush=True)
    # Count the pages of this batch only, from the local copies (write_index would otherwise fetch every uncounted
    # served PDF from the bucket).
    sys.path.insert(0, str(ROOT / "scripts/library"))
    import count_pages  # noqa: E402
    mirror_captures.count_new_pages = lambda all_rows: count_pages.count_new([r for r in all_rows if r["key"] in set(added)], [tree])
    mirror_captures.write_index(index)
    print(f"{len(added)} filed")


# ---------------------------------------------------------------- records

def stored() -> dict[str, dict]:
    return {row["key"]: {"storage_key": row["key"], "checksum": row["sha256"], "media_type": row["media_type"], "bytes": int(row["bytes"])}
            for row in capture_index.read_rows()}


def date_parts(date: str) -> list[list[int]]:
    return [[int(part) for part in date.split("-")]]


def places_note(places: list[str]) -> str:
    names = [TERRITORY_NAMES[place] for place in places]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def records(args) -> None:
    copies = stored()
    out = []
    for item in items():
        path = SOURCES / item["key"][0] / f"{item['key']}.yaml"
        citation = {"type": item.get("type", "legislation"), "title": item["title"]}
        if item["kind"] == "territorial-statute" and item.get("container"):
            citation["container-title"] = item["container"]
            if item.get("short"):
                citation["container-title-short"] = item["short"]
            if item.get("volume"):
                citation["volume"] = item["volume"]
            if item.get("chapter"):
                citation["chapter-number"] = item["chapter"]
            if item.get("section"):
                citation["section"] = item["section"]
        elif item["kind"] != "territorial-statute":
            if "granule" in item:
                citation["container-title"] = "United States Statutes at Large"
            else:
                citation |= {"container-title": "Federal Register", "container-title-short": "Fed. Reg."}
            citation |= {"volume": item["volume"], "page": item["page"]}
        if item.get("number"):
            citation["number"] = item["number"]
        author = {"executive-order": "United States", "intergovernmental-agreement": "United States",
                  "federal-statute": "United States Congress"}.get(item["kind"])
        if item["kind"] == "territorial-statute":
            author = {GUAM: "Guam Legislature", NMI: "Northern Mariana Islands Legislature", SAMOA: "American Samoa Legislature (Fono)",
                      PR: "Asamblea Legislativa de Puerto Rico"}[item["places"][0]]
        citation["author"] = [{"literal": author}]
        citation["URL"] = item["link"]
        if item["date"]:
            citation["issued"] = {"date-parts": date_parts(item["date"])}
        citation["accessed"] = {"date-parts": [[2026, 12, 15]]}
        record = {"key": item["key"], "kind": item["kind"], "citation": citation, "original_link": item["link"], "retrieved": TODAY, "archives": []}
        copy = copies.get(item.get("store", ""))
        if copy:
            record["file"] = copy
        if "pages" in item:
            # Both executive orders are cut from the same Federal Register issue, which is their link.
            record["shares_link_with"] = [other["key"] for other in FEDERAL if "pages" in other and other["key"] != item["key"]]
        if item["served"]:
            record["rights"] = {"status": "no-permission-needed", "basis": "us-government-work",
                                "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).", "redistribution": True}
            record["jurisdictions"] = [{"level": "federal"}] + [{"level": "territory", "state": place} for place in item["places"]]
        else:
            record["rights"] = {"status": "no-permission-needed", "basis": "government-edict",
                                "basis_note": "Territorial law is a government edict with no copyright (Georgia v. Public.Resource.Org, Inc., 590 U.S. 255 (2020)). Linked, not served: territorial law stays link only on the site.",
                                "redistribution": False}
            record["jurisdictions"] = [{"level": "territory", "state": place} for place in item["places"]]
        if item["nations"]:
            record["tribes"] = item["nations"]
        record["topics"] = ["territories"]
        record["subjects"] = item["subjects"]
        record["access"] = {"open": True, "pull_from": ["free-web"]}
        record["found_in"] = [SESSION]
        where = ("The stored copy is GovInfo's slip of the Statutes at Large." if "granule" in item
                 else f"The stored copy is pages {item['pages'][0]}-{item['pages'][1]} of the Federal Register issue of July 3, 1951 ({FR_ISSUE} on GovInfo), cut unchanged." if "pages" in item
                 else f"Read from {item['source']}." + (" A private copy is stored; territorial law is linked, not served." if copy else " Linked only; no copy is stored."))
        record["notes"] = (f"Indigo Book citation: {item['cite']}. {item['why']} Territory: {places_note(item['places'])}. {where} "
                           f"Chosen by hand for corpus gap rank 22 (the territories' Indigenous land and self-government laws) on Dec. 15, 2026; "
                           f"generated by {SCRIPT}; the summary was written from the document's heading and section list, not a full reading (Unverified).")
        record["review"] = {"status": "unverified", "by": SCRIPT, "date": TODAY,
                            "checks": [{"check": "summary", "result": "missing", "detail": "Written from the heading and section list; not read in full by a person"}]}
        if path.exists():
            print(f"exists, left alone: {item['key']}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(dump(record), encoding="utf-8")
        out.append({"record": item["key"], "kind": item["kind"], "territories": ";".join(item["places"]), "title": item["title"],
                    "citation": item["cite"], "link": item["link"], "stored": item.get("store", "") if copy else "",
                    "served": "yes" if item["served"] and copy else "no"})
    attach_covenant(copies)
    ITEMS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with ITEMS_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(out[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(out, key=lambda row: (row["territories"], row["record"])))
    print(f"{len(out)} items; {sum(1 for row in out if row['stored'])} with stored copies")


def attach_covenant(copies: dict[str, dict]) -> None:
    """The Covenant's record links cnmilaw.gov; the bucket already serves GovInfo's slip (90 Stat. 263)."""
    path = SOURCES / "c/cnmi-covenant.yaml"
    text = path.read_text(encoding="utf-8")
    copy = copies.get("govinfo/STATUTE-90/STATUTE-90-Pg263.pdf")
    if not copy or re.search(r"^file:", text, re.M):
        return
    block = dump({"file": copy})
    text = re.sub(r"^(history:)", block + r"\1", text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8")
    print("attached the stored copy to cnmi-covenant")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("fetch", "file", "records"):
        sub.add_parser(name).add_argument("--work", required=True)
    args = parser.parse_args()
    {"fetch": fetch, "file": file, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
