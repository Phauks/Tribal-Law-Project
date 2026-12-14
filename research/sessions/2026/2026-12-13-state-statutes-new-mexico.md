---
id: 2026-12-13-state-statutes-new-mexico
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session saved the chapter PDFs of the New Mexico Statutes Annotated 1978 through Trevor's own browser, wrote the New Mexico adapter in the shared pipeline (scripts/law/state_statutes/), ran it, read the spot-check sample and every strong hit a reader marked none, and settled 34 sections in research/state-statutes/nm/settled.json. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, in 11 batches of about 144, and gave each section a core, incidental or none verdict.
- kind: page-fetch
  name: NMOneSource (New Mexico Compilation Commission)
  detail: 'All 84 chapter PDFs of the New Mexico Statutes Annotated 1978 (nmonesource.com/nmos/nmsa/en/<item>/1/document.do, 159 MB), saved one chapter about every 20 seconds in Trevor''s own Chrome with his approval (Dec. 13, 2026), because NMOneSource shows scripts a check that it is "for people, not programs". The site publishes no terms of use, and its robots.txt does not exclude the statutes. No check appeared. The SHA-256 of each PDF is in research/state-statutes/nm/chapter-pdfs.sha256.'
purpose: 'Trevor asked on Dec. 13, 2026 to read New Mexico from his browser, the last route open for the state after NMOneSource turned scripts away (Nov. 27, 2026).'
queries:
- Which sections of the New Mexico Statutes Annotated 1978 are Indian law, labeled core or incidental, by the Oklahoma pilot's method
- How well the keyword pass finds them, measured on random samples of the other sections
sources_added: []
limits: 'Reader verdicts are Unverified until a person checks them (Trevor will review every state''s labels once all are in). Recall rests on samples of 300 non-hits near a strong hit and 300 other non-hits. Each record links to its chapter''s page on NMOneSource, which has no stable address for one section, and is not served (state statutes stay link only). Sections in force only. The publisher''s annotations are left out of every stored text.'
---

# State statutes sweep: New Mexico

The method is the one in the first sweep's notes (research/sessions/2026/2026-11-27-state-statutes-sweep.md) and in `scripts/law/state_statutes/README.md`. New Mexico's results are in `research/state-statutes/nm/`, and the state note the readers were given is in `research/state-statutes/reader-prompt.md`.

| State | Sections in force | Strong hits | Weak-only hits | Indian law sections | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| New Mexico | 27,257 | 645 | 324 | 776 | 233 | 543 | 0 of 600 |

## The download

NMOneSource is the New Mexico Compilation Commission's free official site. On Nov. 27, 2026 it answered a script with a check that it is "for people, not programs", so the chapters were saved in Trevor's own browser, one chapter at a time with pauses of about 20 seconds. The list of chapters is the site's own (84 entries, among them chapters 22A, 24A, 32, 32A, 42A, 46A, 46B, 59 and 59A), and each chapter is one PDF. The Compilation Commission's "terms of use" link points to Lexum's terms for the separate my.NMOneSource account service, which no longer exists at that address; NMOneSource itself publishes none.

## The split

Each chapter PDF prints a section as its number and catchline ("1-1-1. Election Code."), its text, a "History:" line and then the publisher's ANNOTATIONS: notes, cross references, case notes and law review references. The adapter keeps the number, catchline, text and history line and leaves the annotations out. A section's first enactment is the first session law its history line names ("Laws 1969, ch. 240"), or the page of the territorial laws for the oldest ("Laws 1851-1852, p. 292"); 33 sections in force name neither in a form the adapter reads. Sections whose catchline says they were repealed, recompiled or transferred are not read (3,815). Section 11-13-2, the revenue sharing of tribal gaming revenue, prints a whole compact form with tables that come out of the PDF as columns of fragments; the reader still marked it core.

## What the readers found

The core sections include the Indian Affairs Department and the State-Tribal Collaboration Act, the Indian Education Act and the American Indian post-secondary education division, the Indian Family Protection Act (Chapter 32A, Article 28), the Native American Voting Rights Act (Chapter 1, Article 21A), the Tribal Infrastructure Act and Indian capital outlay funds, the Indian Arts and Crafts Sales Act (Chapter 30, Article 33), cigarette, gasoline and gross receipts tax rules for tribes and tribal land, the Indian water rights settlement fund, the Office of Indian Elder Affairs, the Museum of Indian Arts and Culture, the tribal libraries fund and the compact-negotiation and gaming revenue sections. The incidental sections give tribes, pueblos, tribal members, tribal courts or the Indian Affairs Department a specific role in a law about something else: seats on boards, agreements, tribal identification for voting, exemptions and notices.

The readers marked 34 strong hits none. The session read each again and settled them: 25 incidental (most are a seat for the secretary of Indian affairs or the department on a state board, which earlier states count as a role, as North Carolina's settled sections did for its Commission of Indian Affairs), one core (§ 66-8-137.4, whose stated purpose is traffic agreements with Indian tribes and pueblos), and eight none (county and authority boundaries traced along reservation lines, a state symbol, findings and race reporting categories). Neither recall sample found a miss.

## Stored texts

Each record's section text (catchline, text and history line) is stored in the bucket at `state-statutes/nm/<record key>.txt` (`texts.py run NM`, read from this session's PDFs) and checked there, and its SHA-256 is in research/capture-index.csv.
