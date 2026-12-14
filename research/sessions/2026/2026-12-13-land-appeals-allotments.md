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
- kind: archive
  name: Internet Archive (Wayback Machine)
  detail: 'The captures of the Board''s 302 selected decision files on www.oha.doi.gov (nearly all made Mar. 25, 2026), fetched Dec. 14, 2026 by the "fetch archived copies" GitHub job (scripts/captures/fetch_archived_copies.py), since this cloud cannot reach web.archive.org. The archive refused many connections, so it took five runs.'
- kind: archive
  name: Decisions of the Department of the Interior (Interior Library)
  detail: The 276 of the Board's decisions the volumes print (1970-1994), cut unchanged from the volumes the Interior Decisions collection stored (research/sessions/2026/2026-12-13-interior-decisions.md).
purpose: 'Corpus gap 21 (acquisition playbook, research/acquisition/playbook.md): the Interior Board of Land Appeals'' decisions on Native allotments, chiefly Alaska Native allotments under the Act of May 17, 1906, legislative approval under section 905 of the Alaska National Interest Lands Conservation Act, and the Alaska Native veterans'' allotments, with the Board''s decisions on Indian allotments on the public domain elsewhere. The project held none.'
queries:
- Every decision in the Board's chronological index, 1970 to Dec. 2026 (research/acquisition/ibla-alaska-allotments/decisions.csv)
- The Board's digest headings "Alaska / Native Allotments", "Alaska National Interest Lands Conservation Act / Native Allotments", "Alaska Native Veteran Allotment" and "Indians / Lands / Allotments on Public Domain"
- Decision names that follow the pattern of the allotment appeals ("Heirs of", "Estate of", the State of Alaska, an Alaska Native corporation or village)
sources_added: []
limits: 'Every record is Unverified: decisions were chosen by a script counting allotment words in their text, so a decision that speaks of an allotment only in passing can be in, and one that never says "Native allotment" three times can be out. Only the 302 decisions the digest or the decision''s name pointed to were read; the Board''s other allotment decisions, named for the applicant alone, were not. The child and protected person check holds back any decision whose text speaks of a minor, a guardian or a conservator, which in allotment appeals can be an applicant who applied as a minor long ago.'
---

# Interior Board of Land Appeals decisions on Native allotments: session notes

## How the Board lists its decisions

The Board's chronological index is on www.doi.gov, one page per calendar year since 1970 (`/oha/organization/ibla/Finding-IBLA-Decisions/Chronological-Index-of-Decisions/calendar-year-YYYY`). Each row gives the decision's name, the date decided and its citation, linked to the decision's PDF on www.oha.doi.gov (`/IBLA/Ibladecisions/117IBLA/117IBLA162.pdf`). It lists 10,903 decisions, 1 IBLA through 201 IBLA. The index gives no subject, and the names are the parties' alone ("STATE OF ALASKA", "HEIRS OF ...", or the applicant's name), so no name in it says "Native allotment".

The Board also publishes a subject digest on www.doi.gov (`IBLA-Digest.pdf`, 499 pages, 3,800 headnotes, decisions of Oct. 1999 to Oct. 2007, 151 IBLA to 172 IBLA). Its headings name the allotment programs.

www.doi.gov allows scripts (robots.txt with Crawl-delay 1). www.oha.doi.gov's robots.txt is `User-agent: *` / `Disallow: /` (last changed Aug. 31, 2023). The decision PDFs are there, so the script fetched none of them from that host. The project owner chose (Dec. 14, 2026) to take the Internet Archive's captures of those files instead, and to use the printed Interior Decisions volumes where they print a decision. The Board's search database is on the same host (port 8080); its robots.txt did not answer, and it was not used.

## What was built

`scripts/law/land_appeals_allotments.py` has five steps. `list` reads the index and the digest. `select` chooses the allotment decisions and writes `selected.csv` (with each decision's method, program and privacy hold) and `manifest.csv` in `research/acquisition/ibla-alaska-allotments/`. `fetch` asks each host's robots.txt before fetching, backs off on 429 and 5xx, checks `%PDF` and records each file's SHA-256. A disallowed file is marked `skipped`. `store` files the fetched PDFs in the bucket under `interior-board-of-land-appeals/`. `records` writes the source records and `research/land-appeals/held-back.csv`.

A decision is chosen when the digest files it under an allotment heading (confirmed), when its name says so (none did), or when its text speaks of a Native allotment, the 1906 Act, 43 U.S.C. § 270-1, section 905, the veterans' acts or 25 U.S.C. §§ 334, 336 (confirmed; the text step runs once copies can be taken). Names that follow the allotment appeals' pattern are listed as candidates, with no record, until their text is read. Each decision is tagged with its program: `alaska-1906-act`, `anilca-905`, `alaska-native-veterans`, `public-domain-allotment`, or `native-allotment` when the digest does not tell which.

## Results

- Listed: 10,903 decisions (1970-2026).
- Read: all 302 selected decisions, from the Internet Archive's captures (`archived` step; the manifest's note gives each capture's address). Interior Decisions prints 276 of the Board's decisions, cut by the `printed` step; their text decided nothing in the end, since the archive had every one the volumes and the selection share.
- Confirmed: 156 allotment decisions, 1975 to 2020: 44 by the digest's headings (43 of them also by text) and 112 by text alone ("Native allotment" at least three times, or the veterans' acts). 145 candidates were read and dropped; one digest headnote candidate (157 IBLA 302) was dropped too.
- Held back: 13, about a child or a protected person (`research/land-appeals/held-back.csv`). Their copies are stored but not served, and three records an earlier run wrote for 151 IBLA 16, 157 IBLA 210 and 171 IBLA 330 were removed.
- Already held: 3 printed in Interior Decisions already have records from that collection (41 IBLA 207, 56 IBLA 242, 83 IBLA 237); no second record was written.
- Records: 140, all Unverified, each with the archived copy. Topics: `alaska-native-allotments` 138, `alaska-native-allotment-act` 130, `anilca-905-legislative-approval` 71, `alaska-native-veterans-allotments` 17, `public-domain-allotments` 12; 4 note their printing in Interior Decisions.
- Stored: 157 files under `interior-board-of-land-appeals/` (the 156 confirmed and the dropped headnote candidate).

## Next

The Board's other allotment decisions are named for the applicant alone ("Mary Smith"), so finding them needs the text of all 10,903 decisions, which only the archive's captures could give (about 2 GB, several days of throttled runs). The 3 Interior Decisions records could take the Board's own copy as well.

The Indian Appeals decisions (scripts/law/ibia_decisions.py, Nov. 26, 2026) were fetched from www.oha.doi.gov under the same robots.txt, with a browser-like user agent. The owner should know.

The site's collections registry (`site/src/lib/server/collections.ts`) lists these records under "Other Court Cases". A collection of their own would need a predicate for the authority "Interior Board of Land Appeals", that authority left out of `other-court-cases`, and a `heldBack` count read from `research/land-appeals/held-back.csv`, like the Indian Appeals entry.
