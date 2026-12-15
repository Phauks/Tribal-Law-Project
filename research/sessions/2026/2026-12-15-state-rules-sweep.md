---
id: 2026-12-15-state-rules-sweep
date: '2026-12-15'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session extended the state statutes pipeline (scripts/law/state_statutes/) with a rules body (scripts/law/state_rules/), wrote the Washington adapter, probed every state's official administrative code host from the cloud and from GitHub's runners, read the spot-check samples and every strong hit a reader called none, and settled verdicts in research/state-rules/<state>/settled.json. Helper sessions (Claude) wrote the other states' adapters. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, each rule whole, and gave each a core, incidental or none verdict.
- kind: page-fetch
  name: Official state administrative codes
  detail: Each state's official online administrative code, read by script with the agent "TribalLawProject/1.0 (research archive)", on Dec. 15, 2026 (Pacific time). The host, route and robots.txt reading for each state are in scripts/law/state_rules/README.md and in research/state-rules/<state>/sweep.json.
purpose: 'Gap 18 of the corpus gap list (research/analyses/2026-12-13-corpus-gaps.md): state agency law. Trevor asked on Dec. 15, 2026 to begin on state agency law.'
queries:
- Which rules of each state's administrative code are Indian law, labeled core or incidental, by the state statutes sweep's method
- How well the keyword pass finds them, measured on random samples of the other rules
sources_added: []
limits: 'Reader verdicts are Unverified until a person checks them. Recall rests on samples of non-hits near a strong hit and of other non-hits. Each record links to the rule on the state''s official site and is not served (state agency law stays link only). Rules in force only. States whose official code is only on LexisNexis or Westlaw, or whose host refuses scripts or forbids them by its terms or robots.txt, are not read (listed below).'
---

# State rules sweep

The state rules sweep reads each state's administrative code with the state statutes sweep's method (research/sessions/2026/2026-11-27-state-statutes-sweep.md): a keyword pass splits the code into strong hits, weak-only hits, near non-hits and other non-hits; small-model readers read every hit and samples of the non-hits blind to their pool; the session reads a sample of their verdicts and every strong hit they called none. One change: the readers see every rule whole, never an excerpt (Trevor, Dec. 14, 2026: no document is cut for a model's reading), from a plain-text rendering wrapped at 120 characters that they page through 200 lines at a time (`scripts/law/state_rules/reading_text.py`). The reading instructions are research/state-rules/reading-instructions.md and the reader prompt, with each state's note, is research/state-rules/reader-prompt.md.

| State | Rules in force | Strong hits | Weak-only hits | Indian law rules | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Minnesota | 15,602 | 147 | 248 | 210 | 45 | 165 | 0 of 600 |
| South Dakota | 19,950 | 113 | 206 | 174 | 38 | 136 | 1 of 600 |
| North Dakota | 11,487 | 88 | 115 | 135 | 36 | 99 | 2 of 600 |
| Montana | 13,784 | 252 | 254 | 354 | 64 | 290 | 3 of 600 |
| Nebraska | 11,953 | 99 | 130 | 126 | 22 | 104 | 0 of 600 |
| New Mexico | 42,784 | 637 | 551 | 933 | 230 | 703 | 1 of 600 |
| Wyoming | 13,474 | 73 | 194 | 125 | 8 | 117 | 0 of 600 |
| Nevada | 30,729 | 128 | 241 | 153 | 69 | 84 | 0 of 600 |
| Connecticut | 14,287 | 40 | 157 | 85 | 47 | 38 | 0 of 508 |
| Maryland | 29,516 | 62 | 279 | 76 | 22 | 54 | 2 of 600 |
| Missouri | 5,741 | 38 | 131 | 42 | 2 | 40 | 0 of 424 |
| Delaware | 1,113 | 22 | 74 | 27 | 0 | 27 | 1 of 130 |
| Rhode Island | 1,158 | 36 | 112 | 41 | 2 | 39 | 0 of 159 |
| West Virginia | 1,460 | 22 | 149 | 26 | 1 | 25 | 0 of 155 |
| Mississippi | 25,096 | 157 | 419 | 177 | 37 | 140 | 1 of 500 |
| Iowa | 16,691 | 75 | 172 | 99 | 9 | 90 | 1 of 600 |
| Kansas | 9,328 | 34 | 86 | 43 | 2 | 41 | 0 of 600 |
| Alaska | 14,729 | 135 | 203 | 212 | 38 | 174 | 4 of 600 |
| North Carolina | 19,612 | 64 | 229 | 82 | 14 | 68 | 0 of 600 |
| Kentucky | 4,178 | 27 | 134 | 31 | 0 | 31 | 0 of 356 |
| Georgia | 12,926 | 23 | 220 | 38 | 15 | 23 | 0 of 396 |
| Louisiana | 26,206 | 106 | 406 | 136 | 22 | 114 | 0 of 600 |
| Hawaii | 11,775 | 68 | 254 | 277 | 221 | 56 | 2 of 411 (11 before the chapter fix below) |
| Florida | 14,822 | 68 | 457 | 78 | 3 | 75 | 0 of 600 |
| Oregon | 40,837 | 839 | 1,166 | 1,163 | 223 | 940 | 0 of 600 |
| South Carolina | 4,853 | 32 | 76 | 40 | 13 | 27 | 0 of 477 |
| Washington | 51,199 | 743 | 924 | 1,054 | 105 | 949 | 1 of 600 |
| District of Columbia | 20,359 | 25 | 275 | 21 | 0 | 21 | 0 of 507 |
| Virginia | 21,853 | 58 | 237 | 72 | 4 | 68 | 0 of 600 |
| Idaho | 8,453 | 69 | 142 | 110 | 37 | 73 | 1 of 486 |
| Alabama | 15,193 | 70 | 218 | 106 | 15 | 91 | 0 of 478 |
| Total, 30 states and the District | 531,148 |  |  | 6,246 | 1,344 | 4,902 |  |

"Rules in force" counts the sections each state's code prints as live (repealed, reserved and expired sections are left out). A recall-sample miss is a rule the keyword pass did not flag that a reader called core or incidental. Each state's results are in research/state-rules/<state>/indian-law-sections.csv and its records (kind state-regulation) in content/sources/.

## Settled verdicts

New Mexico: 12.2.7.6 NMAC, the objective of the rule on comparative price advertising for Native American jewelry, which a reader called none, is core like the rest of its part.

The other strong hits the readers called none were read again and the readers were right: race categories in workforce and statistics forms, reservation lines used only to draw hunting units, water segments and road closures, "IHS" meaning the International Hearing Society or intensive home services, and "BIA" in a bare list of abbreviations.

Mississippi: 16-4 chapter 1, which a reader called core, is none, because the source prints only the word "Repealed" and no rule text remains; 16-3 rule 12.1.3, a list of the statutory authorities for archaeology work that names the Native American Graves Protection and Repatriation Act among others, is incidental.

Oregon: OAR 257-055-0001, which bars staff of the State Police Tribal Gaming Section (the unit that oversees tribal casinos under the compacts) from gaming industry jobs, is incidental; OAR 410-200-0230, Medicaid verification that accepts an applicant's attestation of American Indian or Alaska Native status, is incidental, because that status carries the federal bar on premiums and cost sharing (42 U.S.C. § 1396o(j)).

## Hawaii chapter names

The first Hawaii recall samples found 11 Indian law rules the keyword pass missed (9 of 111 near non-hits, 2 of 300 other non-hits). Nine sat in two kinds of chapter: Title 10 (Department of Hawaiian Home Lands), whose files print no title name, and the community-based subsistence fishing area chapters (HAR chapters 13-60.8 to 13-60.11), which exist to protect Native Hawaiian fishing practices (Haw. Rev. Stat. § 188-22.6). The Hawaii adapter now names Title 10, the chapter-name pattern (`CHAPTER_LAW` in scripts/law/state_statutes/core.py) now matches "Community-Based Subsistence Fishing", and `batches HI --extend` sent the 17 newly flagged rules not yet read to a reader. Two misses remain outside any pool: HAR 13-60.4-2 (incidental, West Hawai‘i fishery area) and HAR 15-301-1 (core, the Kikala-Keokea housing loan fund).

## Known issues

Mississippi: the heading of 16-5 rule 19.1 reads "Event Rental", but its text is the archaeology collections policy; the parser took the heading from the wrong line. The record links to the right rule.

Hawaii: the sweep reads only the chapters published as text PDFs; 201 chapters are scanned images and need OCR first. West Virginia: 148 rules are scans and are not read.

Maryland: the official COMAR site publishes the text under a Creative Commons noncommercial share-alike license; records link only, as for every state.

Kentucky: 58 emergency regulations were treated as not in force, because each lapses unless an ordinary regulation replaces it.

## Washington, Virginia and the District of Columbia

Washington's rules were read from the Legislature's lawfilesext share (one page per section), because app.leg.wa.gov's robots.txt disallows all agents; 57,366 sections, 51,199 in force. Two strong hits a reader called none are settled as incidental (research/state-rules/wa/settled.json): WAC 222-12-044, which names tribal governments among the participants in forest practices cooperative forums, and WAC 173-26-191, which names tribes among the parties a shoreline cumulative-effects analysis may involve.

The District of Columbia's rules were fetched on GitHub's runners. The runner converted only part of the Word files before its LibreOffice step ended, so the rest (6,809) were converted in the cloud session from the same downloaded files; one (29-908) would not convert. Four contents entries print the section number without its title (2200 in chapter 29-22); the adapter puts the title back.

Virginia's rules were fetched on GitHub's runners at the Legislative Information System's 10-second Crawl-delay; 25,847 sections, 21,853 in force. Four rules are core: Medicaid participation by Indian Health Service facilities (12VAC30-10-290), reimbursement for Indian Health Service tribal 638 facilities (12VAC30-80-26), the State Medical Care Advisory Committee rule with its tribal consultation (12VAC30-10-40), and the sales tax rule on sales by Indians (23VAC10-210-750). The seven strong hits a reader called none mention Native people only as a race category on a data form, in a list of protected groups, in the title of a federal cost circular, or as history; they stay none.

## Idaho and Alabama

Trevor chose on Dec. 15, 2026 to read both. Idaho's rules were read from the Office of the Administrative Rules Coordinator's chapter PDFs (adminrules.idaho.gov/rules/current), listed by the Current Rules page's own service with the one-time page token the page hands every visitor; 370 chapters, 8,457 sections, 8,453 in force. The near sample's one miss is IDAPA 16.03.05.433, on Bureau of Indian Affairs adult custodial care and child welfare assistance payments, which names the Bureau only by its initials; the reader found it and it is a record.

Alabama's rules were read from the Legislative Services Agency's code site (admincode.alaleg.gov) through the service its pages load each rule from, with the request header the site's own script sends, as Trevor approved; 145 agencies, 2,395 chapters, 19,064 rules, 15,193 in force. The core rules include the Alabama Indian Affairs Commission's rules on recognizing tribes, bands and groups (chapter 475-X-3) and the Department of Human Resources' Indian Child Welfare Act chapter (660-5-36). The four strong hits a reader called none name Native people only as a code on a crime report or arrest form, the Bureau of Indian Affairs as one setting for teaching experience, or "IHS" as the International Hearing Society; they stay none.

## States not read

Each is listed with its reason in scripts/law/state_rules/README.md ("States not read"). In short: California, New York, New Jersey and Vermont publish their official codes only on Westlaw or LexisNexis, whose terms forbid scripts; Colorado's terms forbid automated reading; Arkansas, Oklahoma and Arizona serve a CAPTCHA or bot challenge; Maine, Massachusetts, Tennessee and Texas refuse scripts; Pennsylvania's and Ohio's robots.txt block every agent; Utah's rules service answers 500 to every request; Wisconsin and New Hampshire answer only GitHub's runners; Michigan's official app turns scripts away and its publisher claims copyright in the arrangement; Illinois (about 154 hours at its crawl delay) and Indiana wait on a longer run.

