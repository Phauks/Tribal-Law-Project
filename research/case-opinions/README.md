# Case opinions

`opinions.csv` lists each opinion in the cases whose text the website serves, so a case's page can show each one in a folding section of its own (Trevor Goldsmith asked on Nov. 27, 2026 that readers "be able to directly read the majority and minority opinions of cases on our website" and chose design B, one fold per opinion). Written by `scripts/caselaw/case_opinion_texts.py index`.

| Column | What it holds |
|---|---|
| `record` | The case's source record key (`content/sources/`). |
| `copy` | The served copy that holds the text (`research/capture-index/`, `/copies/<key>`). |
| `position` | The opinion's place among the copy's opinions, from 0. |
| `kind` | `majority`, `concurrence`, `dissent` and the other kinds in `site/src/lib/case-opinions.ts`. |
| `author` | The writer's surname: for a Supreme Court case from the record's opinions block or its bench where the copy's line matches one, otherwise read from the copy's writer line. Empty for a per curiam opinion or a line that names no one. |
| `first_page`, `last_page` | The report pages it starts and ends on, from the copy's page numbers. |
| `words` | Its length in words, without page numbers. |

The text itself is not in git. The website reads it from the copy when a reader opens the page (`site/src/routes/cases/[id]/opinions.json`), so a redaction, a privacy hold or a nation's choice that governs the copy governs the page too.

The Supreme Court copies (topic `supreme-court-opinions`, keys `caselaw-access-project/us/<volume>/<file>.html`) are the Caselaw Access Project's text of the United States Reports, volumes 1 to 572, read by OCR, built by `case_opinion_texts.py supreme-court`. The Library of Congress scan of the report stays the official copy, and each opinion on the page links to its first page in that scan. Cases decided after volume 572 are not covered yet.

The lower federal courts' copies and every CourtListener copy (keys under `federal-court-opinions/` and `state-court-opinions/courtlistener/`) were first built as plain blocks with no opinion marks, so their cases' pages showed no text. On Dec. 18, 2026 `scripts/caselaw/mark_opinion_copies.py` rebuilt them: the Caselaw Access Project's copies from its HTML of each case (each opinion marked, with its page numbers, footnotes and citation links), and CourtListener's by marking each block, the first as the court's opinion, with repeated blocks left out. CourtListener's text has no page numbers, so their opinions' pages are blank here.

`law-citations.csv` lists the laws each of those opinions cites, for "Cases that cite it" on a law's page (Trevor Goldsmith approved the design on Dec. 23, 2026). `scripts/caselaw/law_citations.py` writes it: it reads the saved copies and counts citations with the code that links them on the site (`site/tools/find-law-citations.mjs`), so nothing is typed by hand and nobody has checked each row. Run it again when opinions are added; a new law record needs no new run, since the site matches citations to laws when it is built (`site/src/lib/server/cases-citing-law.ts`).

| Column | What it holds |
|---|---|
| `case` | The case's source record key. |
| `law` | The citation: `pl:` a public law, `stat:` a Statutes at Large volume and page, `eo:` an executive order, `usc:25:` and `cfr:25:` a section of Title 25 of the United States Code or of the Code of Federal Regulations. |
| `times` | How many times the opinions in the case cite it, in the text or the notes. |

A citation shows that the opinion names the law, not that the case turns on it. An opinion that names a law only in words, or a case whose opinion the site does not hold, is not counted.
