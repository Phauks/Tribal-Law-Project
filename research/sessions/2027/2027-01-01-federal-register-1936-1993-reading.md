---
id: 2027-01-01-federal-register-1936-1993-reading
date: '2027-01-01'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: Claude Haiku 5.5 read each document whole; Claude Sonnet read 88 of the longest again and joined the part readings of 338 very long ones; Claude Opus sorted the unclear answers and titled the notices cut out by hand; a script checked each answer against the document's own text. No person has checked an answer.
- kind: page-fetch
  name: govinfo.gov
  detail: The 6,828 issue PDFs, read again by the corrected script.
purpose: 'Give the 1936-1993 Federal Register records titles, authors, topics and nations read from the whole document, take down the records that describe a neighbor''s paper, and write records for the Native notices the first cut joined to a neighbor or left without one.'
queries: []
sources_added: []
limits: 'Every record is Unverified. Titles, authors and kinds come from a model''s reading of the scan''s text, which has reading errors; no person has compared them with the printed pages. 10 very long records have not been read. Nations are linked only where a name fits one profile.'
---

# Reading the Federal Register documents of 1936-1993: session notes

This continues the [first cut](../2026/2026-12-13-federal-register-1936-1993.md) of Dec. 13-14, 2026.

## What the reading found

Each document was read whole and its answer kept in `research/acquisition/federal-register-1936-1993/readings.csv` (title, author, kind, topics, nations, and whether the document is about Native people, affects them, names them in passing, or does not concern them). The reading showed two faults of the first cut. It joined some notices to the ones printed beside them where the scan lost a filing line. It also kept some papers only because the next notice on the page names Indians.

## The second cut

`scripts/law/federal_register_issues.py cut --again` reads every issue with both faults corrected. `scripts/law/federal_register_additions.py` stores what it found and brings the records into line; `additions.csv` lists each document with the decision and its reason.

- 4,338 new records: 2,111 documents the second cut found, and 2,227 stored on Dec. 14, 2026, without a record. By decade: 90 from the 1930s, 155 from the 1940s, 339 from the 1950s, 452 from the 1960s, 1,400 from the 1970s, 1,257 from the 1980s and 645 from 1990-1993. Of these, 1,202 link at least one nation.
- 1,476 records taken down because the file holds a paper that does not concern Native people (a neighbor's paper, an order form, or a place name such as the Indian Point nuclear plant), or because a clean cut of the same notice replaces it. Their files stay in the bucket, without a record.
- 20 documents kept out for review.
- 404 documents the second cut found that do not concern Native people or name them only in passing; they are listed and not stored.

## Where the records stand

12,405 records come from these issues: 7,281 about Native people or nations, 4,229 that affect them, 626 that the reading says name them in passing, do not concern them, or could not settle, and 269 not read. 3,586 link at least one nation, and 11,248 have a topic. The 626 stay up until someone looks at them, because the scan's text names Indians or tribes and a model's answer alone does not take a record down. 72 records, nearly all of them unread, still have no title.

## Settling the unclear records

Later on Jan. 1, 2027, a script and a second reading settled some of the records that the first reading left open.

- 109 more records were taken down. For 80, the only matches in the text are place names, species, survey lines or the name of a housing office. Two models read 23 others whole, and both found no Native people in them or only a passing name. Another is a coal price schedule whose Native matches are all names of mines, companies and places. Another is a list of surplus federal buildings. The last 4 are several papers cut as one, and the Native notice in each already has its own file and record.
- 8 records have new titles, topics and nations. In 5 of them the second reading found that the paper is about or affects Native people after all. The other 3 are long documents read whole for the first time.

There are now 12,307 records: 7,292 about Native people or nations, 4,235 that affect them, 519 still unclear, and 261 not read. 3,600 link at least one nation, and 11,081 have a topic.

## The very long documents and the last unclear records

On the same day, models read two more groups: 816 short documents (the unclear records, and stored files without a record that no one had read) and 208 of the 338 very long documents. Claude Haiku read each short document whole. It read the long ones in consecutive stretches with nothing left out, and Claude Sonnet joined the stretches into one answer. Sonnet also read a sample of the short ones again.

An answer that a paper names Native people "only in passing" did not settle whether its record should stay, so those papers were sorted by one rule. A record comes down when every Native word is the name of a place, company, species or office title, a standard paragraph, an address list, or the country India. It stays, labeled as affecting Native people, when the paper acts on an Indian office, land or claim, carries out the Alaska Native Claims Settlement Act, deals with a particular nation or reservation, or sets rules for Indian housing authorities.

- 379 records were taken down: 354 whose own paper does not name Native people or names them only in passing, 21 that hold several papers cut as one where the Native notice now has its own file, and 4 that a cleaner cut replaces.
- 46 records were added. 9 are documents that only the second cut found, 15 were stored without a record, and 22 are notices cut out of a file where the cutter ran two papers together, such as Public Land Order 2007 of 1959, which added land in Utah to the Navajo Reservation.
- 358 stored files without a record stay without one: 321 do not concern Native people or name them only in passing, and in 37 the Native notice beside the paper already has its own file.
- About 270 records have new titles, topics or nations. In the record for FR Doc. 85-9000, the title now names the notice of Indian estates in the file instead of a Medicare notice.

## The last of the very long documents

The other 130 very long documents were read the same way, later on the same day. So was the 1970 guide to record retention (Feb. 21, 1970), which the list of very long documents had missed. Of the 130, 124 concern or affect Native people and 6 do not.

- 24 records were added: 16 documents that the second cut found, and 8 papers cut out of a file where the cutter ran papers together. One of the 8 is the 1992 notice that approved the Cocopah Indian Tribe's gaming compact with Arizona, which stood behind 50 pages of a securities list.
- 17 records were taken down: 5 whose own paper does not concern Native people or names them only in passing, 11 that a cleaner cut replaces, and 1 that held several papers.
- About 100 records have a title, author, topics or nations for the first time.
- The Federal Acquisition Regulation of 1983 (FR Doc. 83-25334) is one document again. The scan holds a page from a later issue, which had split it in two.

There are now 11,970 records: 7,352 about Native people or nations, 4,607 that affect them, 10 not read, and 1 unsure. 3,707 link at least one nation, and 11,500 have a topic.
