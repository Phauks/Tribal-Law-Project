---
id: 2027-01-01-internet-archive-volumes
date: '2027-01-01'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session searched the Internet Archive, read the titles and the opening pages of the scans, chose what to take, downloaded it into the bucket and wrote the capture index rows and records.
- kind: archive
  name: Internet Archive (archive.org)
  detail: The item search (advancedsearch and the scrape service), the metadata service (/metadata/<item>/files) for each item's file list and MD5s, and the download service, four downloads at a time.
- kind: page-fetch
  name: Project Gutenberg, U.S. Copyright Renewals, 1950-1977 (ebook 11800)
  detail: The transcribed renewal entries of the Catalog of Copyright Entries, searched as one text for the title, the authors and the publisher of the 1938 volume.
- kind: page-fetch
  name: Bureau of Indian Affairs (bia.gov)
  detail: The 22 listing pages of past Tribal consultations, each consultation's page, and the PDFs they link, one request a second.
- kind: other
  name: Regulations.gov API, version 4
  detail: Every docket and comment title of the Bureau of Indian Affairs, the National Indian Gaming Commission and the Indian Health Service. No comment's text was fetched.
purpose: 'Trevor asked on Jan. 1, 2027, for more avenues of materials and whether old books can be hosted, and, shown eleven ranked sources, answered "We should attempt to get all of these." This session takes the sources a script can reach, most of them on the Internet Archive.'
queries:
- Which printed volumes hold the colonial treaties and the treaties the Confederate States made with Native nations, neither of which the project held
- Whether the 1938 printing of Benjamin Franklin's Indian treaties had its copyright renewed
- What records of its consultations with Native nations the Interior Department publishes
- Which federal rules nations commented on, as Regulations.gov lists them
- Which congressional hearings, reports and prints on Indian affairs from before 1995 the Internet Archive holds and GovInfo and the Serial Set do not
- Which of the National Archives' photographs of the signed Indian treaties can be had without its catalog, which bars scripts
- What the Board of Indian Commissioners, the reform associations, the Society of American Indians and the Indian Service published on federal Indian policy from 1869 to 1945
- Which older books, memorials, court records and agency compilations on Indian law and policy are out of copyright and not yet held
- Which Bureau of American Ethnology publications bear on the names, languages, towns and governments of nations
- Which orders and opinions of the federal courts in cases with a Native party have been shared from the courts' own dockets
sources_added:
- indian-treaties-printed-by-benjamin-franklin-1736-1762
- statutes-at-large-of-the-provisional-government-of-the-confederate-states-1861-1862
limits: 'Every record is Unverified: the catalog entry, the title page and the running heads were read, not the volume. The renewal search found nothing in a transcription of the printed catalogs, which can hold errors; the Copyright Office''s own records were not searched. The scans'' text comes from the Internet Archive''s OCR, which reads the Franklin printings'' long s as f.'
---

# Volumes from the Internet Archive

Thread "Find more materials to collect". The download lists are under `research/acquisition/`, one folder a collection, and `scripts/law/internet_archive_volumes.py` carries them out. What may be served follows decision record [0071](../../../docs/decisions/0071-serve-books-whose-copyright-has-ended.md).

## Colonial and Confederate treaties

- **The gap.** The earliest treaty among the project's records is the Delaware treaty of 1778, and no record's title named a Confederate treaty.
- **Colonial treaties.** *Indian Treaties Printed by Benjamin Franklin, 1736-1762* (Historical Society of Pennsylvania, 1938) reproduces Franklin's printings of the treaties and conferences between the colonies, mostly Pennsylvania, and the Haudenosaunee, Lenape, Shawnee and other nations (`indiantreatiespr00vand`, University of Pittsburgh scan, 450 pages). The volume carries a 1938 copyright notice. A 1938 copyright had to be renewed in 1965 or 1966, and the transcribed renewals list neither the title nor the Historical Society of Pennsylvania. Carl Van Doren's entry for 1966 renews only his *Benjamin Franklin* and a textbook, and Julian P. Boyd's first entry is for a 1941 book. So the copyright ended, and the site serves it.
- **Confederate treaties.** The *Statutes at Large of the Provisional Government of the Confederate States of America* (Richmond, 1864) prints nine treaties of 1861 with nations in the Indian Territory at pages 289 to 411 (`statutesatlarge00conf`, Duke University scan, 486 pages). The list and dates in the record are from the volume's own table of contents.
- **Next.** Each treaty could become a record of its own, as the United States treaties are, so that it shows on its nations' pages.

## Interior consultations

- **What they are.** The Bureau of Indian Affairs keeps a list of [past Tribal consultations](https://www.bia.gov/service/tribal-consultations/past-tribal-consultations), with the letter that opened each one and, for many, the slides, the draft rule, a transcript and a summary of comments. 231 PDFs were stored: 106 letters, 18 transcripts, 17 presentations, 17 reports, 9 agendas and 64 other documents, 4,922 pages.
- **Left out.** 17 PowerPoint and Word files (the script stores PDFs only), 3 Federal Register documents, 8 files of other publishers, 7 that are not consultation documents, and 1 whose bytes the Indian Affairs Manual already holds.
- **Dates.** A letter's date is the one stamped at its head; a transcript's, agenda's or presentation's is the one on its first page; otherwise the date is the one in the publisher's file name. 95 documents have none of these and carry no date.
- **Not served.** The 1914 Lower Chinook and Clatsop annuity roll, published with the Chinook judgment fund consultation, names individuals and families. It is stored and not served.

## Comments on federal rules

`scripts/law/rule_comment_listing.py` lists 181 dockets and counts 4,788 comments on them; 859 comment titles name a nation or an organization of nations. The count misses a nation whose name has none of the words the script looks for (tribe, nation, band, pueblo, community and the like). The list of those comments is not in the repository: a nation's comment is its own writing, and whether to link to them one by one is open.

## Congressional hearings and committee papers

- **How they were found.** Searches of the Internet Archive for congressional titles on Indian affairs gave 958 items. Most are microfiche of documents from 1977 to 1994; others are library scans of hearings from before 1935, among them parts of the Senate's *Survey of Conditions of the Indians in the United States* and the Joint Commission of 1913 and 1914.
- **What was taken.** 397 documents, 101,534 pages: 335 hearings, 27 committee prints, 21 House reports, 9 Senate reports and 5 others. Each title was compared with the records already held, and `selection.csv` gives the reason for every item left out.
- **What was read.** The catalog entry and the opening pages, for the title, the committee, the dates and the numbers. Some hearings show no date held, and some early ones no Congress; those fields are blank.
- **Joint Commission volumes.** Libraries bound the parts differently, so the three volumes taken overlap: Parts 1 to 9, 9 to 14, and 11 to 18. A fourth, another copy of Parts 11 to 18, is in the bucket and not indexed.
- **Wanted.** The Internet Archive only lends its scan of the 1993 hearing on Ada Deer's nomination as Assistant Secretary for Indian Affairs, so it was not taken.
- **Still missing.** Later parts of the *Survey of Conditions* did not turn up. *White Earth Reservation* is held to No. 29; the catalog entry speaks of 49.

## Photographs of the signed treaties

- **What they are.** The National Archives photographed the handwritten originals in its series "Indian Treaties, 1722-1869", numbered as Ratified Indian Treaties. Its catalog's rules for robots bar scripts, so nothing was taken from there.
- **What was taken.** People have uploaded 47 of them to the Internet Archive under the Archives' own numbers: 510 pages. Two more uploads repeat Ratified Indian Treaty 17 and were skipped. Each upload was matched to its treaty by that number, and then by parties and date.
- **Where they went.** 39 join treaties the project already had, as a picture of the signed original beside the printed text. The other 8 are new records: Ratified Indian Treaties 1 to 7, which Great Britain and the colonies made between 1722 and 1768, and 19A, of 1793.
- **Dates left blank.** The catalog gives Ratified Indian Treaty 5 only a year and Ratified Indian Treaty 3 only a month.
- **Still missing.** The other 327 of the 374 open only in a browser, at the National Archives Catalog. The scans are handwriting, so they have no text that can be searched.

## Reform organizations and policy records

- **What was looked for.** The published record of the people who shaped federal Indian policy between the Civil War and 1945, and of the Native people who answered them.
- **What was taken.** 231 documents, 26,350 pages: 108 issues of the Indian Service's magazine *Indians at Work* (1933 to 1945); 47 annual reports and other papers of the Board of Indian Commissioners (1869 to 1928); 29 issues and papers of the Society of American Indians (1912 to 1920); 21 reports and pamphlets of the Indian Rights Association (1884 to 1924); 8 volumes of the Lake Mohonk conferences (1885 to 1916); and 18 others, among them the Yakima Nation's memorial of 1913 against Senate Bill 6693. `selection.csv` gives the reason for each of the 84 items left out.
- **Rights.** The Board's and the Indian Service's works are works of the United States government. The others were published before 1932, so their copyright has ended.
- **Kept but not served.** Six boxes of the Board's files for 1912 to 1922, from the Edward E. Ayer Papers, are unpublished letters by many people, and their rights were not worked out.
- **Dates.** The year of a Board report is the one the report covers, not the one it was printed in.

## Older books and records

- **What was taken.** 123 works, 27,000 pages, printed between 1728 and 1937: 47 books, 32 publications of the Indian Office, the Interior Department and other agencies, 28 memorials, protests, letters and pamphlets, 13 court records and briefs, and 3 legislative documents.
- **Nations' own words.** Among them are seven papers of the Cherokee Nation and its Principal Chief, John Ross, from 1836 to 1896, two memorials of the Delaware Tribe, and papers on the Choctaw Nation's claims.
- **Rules of the time.** The set includes the 1883 *Rules Governing the Court of Indian Offenses*, the Indian Office's compilations of its laws and regulations, and the collections of treaties printed in 1826, 1837, 1848 and 1873.
- **Rights.** Works of the United States government have no copyright. The others were published before 1932, so their copyright has ended, except J. P. Kinney's *A Continent Lost, a Civilization Won* (1937). No renewal of its copyright was found in the Copyright Office's records for 1964 and 1965, so its protection ended after 28 years.
- **Kept but not served.** The Indian Office's 1922 compilation on peyote describes ceremonies.
- **Left out.** 19 items, with the reason for each in `selection.csv`: some were already held, and three are unpublished theses. Rex M. Potterf's *Indian Treaties as the Basis for Land Titles* (1931) is only lent by the Internet Archive.
- **Titles.** They are kept as printed, including words no longer used for Native people.

## Bureau of American Ethnology

- **What was taken.** 24 titles, 10,732 pages, printed between 1881 and 1962: the *Handbook of American Indians North of Mexico* and the *Handbook of American Indian Languages*, each in two parts; John R. Swanton's *The Indian Tribes of North America*; eight bibliographies of language families by James Constantine Pilling; and studies of intertribal organizations, towns and houses, and the nations of Virginia and the Carolinas.
- **Why these.** They were picked for the names, languages, towns and governments of nations. The Bureau's volumes on ceremonies, sacred songs and burials were not collected.
- **Kept but not served.** The First, Forty-second and Forty-sixth Annual Reports each mix accounts of government with ceremonies or burials, so they wait for a person to read them.
- **Left out.** *The Omaha Tribe*, in the Twenty-seventh Annual Report, was left out because it prints sacred material.
- **Rights.** Works of the United States government have no copyright. Bulletins 149 and 180 also print papers by people outside the government. A search of their text found no copyright notice, which the law then required.

## Federal court orders

- **What they are.** Lawyers and readers share the papers they buy from the federal courts through the Free Law Project, and the Internet Archive keeps them, one item a docket. A search for captions with a nation, a tribe, a band, a pueblo or a federal Indian agency found 1,860 dockets, and 1,251 have a Native party. `dockets.csv` gives the reason for each one left out, except that a docket whose papers are all held back for privacy is not listed.
- **What was taken.** The courts' own papers only: 1,985 orders, opinions, judgments and magistrate judges' recommendations in 755 cases, 16,222 pages. No one owns the copyright in those. Complaints, motions and briefs belong to the lawyers who wrote them. The script read each of the 4,942 papers on the dockets to tell which it was, and kept no lawyer's paper.
- **How they are recorded.** One record for a case, which opens on its longest paper and lists the others. 206 of the cases already had a record, for a published or slip opinion, and their papers joined it. The other 549 are new.
- **How good the sorting is.** The script goes by a paper's heading and a judge's name or signature line, so some orders whose headings are unusual were passed over, and a few headings are cut short. 57 papers have no date the script could read.
- **Privacy.** Papers about a child, a protected person, a protection order or an abuse charge are held back and are not listed here. The first check, by script, counted words and missed some short orders. Every paper was then searched again for any word about a family, a guardian or abuse, and up to three passages from each paper it found were read, on Jan. 2, 2027. The script now holds a paper on one such word until someone reads it.
- **Not the whole docket.** A case has only the papers someone shared.
