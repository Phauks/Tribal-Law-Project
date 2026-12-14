---
id: 2026-12-13-oversight-reports
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/oversight_reports.py and ran it; no record was written by hand.
- kind: other
  name: GovInfo API (api.govinfo.gov)
  detail: With the project's free api.data.gov key (DATA_GOV_API_KEY). Its search, each candidate's text and its PDFs in the GAO Reports collection (GAOREPORTS, about 16,600 products, 1994-2008).
- kind: library-database
  name: ERIC (api.ies.ed.gov/eric and files.eric.ed.gov)
  detail: The Education Department's library, which keeps the full text of the Accountability Office's reports on education, Indian education among them, from 1972 to 2026.
- kind: page-fetch
  name: Inspectors General's websites
  detail: www.doioig.gov (sitemap, report lists for the Bureau of Indian Affairs and the Special Trustee, report pages and PDFs, 30 seconds apart as its robots.txt asks; some of its PDFs are linked from www.oversight.gov, which serves files to scripts), oig.hhs.gov (its Indian Health Service list and its search), oig.justice.gov (sitemap, report pages, PDFs and legacy pages; its newer PDFs are served from www.oversight.gov), oig.treasury.gov (report tables).
purpose: 'Corpus gap 19 (research/analyses/2026-12-13-corpus-gaps.md): the Government Accountability Office''s and the Inspectors General''s reports on Native affairs. Trevor approved collecting it on Dec. 13, 2026, by script only (research/acquisition/playbook.md).'
queries:
- 'GovInfo search, collection GAOREPORTS: title or full text holding Indian, Indians, tribal, tribe, tribes, Native American(s), Alaska Native(s), Native Hawaiian(s), Navajo, Cherokee, Sioux, Pueblo, Apache, Hopi, Choctaw, Seminole, Chickasaw, Rancheria, Eskimo, Osage, Chippewa or Lumbee (2,153 candidates)'
- 'ERIC: publisher or institution "Government Accountability Office" or "General Accounting Office", with the same words (47 candidates)'
- 'doioig.gov: every report address in its sitemap (2,884) that names Native people, a nation, BIA, BIE or OST, and its report lists for the Bureau of Indian Affairs and the Special Trustee for American Indians'
- 'oig.hhs.gov: its list for the Indian Health Service, and its search for tribal, tribe, tribes, Indian, Alaska Native, Native Hawaiian and Native American'
- 'oig.justice.gov: every report address in its sitemap (3,120) that names Native people, a nation, a pueblo, a rancheria or a reservation'
- 'oig.treasury.gov: its tables of audit, CARES Act, investigation and other reports'
sources_added: []
limits: 'Records are generated from each office''s own listing and are Unverified. GovInfo''s GAO collection ends in 2008 and gao.gov refuses scripts, so the Accountability Office''s reports after 2008 are here only when ERIC keeps them (education reports). A product is kept from GovInfo when its title names Native people or a nation, or its summary names them twice, once at least as a people or program; one that mentions them only in its body is listed in the review file, not kept. GovInfo has no PDF of 12 early products and keeps only their summaries, and the Justice Inspector General''s audits before about 2009 are web pages of their executive summaries. oversight.gov''s pages and the Education Department''s Inspector General answer scripts with 406, so their own lists were not read.'
---

# Accountability Office and Inspector General reports: session notes

## What was built

`scripts/law/oversight_reports.py` lists each office's candidates, decides which are about Native affairs, writes every candidate and the decision on it to `research/reviews/2026-12-13-oversight-reports.csv`, keeps the download list `research/acquisition/oversight-reports/manifest.csv` (playbook section 2: resumable, each file's type checked and its SHA-256 kept), stores each copy in the bucket under `oversight-reports/<key>.pdf` (or `.html` for a report kept as a web page), adds it to the capture index and writes one source record for it.

A report is kept when its title names Native people or a nation (the tests of `scripts/law/congressional_documents.py`, with "Indian Ocean", "Apache helicopter", "Sioux City" and a county's name taken out), when the office filed it under the Bureau of Indian Affairs, the Indian Health Service or the Special Trustee for American Indians, or, for an Accountability Office product, when GovInfo's summary of it names Native people twice.

Records are kind `federal-agency-document`. An Accountability Office record has genre `Government Accountability Office report`, `testimony` or `Comptroller General decision`, and its author is the U.S. General Accounting Office before July 7, 2004 and the U.S. Government Accountability Office after; its key is `gao-<number>` (`gao-05-290`, `gao-t-rced-99-287`, `gao-b-261111`), or `gao-<ERIC number>` when ERIC gives no report number. An Inspector General record has genre `Inspector General report`, its office as author, and the key `inspector-general-<department>-<report number>`. Both are served (United States government works, 17 U.S.C. § 105). The Statistics page counts them as two new collections, Government Accountability Office Reports and Inspector General Reports.

## Results

- Accountability Office: 146 products kept of 2,193 candidates (116 from GovInfo, 1993-2008, and 30 from ERIC, 1972-2026), 174 MB.
- Health and Human Services Inspector General: 111 reports kept of 233 candidates (1988-2026), 199 MB.
- Justice Inspector General: 99 reports kept of 102 candidates (1996-2026), 128 MB.
- Treasury Inspector General: 22 reports kept (Coronavirus Relief Fund reviews of nations' spending), 20 MB.
- Interior Inspector General: 366 reports kept of 463 candidates (1993-2026), 474 MB. doioig.gov lists many reports twice, from two site migrations (the same title and number, or the same PDF, under a second address ending in -0 and dated a day apart); the twins are left out in the review file. Ten report pages linked a PDF that answered 404 (an old www.doi.gov/oig address or a space encoded twice); nine were found at the same file name in doioig.gov's 2021-migration folder. One, Q-IN-OST-0001-2009 (the Special Trustee's trust fund statements for 2009), is served as application/pdf but begins with null bytes, so it is not kept.
- In all: 744 files, 996 MB, in the bucket under `oversight-reports/`, each with a capture index row and a source record.

## Next

- The Accountability Office's reports after 2008 outside education: gao.gov refuses scripts (403 on every page, PDF and its robots.txt, Dec. 13, 2026). Its reports RSS feed answers but lists only the latest 25.
- Other Inspectors General with tribal programs: Housing and Urban Development (Native American housing block grants), Agriculture, Environmental Protection, Homeland Security (FEMA) and the Treasury's Inspector General for Tax Administration (the IRS's Indian Tribal Governments office).
- A reading of the review file's left-out candidates whose text names Native people often (Bilingual Voting Assistance, the Treaty of Guadalupe Hidalgo land grants).
