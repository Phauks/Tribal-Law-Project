---
id: 2026-12-14-state-statutes-georgia
date: '2026-12-14'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote the Georgia adapter in the shared pipeline (scripts/law/state_statutes/), ran it on Public.Resource.Org's bulk release of the Official Code of Georgia Annotated, checked the split, and read the spot-check sample and the two strong hits a reader marked none. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, in seven batches of 136 or fewer, and gave each section a core, incidental or none verdict.
- kind: page-fetch
  name: Official Code of Georgia Annotated, release 73 (Public.Resource.Org)
  detail: 'One download of gov.ga.ocga.2019.08.21.release.73.zip (law.resource.org/pub/us/code/ga/), the whole code as one OpenDocument file per title (53 titles), on Dec. 14, 2026; its SHA-256 (c6cc46b0bf370118e32d2ce2d2977413242f35b8dc103c6452cba947eb74f332) is checked before it is unpacked.'
purpose: 'Arkansas, Georgia, Mississippi and Tennessee were parked on Dec. 3, 2026 because their codes are online only on LexisNexis sites whose terms forbid automated reading. Trevor asked on Dec. 13, 2026 to try every missing state; the browser is ruled out for these four by the same terms. Georgia is the one of the four with a whole, free, machine-readable copy elsewhere: Public.Resource.Org''s releases, which Georgia v. Public.Resource.Org, Inc., 590 U.S. 255 (2020), held free of copyright. Its newest release is of Aug. 21, 2019, so this is the code as it stood after the 2019 session.'
queries:
- Which sections of the Official Code of Georgia Annotated (2019) are Indian law, labeled core or incidental, by the Oklahoma pilot's method
- How well the keyword pass finds them, measured on random samples of the other sections
sources_added: []
limits: 'The text is the 2019 code: sections enacted, amended or repealed since the 2019 session are not reflected, and each record says so. Reader verdicts are Unverified until a person checks them (Trevor will review every state''s labels once all are in). Recall rests on samples of 291 non-hits near a strong hit and 300 other non-hits. The release has no address for one section, so each record links to the release''s page and is not served (state statutes stay link only). Sections in force only. The publisher''s annotations are left out of every stored text.'
---

# State statutes sweep: Georgia

The method is the one in the first sweep's notes (research/sessions/2026/2026-11-27-state-statutes-sweep.md) and in `scripts/law/state_statutes/README.md`. Georgia's results are in `research/state-statutes/ga/`, and the state note the readers were given is in `research/state-statutes/reader-prompt.md`.

| State | Sections in force | Strong hits | Weak-only hits | Indian law sections | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Georgia (2019) | 27,444 | 48 | 304 | 60 | 24 | 36 | 0 of 591 |

## The source

Georgia's own free code site is published by LexisNexis, and the earlier session's reading of its terms ruled out scripts (research/sessions/2026/2026-12-03-state-statutes-alabama-illinois.md). Public.Resource.Org publishes the whole annotated code in bulk at law.resource.org/pub/us/code/ga/; its newest release, number 73, is dated Aug. 21, 2019. Every record's notes say that the text is the code as it stood after the 2019 session.

## The split

Each title file prints the title, chapter and article heads in capitals, each chapter's table of contents ("Sec." and one line per section), and then each section as its number and catchline followed by labeled parts: "Statute text", "History" and "Annotations". The adapter keeps the statute text and the history line and leaves out the annotations (cross references, law reviews, case notes and opinions of the Attorney General). A numbered line counts as a section head only when its statute text or history follows; the last line of a chapter's table of contents is followed by the chapter's own annotations, and an earlier version of the parser took those 765 lines for sections. A section printed in two versions, one before and one after an amendment takes effect, leads its catchline with "(Effective ...)"; the adapter reads both as one section and the readers were told to judge from both (34 sections). A repealed or moved section keeps its number with a one-line note ("Reserved. Repealed by Ga. L. 2010, p. 12, ...", "Redesignated as ..."), and 786 such sections are marked repealed and 21 reserved and are not read: 28,251 sections in all. A section's first enactment is the first session law its history names, when the history starts with one; a history that starts with an older code ("Orig. Code 1863, § 5; ...") gives no year.

## What the readers found

Georgia has no federally recognized tribe. Most of its core sections are the American Indian human remains and burial objects article (§§ 44-12-260 to 44-12-264), the Council on American Indian Concerns (§§ 44-12-280 to 44-12-285), the statute recognizing three tribes (§ 44-12-300), the protection of aboriginal and burial sites and the ban on trading burial objects (§§ 12-3-620 to 12-3-622), the ban on displaying American Indian remains (§ 31-21-45), the cemetery permit's notice to the council (§ 36-72-5), the section keeping American Indian remains and burial objects out of the Georgia Museum Property article (§ 10-1-529.7), the Indian Child Welfare Act exemptions in the juvenile code and the child custody act (§§ 15-11-100.1, 15-11-260.1 and 19-9-43), and the designation of the state's Southeastern Indian interpretive center (§ 50-3-80). The incidental sections are mostly uniform acts' definitions that count tribes as a "state", the adoption sections' Native American heritage affidavits and surrender forms, voter identification by tribal card, minority business definitions, health insurance exclusions for the Indian Health Service, child abuse registry access for tribes, and consultation with tribes on historic properties.

The readers marked two strong hits none. The session agreed that the lupus council's findings name Native American women only as a statistic (§ 31-49-1), and marked the teachers' retirement credit for service in Bureau of Indian Affairs schools incidental (§ 47-3-89), as Alaska's and Indiana's like sections were. The 40 verdicts read at random all agreed, and neither recall sample found a miss.

## Stored texts

Each record's section text (catchline, statute text and history line) is stored in the bucket at `state-statutes/ga/<record key>.txt` (`texts.py run GA`, read from this session's download) and checked there, and its SHA-256 is in research/capture-index/state-statutes.csv.
