---
id: 2026-12-15-state-indian-affairs-reports
date: '2026-12-15'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One helper session (Claude) looked for each state's report series from the survey of state attorney general opinion sites (research/acquisition/state-agency-law/attorney-general-survey.md on the project files mount, last column) and in the other states with Native nations, wrote scripts/law/state_indian_affairs_reports.py, ran it state by state, and added the State Indian Affairs Reports collection to the site. To learn what one Maine series is (the library's directory prints file names only), it read one short agency report whole (the Maine Department of Transportation's 2023 report, six pages) and counted the words "Public Advocate" in another; no model read any other report's text.
- kind: page-fetch
  name: State Indian affairs report listings
  detail: Each state's official report page, library list or mandated reports database, read by script with the agent "TribalLawProject/1.0 (research archive)" on Dec. 15, 2026, honoring robots.txt and its Crawl-delay (10 seconds on gotr.azgovernor.gov and tribalaffairs.ca.gov, at least one second between requests to any host). Each state's route is in the script's docstring.
purpose: 'Gap 18 of the corpus gap list (research/analyses/2026-12-13-corpus-gaps.md): state agency law, third part. The first two parts are the state administrative rules (research/sessions/2026/2026-12-15-state-rules-sweep.md) and the state attorney general opinions (research/sessions/2026/2026-12-15-state-attorney-general-opinions.md). This part lists the reports of state Indian affairs commissions and offices, and state agencies'' tribal consultation and government-to-government reports, as link-only records.'
queries:
- Which report series does each state's Indian affairs commission or office publish, and which state agencies publish yearly tribal consultation or government-to-government reports, on an official site a script may read
sources_added: []
limits: 'Titles, years and agencies are the listing''s words. Where a listing prints only a file name (Maine''s Tribal-State Collaboration Act reports) or only a year (New Mexico''s, North Carolina''s, Arizona''s archive), the record''s title describes the series and its notes say what the listing prints. Where the listing gives an agency only by its letters (Arizona, many Oregon reports, Maine''s file names), the record''s author is the agency''s full name from the script''s table; three Oregon agencies whose letters the session could not expand with confidence (BSPA, OPSC, OTLB) keep the letters. Issued dates are exact only where the listing prints one (Minnesota, the Maine commission); otherwise the record gives the year the listing names, the last year of a fiscal span. No report''s text was read for a record. Every record is Unverified and link only: it links the state''s own copy, and nothing is stored or uploaded. Older reports outside these listings (Minnesota''s council before 2011, Washington''s 2023 highlights, Utah''s reports to the Legislature) are not here.'
---

# Reports of state Indian affairs commissions and offices

The script (scripts/law/state_indian_affairs_reports.py) reads each state's listing (`list <state>`) and writes every report it lists, with its title, year, date where printed, agency and address, to research/state-indian-affairs-reports/<state>/reports.csv. `write <state>` turns that file into records of the kind state-agency-document (citation genre "Annual report" or "Report"), one per report: one a year, and one per agency a year where the series is per agency. The site lists them as the State Indian Affairs Reports collection under State law (every state-agency-document whose genre is not "Attorney general opinion"). Keys are `<state>-<series>-<year>[-<agency>]`; where one agency filed two documents in a year (Oregon), the second key ends in -2.

| State | Series | Years | Records |
| --- | --- | --- | --- |
| Oregon | Agencies' government-to-government annual reports under ORS 182.166, from the Legislative Commission on Indian Services' library (one per agency a year) | 2006-2025 | 695 |
| Arizona | Agencies' tribal consultation annual reports under A.R.S. 41-2051 (one per agency a year) | FY2023-FY2025 | 109 |
| Arizona | Governor's Office on Tribal Relations annual reports (formerly the Commission of Indian Affairs) | 2005-2015 | 11 |
| Arizona | State Museum's annual reports of discoveries under A.R.S. 41-844 | 2022-23 to 2024-25 | 3 |
| New Mexico | State-Tribal Collaboration Act reports: the Indian Affairs Department's own yearly report (2009-2026, none listed for 2017, 2020, 2021) and each agency's report for 2025 and 2026 (one for 2023) | 2009-2026 | 75 |
| New Mexico | Indian Affairs Department's State-Tribal Collaboration Act compilation reports | 2020-2024 | 5 |
| Maine | Maine Indian Tribal-State Commission annual reports and summaries of activities, from the commission's library | 1999-2025 | 13 |
| Maine | Agencies' biennial reports under the Tribal-State Collaboration Act, 5 M.R.S. section 11055, from the Law and Legislative Reference Library (one per agency) | 2023, 2025 | 32 |
| Montana | Governor's Tribal Relations Report under MCA 2-15-143 (with the 2005 appendix) | 2005-2026 | 23 |
| Montana | Tribal Financial Assistance Report | 2026 | 1 |
| Washington | Centennial Accord Agency Highlights (2023's link answers 404) | 2007-2026 | 19 |
| North Carolina | Commission of Indian Affairs annual reports | 2003-04 to 2024-25 | 14 |
| Minnesota | Indian Affairs Council report to the Governor and Legislature, from the Legislative Reference Library's mandated reports database | 2012-2026 | 9 |
| Minnesota | Indian Affairs Council: Dakota and Ojibwe language revitalization report; sunset review report | 2011 | 2 |
| Wisconsin | Department of Children and Families Agency Highlights for its yearly tribal consultation | 2024-2026 | 3 |
| California | Governor's Office of Tribal Affairs annual reports (2020, 2021) and the Tribal Nation Grant Fund annual report (FY 2020-21) | 2020-2021 | 3 |
| North Dakota | Indian Affairs Commission: fifty-year anniversary report (1999) and tribal court study (1985) | 1985, 1999 | 2 |
| Utah | Division of Indian Affairs annual report | 2018 | 1 |
| Total, 12 states | | | 1,020 |

## Notes by state

Oregon: the library is a SharePoint list paged by 30; the script follows its next-page address (24 pages, 695 files). The library's Department column is filled for the older reports only, so the agency comes from the title ("2025 Annual Report - ODVA") and the script's table of Oregon agencies; the Liquor Control Commission is called the Liquor and Cannabis Commission from 2021. Each record's notes give the library's own title, department, subject area and year.

Arizona: the agencies' reports are listed by the agency's letters only ("ADCRR Tribal Consultation Annual Report FY2023"); the script's table gives each agency's full name. The archive files are listed as "Annual Report 05" to "Annual Report 15" under the office that the page says was formerly the Commission of Indian Affairs.

New Mexico: the 2026 agency reports sit under "Reports from Other Agencies" with no year printed; the year is taken from the file name (FY26, 2026) or, failing that, the upload folder (2026). One of them is the Economic Development Department's FY23 report. The 2022 agency reports are offered only as one zip file (Agency-STCA-Reports-2022.zip) and are left out; the 2024 compilation report is a Word file.

Maine: the commission's own library (mitsc.org) gives each annual report's title and publication date and links the commission's file; the Law and Legislative Reference Library keeps deposit copies of most of them (lldc.mainelegislature.org/Open/Rpts/e78_m2m33_<years>.pdf), which these records do not link. The library's e78_m2m38_<year>_<agency>.pdf files are the agencies' Tribal-State Collaboration Act reports: the session read the Department of Transportation's 2023 report whole to learn what the series is (a report "AS REQUIRED UNDER Title 5, Chapter 376, Section 11055" to the committee of jurisdiction and the commission), and the OPA file names the Office of the Public Advocate. Other e78_m2 files in the directory (1952, 1977, 2002-2004, 2016, 2022 and one undated) have no title in the listing and were left out.

Minnesota: the mandated reports database (agency 659) lists the council's mandates; the detail page of each lists the reports received. The council's report to the Governor and Legislature appears under two mandates (Minn. Stat. 3.922, subd. 11, and 2011 1st Spec. Sess. ch. 10, art. 1, sec. 38); each report is kept once. The Legacy funding report mandate's only report received is the Minnesota Humanities Center's, so it is left out. The database reaches the council's reports from 2011 on; the survey's "1985 on" are in the library's catalog (Primo), which was not read.

Washington: the 2023 Agency Highlights link (goia.wa.gov/node/98) answers 404. The page also lists agencies' Centennial Accord plans and consultation policies, which are plans rather than reports and are left out.

Wisconsin: the Department of Children and Families posts the materials of each yearly tribal consultation; the Agency Highlights are the department's account of its year for the tribes. Its consultation action plans, agendas and briefings are left out.

North Dakota: the commission's publications page also lists the State of the Tribes addresses (Legislative journals) and a tribal program directory, which are not reports and are left out.

## Not read

| State or body | Why |
| --- | --- |
| Colorado Commission of Indian Affairs | ccia.colorado.gov answers 403 to robots.txt (the reports page, ccia.colorado.gov/initiatives/reports/, was not read). |
| California Native American Heritage Commission | nahc.ca.gov answers 403. |
| Michigan (Executive Directive 2019-17 consultation reports) | michigan.gov's terms forbid scripts; no request was sent. |
| Nebraska Commission on Indian Affairs | The nebraska.gov portal terms forbid bots; no request was sent. |
| Nevada Department of Native American Affairs | No report series on dnaa.nv.gov (its pages and its media list were read); the old Indian Commission's archives are at the State Library, not checked. |
| Utah, other years | Only the 2018 annual report is on indian.utah.gov; the division's reports to legislative interim committees (le.utah.gov) were not looked for. |
| South Dakota Department of Tribal Relations | No report series on sdtribalrelations.sd.gov. |
| North Dakota, a series | The Indian Affairs Commission posts no yearly report; the State Auditor's biennial audits of it were not looked for. |
| Idaho Council on Indian Affairs | A legislative council; its page lists no reports. |
| Oklahoma Secretary of Native American Affairs | No report series found (the survey; the Indian Affairs Commission was abolished in 2011). |
| Connecticut Indian Affairs Council | No report series found (the survey); portal.ct.gov/ciac returned an old-browser notice page. |
| Kansas, New York, Alaska | No state Indian affairs office with a report series (the survey). |
| Arizona before 2005, Washington 2023, Minnesota before 2011 | Not in the listings read (above). |

Nothing refused the script in the states read; the two 403s above came during the search for series, and nothing was retried.
