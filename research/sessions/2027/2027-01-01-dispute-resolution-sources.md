---
id: 2027-01-01-dispute-resolution-sources
date: '2027-01-01'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session searched for sources, compared them with the project's records, chose what to take, downloaded it into the bucket and wrote the capture index rows and records.
- kind: page-fetch
  name: Publishers' own pages
  detail: Alaska Court System, California courts, justice.gov, udall.gov, bjs.ojp.gov, ojp.gov, ERIC, GovInfo, United Nations documents, Northern Review, Turtle Talk and civilrightsmediation.org, each within its robots.txt.
- kind: archive
  name: Internet Archive (archive.org)
  detail: Community Relations Service annual reports for 1980, 1985-1990, 1994, 2000 and 2001.
- kind: web-search
  name: Web search
  detail: Searches for peacemaking, mediation, arbitration and restorative justice sources that concern Native nations.
purpose: 'Trevor asked on Jan. 1, 2027, for "a spike to find more alternative dispute resolution resources relating to tribes" and, shown fifteen ranked sources, chose "All that scripts can reach."'
queries:
- Which courts and Tribes have written agreements on referring cases to each other
- What federal mediators have published about disputes that involve Native nations
- How many Tribal court systems report an Indigenous or traditional court
- Which sources on peacemaking, mediation and arbitration the project did not hold
sources_added:
- alaska-court-system-eyak-restorative-justice-plan
- bureau-of-justice-statistics-tribal-courts-in-the-united-states-2014
- usc-42-7474
- civil-rights-mediation-oral-history-project
- nagpra-review-committee-meetings-1992-2026
limits: 'Every record is Unverified: titles, dates and signature pages were read, and the rest by word search, not in full. "Not held" was checked against record titles, links and the capture index, and partly against the full-text library.'
---

# Dispute resolution sources

Thread "Find more tribal dispute resolution resources". The list, with the reason for each choice, is `research/acquisition/dispute-resolution-sources/selection.csv`, and `scripts/law/internet_archive_volumes.py` carries it out. Peacemaking stays its own track in the records' `methods` field and is not filed as a kind of alternative dispute resolution.

## Taken

- 22 plans between the Alaska Court System and Tribes for referring criminal cases to a circle or other Tribal proceeding. With Minto and Nenana, held before, they complete the Tribal plans on the court's page. Each date is the last signature read on the scan. Every plan says the court is not bound by the Tribe's recommendation.
- 18 annual reports of the Justice Department's Community Relations Service (1980 to 2014, with gaps) and its flyer on conflict resolution in Indian country. The word search of the 1987 scan found no mention of Native nations.
- Eight case briefings of the U.S. Institute for Environmental Conflict Resolution that involve Tribes, of the 41 on its page.
- The Bureau of Justice Statistics survey of Tribal courts in 2014, with its data tables.
- Agreements and manuals of the joint courts that the Hoopa Valley and Yurok Tribes run with California counties.
- One article under an open license, a 1992 evaluation of rural Alaska programs, two Bureau of Indian Education manuals, three United Nations studies, and the 2019 award in the Seneca Nation's gaming compact arbitration.

## Kept privately or linked only

The stored copies marked `no` are not served: works with a private author or owner, United Nations documents, the unsigned Yurok and Del Norte County agreement, the arbitration award, and three Alaska plans (Allakaket, Kaltag and Koyukuk) whose signature page prints an individual's own email address. The mediators' oral histories and the Tanana Chiefs Conference handbook are linked, with no copy.

## Not collected

- The Navajo and Hopi land dispute hearings of 1972 and 1974 were on the ranked list by mistake: the project already held both (`congressional-hearing-92shrg83918o` and `congressional-hearing-93shrg37427o`), with copies.
- NAGPRA Review Committee minutes and transcripts. The National Park Service's robots.txt closes `/DataStore/DownloadFile/` to scripts. The links to all 92 meetings are in `repatriation-review-committee-meetings.csv`.
- An older briefing of the same environmental mediators in the University of North Texas web archive, whose robots.txt bars the assistant's crawler. Its National Bison Range case is in one of the briefings taken.
- Community Relations Service reports for other years: 2019 and 2020 answered 403.
