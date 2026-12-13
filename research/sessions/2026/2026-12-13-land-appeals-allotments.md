---
id: 2026-12-13-land-appeals-allotments
date: '2026-12-13'
researchers:
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/land_appeals_allotments.py and ran it; no record was written by hand.
- kind: page-fetch
  name: www.doi.gov
  detail: The Interior Board of Land Appeals' chronological index (57 year pages, 1970-2026) and its subject digest (IBLA-Digest.pdf), one request at a time, a second apart (robots.txt Crawl-delay 1).
purpose: 'Corpus gap 21 (acquisition playbook, research/acquisition/playbook.md): the Interior Board of Land Appeals'' decisions on Native allotments, chiefly Alaska Native allotments under the Act of May 17, 1906, legislative approval under section 905 of the Alaska National Interest Lands Conservation Act, and the Alaska Native veterans'' allotments, with the Board''s decisions on Indian allotments on the public domain elsewhere. The project held none.'
queries:
- Every decision in the Board's chronological index, 1970 to Dec. 2026 (research/acquisition/ibla-alaska-allotments/decisions.csv)
- The Board's digest headings "Alaska / Native Allotments", "Alaska National Interest Lands Conservation Act / Native Allotments", "Alaska Native Veteran Allotment" and "Indians / Lands / Allotments on Public Domain"
- Decision names that follow the pattern of the allotment appeals ("Heirs of", "Estate of", the State of Alaska, an Alaska Native corporation or village)
sources_added: []
limits: 'The decisions'' own text was not read and no copy is kept: the Office of Hearings and Appeals'' robots.txt (www.oha.doi.gov, where every decision PDF sits) says "Disallow: /" for every agent, and the project honors robots.txt. So only the decisions the Board''s digest files under an allotment heading (Oct. 1999 to Oct. 2007) are confirmed and have records; the rest of the Board''s allotment decisions, most of them named for the applicant alone, cannot be found from the index. Every record is Unverified, and the child and protected person check used only each decision''s name and the digest''s headnotes.'
---

# Interior Board of Land Appeals decisions on Native allotments: session notes

## How the Board lists its decisions

The Board's chronological index is on www.doi.gov, one page per calendar year since 1970 (`/oha/organization/ibla/Finding-IBLA-Decisions/Chronological-Index-of-Decisions/calendar-year-YYYY`). Each row gives the decision's name, the date decided and its citation, linked to the decision's PDF on www.oha.doi.gov (`/IBLA/Ibladecisions/117IBLA/117IBLA162.pdf`). It lists 10,903 decisions, 1 IBLA through 201 IBLA. The index gives no subject, and the names are the parties' alone ("STATE OF ALASKA", "HEIRS OF ...", or the applicant's name), so no name in it says "Native allotment".

The Board also publishes a subject digest on www.doi.gov (`IBLA-Digest.pdf`, 499 pages, 3,800 headnotes, decisions of Oct. 1999 to Oct. 2007, 151 IBLA to 172 IBLA). Its headings name the allotment programs.

www.doi.gov allows scripts (robots.txt with Crawl-delay 1). www.oha.doi.gov's robots.txt is `User-agent: *` / `Disallow: /` (last changed Aug. 31, 2023). The decision PDFs are there, so the script fetched none of them. The Board's search database is on the same host (port 8080); its robots.txt did not answer, and it was not used.

## What was built

`scripts/law/land_appeals_allotments.py` has five steps. `list` reads the index and the digest. `select` chooses the allotment decisions and writes `selected.csv` (with each decision's method, program and privacy hold) and `manifest.csv` in `research/acquisition/ibla-alaska-allotments/`. `fetch` asks each host's robots.txt before fetching, backs off on 429 and 5xx, checks `%PDF` and records each file's SHA-256. A disallowed file is marked `skipped`. `store` files the fetched PDFs in the bucket under `interior-board-of-land-appeals/`. `records` writes the source records and `research/land-appeals/held-back.csv`.

A decision is chosen when the digest files it under an allotment heading (confirmed), when its name says so (none did), or when its text speaks of a Native allotment, the 1906 Act, 43 U.S.C. § 270-1, section 905, the veterans' acts or 25 U.S.C. §§ 334, 336 (confirmed; the text step runs once copies can be taken). Names that follow the allotment appeals' pattern are listed as candidates, with no record, until their text is read. Each decision is tagged with its program: `alaska-1906-act`, `anilca-905`, `alaska-native-veterans`, `public-domain-allotment`, or `native-allotment` when the digest does not tell which.

## Results

- Listed: 10,903 decisions (1970-2026).
- Confirmed by the digest's headings: 44 decisions, 151 IBLA 16 (1999) to 172 IBLA 280 (2007). By program, counting a decision under each program it names: 1906 Act 25, veterans' allotments 16, section 905 9, program not told 8, public domain allotments 1 (158 IBLA 260).
- Candidates: 257 by name and 1 by a digest headnote that mentions an allotment only in passing (157 IBLA 302, a village eligibility case).
- Held back: none, though only the names and the digest's headnotes could be checked.
- Fetched and stored: none (robots.txt). All 302 manifest rows are `skipped`.
- Records: 44, all Unverified, with no stored copy. Topics `alaska-native-allotments` (or `public-domain-allotments`), a tag for each program, and `interior-board-of-land-appeals`.

## Next

The project owner should decide whether the Board's files may be taken some other way, since www.oha.doi.gov asks scripts to stay out. The Internet Archive holds copies (its availability service lists 117 IBLA 162, captured Mar. 25, 2026), but web.archive.org reset this cloud session's connections. The Department's *Decisions of the Department of the Interior* (gap 3, another thread) reprints some of the Board's decisions and could confirm those by text. Once text can be read, run `fetch` and then `select` again: the text method confirms or drops the 258 candidates, and the volumes before 151 IBLA and after 172 IBLA (most of the Alaska allotment appeals, from the 1970s to the 1990s) need a full text reading, since the index alone cannot find them.

The Indian Appeals decisions (scripts/law/ibia_decisions.py, Nov. 26, 2026) were fetched from www.oha.doi.gov under the same robots.txt, with a browser-like user agent. The owner should know.

The site's collections registry (`site/src/lib/server/collections.ts`) would list these records under "Other Court Cases". A collection of their own would need a predicate for the authority "Interior Board of Land Appeals", that authority left out of `other-court-cases`, and a `heldBack` count read from `research/land-appeals/held-back.csv`, like the Indian Appeals entry.
