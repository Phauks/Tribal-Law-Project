# State rules sweep

Corpus gap 18 (docs/data-roadmap.md, "Gaps to a full corpus"): the Indian law in each state's administrative code. The sweep is the state statutes pipeline (`scripts/law/state_statutes/`, whose README explains every step) run with `--body rules`: the same keyword pass, blind reading pools, review and merge, and the same record writer. Only three things differ:

- the adapters are in `rule_adapters/`, one module per state, each a `Rules` subclass (`rule_adapters/base.py`) named `ADAPTER`; `rule_adapters/__init__.py` already lists every jurisdiction's module name, so a new state needs only its module;
- the lists go in `research/state-rules/<state>/` and the work folder defaults to `/tmp/state-rules/<state>/` (or `STATE_RULES_WORK`);
- the readers see every rule whole, never an excerpt (Trevor, Dec. 14, 2026: no document is cut for a model's reading), and follow `research/state-rules/reading-instructions.md` through `research/state-rules/reader-prompt.md`.

Records are kind `state-regulation`, link only, Unverified, with the same `state_law` block (relevance and Indigo Book citation) as the statutes; the site lists them as the State Regulations collection under State law.

```
python3 scripts/law/state_rules/run.py fetch WA
python3 scripts/law/state_rules/run.py parse WA
python3 scripts/law/state_rules/run.py batches WA
python3 scripts/law/state_rules/spot_check.py WA
python3 scripts/law/state_rules/run.py review WA
python3 scripts/law/state_rules/run.py merge WA
python3 scripts/law/state_rules/run.py write WA
```

## Writing an adapter

Fill in the class attributes and `fetch(raw)` and `parse(raw)` as for a statutes adapter. The `Rules` base adds the record facts (kind, writer, rights note, research session) and a `get()` that names the project honestly (`TribalLawProject/1.0 (research archive)`) and backs off 2, 4, 8, 16 and 60 seconds; use it, not a browser's user agent. The state's statutes adapter (`scripts/law/state_statutes/adapters/<state>.py`) already has its nations' names and the place names to take out; copy them.

For each section yield a `core.Section` with: `number` as the code prints it; `heading`; `text`, the whole rule without its history note; `url`, the official page for the rule (or its chapter's page or PDF when there is none for one rule); `title`, the chapter or part it sits in, and `title_name`, the agency and chapter names as the code prints them; `history`, the source note; `status` (`live`, or `repealed` for repealed, reserved, expired or transferred rules, which are not read); `act`, the rule-making order (register number) that first adopted it, so the readers' recall pool can find its siblings; and `enacted`, the date of that first adoption when the note gives it.

Before fetching, read the host's robots.txt and terms of use. Do not read a site whose robots.txt disallows the pages you need, or whose terms forbid automated reading (LexisNexis, Westlaw, Justia and the like), and never work around a bot challenge (research/acquisition/playbook.md). Check the split against the code's own table of contents: a section count far from the code's is a parsing bug.

## States

| State | Adapter | Source |
| --- | --- | --- |
| Alabama | `rule_adapters/alabama.py` (Trevor approved the site's request header, Dec. 15, 2026) | The Alabama Administrative Code, read from the Legislative Services Agency's code site (admincode.alaleg.gov) through the service its pages load each rule from (api/graphql): the site's stored queries for the agencies, each agency's chapters and each chapter's rules, with text, authority and history; each record links to the rule's page (administrative-code/<rule>) |
| Alaska | `rule_adapters/alaska.py` | The Alaska Administrative Code, read from the Legislature's print view of each title (akleg.gov/basis/aac.asp?media=print&secStart=<title>&secEnd=<title>.99.999), the same service the statutes adapter reads |
| Connecticut | `rule_adapters/connecticut.py` | The Regulations of Connecticut State Agencies, read from the Secretary of the State's eRegulations System (eregulations.ct.gov/eRegsPortal) |
| Delaware | `rule_adapters/delaware.py` | The Delaware Administrative Code, read from the Registrar of Regulations' site (regulations.delaware.gov/AdminCode) |
| District of Columbia | `rule_adapters/district_of_columbia.py` | The D.C. Municipal Regulations (DCMR), read from the Office of Documents and Administrative Issuances' site (dcregs.dc.gov) |
| Florida | `rule_adapters/florida.py` | The Florida Administrative Code, read from the Department of State's Florida Administrative Rules site (flrules.org): its browse page lists the departments, each department's page its divisions, each division's page its chapters (chapters printed in grey, without a link, are no longer in force), and each chapter's page links the Word file of the whole chapter as in force (gateway/readFile.asp?...&type=4&file=<chapter>.doc) |
| Georgia | `rule_adapters/georgia.py` | The Rules and Regulations of the State of Georgia, read from the Secretary of State's PDF of each department's rules (rules.sos.ga.gov/Download_pdf.aspx?st=GASOS&year=<year>&dept=Departments&pdf=<department>), listed on its Download page |
| Hawaii | `rule_adapters/hawaii.py` | The Hawaii Administrative Rules |
| Idaho | `rule_adapters/idaho.py` (Trevor approved reading the page token, Dec. 15, 2026) | The Idaho Administrative Code (IDAPA), read from the Office of the Administrative Rules Coordinator's chapter PDFs (adminrules.idaho.gov/rules/current/<title>/<chapter>.pdf), listed by the Current Rules page's own service (wp-json/dfm-document-display/fetch-documents) with the page token it hands every visitor |
| Illinois | `rule_adapters/illinois.py` | The Illinois Administrative Code, read from the General Assembly's public file repository (ftp.ilga.gov/JCAR/AdminCode), which the Joint Committee on Administrative Rules keeps and updates weekly: one HTML file for each section (and for each appendix, table and illustration), in a folder for each title, named <title><part><subpart letter or 0><section x 10>R.html |
| Iowa | `rule_adapters/iowa.py` | The Iowa Administrative Code, read from the Legislative Services Agency's files on legis.iowa.gov |
| Kansas | `rule_adapters/kansas.py` | The Kansas Administrative Regulations, read from the Secretary of State's regulations site, rules.ks.gov (the Secretary of State's own pages, sos.ks.gov/publications, send readers there; its printed volumes stop at 2022) |
| Kentucky | `rule_adapters/kentucky.py` | The Kentucky Administrative Regulations, read from the Legislative Research Commission's page for each regulation (apps.legislature.ky.gov/law/kar/titles/<title>/<chapter>/<regulation>/), listed on each chapter's page, which each title's page lists (apps.legislature.ky.gov/law/kar/titles.htm) |
| Louisiana | `rule_adapters/louisiana.py` | The Louisiana Administrative Code, read from the Office of the State Register's Word file of each title (or of a title's volume or part), listed on its Louisiana Administrative Code page (doa.la.gov/doa/osr/louisiana-administrative-code/) |
| Maryland | `rule_adapters/maryland.py` | The Code of Maryland Regulations (COMAR), read from the Division of State Documents' own bulk release of COMAR in XML, the GitHub repository maryland-dsd/law-xml-codified (branch current-cc-by-nc-sa, the current publication) |
| Minnesota | `rule_adapters/minnesota.py` | The Minnesota Rules, read from the Revisor of Statutes' full-text chapter pages (revisor.mn.gov/rules/<chapter>/full), listed on its numerical table of chapters (revisor.mn.gov/rules/numerical/) |
| Mississippi | `rule_adapters/mississippi.py` | The Mississippi Administrative Code, read from the Secretary of State's PDF of each part (sos.ms.gov/adminsearch/ACCode), listed agency by agency by the code search's own service (AdminSearchService.asmx/CodeSearch, the call the search page makes when an agency is chosen) |
| Missouri | `rule_adapters/missouri.py` | The Code of State Regulations, read from the Secretary of State's chapter PDFs (sos.mo.gov/adrules/csr/current), listed on each title's page |
| Montana | `rule_adapters/montana.py` | The Administrative Rules of Montana, read from the Secretary of State's rules site (rules.mt.gov), a script application whose public service (rules.mt.gov/api/policy-library-public) it reads too: the collection's tree of titles, chapters and subchapters, each subchapter's list of rules (with each rule's status and history), each rule in force's record, and the accessible HTML document of its version in force (rules.mt.gov/policy-library-documents/text/html/<SHA-256>) |
| Nebraska | `rule_adapters/nebraska.py` | The Nebraska Administrative Code, read from the Secretary of State's rules and regulations site (rules.nebraska.gov), a script application whose own service (rules.nebraska.gov/api) it reads too: the list of titles (api/title/) and each title's chapters (api/chapter/GetByTitleId/<id>), each with the chapter's text in HTML and the name of its PDF. robots.txt allows everything |
| Nevada | `rule_adapters/nevada.py` | The Nevada Administrative Code, read from the Legislative Counsel Bureau's whole-chapter pages (leg.state.nv.us/NAC/NAC-<chapter>.html), listed on its table of chapters (NAC/Chapters.html) |
| New Mexico | `rule_adapters/new_mexico.py` | The New Mexico Administrative Code, read from the State Records Center and Archives (srca.nm.gov), which publishes it |
| North Carolina | `rule_adapters/north_carolina.py` | The North Carolina Administrative Code, read from the Office of Administrative Hearings' code pages (reports.oah.state.nc.us/ncac.asp), which list every title, chapter and rule, and the one HTML file it publishes for each rule (or for a run of rules repealed together) |
| North Dakota | `rule_adapters/north_dakota.py` | The North Dakota Administrative Code, read from the Legislative Branch's chapter PDFs (ndlegis.gov/information/acdata/pdf/<chapter>.pdf), listed by title, article and chapter on its Administrative Code page (ndlegis.gov/agency-rules/north-dakota-administrative-code) |
| Oregon | `rule_adapters/oregon.py` | The Oregon Administrative Rules, read from the Secretary of State's Oregon Administrative Rules Database (secure.sos.state.or.us/oard) |
| Rhode Island | `rule_adapters/rhode_island.py` | The Rhode Island Code of Regulations (RICR), read from the Secretary of State's rules site (rules.sos.ri.gov) |
| South Carolina | `rule_adapters/south_carolina.py` | The Code of State Regulations (unannotated), read from the Legislative Services Agency's Word file of each chapter (scstatehouse.gov/getfile.php?TYPE=CODEOFREGS&CHAPTER=<n>), listed on its Code of Regulations page (scstatehouse.gov/coderegs/ statmast.php); chapter 61, the Department of Environmental Services, comes in parts listed on coderegs/Chapter61Word.php |
| South Dakota | `rule_adapters/south_dakota.py` | The Administrative Rules of South Dakota, read from the Legislature's rules service (sdlegislature.gov/api/Rules), one call per chapter, listed in the Legislature's rules sitemap (sdlegislature.gov/Rules.xml, which robots.txt names) |
| Virginia | `rule_adapters/virginia.py` | The Virginia Administrative Code, read from the Division of Legislative Automated Systems' Virginia Law site (law.lis.virginia.gov): each title's expanded contents (admincodeexpand/title<t>) list its agencies and chapters, and each chapter's full-text page (admincodefull/title<t>/agency<a>/chapter<c>) prints all its sections |
| Washington | `rule_adapters/washington.py` | The Washington Administrative Code, read from the Code Reviser's file share (lawfilesext.leg.wa.gov/law/WAC), which holds one HTML file for every section in force, in a folder for each title and chapter |
| West Virginia | `rule_adapters/west_virginia.py` | The Code of State Rules, read from the Secretary of State's Administrative Law pages (apps.sos.wv.gov/adlaw/csr) |
| Wyoming | `rule_adapters/wyoming.py` | The Wyoming Administrative Rules, read from the Secretary of State's rules system (rules.wyo.gov), which has no robots.txt and no terms of use |

## States not read

| State | Why |
| --- | --- |
| Arizona | apps.azsos.gov serves a bot challenge to the cloud and answers runners 200 then 403; not worked around |
| Arkansas | The official code site asks for a CAPTCHA |
| California | The official code is published only on Westlaw, whose terms forbid scripts |
| Colorado | The Secretary of State's terms of use forbid automated reading |
| Illinois | ftp.ilga.gov asks for a 10-second crawl delay: about 154 hours; adapter written, not run |
| Indiana | iar.iga.in.gov is a script page for every address; to try from a runner |
| Maine, Massachusetts, Tennessee | 403 to the cloud and to GitHub's runners |
| Michigan | Every page of the official app redirects scripts to an error page, and the publisher claims copyright in the code's arrangement; not read |
| New Hampshire, Wisconsin | Answer only GitHub's runners; adapters to write |
| New Jersey | The official code is published only on LexisNexis, whose terms forbid scripts |
| New York | The official code is published only on Westlaw, which also serves a bot challenge |
| Ohio | codes.ohio.gov's robots.txt reads as blocking every agent |
| Oklahoma | rules.ok.gov serves a bot challenge to the cloud and to runners |
| Pennsylvania | pacodeandbulletin.gov's robots.txt disallows everything |
| Texas | The Secretary of State's code viewer refuses scripts (HTTP 406) |
| Utah | The rules service answers 500 to every request |
| Vermont | The official code is published only on LexisNexis |
