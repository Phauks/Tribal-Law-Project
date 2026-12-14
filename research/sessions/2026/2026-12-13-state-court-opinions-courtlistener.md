---
id: 2026-12-13-state-court-opinions-courtlistener
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session extended scripts/caselaw/courtlistener_federal_opinions.py to the state and territorial courts and ran it on a GitHub runner. Four smaller Claude models each read a quarter of the 310 borderline cases (short excerpts around the Indian law terms, plus the caption, court and date) and judged whether each is an Indian law case; a fifth read a random 60 of the cases kept by score alone, as a check.
- kind: page-fetch
  name: CourtListener bulk data (Free Law Project)
  detail: The 2026-09-30 release of the courts, opinion clusters, dockets, citations and opinions files, read as they downloaded (the opinions file is about 55 GB compressed).
purpose: 'Corpus gap 12 (docs/data-roadmap.md, "Gaps to a full corpus"): the published state court opinions on Indian law decided after the Caselaw Access Project ends, which Trevor approved collecting on Dec. 13, 2026.'
queries:
- Every opinion of a state or territorial court filed on or after Jan. 1, 2018 in CourtListener's bulk files, scored by the tier 2 and 3 study's Indian law terms
- For cases scoring 3 to 9, whether excerpts show an Indian law case (research/state-court-opinions/reading-instructions.md)
- Which selected cases concern children or protected persons, to hold for a privacy review
sources_added: []
limits: 'CourtListener holds what the courts publish online, so trial courts are thin and some appellate opinions have no reporter citation yet (the record gives the docket instead). Cases scoring under 3 were not read. The AI readers saw excerpts, not whole opinions; their judgments are in research/state-court-opinions/courtlistener/readings.json, and the spot check agreed with the score for 59 of 60 cases (the one it rejected was left out). Child and protected-person cases are held, as in the first state set. Records start unverified.'
---

# State court opinions on Indian law since 2018: session notes

The steps are described at the top of `scripts/caselaw/courtlistener_federal_opinions.py` (`--courts state --stream`) and `scripts/caselaw/state_court_opinions.py` (`--courts state-courtlistener`). Outputs are in `research/state-court-opinions/courtlistener/`.

## What was found

CourtListener's 2026-09-30 release lists 593,418 opinion clusters filed in state and territorial courts since Jan. 1, 2018. Reading all 10.9 million opinions in the file found 1,967 of those clusters with at least one Indian law term. Of them, 29 were already held by citation and 9 by date and caption (the Caselaw Access Project's last state volumes reach into 2018 and 2019), and 5 were the Oklahoma Attorney General's opinions, which are not a court's. That left 1,924 candidates, 1,842 once those sharing a citation are counted once: 574 scoring 10 or more (564 kept by score; the other 10 use only "Native American" and the like and were read), 310 to read in all, and the rest scoring under 3, which were not read.

The readers judged 178 of the 310 borderline cases to be Indian law cases. Of 60 cases kept by score and checked, 59 were confirmed; the other (a child placement case citing Indian Child Welfare Act cases by analogy) was left out. CourtListener sometimes holds one opinion twice; 26 such copies were found by their text and folded into one case each.

That made 715 cases. Of them, 524 are held for a privacy review (cases about children or protected persons, nearly all under the Indian Child Welfare Act), listed only in the project's private files, never in git, and 191 have records. 101 of the 191 give a reporter citation; the other 90 are too recent to have one and give the docket number instead.

The Tribal courts' opinions were counted too: CourtListener holds none filed since 2018.

## Hosting

Each record's copy is the court's opinion only, built from CourtListener's text, and served from R2 under `state-court-opinions/courtlistener/` (decision record 0060).
