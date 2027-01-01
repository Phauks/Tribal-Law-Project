---
id: 2027-01-01-nation-laws-reading
date: '2027-01-01'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: AI readers read every text in full and filled in one form for each. A second AI reader settled the titles and dates that a script could not match to the text. Scripts checked each quotation and date against the text and wrote the records.
- kind: archive
  name: Nations' own websites
  detail: The files saved from the websites of 220 nations on Dec. 13 and 14, 2026 (session 2026-12-13-nation-sites). Nothing was downloaded again.
purpose: Trevor asked on Dec. 23, 2026 for a full reading of the files already held. This session read the nations' own laws and corrected the records of the documents found on nations' websites, whose titles and kinds had come from link text and file names.
queries:
- What each document calls itself, and what kind of document it is
- When it was adopted and last amended
- Whether the copy is a draft, a proposal, unsigned, marked with changes or repealed
- Which documents are not laws of the nation
- Which copies are older editions of another copy on the same website
sources_added: []
limits: No person has checked these records, so every one stays Unverified. Of 12 titles and dates that a second AI reader compared early in the reading, 4 were wrong; every title and date was then checked against the text by script, and the doubtful ones were read again. 1,032 records still have no date because the text shows none that the script could confirm. A newer edition may exist that the project does not hold. Subjects were assigned by the AI readers and have not been sampled.
---

# Reading the laws on nations' websites

Thread "Analyze the nations' codes and constitutions." The findings for each record are in [`research/acquisition/nation-sites/readings.csv`](../../acquisition/nation-sites/readings.csv), and [`scripts/law/apply_nation_site_readings.py`](../../../scripts/law/apply_nation_site_readings.py) writes them into the records.

## What changed

1. 3,850 records were corrected. 3,629 have a new title, and 2,818 now have a date. Each record's notes say whether the date is the day of adoption, the last amendment or the day the law took effect.
2. 423 records changed kind. 297 are not laws (forms, federal statutes, treaties, letters, guides and the like), 63 filed as codes or constitutions are rules of court, and 63 filed as constitutions are codes, ordinances, resolutions or committee bylaws.
3. 153 records say that the copy is a draft, a proposal, unsigned, marked with changes or repealed. 48 name a newer edition on the same website.
4. 10 laws on the websites of Bands were enacted by the Minnesota Chippewa Tribe, and now say so.
5. The documents listed on 154 nation pages carry the corrected titles. Documents that are not laws left those lists and keep their own records.

## Copies held back

The website no longer serves 18 works by outside authors or publishers that nations' websites carry, such as journal articles and grammars. The project's rule is to cite and link those. It also holds back one court order that names a private person. One banishment order naming a private person is no longer cited at all. The stored files were not changed or deleted, and each hold can be lifted.

## Left for later

- Document histories for the 48 older editions.
- 4 Lumbee ordinances whose scans are upside down and could not be read.
- A check of the topics before any comparison relies on them. Readers of the first 100 smaller batches used the topic for family and elder processes too often.
