---
id: 2026-12-13-nation-sites
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/nation_site_documents.py and ran it. No model read any document; every step was a script, and the rules that set files aside were tuned by reading samples of the link texts.
- kind: page-fetch
  name: Native nations' own websites
  detail: Every website the profiles list (531 addresses; 521 to visit, the rest shared by several nations, social media or a state's site), read by a temporary GitHub Actions job in 20 shards on Dec. 13-14, 2026, at least one second between requests to a host, honoring robots.txt and reading any terms of use the home page links to before going further. The job kept the files as run artifacts; the session checked each by type, hashed it with SHA-256, stored it in the bucket and read it back before writing its capture index row. The workflow was removed before the pull request.
purpose: 'Corpus gap ranks 6 and 7, Native nations'' codes and constitutions (research/analyses/2026-12-13-corpus-gaps.md): 279 federally recognized nations had no code linked from their profile and 256 no constitution. Trevor approved collecting all the ranked gaps by script on Dec. 13, 2026 (project thread "Find gaps in the Native law corpus"), from the nations'' own websites only and only where their terms allow, with no requests to anyone.'
queries:
- Links to constitutions, bylaws, charters, codes, ordinances, statutes and court rules on each nation's own website, up to 150 pages a site
sources_added: []
limits: 'Every record is Unverified: the kind and title come from the nation''s link text, the file name and the file''s opening text, read by script, and no document was read against its record. Files were kept when their link, name or page named a governing document; reports, forms, letters, budgets, bills in Congress, court opinions, resolutions that support or authorize something, and files hosted by another publisher (a state or federal government, the National Indian Law Library) were set aside as private copies, so a few real laws may have been set aside and a few other documents kept. A site was not read past a robots.txt rule, a browser check, a 401 or 403, or terms that forbid automated access; where its terms forbid copying, its files were listed and not downloaded. Terms that limit only commercial use were not treated as a bar for a noncommercial archive. Code publishers (eCode360, Municode and the like) were never fetched. Sites that serve pages only through scripts in the browser show the crawler little. Each nation''s visit is logged in research/search-logs/governing-documents/.'
---

# Nations' codes and constitutions from their own websites: session notes

## What was built

`scripts/law/nation_site_documents.py` has seven steps. `targets` lists each website the profiles give (`research/acquisition/nation-sites/sites.csv`). `crawl` visits the sites, one shard at a time, and downloads the files that look like governing documents. `merge` joins the shards. `classify` names each file's kind (constitution, bylaws, charter, court rules, code, ordinance, statute, or other) from the nation's own label first and the file's opening text second, and writes the download list (`research/acquisition/nation-sites/manifest.csv`, the acquisition playbook's columns). `file` stores each kept file under `tribal-law/nation-sites/<nation>/` or `constitutions/<nation>/`, served on the site as the nation's own law (decision record 0031). `records` writes a source record for each, adds profile entries (one per constitution, charter or set of court rules; one per code page when a nation publishes its code as many files), and adds a search log entry for each nation visited.

## Results

- 521 sites to visit: 519 read or tried, 2 not reached before the job's time ran out (`research/acquisition/nation-sites/sites-not-read.csv`). Of the 519: 434 read (up to 150 pages each), 31 skipped (robots.txt or terms that forbid automated access), 24 not answering, 16 refusing (403 or a browser check), 12 with terms that limit copying (files listed, none downloaded), 2 gone.
- 5,328 files downloaded; 529 set aside as not the nation's own governing documents (private copies, not served). 4,115 new files in the bucket (4.9 GB), each with its SHA-256; files the index already held were not stored again.
- 4,342 records (Unverified) for 220 nations: 3,988 codes, ordinances and statutes (`tribal-code`), 174 constitutions and bylaws (`tribal-constitution`), 151 court rules (`tribal-court-rule`) and 29 corporate charters (`other`). 4,338 are served. A further 161 files the sites link to were already on file under an earlier record by the same address, so no second record was written; their stored copies point to that record.
- 410 profile entries: one for each constitution, charter or set of court rules (or one for the page, when a nation lists more than three), and one for each nation's code page. Federally recognized nations with a code linked rose from 302 to 348 of 581, and with a constitution linked from 325 to 333 (with the Library of Congress set).
- 516 nation-website searches logged in the governing-documents search logs: 228 found, 204 found nothing, 47 blocked (robots.txt, terms or refusal), 23 errors, 12 not public (terms limit copying), 2 dead links.

## Next

The 87 sites not read in full are in `research/acquisition/nation-sites/sites-not-read.csv` and in each nation's search log: a person can read the 12 sites' terms that limit copying, and the refusing sites need a browser (Trevor's, with his permission each time) or a later retry; the 24 that did not answer and the 2 not reached can be tried again by script. Read the new copies with `scripts/law/scan_texts.py` and the OCR pass so their text shows on the site.
