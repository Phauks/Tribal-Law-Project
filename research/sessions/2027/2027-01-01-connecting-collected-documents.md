---
id: 2027-01-01-connecting-collected-documents
date: '2027-01-01'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude Haiku, a low-cost reader
  detail: Read every document of three collections from first page to last, in parts of whole pages (about 90 KB each), and answered the questions in research/acquisition/reading-brief.md. It did not see the records.
- kind: ai-assistant
  name: Claude Sonnet
  detail: Read 12 of the hearing parts again, drawn at random, to measure what the first reader gets wrong or misses.
- kind: other
  name: scripts/law/collected_connections.py
  detail: Checked every quoted passage against the text, linked the nations' names, found the hearing days and wrote the records.
- kind: other
  name: Congress.gov API
  detail: The bills the title pages print, since 1973, and the laws they became.
purpose: 'Trevor asked on Jan. 1, 2027, that the newly collected records be checked against their sources and connected to the right nations, topics and cases.'
queries:
- Which nations testify in, write to, or are the subject of each collected hearing, consultation paper and reform publication
- Whether the titles, dates and bill numbers taken from catalog entries agree with the scans
- Which laws the bills heard in these hearings became
sources_added: []
limits: 'Every record stays Unverified: no person checked an answer. The reader misses nations. In 12 hearing parts read twice, the second reader confirmed 27 of its 28 nations and found 8 more, so about one nation in four was missed there. That is a small sample.'
---

# Checking and connecting the documents collected in January 2027

The collections are the Interior consultations, the reform and policy records, the congressional committee documents and the photographs of signed treaties that [Volumes from the Internet Archive](2027-01-01-internet-archive-volumes.md) describes. Their records took titles, dates and numbers from catalog entries, and only the few titles that name a nation linked one.

## What the sample showed

One hundred and four documents were read whole first, in 434 parts. The reader's quotations stood in the text 97% to 99% of the time. The records' common mistakes were hearing days taken from letters printed in the hearing, missing bill numbers and no nations.

## What was connected

| Collection | Read in full | Name a nation | Links to nations | Have topics |
| --- | --- | --- | --- | --- |
| Interior consultations | 227 | 30 | 319 | 225 |
| Reform and policy records | 231 | 213 | 2,188 | 231 |
| Congressional hearings, reports and prints | 397 | 340 | 3,547 | 394 |

Together they name 437 nations. 211 of the congressional documents give the bills they are on, and 64 link to the laws those bills became. Most consultation papers are letters to every nation, so they name none.

A nation is linked when its own officers or members testify, write or sign, or when a whole article, chapter or section is about it. Names that fit no one nation, such as "Sioux" or "Chippewa", link none; `connections.csv` keeps them in its `names` column. `research/acquisition/names-in-documents.csv` gives the nations for 878 printed names that the nations' own records do not hold.

The documents' citations to cases in the library already become links when a page shows the text, so no case was added to a record by hand.

## What was corrected

- **Hearing days.** 74 hearings had a day corrected or added from the scan's title page and its dated sittings. The day is now in `selection.csv`.
- **Reports filed as hearings.** Two scans cataloged as hearings are the House report on the Native American Programs Amendments of 1986, H.R. Rep. No. 99-539. One also holds the report on H.R. 4421.
- **Indian Truth.** Two issues cataloged as 1924 are Volume 26, Number 1 (January to May 1949) and Volume 25, Number 2 (March and April 1948). Neither prints a copyright notice, so both are in the public domain under the 1909 Act as codified in 1947 (17 U.S.C. §§ 10, 19 and 20).
- **Board of Indian Commissioners.** The volume cataloged as the 1928 report holds five, the fifty-ninth to the sixty-third (1928 to 1932).
- **Signed treaties.** Eight of the 47 records changed, most of them to name the nations the manuscript names. One, titled as the 1793 treaty with the Six Nations, holds New York's treaties of 1785 to 1790 with the Oneida, Tuscarora, Onondaga and Cayuga Nations, in a copy certified in 1793.
- **Franklin's treaties.** The volume now lists the 16 nations whose treaties it prints.
- **Scans without text.** Eighteen Google scans carried only Google's notice as text. Our OCR read them (4,016 pages), and 0.45% of the words it read are not in a dictionary ([pages](../../ocr/2027-01-01-scans-without-text-pages.csv)).
- **Archived copies.** 230 of 231 consultation records now list the site's own copy, after a download matched its SHA-256. The 1914 Chinook annuity roll is stored and not served.

## What was tried and not used

A script that searched the texts for every nation's names and aliases does not find what the reader missed. The missed nations are named in full three times or fewer in their part. At three mentions or more, the search added one right nation and four wrong ones.

## Left open

- Seven laws that these hearings led to are not in the library: Pub. L. Nos. 99-130, 99-264, 100-580, 101-486, 101-501, 102-184 and 102-524.
- The older books and papers and the repatriation committee's minutes were connected by script only (below). The collections still arriving are not connected.

## Older books and ethnology volumes, January 2, 2027

The 123 older books and papers and the 24 Bureau of American Ethnology volumes were connected without reading them in full. A nation is linked when the title or the contents page names it, or when a script's count of names in the text shows that the work is largely about it. General works that name many nations in passing, such as the treaty compilations and the handbooks, link none. Topics come from the titles. 80 of the 147 records now name a nation, up from 45, and all 147 have topics.

- **Lumpkin's *The Removal of the Cherokee Indians from Georgia*.** The Internet Archive numbers its two volumes the wrong way round. Each record now holds the volume its title page prints.
- **The Senate report on S. 2870.** The catalog dates it 1889. The bill belongs to the Fifty-second Congress, and [its Senate report](../../../content/sources/s/senate-report-52-1079-session-1.yaml) is dated July 26, 1892, so the record now says 1892.
- **Scans without text.** Three Google scans carried only Google's notice (Morse's 1822 report, Langworthy's *Indian Land Titles* and the 1906 *Laws, Decisions, and Regulations*), and two had no text at all (volume 2 of the record in *New York ex rel. Kennedy v. Becker* and *Hastain's Township Plats of the Creek Nation*). Our OCR has now read all five, and read `senate-hearing-100-983` again ([pages](../../ocr/2027-01-02-older-scans-without-text-pages.csv)). The nations and topics of these five books come from their titles.

## The Repatriation Review Committee's minutes, January 2, 2027

The minutes of the committee's meetings print nations under their full names, in the lists of people present, the headings and the discussion. `scripts/law/nations_in_minutes.py` links a meeting to each nation whose full name its minutes print at least twice. 64 sets of minutes name 187 nations, with 678 links. In 45 links drawn at random from those with only two or three mentions, every name stood in the text and fit its nation, apart from two short names ("Kootenai Tribe" and "Mohawk Nation") that could mean more than one. The script now leaves such short names out. Transcripts and meeting materials, which are not served, were not searched.

## Community Relations Service reports, January 2, 2027

The sources on mediation and peacemaking already named their nations, except the Community Relations Service's annual reports. 16 of those reports, and one briefing on consultation, now link the nations whose cases or speakers they describe, with 40 links in all, each from a passage read for that purpose.

## Federal court orders, January 2, 2027

The 549 new court cases took their nations from a match on each caption, which left 136 cases with none and gave four the wrong nation.

- **Matched from the papers.** `research/acquisition/court-dockets/nations.csv` settles 117 cases from the caption and the papers themselves and links 106 of them to nations, and `scripts/law/court_docket_orders.py nations` puts this in the records. 515 of the 549 cases now link a nation.
- **Corrected.** *Nanomantube* is about the Kickapoo Tribe in Kansas, not the Kickapoo Tribe of Oklahoma. *Maddy* is about a company of the Oneida Indian Nation in New York, not the Oneida Nation in Wisconsin. The Hunter Tsalagi Choctaw Tribe and Cherokee Nation West are groups of their own.
- **Older records with the same mistake.** Four federal cases about the Oneida Indian Nation in New York were linked to the Oneida Nation in Wisconsin (*Johnson*, *Jones*, *Cuomo* and *Shenandoah*), and five Court of Claims opinions in Docket No. 301, which both nations brought, were linked only to the Oneida Nation in Wisconsin. All nine are corrected from the opinions.
- **Not linked.** Eleven cases name a group that has no record here, such as the Blood Tribe in Canada, or a name that several groups use, such as the Gabrielino-Tongva Tribe. Most of the other 23 are suits against a federal agency that name no nation.
- **Limits.** Passages were read, not whole papers. Where a company's name does not say which nation owns it, as with the Tribal Casino Gaming Enterprise and Oneida Nation Enterprises, the link rests on general knowledge and not on the papers.
