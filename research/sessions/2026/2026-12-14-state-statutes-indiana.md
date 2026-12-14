---
id: 2026-12-14-state-statutes-indiana
date: '2026-12-14'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session found how the General Assembly's code page loads its text (one page load in Trevor's own Chrome, with his go-ahead), wrote the Indiana adapter in the shared pipeline (scripts/law/state_statutes/), ran it, checked the split against the site's own section lists, and read the spot-check sample and the three strong hits a reader marked none. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, in seven batches of 149, and gave each section a core, incidental or none verdict.
- kind: page-fetch
  name: Indiana Code title files (Indiana General Assembly)
  detail: 'The 36 title files of the 2026 Indiana Code (iga.in.gov/ic/2026/Title_<n>.html, 197 MB with the Title_<n>.json section lists), one request every two seconds, on Dec. 14, 2026. The code page (iga.in.gov/laws/2026/ic/titles/<n>) is a script application that cloud sessions cannot load, but it reads each whole title from these files, and they answer scripts.'
purpose: 'Trevor asked on Dec. 13, 2026 to try the browser for every missing state code; Indiana came after New Mexico and West Virginia. On Nov. 27, 2026 Indiana was parked until Trevor had a key for the General Assembly''s data service. Trevor chose (Dec. 14) to let the session use his Chrome; one page load there showed the code page''s own source files, which need neither a browser nor a key.'
queries:
- Which sections of the Indiana Code are Indian law, labeled core or incidental, by the Oklahoma pilot's method
- How well the keyword pass finds them, measured on random samples of the other sections
sources_added: []
limits: 'Reader verdicts are Unverified until a person checks them (Trevor will review every state''s labels once all are in). Recall rests on samples of 300 non-hits near a strong hit and 300 other non-hits. Each record links to the section on the code page and is not served (state statutes stay link only). Sections in force only. The recodification notes are left out of every stored text.'
---

# State statutes sweep: Indiana

The method is the one in the first sweep's notes (research/sessions/2026/2026-11-27-state-statutes-sweep.md) and in `scripts/law/state_statutes/README.md`. Indiana's results are in `research/state-statutes/in/`, and the state note the readers were given is in `research/state-statutes/reader-prompt.md`.

| State | Sections in force | Strong hits | Weak-only hits | Indian law sections | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Indiana | 75,492 | 117 | 245 | 226 | 150 | 76 | 0 of 600 |

## The download

The fourth batch's session (research/sessions/2026/2026-11-27-state-statutes-fourth-batch.md) found that iga.in.gov sends cloud sessions only an empty page shell, and that the General Assembly's data service needs a key. Trevor let this session open the code page once in his own Chrome. The browser's list of requests showed that the page reads each title whole from a plain file, `iga.in.gov/ic/<year>/Title_<n>.html`, with the title's list of articles, chapters and sections in `Title_<n>.json`; those files answer a script from the cloud, so the tab was closed and the code was read by script. The session years the site lists say the 2026 code is the newest.

## The split

Each title file prints the title, article, chapter and section heads as blocks whose id is the citation ("1-1-1-2"), the section's text as paragraphs, and its history line in italics ("As added by P.L.1-1990, SEC.1. Amended by ..."). The editors' recodification notes ("[2007 Higher Education Recodification Citation: New.]") are left out. A section printed in two versions, one before and one after an amendment takes effect, has the ids `<number>-a` and `<number>-b`; the adapter reads both as one section and the readers were told to judge from both (573 sections). The split matches the title files' own section lists exactly: 82,127 sections, of which 6,635 print only "Repealed" or "Expired" and are not read. A section's first enactment is the first public law its history line names.

## What the readers found

Most of Indiana's core sections are the Pokagon Band of Potawatomi Indians' gaming compact, which the General Assembly enacted as a whole article of the Code (Article 4-29.5), with the tribal gaming article it rests on (Article 4-29), the Pokagon Band compact fund (§ 4-12-1-20) and the Pokagon Indiana education fund. The rest are the agreements with federally recognized tribes chapter (Article 5-33.5), tribal police officers' state police powers (Chapter 5-2-24), the enforcement of tribal court judgments (Chapter 34-39-5), the Indiana Native American trust license plate and fund (Chapter 9-18.5-22), the Indian child custody and child welfare sections, the recognition of tribal notarial acts and the Native American sections of the Indiana Cultural Commission chapter (Chapter 4-23-36). The incidental sections are mostly definitions that count tribal police, tribal law enforcement agencies, tribal protection orders or tribes as a "state", minority categories, consultation with tribes on carbon sequestration wells and Great Lakes water, and the Pokagon Band's seat and trust land site in the Midwest Continental Divide Commission (Chapter 36-10-16).

The readers marked three strong hits none, and the session agreed with each: the personalized license plate section only lists the Native American trust plate among the plates that may be personalized (§ 9-18.5-2-1), and two school sections list Chief Seattle's letter among historical documents a teacher may read (§§ 20-30-5-3 and 20-51-4-1). The 40 verdicts read at random all agreed, and neither recall sample found a miss.

## Stored texts

Each record's section text (catchline, text and history line) is stored in the bucket at `state-statutes/in/<record key>.txt` (`texts.py run IN`, read from this session's download) and checked there, and its SHA-256 is in research/capture-index.csv.
