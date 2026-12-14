---
id: 2026-12-13-indian-health-manual
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/indian_health_manual.py and ran it from a cloud session; no record was written by hand.
- kind: page-fetch
  name: ihs.gov
  detail: The Indian Health Service's Indian Health Manual site (https://www.ihs.gov/ihm/), its listings, the site's sitemap and every page and file they name, four streams a second apart, with the HydrantID intermediate certificate added to the trusted bundle.
purpose: 'Corpus gap 20 (research/analyses/2026-12-13-corpus-gaps.md): the Indian Health Manual, which the data roadmap had left for a hand pull because ihs.gov did not answer the cloud. Trevor approved collecting it on Dec. 13, 2026 (thread "Find gaps in the Native law corpus"). This session gives every document on the manual site its own source record and a stored copy, served by the site.'
queries:
- The manual site's listings (parts and chapters, circulars, special general memorandums, General Administration Manual, delegations of authority, transmittal notices), Dec. 13, 2026
- The ihs.gov sitemap, every address under /ihm/ (and /IHM/), Dec. 13, 2026
sources_added: []
limits: 'The records carry the listings'' facts (number, title, date signed, review date, responsible office) or, for a page no listing dates, the date the page prints; nobody has read the documents, so every record is Unverified. Six pages redirect to HHS policies on www.hhs.gov, which answered 403; 150 addresses answered 404, among them 12 special general memorandums the listing still links. Organizational charts are left out (not policy issuances), as are listing rows that point to GovInfo or HHS copies of other agencies'' documents.'
---

# Records for the Indian Health Manual: session notes

## What was built

`scripts/law/indian_health_manual.py` has five steps. `certificate` writes a CA bundle with the HydrantID Server CA O1 intermediate that www.ihs.gov leaves out of its handshake. `map` reads every listing on the manual site and the site's sitemap and adds each document to the download list, `research/acquisition/indian-health-manual/manifest.csv`. `fetch` downloads the list's rows (resumable), checks each file's type, records its size and SHA-256, and adds the documents and files each saved page links. `file` stores each download in the bucket under `indian-health-manual/` and adds it to the capture index through `capture_index.write_rows`. `records` writes one source record per document. The text of each stored PDF was then taken by `scripts/law/scan_texts.py`, as for the Indian Affairs Manual.

Three of the listings are filled by the site's own `remote.cfc` calls (circulars by year, special general memorandums, each delegation's instruments); the script makes the same read-only requests the pages make. Some listing rows sit in HTML comments and are not shown on the site; they are taken too, and their records say so.

## Records

Each document is a `federal-agency-document` with author U.S. Department of Health and Human Services, Indian Health Service, collection title "Indian Health Manual", a genre for its kind (Indian Health Manual chapter, exhibit, appendix or transmittal notice; Indian Health Service circular, special general memorandum or delegation of authority; General Administration Manual chapter), the number the Service uses (IHM 3-18, IHS Circular No. 24-02, IHM Transmittal Notice No. 24-18) and its part or series as its section. Each record's copy is the page saved byte for byte as served (text/html); the site reads its text from the page. The site lists them as the Indian Health Manual collection.

## Results

The site lists 11 parts with 130 chapter rows, 147 circulars, 17 special general memorandums (12 more in hidden rows), 5 General Administration Manual chapters, 230 delegation instruments and 651 transmittal notices; the sitemap and the pages' own links add exhibits, appendices, older chapters and circulars no listing shows. In all the download list has 1,699 rows: 1,507 files stored (1,402 pages and 105 linked files: 91 PDFs, 10 Word and 4 Excel files; 156,718,882 bytes), 150 missing (404), 6 refused (redirects to www.hhs.gov, which answered 403) and 36 skipped. The 1,408 records are 127 chapters, 180 exhibits, 15 appendices, 171 circulars, 3 special general memorandums, 28 General Administration Manual documents, 231 delegations and 653 transmittal notices. The 91 PDFs all had a text layer.

## Next

A person reads the chapters on eligibility and Purchased/Referred Care (Part 2), Tribal consultation and self-determination (Part 6) and the delegations under the Indian Self-Determination and Education Assistance Act first, and links each to the statutes and regulations it carries out. The special general memorandums the listing links but the site no longer serves may have Wayback Machine copies. A source watch for the manual's listings needs a host that reaches ihs.gov.
