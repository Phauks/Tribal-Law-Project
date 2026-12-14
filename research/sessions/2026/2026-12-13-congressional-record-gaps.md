---
id: 2026-12-13-congressional-record-gaps
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session listed the Serial Set packages the corpus gap count found, read GovInfo's summary of each, searched GovInfo again for Serial Set titles naming a nation, a tribe or a reservation, decided the doubtful titles, downloaded every kept package into the bucket, and wrote the capture index rows and records. Smaller Claude models (Haiku) read the 3,503 titles of the second search in six batches of about 584 and marked each yes, no or unsure; the session read every unsure title, every title the models kept and every title where a model and the session's title rules disagreed.
- kind: archive
  name: Internet Archive (archive.org)
  detail: The item search (advancedsearch) and metadata service (/metadata/<item>) for American State Papers and the Commissioner's reports, with each file's MD5 checked after download.
- kind: legal-database
  name: GovInfo API (api.govinfo.gov)
  detail: The search service for the second list and the package summary service (/packages/<package>/summary) for each package's type, chamber, Congress, session, document and serial numbers, pages and date, with the api.data.gov key. Package PDFs came from GovInfo's public address (www.govinfo.gov/content/pkg/<package>/pdf/<package>.pdf), which needs no key.
purpose: 'Trevor approved collecting the corpus gaps on Dec. 13, 2026 (thread "Find gaps in the Native law corpus", PR #804). This session takes the congressional ones: the Serial Set documents GovInfo holds that no record cites (rank 8), the Commissioner of Indian Affairs annual reports (rank 13), American State Papers: Indian Affairs (rank 17) and floor debate on the Acts we hold (rank 9). Rules: scripts only, no requests to anyone, the browser only with Trevor''s permission each time.'
queries:
- Which GovInfo Serial Set packages with "Indian" in the title no record cites (the corpus gap list, research/data-roadmap/2026-12-13-corpus-gaps/serial-set-not-held.csv)
- Which Serial Set packages whose titles name a nation, a tribe or a reservation the first search missed, and which of them concern Native peoples
- For each Act we hold, which bill became it (GovInfo's Statutes at Large granule summaries), and which days of the Congressional Record name that bill together with Indians, tribes, Alaska Natives or Native Hawaiians
sources_added: []
limits: 'Every record is Unverified: only GovInfo''s package summary, the Archive''s catalog or the Record''s MODS record was read, not the document. A day of floor debate is kept when it names the bill and mentions Native people anywhere, so many name the bill only in a list or in passing, and debate that names an Act only by its title is missed. The title reading keeps a document whose title names a Native people, a reservation, allotments or Indian affairs; a document about one nation whose title names none of these is still missed, and doubtful titles (school districts on the Yakama Reservation, archaeological monuments, private relief for a person named Crow) were kept or dropped by judgment, each with its reason in triage.csv. GovInfo''s dates of January 1 mean only the year is known (its dateIssuedNotSpecified field), so those records carry the year alone.'
---

# The congressional record gaps

Thread "Collect the congressional record gaps" (workstream C of the corpus acquisition). The rules every thread follows are in the shared acquisition playbook; this session's download lists are under `research/acquisition/`.

## Serial Set documents GovInfo holds and we did not (rank 8)

- **The first list.** The corpus gap count listed 1,377 Serial Set and Congressional Documents packages with "Indian" in the title that no record carried. GovInfo's summaries give them 80,483 pages. One, *Riddick's Senate Procedure* (GPO-RIDDICK-1992), is a false match and GovInfo serves no PDF for it; it is marked skipped. The other 1,376 were stored.
- **The second list.** A search of Serial Set and Congressional Documents titles for 100 terms ("tribe", "reservation", "allotment" and the names of nations, agencies and reservations), less every package already held or listed, found 3,503 packages. Most are places named for a nation (Iowa, Omaha, Miami, Wichita Falls), streams named Creek, military reservations or people with such surnames. The reading kept 182 (`research/acquisition/serial-set-govinfo/triage.csv`, with each title's verdict and reason). A further search for pre-1900 titles with "Indian" found 16 more, all of them Florida's Indian River or Indian Key, the West Indies or Corps of Engineers letters, so none was kept.
- **Stored.** 1,558 packages, 91,243 pages by GovInfo's count, about 50 GB, in the bucket at `serial-set/<package>.pdf`, each checked as a PDF and by SHA-256 (`research/acquisition/serial-set-govinfo/manifest.csv`). They include the Commissioner of Indian Affairs' reports for the fiscal years 1899 to 1920 except 1914, printed as the Indian Affairs volumes of the Interior Department's annual reports. They also include the first five volumes of Kappler's *Indian Affairs: Laws and Treaties* (1903-1941).
- **Records.** One `congressional-document` record per package (`serial-set-<package>`), 1,557 in all; Kappler's volume 2 already had a book record linking its GovInfo page, so its stored copy went to that record instead. The records are like those of `scripts/law/serial_set.py`, with the Indigo Book number (for example "S. Doc. No. 319, 58th Cong., 2d Sess. (1904)"), the serial number, GovInfo's page count and subjects. Script: `scripts/law/serial_set_govinfo.py`.

## American State Papers: Indian Affairs (rank 17)

- **Found.** The Internet Archive holds the University of Pittsburgh Library System's scans of both volumes of Class II, Indian Affairs: `americanstatepap_c01unit` (volume 1, printed 1832, editors Walter Lowrie and Matthew St. Clair Clarke, covering March 3, 1789, to March 3, 1815) and `americanstatepap_d02unit` (volume 2, printed 1834, editors Lowrie and Walter S. Franklin, covering 1815 to 1827). The title pages were read to confirm the class and volume, since the Archive's titles do not give the class. The Library of Congress's copies in A Century of Lawmaking refuse scripts from the cloud.
- **Stored.** Each volume's PDF (962 and 918 pages) and the Archive's full text, checked against the Archive's MD5, in the bucket at `american-state-papers/` (`research/acquisition/american-state-papers/manifest.csv`).
- **Records.** `american-state-papers-indian-affairs-volume-1` and `-volume-2`, book citations under the collection title "Class II, Indian Affairs". Nine treaty records already quote their pages from these scans. Script: `scripts/law/american_state_papers.py`.

## Commissioner of Indian Affairs annual reports (rank 13)

- **Already in.** The reports for the fiscal years 1899 to 1920, except 1914, came in with the Serial Set documents above, printed as the Indian Affairs volumes of the Interior Department's annual reports.
- **Found and stored.** 1825: the Indian Office's report is among the documents accompanying the President's message of December 6, 1825 (GovInfo package SERIALSET-00125_00_00-004-0002-0000, stored whole, 160 pages). 1826 to 1845: the Internet Archive item `1826-report-from-the-indian-office`, one PDF a year (twenty files; the uploader named two of them "1837-38" and "1844-45"), each checked against the Archive's MD5. 1929 to 1932: the Prelinger Library's bound volume (`usindianaffairs29usdorich`). All 22 files are in the bucket at `commissioner-reports/` (`research/acquisition/commissioner-reports/manifest.csv`), with page counts read from the PDFs.
- **Records.** One `federal-agency-document` record a year or volume, `commissioner-of-indian-affairs-annual-report-<years>`. Before 1832 the report came from the head of the Indian Office in the War Department, and the records say so. Script: `scripts/law/commissioner_reports.py`.
- **Not found by script.** 1846 to 1898 are in the Serial Set and mostly already held. 1921 to 1928 are on neither GovInfo nor the Internet Archive, and fiscal 1914, volume II (serial 6815), is not on GovInfo. HathiTrust's pages sit behind a bot check, and the University of Wisconsin's digital collection (item AH64S4VDDFXXVS87, 1921 to 1932) bars Anthropic's crawler in its robots.txt, so these wait on Trevor's browser.

## Floor debate on the Acts we hold (rank 9)

- **The bills.** Of 617 records of federal statutes, 523 name a bill once GovInfo's Statutes at Large granule summaries are read (their references to the BILLS collection give the bill's type, number and Congress). A record that names no GovInfo granule was matched through its "N Stat. P" citation when that is the Act's first page. The other 94 are mostly U.S. Code chapters and sections, House Concurrent Resolution 108 and Acts cited at a page inside them.
- **The search.** For each bill, GovInfo's full-text search of the Congressional Record in that Congress's days: the bound edition (1873 on) for Congresses before the 104th, the daily edition from the 104th (1995) on. A day or item had to name the bill ("H.R. 7902") and also Indians, tribes, Alaska Natives or Native Hawaiians. Without that second test an omnibus Act brought up to 1,852 days and the whole search 20,711; with it, 7,744. Daily items titled as lists of cosponsors, bills referred, messages and similar business were dropped, and the History of Bills and Index granules (2,011 hits) were noted but not collected.
- **Stored.** 7,740 granules for 506 Acts: 5,989 chamber-days of the bound Record (1883 to 1994) and 1,751 items of the daily Record (1995 to 2025), 530,305 pages and 191.5 GB, in the bucket at `floor-debate/<granule>.pdf` (`research/acquisition/floor-debate/manifest.csv`). For four daily items GovInfo answers with its "Page Not Found" page. Page counts come from the printed page ranges in GovInfo's MODS records, which matched the PDFs in eight sampled granules.
- **Records.** One `congressional-document` record per granule (`congressional-record-<granule>`), cited by volume and first page (for example "78 Cong. Rec. 11252 (1934)" or "155 Cong. Rec. S11607 (daily ed. Nov. 19, 2009)"). Each names its bills and, under `legislative.laws`, the Acts it is legislative history of, so an Act's page lists it. GovInfo dates a bound chamber-day by when it was issued, often the next day, so the record takes the date of the sitting from the granule's title. Script: `scripts/law/floor_debate.py`.
- **Not reached.** Debate before 1873 (the Annals of Congress, Register of Debates and Congressional Globe) is not on GovInfo, and the Library of Congress's copies refuse the cloud. Eight of the Acts fall there, among them the Removal Act of 1830, the Trade and Intercourse Acts of 1790 and 1834 and the General Crimes Act of 1817.

