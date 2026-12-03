---
id: 2026-12-03-host-remaining-government-documents
date: '2026-12-03'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/host_no_copy.py, ran it, and corrected scripts/review/text_coverage.py. No model read any document; every step was a script.
- kind: page-fetch
  name: GovInfo, the Federal Register API, the Library of Congress (tile.loc.gov), the Internet Archive, the Indian Health Service and other federal sites
  detail: Each record's own government file, fetched from the cloud session on Nov. 28 and Dec. 3, 2026, checked by type, hashed with SHA-256, stored in the bucket and read back before its capture index row was written.
- kind: page-fetch
  name: Wisconsin Legislative Reference Bureau's chapter PDFs of the Wisconsin Statutes
  detail: 'All 470 chapter PDFs (docs.legis.wisconsin.gov/document/statutes/<chapter>.pdf), downloaded by a temporary GitHub Actions job on the working branch because the site refuses cloud sessions; the job kept only the text pdftotext took from each, as a run artifact. The workflow was removed before the pull request.'
purpose: 'Trevor asked on Nov. 28, 2026 to get the records whose page has no copy down to zero wherever the project may host the document ("for the no copy now, want to verify that we cannot host anything else of these types. Would prefer to get down to 0 for a lot, which should be possible for regulations orders, treaties, etc."), and the same day chose to host the 1,045 gaming compacts, removable on request.'
queries:
- Which records with no copy are documents the project may share, and where a public copy of each can be fetched by script
sources_added: []
limits: 'The texts are the files'' own text layers, unchecked. 54 congressional scans have no usable text layer and wait for OCR (research/reviews/2026-12-03-new-scans-needing-ocr.csv). The records still without a copy, and why, are in research/reviews/2026-12-03-records-still-without-a-copy.csv.'
---

# Hosting the remaining government documents: session notes

Records whose page shows no copy fell from 9,633 to 6,467 of 71,791 (`scripts/review/text_coverage.py`), and records whose page shows text rose from 62,661 to 65,224.

## What changed

- **The count itself.** `text_coverage.py` read only a record's `supremecourt` reading link, while the site also turns a Library of Congress reading link into the scan of the United States Reports (`site/src/lib/reading-links.ts`, `officialReportLinks`) and finds a stored state statute text by the record's key (`storedStatuteText`). With both rules, 582 Supreme Court cases and 15 state statutes that already showed a copy left the no-copy count, which became 9,036.
- **Gaming compacts.** The 1,200 compact PDFs from the Bureau of Indian Affairs, with their texts, were already in the bucket under `gaming/compacts/`, kept privately. Under decision record 0069 they are now served, and 1,171 compact records carry `government-edict` rights. Two compact records name no file.
- **Federal documents.** `host_no_copy.py` stored 408 new files and found 176 more already in the bucket: 261 congressional hearings, reports and prints from GovInfo (some reports are kept only in parts, `-pt1.pdf` and on), 110 Federal Register notices (the 1994 notices from GovInfo's text pages, which GovInfo keeps without PDFs), 63 district court opinions, Statutes at Large and Public Law pages, U.S. Reports scans, Internet Archive items and 51 government web pages. 61 of the files already kept privately were government publications the records cite, and are now served. 55 Federal Register and statute records lost an old "facts only" label for the government-work label their documents carry.
- **State statutes.** North Carolina's site now answers cloud sessions, so `texts.py run NC` stored 160 of its 161 texts (one record is not a single section). Wisconsin's 633 texts were stored from the GitHub download.

## Hosts

- `www.loc.gov` refuses cloud sessions, but `tile.loc.gov`, which serves the scans, does not.
- `www.ihs.gov` sends its certificate without the intermediate that signs it (HydrantID Server CA O1). Adding that intermediate, published by IdenTrust, to the trusted bundle lets the fetch check the certificate as usual. GitHub's runners could not reach the site at all.
- `digitalcommons.law.ou.edu`, the only online copy of 1,973 Serial Set documents in volumes GovInfo does not hold, answers every script with a Cloudflare bot challenge. That is a refusal, so the documents were not fetched by any route. Other public copies of those volumes exist (Google's scans at the Internet Archive and HathiTrust), but they carry no volume numbers, so matching each document to its pages is a separate job.

## What is left

Of the 6,467, most are third-party works the project links to by its rules: web pages of nations and others (2,981), journal articles and books, the National Indian Law Library's copies (decision record 0043), and 240 petitioners' documents from the acknowledgment files. The government documents still without a copy are the 1,973 Oklahoma-only Serial Set documents, 166 treaty documents whose only transcription is Oklahoma State University's (41 matched pages in government printings wait on a person's review in research/reviews/2026-11-28-treaty-text-matches.csv), 65 Library of Congress maps (`www.loc.gov` item pages, which need a fetch from outside the cloud), 47 Missouri sections, foreign and territorial laws, and a few files whose host refused (13 in the list).
