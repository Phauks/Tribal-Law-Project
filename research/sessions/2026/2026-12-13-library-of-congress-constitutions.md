---
id: 2026-12-13-library-of-congress-constitutions
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/constitutions/library_of_congress_constitutions.py and ran it. 63 titles that use an older name, a band's name or no name were matched to a nation by hand in research/acquisition/library-of-congress/nation-matches.csv (two by reading the printed cover); no record was written by hand.
- kind: page-fetch
  name: Library of Congress file server (tile.loc.gov)
  detail: Each item's PDF at tile.loc.gov/storage-services/service/ll/llscd/<item>/<item>.pdf, one a second, checked as a PDF, hashed with SHA-256, stored in the bucket and read back before its capture index row was written. www.loc.gov was not used; it answers the cloud session with a browser check and a GitHub runner with a 503 page.
purpose: 'Corpus gap rank 7, Native nations'' constitutions (research/analyses/2026-12-13-corpus-gaps.md): the 229 items of 1934 and later on the list of Library of Congress items not in our records were not catalogued. Trevor approved collecting all the ranked gaps by script on Dec. 13, 2026 (project thread "Find gaps in the Native law corpus").'
queries:
- Every item dated 1934 or later, or undated, on research/harvard-resources/library-of-congress-items-not-in-our-records.csv
sources_added: []
limits: 'Every record is Unverified: only the catalog title was read, not the document. Nations were matched by name (scripts/law/nation_names.py) and by hand where the title uses an older name; three automatic matches were wrong and were corrected by hand (the Mescalero Apache documents had matched the Apache Tribe of Oklahoma, and the Iowa Tribe of Kansas and Nebraska had matched the Iowa Tribe of Oklahoma), so other matches may still be wrong. 25 files answered 525 or 520 on the first try and came on the second or third. A profile gets a new governing_documents entry only when it had none of that kind, so most of these copies are reached from the records, not the profile.'
---

# Library of Congress constitutions and charters, 1934-1960: session notes

## What was built

`scripts/constitutions/library_of_congress_constitutions.py` has three steps. `fetch` downloads each item's PDF from the Law Library's file server and keeps the download list in `research/acquisition/library-of-congress/manifest.csv` (the acquisition playbook's columns). `file` stores each PDF under `constitutions/<nation>/<sha256 prefix>.pdf`, served on the site as the nation's governing document (decision record 0031). `records` writes one source record for each, and a profile entry where the profile had no constitution or corporate charter.

## Results

- 229 of 229 items fetched (107 MB): 121 constitutions and bylaws (kind `tribal-constitution`) and 108 corporate charters (kind `other`, genre "Corporate charter"), for 140 nations, printed by the Office of Indian Affairs from 1935 to 1960.
- None of the 229 files was already in the capture index (compared by SHA-256).
- 7 profile entries added (nations whose profile had no constitution or charter of that kind).

## Next

Add these copies to the nations' constitution histories (`content/documents/`) with `scripts/constitutions/build_catalog.py`, and read them with `scripts/law/scan_texts.py` and the OCR pass so their text shows on the site.
