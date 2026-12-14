---
id: 2026-12-14-state-statutes-west-virginia
date: '2026-12-14'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote the West Virginia adapter in the shared pipeline (scripts/law/state_statutes/), ran it, checked the split against the site's sitemap, read the spot-check sample and every keyword hit's verdict, and settled one section in research/state-statutes/wv/settled.json. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, in five batches of about 125, and gave each section a core, incidental or none verdict.
- kind: page-fetch
  name: West Virginia Code online (West Virginia Legislature)
  detail: 'The 139 chapter pages of code.wvlegislature.gov and, for each of the 2,374 articles they list, the site''s own "Display all Article N Sections" answer (a POST to /wp-admin/admin-ajax.php with action get_all_sections), one request at a time with a half-second pause, on Dec. 13, 2026 (Pacific time). The 62 sections those answers leave out or print under a slip in the number were read from their own pages. The site publishes no terms of use, and its robots.txt excludes only /wp-admin/ (it allows admin-ajax.php).'
purpose: 'Trevor asked on Dec. 13, 2026 to try the browser for every missing state code; West Virginia came second, after New Mexico. Its Legislature''s sites had refused cloud sessions, GitHub''s runners and Trevor''s own computer on Nov. 28, 2026, but on Dec. 13 code.wvlegislature.gov answered cloud sessions, so no browser was needed.'
queries:
- Which sections of the West Virginia Code are Indian law, labeled core or incidental, by the Oklahoma pilot's method
- How well the keyword pass finds them, measured on random samples of the other sections
sources_added: []
limits: 'Reader verdicts are Unverified until a person checks them (Trevor will review every state''s labels once all are in). Recall rests on samples of 79 non-hits near a strong hit (every one there is) and 300 other non-hits. Each record links to the section''s own page and is not served (state statutes stay link only). Sections in force only. The site prints no history lines, so records carry no enactment year.'
---

# State statutes sweep: West Virginia

The method is the one in the first sweep's notes (research/sessions/2026/2026-11-27-state-statutes-sweep.md) and in `scripts/law/state_statutes/README.md`. West Virginia's results are in `research/state-statutes/wv/`, and the state note the readers were given is in `research/state-statutes/reader-prompt.md`.

| State | Sections in force | Strong hits | Weak-only hits | Indian law sections | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| West Virginia | 26,129 | 27 | 216 | 31 | 3 | 28 | 0 of 379 |

## The download

The New Hampshire and West Virginia session (research/sessions/2026/2026-11-28-state-statutes-new-hampshire-west-virginia.md) found both of the Legislature's hosts refusing every route on Nov. 28, 2026. On Dec. 13 code.wvlegislature.gov answered a cloud session, so the code was read by script after all. The site is a WordPress site. Its sitemap lists 139 chapters, 2,374 articles and 31,324 sections. Each article's page has a "Display all Article N Sections" button that asks the site for the whole article at once; the adapter makes the same call, with the headers the page sends (the site answers nothing without them), so the code took about 2,500 requests rather than one per section.

## The split

The combined answer prints each section's number and catchline as a heading ("§1-1-1. Counties comprising state of West Virginia.") and its text as paragraphs. Some articles print the heading as a paragraph or a larger heading instead, some numbers carry an en dash, a space or a stray "0", lower-case article letters ("18-2e-3c") or a parenthesized part ("§11-2-5(56)"), and a few sections are missing from their article's answer; the adapter mends the numbers, and reads the 62 missing sections from their own pages. The split finds 31,323 of the sitemap's 31,324 sections; the last one (8-29-8A) is the same page as § 8-29B-8a, which is read under its own article. Part titles inside an article ("PART 5. TEMPORARY RELIEF ...") are left out of the section texts. Sections whose text says they were repealed are not read (5,173); 21 are reserved. The site prints no history lines, so the recall pool of near non-hits is only the sections printed within two of a strong hit (79 in all, every one read).

## What the readers found

West Virginia has no federally or state-recognized tribe, and its Indian law is almost all incidental: uniform acts' definitions that count tribes as a "state" (custody, support, protective orders, guardianship, trusts, electronic transactions, disclaimers), the full faith and credit given to tribal protection orders, certified questions to and from a tribe's highest court, Indian Health Service programs as creditable health coverage, the motor fuel tax's treatment of reservations, minority business and racial profiling categories, a tribal identification card for sex offender registration, and the English-language law's carve-out for Native American languages. The three core sections are the protection of unmarked graves and human remains, with its rules for Native American sites and lineal descendants (§ 29-1-8a), the recognition of notarial acts under the authority of a federally recognized Indian tribe (§ 39-4-12) and the custody act's application to Indian tribes (§ 48-20-104).

The readers marked no strong hit none. The session settled one verdict: the readers marked § 2-2-1a core, but the section lists memorial days and weeks, one of which is Native American Indian Heritage Week, so its subject is observances in general and it is settled incidental. The 40 verdicts read at random all agreed, and neither recall sample found a miss.

## Stored texts

Each record's section text (catchline and text) is stored in the bucket at `state-statutes/wv/<record key>.txt` (`texts.py run WV`, read from this session's download) and checked there, and its SHA-256 is in research/capture-index.csv.
