---
id: 2026-12-15-indian-depredation-claims
date: '2026-12-15'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session confirmed the National Archives' description of the case files, read the Caselaw Access Project's volumes of the Court of Claims Reports and the United States Reports for the depredation cases, read by hand the cases the court's docket label and caption did not settle, searched GovInfo's Serial Set, counted the words about the claims in each candidate's text layer, wrote the keep rule and checked it against samples of kept and dropped titles, stored the kept files and wrote the records.
- kind: archive
  name: National Archives Catalog (catalog.archives.gov)
  detail: The description of the series "Indian Depredation Case Files" (National Archives Identifier 2734773), read to confirm the record group, the case numbers and the dates. It was read with two scripted requests before the catalog's robots.txt was checked; robots.txt disallows all robots, so nothing more was read or collected from it.
- kind: legal-database
  name: Caselaw Access Project (static.case.law)
  detail: The volume files of the Court of Claims Reports, volumes 22 to 62 (1887-1923), and of the United States Reports, volumes 138 to 256 (1890-1921).
- kind: legal-database
  name: GovInfo API (api.govinfo.gov)
  detail: Full-text search of the Serial Set collection and the package summary service, with the api.data.gov key. Package PDFs came from GovInfo's public address, which needs no key.
purpose: 'Corpus gap rank 23 (Dec. 13, 2026): the Indian depredation case files. The files themselves are at the National Archives and not digitized, and copies would need a request, which the acquisition rules forbid. On Dec. 15, 2026 Trevor chose to collect by script what is published about the claims: the Court of Claims'' opinions, the Supreme Court''s decisions on appeal, and the Serial Set documents about the claims.'
queries:
- What the National Archives holds (record group, series, case numbers, dates, extent)
- Which opinions in the Court of Claims Reports are Indian depredation cases, and which of them the project already holds
- Which Supreme Court decisions concern the depredation claims, and which have records
- Which Serial Set documents on GovInfo are about the claims, beyond those already held
sources_added: []
limits: 'Every record is Unverified. The Court of Claims decided most of the 10,842 claims without a printed opinion, so the opinions are a small part of the cases; the case files (petitions, evidence, findings) remain only at the National Archives. The Serial Set reading counts words in GovInfo''s text layer, which is OCR of old print and misses words; a short private relief report is kept on one or two mentions, a long volume only when the claims fill a part of it or its subject is claims. The 1892 and 1895 Attorney General reports are not on GovInfo under that title.'
---

# The Indian depredation claims

Thread "Collect Indian depredation claim records" (corpus gap rank 23). The rules every acquisition thread follows are in `research/acquisition/playbook.md`; this session's lists are in `research/acquisition/indian-depredation-claims/`. Script: `scripts/law/indian_depredation_claims.py`.

## What the National Archives holds

The National Archives' catalog describes the series "Indian Depredation Case Files" (National Archives Identifier 2734773) in the Records of the U.S. Court of Claims, Record Group 123 (Preliminary Inventory PI-58, entry 31). The files are arranged by case number, 1 through 10,842, in 760 boxes, 332.5 linear feet, at the National Archives in Washington. The cases were filed from March 5, 1891, to March 17, 1894, with one more on September 21, 1917. Indexes by claimant and by tribe exist there, and a list of the tribes is Appendix II of PI-58. The files hold petitions, answers, depositions, findings of fact, the court's opinions and the Supreme Court's mandates, and the Office of Indian Affairs' papers on the claims (many going back before 1891).

The Act of March 3, 1891 (26 Stat. 851) gave the Court of Claims the claims; petitions had to be filed within three years. The Act of January 11, 1915 (38 Stat. 791) extended it from citizens to inhabitants and reinstated the claims dismissed for want of citizenship. The jurisdiction ended in 1920 with the last decision on the 1915 Act. The Archives' research page on the Court of Claims (archives.gov/research/native-americans/court-of-claims) says the same and directs requests for copies to its reference branch. The catalog's robots.txt disallows robots, so after the description nothing more was taken from the catalog; 36 file units of the series are described there, which a person could look at.

The last case number in the Reports matches: *Rex v. United States*, 53 Ct. Cl. 320 (1918), is "Indian Depredation No. 10842".

## The Court of Claims' opinions

- **Found.** In the Court of Claims Reports, volumes 22 to 62, 152 opinions and appeal summaries: 124 by the court's docket label ("Indian Depredations, No. 1549"), 8 by a caption naming Indians as defendants with the United States, and 20 read by hand among those that name the claims without either (the court's rulings on the Act, the 1915 reinstatements and attorney's fees). Three captions that matched were Native nations' own claims and were left out. The list, with each case's claim numbers (which are its National Archives case file numbers), is `opinions.csv`.
- **Already held.** 93 opinions had records from the federal court opinions build (Nov. 26, 2026); 14 are the Reports' summaries of Supreme Court decisions on appeal, whose Supreme Court records hold them (a fifteenth, *Valk*, is below).
- **Written.** 45 new `federal-case` records (key ending `-ct-cl`), each with the court's opinion filed as a page (`federal-court-opinions/us-ct-cl/<volume>/<page>.html`), built as the federal set's pages are, without the publisher's head matter. One is the Supreme Court's decision in *Valk*, printed only in the Reports. Nations named in the caption are matched to nation records where one record shares the name, marked not yet checked.
- **Tagged.** Every depredation opinion's record, new or old, carries the topic `indian-depredation-claims`.

## The Supreme Court's decisions

The United States Reports, volumes 138 to 256, hold 23 decisions on the claims: appeals from the Court of Claims and suits over claimants' attorney's fees (`supreme-court.csv`). 19 have records and are tagged. Four have none yet: *Johnson v. United States*, 160 U.S. 546 (1896); *Stone v. United States*, 164 U.S. 380 (1896); *Capital Trust Co. v. Calhoun*, 250 U.S. 208 (1919); and *Calhoun v. Massie*, 253 U.S. 170 (1920). They belong on the Supreme Court list (Trevor's rule that cases affecting Native people belong there) and need `scripts/caselaw/supreme_court_native_cases.py`.

## The Serial Set

- **Search.** GovInfo's full-text search of the Serial Set for "Indian depredation" (1,340), "Indian depredations" (1,451), "depredation claims" (1,156), "depredations committed by" (792) and titles with "depredation" (243): 2,787 packages, of which 863 a record already holds (most of the titled ones came with the University of Oklahoma's index). 1,924 were left (`packages.csv`).
- **Reading.** Each candidate of up to 300 pages (1,222) was downloaded and its text layer counted for "depredation", for the phrases of the claims ("Indian depredation", "depredation claim", "depredations committed by Indians", the docket label) and for Indians or tribes. A volume over 300 pages (702, mostly journals, annual reports, estimates and war records) was kept only when it is the Attorney General's annual report or a list of private claims. The rule (`keep_rule`) drops indexes, journals, committee lists, accounts and lists of reports to be made; appropriation bills unless they say more than a line; other depredations (timber, mails, French spoliations); and long documents that name the claims in passing. A single mention is often only the name of the House Committee on Indian Depredation Claims, so one mention is not enough unless "depredation" comes three times. Every verdict and its reason is in `triage.csv`.
- **Kept and stored.** 154 documents: private relief reports for depredation losses (most from the 1900s and 1910s, many from New Mexico), the Court of Claims' findings sent to Congress, state claims for frontier defense, the Attorney General's annual reports of 1891, 1894 and 1899 to 1921 (each with its section on the defense of the claims), and the House and Senate lists of private claims (1849-1912). They are in the bucket at `serial-set/<package>.pdf`, checked as PDFs and by SHA-256 (`manifest.csv`).
- **Records.** One `congressional-document` record per stored package (`serial-set-<package>`), with the topics `serial-set` and `indian-depredation-claims`, written as `scripts/law/serial_set_govinfo.py` writes them, with the reason each was kept.

## Left

The case files themselves (a request to the National Archives, or a researcher in its reading room); the four Supreme Court decisions without records; the Interior Department's reports to Congress on the claims before 1891 that the University of Oklahoma's index already brought in are held, but no list ties them to claim numbers yet.
