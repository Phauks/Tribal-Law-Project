---
id: 2026-12-13-interior-decisions
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/interior_decisions.py and scripts/law/interior_decision_items.py and ran them; no record was written by hand.
- kind: page-fetch
  name: www.doi.gov
  detail: The 101 volume PDFs of the Interior Library's Administrative Decisions collection (doi_decisions_001.pdf to doi_decisions_101.pdf), four at a time, one second apart, as robots.txt asks.
purpose: 'Trevor approved collecting all 23 gaps in the corpus gap list (thread "Find gaps in the Native law corpus", Dec. 13, 2026). This session collects gap 3, the 101 volumes of Decisions of the Department of the Interior (1881-1994), and gives each decision and opinion about Indian affairs that the project did not already hold a record and a copy of its own.'
queries:
- Every volume of Decisions of the Department of the Interior on the Interior Library's site (https://www.doi.gov/library/collections/law/decisions)
- Every decision and opinion printed in each volume, found by reading the scans' text, and which of them are about Indian affairs
sources_added: []
limits: 'Nobody has read the decisions, so every record is Unverified. Items were found and named by script from the scans'' text layer, which has misread letters (some names and keys keep them). An item ends where the script found the next one begins, so where it missed a start a copy holds more than one decision. Items were not checked against each volume''s table of decisions. Volume 96 (1989) is damaged on Interior''s server, so none of its items were read.'
---

# *Decisions of the Department of the Interior*: session notes

## What was collected

All 101 volumes, 5.5 GB, from the Interior Library (`www.doi.gov/sites/default/files/uploads/doi_decisions_NNN.pdf`; the older `doi.opengov.ibmcloud.com` address redirects there). Volumes 1-52 are the Land Decisions of 1881-1929 ("L.D."), volumes 53-101 the Interior Decisions of 1930-1994 ("I.D."). Each file was checked as a PDF of the size the server announced and stored in the bucket under `interior-decisions/volumes/` with its SHA-256. The download list is `research/acquisition/interior-decisions/manifest.csv`.

Volume 96 is damaged on Interior's server: the file has no page tree, so no reader opens it, and a second download gave the same bytes. It is stored as served and its record says another copy is needed.

## Finding the decisions

`scripts/law/interior_decision_items.py` reads each page's text (volumes 79-89 are printed in two columns and are read a column at a time), fixes each scan page's printed page from the running heads, and finds each item by its capitals caption and the mark that follows it: "Decided" and a date, the Land Decisions' "Secretary Lamar to Commissioner Sparks" letters, "Opinion" or "Instructions" and a date, a circular number, or a Solicitor's M-number. It found 10,992 items. On volume 90, compared by hand with the volume's table of decisions, it found all but two of 62 starts, five of them a page early (the caption at the foot of the page before).

An item is about Indian affairs when its caption names Indians, a tribe, a nation, allotments or Alaska Natives (506), when a headnote or syllabus heading does (68), or when it is a decision of the Interior Board of Indian Appeals or the Alaska Native Claims Appeal Board (189): 763 in all. Another 1,214 items use such words often in their text; they are listed as candidates in `research/acquisition/interior-decisions/items.csv` for a person to read.

## What got records

- 101 book records, one for each volume (`interior-decisions-volume-NNN`), with the stored volume.
- 533 records for the Indian affairs items the project did not already hold: 476 decisions (federal-case) and 57 opinions, instructions and circulars (federal-agency-document), each with a copy of its scan pages cut from the volume unchanged (`interior-decisions/items/<key>.pdf`).

Left out: 117 Board of Indian Appeals decisions that already have records from the Board's own files (those records already note "Also published at ... Interior Decisions"); 23 Solicitor's opinions already held from the 1917-1974 compilation and the Solicitor's index (the copies of 13 cut before this was noticed are filed under the existing records); 59 items about a child or a protected person (listed by citation only, with no copy and no record, as decision record 0057 directs); and 7 items whose caption the script could not read.

## Solicitor's opinions of 1975-1992

The volumes print few of the Solicitor's opinions of those years: the script found 27 M-numbers in volumes 81-99, and only a handful are about Indian affairs. The bound volumes are therefore not the source of the "not online" Solicitor's opinions of 1975-1992; most of those were never printed in them.
