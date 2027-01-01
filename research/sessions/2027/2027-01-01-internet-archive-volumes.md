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
purpose: 'Trevor asked on Jan. 1, 2027, for more avenues of materials and whether old books can be hosted, and, shown eleven ranked sources, answered "We should attempt to get all of these." This session takes the sources the Internet Archive holds.'
queries:
- Which printed volumes hold the colonial treaties and the treaties the Confederate States made with Native nations, neither of which the project held
- Whether the 1938 printing of Benjamin Franklin's Indian treaties had its copyright renewed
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
