---
id: 2026-12-13-indian-statutes
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/indian_statutes.py, ran it over the 2,548 Statutes at Large granules the corpus gap audit found uncited (research/data-roadmap/2026-12-13-corpus-gaps/statutes-at-large-not-held.csv), stored the PDFs, wrote the records and checked a sample of the duplicate matches by hand.
- kind: legal-database
  name: GovInfo (United States Statutes at Large)
  detail: The GovInfo API's granule summaries (api.govinfo.gov/packages/STATUTE-<volume>/granules/<granule>/summary) for each Act's title, date, chapter, class and law number, and each granule's PDF (www.govinfo.gov/content/pkg/STATUTE-<volume>/pdf/<granule>.pdf). All 2,548 downloaded (1.6 GB); 2,468 were new to the bucket, the rest already stored or identical to a stored file.
purpose: 'Trevor approved acquiring every gap in the corpus gap audit on Dec. 13, 2026 (research/analyses/2026-12-13-corpus-gaps.md). This session took gap rank 1: the Acts, resolutions and proclamations in the Statutes at Large whose GovInfo titles name Indians, tribes or nations and that no record cited.'
queries:
- Which Statutes at Large granules with Indian, tribal or nation names in their titles does no record cite
- Which of those are already held under another link (by key, or by volume, page and chapter)
sources_added: []
limits: 'Every record is Unverified. The list rests on a title search, so a few granules are sections or headings of larger Acts (for example the Revised Statutes title on Indian country) or name a place rather than a people. Nations were matched from titles by name only (280 records). The 33 treaties printed in the Statutes at Large (volume 7 and GovInfo''s TREATY class) got no records: they wait to be matched to the treaty records. Duplicate matching used record keys and the volume, page and chapter or date a record cites; a record that cites an Act only in its notes was not matched.'
---

# Indian Acts in the Statutes at Large

The corpus gap audit found 2,548 Statutes at Large granules on GovInfo whose titles name Indians, tribes or nations and that no record linked to (gap rank 1). This session stored every one and wrote records for those the site did not already hold.

## What was stored

All 2,548 PDFs were downloaded from GovInfo. 2,468 were new and went into the bucket under `govinfo/STATUTE-<volume>/<granule>.pdf`, the folder the other Statutes at Large copies use, each checked against its SHA-256 after upload. The rest were already stored, or are the same bytes as a stored file (GovInfo serves a few granules as one PDF). The download list, with each file's status, size and checksum, is `research/acquisition/statutes-at-large/manifest.csv`.

## What was written

2,404 new records:

| What GovInfo calls it | Records | Kind |
|---|---|---|
| Public law (every Act before 1901 counts here) | 1,982 | federal-statute |
| Private law | 177 | federal-statute |
| Joint resolutions, resolutions and other granules | 116 | federal-statute |
| Proclamation | 93 | executive-order |
| House concurrent resolution | 21 | congressional-document |
| Senate concurrent resolution | 15 | congressional-document |

By period: 13 before 1800, 49 from 1800 to 1824, 140 from 1825 to 1849, 171 from 1850 to 1874, 362 from 1875 to 1899, 404 from 1900 to 1924, 575 from 1925 to 1949, 413 from 1950 to 1974, 190 from 1975 to 1999 and 87 since 2000.

Keys follow the other statute records: `public-law-<congress>-<number>` and `private-law-<congress>-<number>` from the 57th Congress (1901) on, `act-<date>-ch-<chapter>` before it, `resolution-<date>-no-<number>` for numbered resolutions without a chapter, `proclamation-<number>`, and `h-con-res-<congress>-<number>` or `s-con-res-<congress>-<number>`.

## What was not written

`research/acquisition/statutes-at-large/not-written.csv` lists the 144 granules that got no new record:

- 111 Acts the site already held under another link, found by record key or by the volume, page and chapter (or date) a record cites. 33 of those records had no stored copy and now have this one.
- 33 treaties printed in the Statutes at Large. Their PDFs are stored; matching them to the treaty records is left for the treaty text review (`research/reviews/2026-11-28-treaty-text-matches.csv`).

## Running it again

```
python3 scripts/law/indian_statutes.py plan
python3 scripts/law/indian_statutes.py fetch --work DIR
python3 scripts/law/indian_statutes.py file --work DIR
python3 scripts/law/indian_statutes.py records
```

Every step resumes. `records` rewrites this session's records in place and keeps their keys.
