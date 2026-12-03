---
id: 2026-12-03-state-statutes-alabama-illinois
date: '2026-12-03'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session audited which states the state statutes sweep still lacks, wrote adapters for Alabama and Illinois in the shared pipeline (scripts/law/state_statutes/), ran it, read every reader verdict that said core or incidental and every strong hit a reader marked none, and settled two Illinois sections in research/state-statutes/il/settled.json. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, in batches of about 150, and gave each section a core, incidental or none verdict. The session also stored Missouri's 47 section texts, which the Missouri batch had left out.
- kind: page-fetch
  name: Legislatures' code services
  detail: 'Alabama: the Alabama Legislature''s Code of Alabama service (alaleg.gov/graphql), the data service its code page (alaleg.gov/code-of-alabama) loads its text from, read 500 sections a call, one call at a time, with a pause (Trevor approved this route on Dec. 3, 2026): 49,269 sections and 9,773 titles, chapters and articles. Illinois: the General Assembly''s file repository of the Illinois Compiled Statutes (ftp.ilga.gov/ILCS), updated Oct. 30, 2026 through Public Act 104-854, one HTML file for each chapter heading, Act title, article heading and section (80,315 files), in the order of its Section Sequence.txt. Missouri: the 49 section pages of revisor.mo.gov that the Missouri records need.'
purpose: 'Trevor asked on Dec. 3, 2026 to consolidate the remaining state statute work into one thread and to know the next step for each missing state. This session audited the 50 states, read Alabama and Illinois, and stored the missing Missouri texts.'
queries:
- Which states and territories the state statutes sweep still lacks, and what each needs
- Which sections of the Alabama and Illinois codes are Indian law, labeled core or incidental, by the Oklahoma pilot's method
- How well the keyword pass finds them in each state, measured on random samples of the other sections
sources_added: []
limits: 'Reader verdicts are Unverified until a person checks them (Trevor will review every state''s labels once all are in). Recall rests on samples of 300 non-hits near a strong hit and 300 other non-hits per state. Each record links to the official site and is not served (state statutes stay link only). Sections in force only. Illinois''s record links go to www.ilga.gov, which turns automated requests away, so they were not opened from this session.'
---

# State statutes sweep: the audit, Alabama and Illinois

The method is the one in the first sweep's notes (research/sessions/2026/2026-11-27-state-statutes-sweep.md) and in `scripts/law/state_statutes/README.md`. Each state's results are in `research/state-statutes/<state>/`, and the state notes the readers were given are in `research/state-statutes/reader-prompt.md`.

## Where the states stand

Before this session 41 states had adapters and records (11,202 state statute records). After it, 43 do. The other seven, and the reason for each:

| State | Why it is not read | Next step |
| --- | --- | --- |
| Arkansas, Georgia, Mississippi, Tennessee | The codes are online only on LexisNexis's free sites. The LexisNexis General Terms forbid access "via mechanical, programmatic, robotic, scripted or any other automated means" without written permission (§ 1.2(a), lexisnexis.com/terms/general, read Dec. 3, 2026), and the free Georgia site's own terms, as quoted in Public.Resource.Org's letter to Georgia of Feb. 25, 2021, forbid "any robot, spider, other automatic software or device". | Parked (Trevor chose to script them only if the terms allowed it, Dec. 3, 2026) |
| New Mexico | NMOneSource shows programs a captcha. | Trevor is saving the 81 chapter PDFs of the New Mexico Statutes Annotated 1978 by hand (Dec. 3, 2026); the chapter list is the Compilation Commission's Scope of Coverage page (nmcompcomm.us) |
| Indiana | iga.in.gov's data service needs an API key. | Trevor emails apitoken.request@iga.in.gov and sets `INDIANA_GENERAL_ASSEMBLY_API_KEY` |
| West Virginia | The Legislature's sites refused cloud sessions, GitHub's runners and, on Nov. 28, 2026, Trevor's computer. | Retry on Trevor's computer |

Pennsylvania is read only in part: its unconsolidated acts (palegis.us/statutes/unconsolidated, published act by act) are not read. The District of Columbia and the territories were never surveyed; whether to add them is Trevor's choice (asked Dec. 3, 2026).

| State | Sections in force | Strong hits | Weak-only hits | Indian law sections | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Alabama | 45,226 | 59 | 521 | 100 | 53 | 47 | 0 of 600 |
| Illinois | 65,657 | 93 | 496 | 120 | 19 | 101 | 0 of 600 |

## Alabama

The Legislature's code page is a script application that loads every section's text, history line and parent from its own data service; the service answers a page of sections at a time, so the whole code is about 120 calls. It answers only requests that carry the header its own page sends (`x-requested-with: XMLHttpRequest`). A section's first enactment is the session law at the head of its history line ("Acts 1984, No. 84-257"). Title 45 holds local laws for single counties, and two of its parts are Indian law: the Escambia County extradition of tribal fugitives to the Poarch Band of Creek Indians (§§ 45-27-84 to 45-27-84.10) and the Mobile County Indian commission for the MOWA Band of Choctaw Indians (§§ 45-49-30 to 45-49-30.07). The rest of the core sections are the Alabama Indian Affairs Commission (§§ 41-9-708 to 41-9-717), the Indian housing authorities (chapters 24-7 and 24-7A), the tribal police of the MOWA, Poarch and Ma-Chis Lower Creek tribes (§§ 36-21-120 to 36-21-128), the Indian heritage license plate (§§ 32-6-550 to 32-6-552) and the state's reservation of aboriginal mounds and burial sites (§ 41-3-1). The Indian Affairs Commission's creating section (§ 41-9-708) already had a record made by hand for the state-recognized tribes' pages (`alabama-code-41-9-708`); it is kept as it is (`HELD`), so 99 records are new. The readers marked no strong hit none, and neither recall sample found a miss.

## Illinois

The General Assembly's website turns automated requests away (it answered this session with an "Automated Request Blocked" page), and its robots.txt names the file repository at ftp.ilga.gov as the place for "automated / bulk data retrieval". Both servers omit their intermediate certificate (Sectigo Public Server Authentication CA OV R40), which the adapter fetches from the address the server's certificate names, as the Connecticut adapter does; that missing certificate, not a block, is why the fifty-state survey found Illinois unreachable. A first try ran from a temporary GitHub job on this branch, which found the repository; the download itself then ran from the cloud session, and the job was removed.

Each section file holds its citation ("(5 ILCS 430/5-15)"), notes such as "(from Ch. 1, par. 301)" and "(Section scheduled to be repealed on ...)", the section's number and catchline in their own tags, its text (sometimes two versions, before and after a Public Act) and its source notes. Older Acts print no catchline, so 19,333 sections in force have none. Section numbers are `<chapter>:<act>/<section>` and are cited "5 Ill. Comp. Stat. 430/5-15 (2026)". The source notes list only recent Public Acts, so no enactment years are recorded, and each section's Act stands in for its session law when the readers' recall pool looks for siblings.

Illinois has no federally recognized nation, and most of its Indian law is incidental: uniform acts' definitions that count tribes as a "state", orders of protection from tribal courts, unemployment rules for tribal employers, and minority categories. The core sections are the Native American Employment Plan Act (20 ILCS 60), the Native American Gaming Compact Act's approval rule (230 ILCS 35/1 and 35/5), the Human Skeletal Remains Protection Act's Native American provisions (20 ILCS 3440), the school units on Native American history and genocide (105 ILCS 5/27-505, 27-520 and 27-525), the Shabbona Lake land agreement with the Prairie Band Potawatomi Nation (20 ILCS 835/3b), Indigenous Peoples Day (5 ILCS 490/7) and the custody act's application to Indian tribes (750 ILCS 36/104). The readers marked eight strong hits none. Six are findings that cite Native Americans only in statistics, and the session agreed. Two were settled incidental, because a race category has legal effect there: the insurance producer examination's minority-examinee definition (215 ILCS 5/500-50) and the race categories officers must record in a traffic stop (625 ILCS 5/11-212). Neither recall sample found a miss.

## Stored texts

Each new record's section text is stored in the bucket (`texts.py run AL` and `run IL`, read from this session's downloads), and so are Missouri's 47, which had none (`texts.py run MO`, which asked revisor.mo.gov for 49 section pages). Fourteen state statute records still have no stored text; all were made by hand before the sweep and link to a chapter, a bill or another site rather than to one section.
