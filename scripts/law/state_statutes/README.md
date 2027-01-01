# State statutes sweep

One pipeline finds the Indian law sections in a state's code and writes a link-only record for each. The steps are the same for every state; only the first two (download and split) differ, and those live in a small adapter per state. The method is the Oklahoma pilot's (research/analyses/2026-11-26-state-statutes-pilot.md, section 7).

## Steps

```
python3 scripts/law/state_statutes/run.py fetch WA      # download the official code into the work folder
python3 scripts/law/state_statutes/run.py parse WA      # split into sections, run the keyword pass
python3 scripts/law/state_statutes/run.py batches WA    # blind reading batches
# readers answer each batch (research/state-statutes/reader-prompt.md wraps reading-instructions.md)
python3 scripts/law/state_statutes/spot_check.py WA     # every batch answered? then 40 random verdicts to read
python3 scripts/law/state_statutes/run.py review WA     # strong hits a reader marked none: read each again, settle in settled.json
python3 scripts/law/state_statutes/run.py merge WA      # the state's list of Indian law sections
python3 scripts/law/state_statutes/run.py write WA      # the records, in content/sources/
```

Downloads, the sections file and the batches go in the work folder (`--work`, or `STATE_STATUTES_WORK`, default `/tmp/state-statutes/<state>/`), not in git. What goes in git, in `research/state-statutes/<state>/`: `sweep.json` (counts from the keyword pass and the reading), `pool-key.json` and `readings.jsonl` (every reader's verdict, so the recall figures can be checked), `indian-law-sections.csv` (the list the records are written from) and, when needed, `settled.json` (hand fixes by section number, which win over a reader).

## The keyword pass and the reading

`core.py` holds the shared term families (STRONG and WEAK). Each adapter adds its own nations' names to WEAK and lists place names (counties, rivers, towns named for nations) to take out before WEAK matches. Readers see four pools without being told which: A, every strong hit; B, every weak-only hit; C, a sample of non-hits enacted by the same session law as a strong hit or printed within two sections of one; D, a random sample of every other section. A fifth pool, E, holds every non-hit in a chapter whose own name is Indian law (a definition in a state Indian child custody chapter names no Native term but is part of that law). A chapter name counts when it has a strong term or a word in `CHAPTER_LAW` ("Indians", "Indian Antiquities", "Indigenous Affairs"), which Delaware's and North Carolina's recall samples added. A `core` or `incidental` verdict in C or D is a miss by the keyword pass: if misses exceed 5% of what was found, widen the terms and read again.

The readers are good at saying no to weak hits and less good at strong ones: in the first three states they marked about one strong hit in twenty `none` when the section gives tribes a role (a seat on a council, a consultation duty). `review` lists every strong hit marked `none`; read each and settle it. Then read about 40 other verdicts at random as a spot check (`spot_check.py`, which first checks that every batch line has an answer; `--misses` lists the recall samples' yes verdicts). After a change to the terms or the parser, `batches --extend` keeps what was read and adds only the new hits.

## Adding a state

Write `adapters/<state>.py` with a `State` subclass (`adapters/base.py`) named `ADAPTER`, and add it to `NAMES` in `adapters/__init__.py`. Fill in:

- the class attributes: `STATE`, `CODE_NAME`, `CODE_SHORT` (the Indigo Book abbreviation), `AUTHOR`, `EDITION`, `RETRIEVED`, `KEY_PREFIX`, `SOURCE_NOTE`, `NATION_NAMES`, `PLACE_NAMES`;
- `fetch(raw)`: download the code from the legislature's own site into `raw`, skipping files already there (`download_all` does this);
- `parse(raw)`: yield a `core.Section` for every section in code order, with its number, catchline, text (without history or editor's notes), history line, a link to the section on the official site, the chapter it sits in, the session law that enacted it (`act`, so the readers' recall pool can find its siblings) and its first enactment year;
- `short_citation(number)` when the Indigo Book form is not `<CODE_SHORT> § <number>`.

Check the split against the code's own table of contents before reading: a section count far from the code's is a parsing bug, not a finding.

Records the project already holds under the same key (most were made by hand for a nation page) are left as they are; so are any listed in the adapter's `HELD`.

## Stored texts

Each record's section text is stored too (decision record 0068, Nov. 28, 2026): `texts.py run <state>` fetches and parses the code again into `/tmp/state-statute-texts/<state>/`, writes one text per record (catchline, text, history line), uploads it to the bucket at `state-statutes/<state>/<record key>.txt` and checks it there; `texts.py index` adds the rows to research/capture-index/. The site finds each text by the record's key, since many records share a chapter page or a title's PDF. North Carolina (ncleg.gov answers 503 to cloud sessions) and Wisconsin (refuses cloud sessions) have no stored texts yet.

### Line breaks and the code's outline

A section's page shows where it sits in its code and steps each subsection in by its level (design/state-statute-outline, Trevor approved it on Dec. 18, 2026). For that, an adapter's `Section` carries `lines`, the section's paragraphs as the official site prints them, and `path`, its levels from the top down as `[kind, number, name]` (`["Title", "7", "Conservation"], ["Part", "VI", "…"], ["Chapter", "54", "…"]`). The adapter also sets `UNIT` (the level the side column lists whole), `section_label()` (the number as the outline shows it), `printed_label()` (as the official site heads the text: "Sec. 25.25.101", "§ 5411") and, when the code's text cites its own sections in a set form, `REFERENCE` (a pattern and the official page of a number). `texts.py run <state> --full` then writes the outline to content/law/state-codes/<state>.json (outline.py) as well as the texts.

A whole code takes hours for many states, so this runs on GitHub: list the states in research/state-statutes/texts-request.json (`{"states": ["AK"]}`) on a branch, and the state statute texts workflow runs `texts.py run <state> --full --no-upload` for each and returns its outline and texts as an artifact. A session with the bucket keys unpacks each into /tmp/state-statute-texts/, copies the outline into content/law/state-codes/, runs `texts.py upload <state>` and then `texts.py index`. Delaware and Alaska were the first two (Dec. 18, 2026).

## States

| State | Adapter | Source |
| --- | --- | --- |
| Washington | `adapters/washington.py` | Full-text chapter pages, app.leg.wa.gov/RCW |
| Oregon | `adapters/oregon.py` | Chapter pages, oregonlegislature.gov/bills_laws/ors (2025 edition) |
| Montana | `adapters/montana.py` | Section pages, mca.legmt.gov (2025) |
| Nevada | `adapters/nevada.py` | Chapter pages, leg.state.nv.us/nrs |
| Delaware | `adapters/delaware.py` (cited by title: section numbers are `<title>:<section>`) | Chapter and subchapter pages, delcode.delaware.gov |
| North Carolina | `adapters/north_carolina.py` | Whole-chapter pages, ncleg.gov; each record links to the section's own page |
| Rhode Island | `adapters/rhode_island.py` | Section pages, webserver.rilegislature.gov/Statutes |
| South Carolina | `adapters/south_carolina.py` | Chapter pages, scstatehouse.gov/code (no section anchors: records link to the chapter) |
| Virginia | `adapters/virginia.py` | Section pages, law.lis.virginia.gov/vacode |
| Alaska | `adapters/alaska.py` (no history lines in the print view; readers are told that Alaska Native Claims Settlement Act corporations count as Native) | Print view of each title, akleg.gov/basis/statutes.asp |
| Arizona | `adapters/arizona.py` (no history lines) | Section pages, azleg.gov/ars, listed on each title's page |
| South Dakota | `adapters/south_dakota.py` | The Legislature's statutes service, one call per chapter (sdlegislature.gov/api/Statutes) |
| Minnesota | `adapters/minnesota.py` (the Revisor prints catchlines in capitals; the adapter gives them title case) | Full-text chapter pages, revisor.mn.gov/statutes |
| North Dakota | `adapters/north_dakota.py` (no source notes in the PDFs, so no enactment years) | Chapter PDFs, ndlegis.gov/cencode, listed with section names on the Century Code page |
| Idaho | `adapters/idaho.py` | Section pages, legislature.idaho.gov/statutesrules/idstat, listed on each chapter's page |
| Kansas | `adapters/kansas.py` | Section pages, ksrevisor.gov/statutes, listed on each chapter's page |
| Vermont | `adapters/vermont.py` (cited by title: section numbers are `<title>:<section>`; appendix titles, such as the municipal charters of title 24, number sections within each chapter) | Full-chapter pages, legislature.vermont.gov/statutes; each record links to the section's own page |
| New Jersey | `adapters/new_jersey.py` | The Legislature's plain-text file of the statutes, pub.njleg.state.nj.us/statutes (no stable address for one section: records link to the statutes database's search for the section's number) |
| Pennsylvania | `adapters/pennsylvania.py` (cited by title: `<title>:<section>`; Consolidated Statutes only) | Whole-title pages, palegis.us/statutes/consolidated; each record links to the section's own page |
| Connecticut | `adapters/connecticut.py` (the site omits its intermediate certificate, which fetch() adds) | Chapter pages of the revision of Jan. 1, 2025, cga.ct.gov/current/pub, with the 2026 Supplement's sections in their place |
| New Hampshire | `adapters/new_hampshire.py` (section numbers are `<chapter>:<section>`, as the code prints them; a run of repealed sections prints as one entry, kept under its first number) | Merged chapter pages, gc.nh.gov/rsa/html/<title>/<chapter>/<chapter>-mrg.htm, listed on each title's contents page, downloaded on GitHub because the site refuses cloud sessions (and slows to a stop for stretches, so the adapter uses three workers and a short timeout); each record links to the section's own page |
| Colorado | `adapters/colorado.py` (the HTML prints each title's contents first; a heading counts as a section only when text or a source note follows it) | The Office of Legislative Legal Services' yearly download of every title in HTML, olls.info/crs (listed on content.leg.colorado.gov); records link to the title's PDF |
| Michigan | `adapters/michigan.py` (chapter 1, the constitution, is not read; a section's act is the public act it sits in) | Whole-chapter pages, legislature.mi.gov/Home/RenderDoc; each record links to the section's own page |
| Wyoming | `adapters/wyoming.py` (no history lines in the PDFs, so no enactment years) | Title PDFs, wyoleg.gov/statutes/compress; each record links to its title's PDF at the section's page |
| Wisconsin | `adapters/wisconsin.py` (the two-column PDF text is split back into columns; history lines reach back only to the acts printed since the 1970s, so no enactment years) | Whole-chapter PDFs, docs.legis.wisconsin.gov/document/statutes/<chapter>.pdf, downloaded on GitHub because the site refuses cloud sessions; each record links to the section's own page |
| New York | `adapters/new_york.py` (needs `NEW_YORK_SENATE_API_KEY`, a free key the service takes in the address, never printed; section numbers are `<law id>:<section>`, cited by each law's name; no history lines) | The Senate's Open Legislation laws service, one call per law (legislation.nysenate.gov/api/3/laws); each record links to the section's page on nysenate.gov |
| Iowa | `adapters/iowa.py` (each record links to the section's own PDF) | Chapter XML files, legis.iowa.gov (2026 edition), listed on each title's page |
| Massachusetts | `adapters/massachusetts.py` (cited by chapter: section numbers are `<chapter>:<section>`; no history lines) | The Legislature's open data service, malegislature.gov/api, one call per chapter and per section |
| Maryland | `adapters/maryland.py` (cited by article: section numbers are `<article>:<section>`; no catchlines and no history lines, so records are named by citation) | Whole-article HTML files, mgaleg.maryland.gov/2026RS/Statute_Web |
| Missouri | `adapters/missouri.py` (the site blocks scripts that ask quickly, so the adapter asks for one page every 1.5 seconds on two workers and stops after 25 failures in a row; the download was finished on GitHub; a catchline may hold dashes of its own, so it runs to the first dash the body goes on from) | Section pages, revisor.mo.gov, listed on each chapter's page |
| Ohio | `adapters/ohio.py` (no history lines) | Whole-chapter pages, codes.ohio.gov, listed on each title's page |
| Texas | `adapters/texas.py` (all 30 codes; section numbers are `<code>:<section>`, cited in each code's own form; catchlines given title case) | The Legislative Council's zipped HTML download of each code, tcss.legis.texas.gov/resources/Zips |
| Oklahoma | `adapters/oklahoma.py` (read in the pilot; `run.py seed OK` turns the pilot's list into this pipeline's list) | Title PDFs, oklegislature.gov |
| California | `adapters/california.py` (the leginfo site refuses scripts; numbers are `<code>:<section>`, cited by each code's own name) | Legislative Counsel's bulk database, downloads.leginfo.legislature.ca.gov (pubinfo_2025.zip) |
| Nebraska | `adapters/nebraska.py` | Printable section pages, nebraskalegislature.gov/laws, listed on each chapter's page |
| Utah | `adapters/utah.py` | XML file of each title, le.utah.gov/xcode |
| Maine | `adapters/maine.py` (cited by title: section numbers are `<title>:<section>`; a section with versions keeps the one in force) | Section pages, legislature.maine.gov/statutes, listed on each chapter's page |
| Florida | `adapters/florida.py` | Whole-chapter pages, leg.state.fl.us/statutes; each record links to the section's own page |
| Kentucky | `adapters/kentucky.py` | PDF of each section, apps.legislature.ky.gov/law/statutes, listed on each chapter's page |
| Louisiana | `adapters/louisiana.py` (the Revised Statutes and the Children's Code, cited "La. Stat. Ann. § <title>:<section>" and "La. Child. Code Ann. art. <n>"; chapter headings print only on a chapter's first section, so the parser carries them forward) | Section pages, legis.la.gov/Legis/Law.aspx, listed on each title's table of contents |
| Hawaii | `adapters/hawaii.py` (Native Hawaiians are Native people, not a tribe: records say "Native Hawaiian or Indian law", and readers are told so; the Hawaiian Homes Commission Act, 1920 and the volume's federal acts are left out) | Section pages, data.capitol.hawaii.gov/hrscurrent (capitol.hawaii.gov refuses cloud addresses), found by walking its folder listings |
| Alabama | `adapters/alabama.py` (Trevor approved reading the Legislature's data service, Dec. 3, 2026) | The Legislature's Code of Alabama service, alaleg.gov/graphql, the service the code page alaleg.gov/code-of-alabama loads its text from, 500 sections a call; each record links to the section on the code page |
| Illinois | `adapters/illinois.py` (section numbers are `<chapter>:<act>/<section>`, cited "5 Ill. Comp. Stat. 430/5-15"; older Acts print no catchlines; the repository's server omits its intermediate certificate, which fetch() adds) | The General Assembly's file repository of the Illinois Compiled Statutes, ftp.ilga.gov/ILCS, one file a section, in the order of its "Section Sequence.txt" (the General Assembly's robots.txt sends automated systems there; www.ilga.gov turns them away); each record links to the section's page on www.ilga.gov |
| New Mexico | `adapters/new_mexico.py` (NMOneSource turns scripts away, so fetch() only checks that the chapter PDFs saved in a person's browser are in `raw/pdfs/`, named nmsa-chapter-<chapter>.pdf, and lists any missing; the publisher's annotations after each section are left out) | Chapter PDFs of the New Mexico Statutes Annotated 1978 from the New Mexico Compilation Commission's NMOneSource, nmonesource.com/nmos/nmsa (SHA-256 of each in `research/state-statutes/nm/chapter-pdfs.sha256`); records link to the chapter's page, since the site has no stable address for one section |
| West Virginia | `adapters/west_virginia.py` (each article's sections come from the site's own "Display all Article N Sections" call, a POST to its admin-ajax.php with action get_all_sections; the few sections that answer leaves out, or prints under a slip in the number, are read from their own pages; the site prints no history lines) | The Legislature's online West Virginia Code, code.wvlegislature.gov, whose sitemap lists every chapter, article and section; each record links to the section's own page |
| Indiana | `adapters/indiana.py` (the code page is a script application, but it reads each whole title from a plain HTML file that answers scripts; sections printed in two versions, ids `<number>-a` and `<number>-b`, are read as one; the recodification notes are left out) | The General Assembly's title files of the Indiana Code, iga.in.gov/ic/<year>/Title_<n>.html, with each title's list of sections in Title_<n>.json; each record links to the section on the code page, iga.in.gov/laws/<year>/ic/titles/<n> |
| Georgia | `adapters/georgia.py` (Georgia's free code site is published by LexisNexis, whose terms forbid automated reading, so the code is read from Public.Resource.Org's bulk release 73 of Aug. 21, 2019, the newest there is: the code as it stood after the 2019 session; fetch() checks the release's SHA-256; each section's statute text and history are kept and the publisher's annotations left out; sections printed in two versions, one before and one after an amendment takes effect, are read as one) | Public.Resource.Org's release of the Official Code of Georgia Annotated, law.resource.org/pub/us/code/ga/ (one OpenDocument file per title); there is no address for one section, so each record links to the release's page |
