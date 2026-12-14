---
id: 2026-12-13-attorney-general-opinions
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/attorney_general_opinions.py and ran it. No model read any opinion; finding, choosing and cutting the opinions were all done by the script.
- kind: archive
  name: Internet Archive, item op-atty-gen
  detail: 'All 43 volumes of the Official Opinions of the Attorneys General of the United States (https://archive.org/details/op-atty-gen, 001.pdf to 043.pdf, 1.4 GB), downloaded by script on Dec. 13, 2026, four streams one second apart.'
- kind: page-fetch
  name: U.S. Department of Justice, Office of Legal Counsel, Opinions by Volume (justice.gov)
  detail: 'Volumes 1-44 (with 4A and 4B) and the supplemental volume of 1933-1977 opinions (https://www.justice.gov/olc/opinions-volume), downloaded by script on Dec. 13, 2026, one request at a time 10 seconds apart (the Crawl-delay in justice.gov''s robots.txt).'
purpose: 'Corpus gap 14 (research/analyses/2026-12-13-corpus-gaps.md, item 6): the opinions of the Attorney General and the Office of Legal Counsel on Indian affairs, of which the project held none. Collected by script under the acquisition playbook (research/acquisition/playbook.md).'
queries:
- Which Attorney General and Office of Legal Counsel opinions are about Indian affairs, by the words of their titles and how often their text uses Indian-affairs words
sources_added: []
limits: 'Opinions were found and chosen by a script reading each volume''s text layer, so boundaries, titles, dates and pages can be wrong, and an opinion whose title and text do not use the script''s words is missed. Every record is Unverified. Opinions since 2021 (not yet in a bound volume) were not collected: justice.gov refuses addresses with a query, so its list of single opinions cannot be paged by script.'
---

# Attorney General and Office of Legal Counsel opinions: session notes

365 opinions on Indian affairs now have records (`content/sources/a/attorney-general-opinion-*.yaml` and `content/sources/l/legal-counsel-opinion-*.yaml`), each with its own PDF cut from its volume, and all 89 volumes are kept whole in the bucket.

## What was fetched

The download list is `research/acquisition/attorney-general-opinions/manifest.csv` (89 rows, all done). Files are under `attorney-general-opinions/` in the bucket: `volumes/` holds the 89 volumes as downloaded (1.6 GB), and `opinions/` holds 365 single opinions cut from them by page range (about 120 MB). Each file is in the capture index with its SHA-256.

| Series | Volumes | Opinions found | On Indian affairs | By title | By text only |
| --- | --- | --- | --- | --- | --- |
| *Official Opinions of the Attorneys General* (1789-1982) | 43 | 7,383 | 343 | 298 | 45 |
| *Opinions of the Office of Legal Counsel* (1977-2020) | 45 | 1,306 | 22 | 20 | 2 |
| Supplemental volume 1 (1933-1977) | 1 | 66 | 0 | 0 | 0 |

## How the script chose them

- **Attorney General volumes.** Each opinion opens with its heading in capitals, a syllabus, and the office and date ("ATTORNEY GENERAL'S OFFICE, May 14, 1857."; from volume 39 the date alone). The script finds each dateline, takes the heading above it, and runs the opinion to the next heading. The printed page comes from the running heads.
- **Office of Legal Counsel volumes.** The table of contents gives each opinion's title, date and printed page; each opinion begins on a new page.
- **Indian affairs.** An opinion is kept when its title names Indian affairs (the script's `SUBJECT_WORDS`: Indian, tribe, tribal, Alaska Native, Native Hawaiian, pueblo, reservation (Indian), gaming, and the names of many nations), or when its text uses words such as "Indians", "tribe" and "Indian country" at least eight times and at least three times a page.
- **Records.** Keys are `attorney-general-opinion-<volume>-op-atty-gen-<page>` and `legal-counsel-opinion-<year>-<slug>`. Each record links to its page in the volume (`#page=`), carries the Indigo Book citation ("Christian Indians, 9 Op. Att'y Gen. 24 (1857)") and the stored file, and names any nations its title matches.

## Known problems for the reviewer

- Three Attorney General cuts run long (2 Op. Att'y Gen. 110, 57 pages; 7 Op. Att'y Gen. 174, 66 pages; 26 Op. Att'y Gen. 123, 43 pages), where the script missed the next opinion's heading.
- An opinion's first or last page may also hold its neighbor's end or start; the cut keeps the whole page.
- Titles of the older volumes were set from capitals into title case; some keep the scan's misreadings ("Pottawa. Tomies"), and a few Office of Legal Counsel titles keep spaces inside words. Three opinions have no title and seven no date.
- The 45 opinions kept for their text alone are the likeliest to be off topic (for example, opinions on claims or accounts that mention Indian funds).

## Hosts

- `www.justice.gov`: robots.txt asks for a 10-second Crawl-delay and forbids `?page=`; its edge answers 403 to any address with a query (the sitemap's pages, the opinions list's search), so only the first page of the list of single opinions can be read. Whole-volume PDFs (`/media/<id>/dl`, which redirect to `/olc/file/<id>/dl`) are fine.
- `archive.org`: the metadata and download endpoints are fine; about 1 MB/s a stream.
- `web.archive.org`: the connection was reset from the cloud session, so archived copies of the list could not be read.

## What is left

- Office of Legal Counsel opinions since 2021 (volumes 45-48 are not yet on the volume page): need the list of single opinions, which justice.gov serves only to addresses without a query beyond its first page. A GitHub runner, or a person, could read it; nothing was tried beyond the cloud.
- A person's review of the 365 records, starting with the text-only matches and the long cuts, and a check against each volume's own index ("Indians" entries) for opinions the words missed.
- 34 volumes from which no opinion was cut are in the capture index with no citing record (`research/capture-orphans.csv`).
