---
id: 2026-12-15-territories-laws
date: '2026-12-15'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session chose the documents by hand from each territory's code and GovInfo, wrote scripts/law/territories_laws.py and ran it. A web-reading helper read the three Puerto Rico laws, whose host does not answer cloud sessions.
- kind: page-fetch
  name: GovInfo (Statutes at Large and the Federal Register)
  detail: 13 Statutes at Large slips and the Federal Register issue of July 3, 1951 (FR-1951-07-03), downloaded by script on Dec. 15, 2026.
- kind: page-fetch
  name: Guam Compiler of Laws (col.guamcourts.gov)
  detail: Nine chapter PDFs of the Guam Code Annotated, downloaded by script one second apart on Dec. 15, 2026; robots.txt allows them.
- kind: page-fetch
  name: Commonwealth Law Revision Commission (cnmilaw.gov)
  detail: The Commonwealth Code's tree, read through the site's own JSON (`/commonwealth-code/<id>/children`), half a second apart, to list chapters and sections.
- kind: page-fetch
  name: American Samoa Bar Association, Code Annotated (asbar.org)
  detail: Chapter pages read for their section lists, one second apart.
- kind: page-fetch
  name: Puerto Rico Office of Management and Budget law library (bvirtualogp.pr.gov)
  detail: Five law PDFs read through a web reader; three kept.
purpose: 'Corpus gap 22 (docs/data-roadmap.md, "Gaps to a full corpus"): the laws on the Indigenous peoples of the five inhabited territories, their land and their self-government. Collected under the acquisition playbook (research/acquisition/playbook.md); Trevor approved starting it on Dec. 15, 2026.'
queries:
- Which chapters of the Guam Code Annotated, the Commonwealth Code and the American Samoa Code Annotated concern Chamorro (CHamoru), Carolinian (Refaluwasch) and Samoan land, registries, political status, language and customary government
- Which Acts, treaties, proclamations and executive orders set up the territories' relation to the United States and their peoples' land
- Which Puerto Rico and U.S. Virgin Islands laws concern Indigenous people
sources_added:
- treaty-of-paris-1898
- tripartite-convention-samoa-1899
- convention-cession-danish-west-indies-1916
- trusteeship-agreement-pacific-islands-1947
- swains-island-joint-resolution-1925
- samoan-cessions-joint-resolution-1929
- guam-organic-act-1950
- revised-organic-act-virgin-islands-1954
- public-law-94-584
- public-law-98-213
- proclamation-5564
- guam-excess-lands-act-1994
- public-law-111-194
- executive-order-10264
- executive-order-10265
- guam-code-1-chapter-17
- guam-code-1-chapter-20
- guam-code-3-chapter-18
- guam-code-3-chapter-21
- guam-code-5-chapter-87
- guam-code-17-chapter-8
- guam-code-21-chapter-75a
- guam-code-21-chapter-76
- guam-code-21-chapter-80
- cmc-1-6921-northern-marianas-descent-registry
- cmc-1-11100-second-marianas-political-status-commission
- cmc-1-2801-department-of-public-lands
- cmc-2-4111-public-land
- cmc-2-4301-homesteads
- cmc-2-4941-actions-concerning-n-m-i-const-art-xii
- cmc-3-1201-chamorro-carolinian-language-policy-commission
- cmc-3-13101-chamorro-and-carolinian-language-education-act-of-2025
- asca-1-chapter-04-matai-title
- asca-2-chapter-14-future-political-status-study-commission
- asca-5-chapter-03-village-government
- asca-5-chapter-04-swains-island
- asca-37-chapter-01-title-to-land
- asca-37-chapter-02-alienation-of-land
- asca-37-chapter-15-separation-of-structures-from-communal-land
- asca-43-chapter-03-procedure-in-lands-and-titles-division
- pr-ley-112-1988-patrimonio-arqueologico-terrestre
- pr-ley-162-2015-centro-ceremonial-indigena-caguana
- pr-ley-26-2016-yacimiento-jacanas
limits: 'The list was chosen by hand, so it can miss a chapter or law; each summary was written from the heading, the section list or a quick reading of the text, not a full reading, and every record is Unverified. Territorial law is link only on the site, so the Guam chapters are private copies and the Northern Mariana Islands, American Samoa and Puerto Rico laws are linked with no copy. The U.S. Virgin Islands Code is published only through LexisNexis, whose terms forbid scripts, so no territorial law of the Virgin Islands was read. Guam public laws on guamlegislature.com were not read (robots.txt disallows every agent); the Compiler''s chapters cite them. The Northern Mariana Islands Indigenous Affairs Office and Carolinian Affairs Office were not found as chapters of the Commonwealth Code.'
---

# The territories' laws: session notes

43 new records (`research/territories-laws/items.csv`), one more record given its stored copy, and 24 files in the bucket. Together with the records the project already held on the territories (the Covenant, the Manu'a and Tutuila instruments of cession, 48 U.S.C. §§ 1421a and 1661, the CNMI and American Samoa constitutions, three Guam chapters, two American Samoa sections, one CNMI section, and the cases *Davis v. Guam*, *Davis v. Commonwealth Election Commission*, *Wabol v. Villacrusis*, *Tuaua* and *Fitisemanu*), the gap's estimate of 20 to 40 primary documents is met.

## By territory

| Territory | Federal (served) | Territorial (linked) | Stored |
| --- | --- | --- | --- |
| Guam | Treaty of Paris (1898), Organic Act (1950), Pub. L. 94-584 (1976), Pub. L. 98-213 (1983), Guam Excess Lands Act (1994) | 9 chapters of the Guam Code Annotated: self-determination and decolonization commissions, the Chamorro and Decolonization registries, the Department of Chamorro Affairs, Chamorro language education, the Chamorro Land Trust (2021 text), historic sites and human remains, the Ancestral Lands Commission and the Land Repatriation Commission | 5 federal, 9 private |
| Northern Mariana Islands | Trusteeship Agreement (1947), Executive Order 10265 (1951), Proclamation 5564 (1986); the Covenant (already held) got its stored GovInfo copy | 8 Commonwealth Code chapters: the Northern Marianas Descent Registry, the Second Marianas Political Status Commission, the Department of Public Lands, public land, homesteads, article XII actions, and the Chamorro and Carolinian language laws | 3 federal (+1) |
| American Samoa | Tripartite Convention (1899), Swains Island resolution (1925), the 1929 resolution ratifying the cessions, Executive Order 10264 (1951), Pub. L. 98-213 § 12 (1983) | 8 Code Annotated chapters: matai titles, the political status commission, village government, Swains Island, title to land, alienation of land, structures on communal land, Land and Titles Division procedure | 5 federal |
| Puerto Rico | Treaty of Paris (1898) | Ley 112-1988 (archaeological heritage council), Ley 162-2015 (Caguana ceremonial center), Ley 26-2016 (Jácanas site) | 1 federal (shared) |
| U.S. Virgin Islands | Convention with Denmark (1916), Revised Organic Act (1954), Pub. L. 94-584 (1976), Pub. L. 111-194 (2010) | None read (code only on LexisNexis) | 4 federal |

Puerto Rico has no law of Indigenous self-government or land; its laws touching the Taíno protect archaeological sites and remains. For the Virgin Islands, the federal record found is Congress's 2010 resolution sending back the 2009 draft constitution, whose provisions favoring groups defined by birth, residency or ancestry the Justice Department questioned (Pub. L. 111-194, recital (3)).

## Hosts

- `col.guamcourts.gov`: the Compiler of Laws' chapter PDFs answer the cloud at `/sites/default/files/<n>gc<chapter>.pdf` (some carry a revision date in the name); the old `guamcourts.gov/compileroflaws/...` addresses answer 404. robots.txt closes only Drupal's own paths.
- `guamlegislature.com`: robots.txt disallows every agent except a few search engines; do not script it. `guamlegislature.gov` and `archives.guamlegislature.gov` allow scripts (Crawl-delay 20 on the first).
- `cnmilaw.gov`: answers the cloud; `/commonwealth-code/<id>/children` (Accept: application/json) gives the code's tree and `/commonwealth-code/search?q=` searches section titles; sections have PDFs at `/docs/cmc_section/T<title>/<section>.pdf`. robots.txt is Cloudflare's managed file: it allows all agents but names AI crawlers.
- `asbar.org`: answers the cloud; chapter pages at `/section/<title>/<chapter>/` list the sections.
- `bvirtualogp.pr.gov`: the connection closes from the cloud session; a web reader reached it.
- `legvi.org`: the sitemap answers 403.
