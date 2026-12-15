---
id: 2026-12-15-state-attorney-general-opinions
date: '2026-12-15'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One helper session (Claude) wrote scripts/law/state_attorney_general_opinions.py from the survey of state attorney general opinion sites (research/acquisition/state-agency-law/attorney-general-survey.md on the project files mount), ran it state by state, read each state's selected titles for false matches, and added the source kind state-agency-document and the State Attorney General Opinions collection to the schema and the site. No model read any opinion's text.
- kind: page-fetch
  name: State attorney general opinion listings
  detail: Each state's official list or subject index of attorney general opinions, read by script with the agent "TribalLawProject/1.0 (research archive)" on Dec. 15, 2026, honoring robots.txt and its Crawl-delay (10 seconds on oag.ca.gov, at least one second between requests to any host). Each state's route is in the script's docstring.
purpose: 'Gap 18 of the corpus gap list (research/analyses/2026-12-13-corpus-gaps.md): state agency law, second part. The first part, state administrative rules, is research/sessions/2026/2026-12-15-state-rules-sweep.md. This part lists state attorney general opinions on Indian affairs as link-only records.'
queries:
- Which opinions in each reachable state attorney general's own listing, subject index or summary are about Indians, tribes, tribal governments or members, reservations, Indian country, Indian gaming or compacts, the Indian Child Welfare Act, Alaska Natives, Native Hawaiians or a nation by name
sources_added: []
limits: 'Selection is by the words of the attorney general''s own titles, subject lines, subject indexes and summaries (or, in Minnesota''s library database, the attorney general''s own subject codes); an opinion whose listing does not name Indian affairs is missed, and an opinion whose listing names them in passing is kept. No opinion''s text was read for a record. Every record is Unverified and link only: it links the state''s own page or file, and nothing is stored or uploaded. Dates are the listing''s; where a listing gives only a year (New York, some Connecticut and South Dakota opinions), the record gives the year. States whose site refuses scripts, closes its opinions in robots.txt or forbids scripts in its terms were not read (below).'
---

# State attorney general opinions on Indian affairs

The script (scripts/law/state_attorney_general_opinions.py) reads each state's listing (`list <state>`), keeps the opinions whose title, subject line, subject heading or summary uses an Indian law word (`INDIAN_WORDS`, `NATION_NAMES` and `QUALIFIED_NAMES`, less the places in `NOT_INDIAN`), and writes them with the words that matched to research/state-attorney-general-opinions/<state>/opinions.csv. `write <state>` turns that file into records of the new kind state-agency-document (citation genre "Attorney general opinion"), which the site lists as the State Attorney General Opinions collection under State law. Where a listing gives no title, or the attorney general's summary does not name Indian affairs, the script may read each opinion's whole text and lists those that use the words at least three times in candidates.csv, for a person to read; it writes no record for them.

| State | Route | Opinions listed | Indian law opinions (records) | Candidates |
| --- | --- | --- | --- | --- |
| Maine | Law and Legislative Reference Library master list (subject lines), 1874 on | 9,140 | 119 | 1 |
| Minnesota | Attorney General's list since 1993 (headnotes), and the Legislative Reference Library database by the Attorney General's Indian subject codes | 163 read (78 on the Attorney General's list, 85 under the Indian codes) | 81 | 24 |
| North Dakota | Cumulative Subject Index (INDIANS heading and other lines naming Indians or tribes), mapped to the opinions table | 6,824 | 48 | 0 |
| South Dakota | Official opinions by year (titles), 1968 on | 1,736 | 19 | 0 |
| Connecticut | Formal opinions by year (addressee and opening lines), 1990 on | 584 | 27 | 0 |
| California | Yearly index (question and conclusion), 1976 on | 1,982 | 11 | 0 |
| Arizona | azag.gov list ("Re:" subjects), 2011 on | 148 | 3 | 0 |
| Oregon | Department of Justice list (one-sentence summaries), 1997 on | 115 | 1 | 0 |
| New York | Opinions list read through its number filter (subject titles, abstracts, statutes) and the Native American Reservations subject view, 1995 on | 537 | 1 | 0 |
| Oklahoma | Opinion pages in oklahoma.gov's sitemap (meta description summaries), 2023 on | 77 | 1 | 5 |
| Kansas | ag.ks.gov list (summaries), 2023 on; Washburn Law School's copy (numbers only), 1974-1979 read whole for candidates | 2,416 (58 on ag.ks.gov, 2,358 at Washburn for 1974-1979) | 2 | 12 |
| Total, 11 states |  |  | 313 | 42 |

## Notes by state

Maine: the Attorney General's own page (www.maine.gov/ag) answers 403, so the library's master list is the route. Penobscot and Passamaquoddy are counted only when the next words are not a river, bay, county, company or district (the Passamaquoddy District Authority, the Passamaquoddy Water District and the Penobscot River opinions are left out). "Jurisdiction over certain reservations" (Aug. 5, 1937) is in candidates.csv: the subject line does not say which reservations and the scan's text layer is unreadable.

Minnesota: the library's codes are 240 (INDIANS) and its subheads, 208c, 218j9, 414a5, 490g, 494b18, 521o, 632d5 and 700a5. Four rows under 240 are only cross references to 335a (pensions for veterans of the Indian wars) and have no opinion. The 24 opinions under 217f3 ("LIQUOR LAWS 1933 - Sale - Minors - Indians & students") are candidates, because that heading joins three subjects. 414a-5 (May 4, 1993) is on both lists and is kept once, from the Attorney General's list.

North Dakota: the index writes some numbers two ways (92-01 and 92-1; 22-L-01 and 2022-L-01); the script matches them. The index covers about 1980 on, so older opinions are not reached. Each record's title is the first line the index prints for it under INDIANS (or its first matching line), and its notes give every index line for it.

South Dakota: the year list posts back on change (`__EVENTTARGET` dll_Years); the number column cuts three-digit numbers (75-14 for 75-141), so the number is taken from the title. The date is the first full date in each selected opinion's HTML text.

New York: robots.txt closes the paged list (`Disallow: /*?*page=`), so the list was read through its own number filter (year, then year and first digit), which reached all 537 opinions without a paged address. Tonawanda is counted only as the Tonawanda Seneca Nation or reservation (two opinions on the city and town were dropped).

Connecticut: each listing heading is the addressee and number; the selection reads the opening lines the year page prints. Dates are read from each selected opinion's page; the 2016-2018 opinions are scanned PDFs without text, so their records give the year.

Oklahoma: only 2023 on is on oklahoma.gov. The one record (2025-19) is the only summary that names Indian affairs; five more opinions use the words in their text (among them 2025-07 on gaming compacts and 2025-14 on pore space in Osage County) and are candidates.

Kansas: the Attorney General's own list (2023 on) prints a summary of each opinion, and two of them (2025-011, the Wyandotte Nation's request for a gaming compact; 2025-012, the Shawnee Indian Mission) name Indian affairs. Washburn Law School's copy of the older opinions prints only numbers, so each opinion is read whole for candidates.csv. That pass reads about 45 opinions a minute at one request a second; this session read 1974-1979 (2,358 opinions, `KANSAS_ARCHIVE_YEARS`) and stopped there. 1980-2023 remain: widen the range and run `list KS` again, and the pages already read come from the cache. Some candidates match only on Cherokee (Cherokee County, Kansas) or on a reservation that may not be an Indian one; the reading pass will set those aside. ksag.washburnlaw.edu leaves the DigiCert Global G2 TLS RSA SHA256 2020 CA1 intermediate out of its chain; the script fetches it from DigiCert and trusts it for that host only.

## Not read

| State | Why |
| --- | --- |
| Idaho | The opinion list is reachable, but every opinion post it links answers 404, so neither title nor text could be read. Opinions before 1985 are inside the annual reports, which were not read. |
| Wyoming | The opinion files are on Google Drive, whose robots.txt disallows the download address (`/uc`); the files were not read. |
| Nebraska, Michigan | Portal terms forbid scripts (nebraska.gov, michigan.gov). |
| Nevada; Oklahoma before 2023 (OSCN) | robots.txt `Disallow: /`. |
| Montana, New Mexico, Colorado, Alaska; Arizona before 2011 (Arizona Memory Project) | Bot challenges (Cloudflare, AWS WAF, DataDome). |
| North Carolina, Washington, Florida | 403 to our agent. |
| Texas | robots.txt closes the opinion pages (`/node/`) that tie a number to its year and summary. |
| Wisconsin, Utah | Not in this pass: Wisconsin's files sit behind ShareFile's JavaScript; Utah's opinions are not on the Attorney General's site. |

Nothing refused the script in the states read.
