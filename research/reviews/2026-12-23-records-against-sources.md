# Records against their sources, Dec. 23, 2026

The lead author asked for a deep review of the app and its files. This part compares records with the documents they describe. It stopped early, at a usage limit, so most collections have no measured error rate yet. AI readers did the reading and scripts did the comparing; no person has checked the results.

This review also made changes, which reviews here usually leave for a later pull request. The request was to fix each pattern in the script and in every record it touched.

## What was read or compared, and what it showed

| Collection | Checked | Result |
| --- | --- | --- |
| Supreme Court cases (631) | Every opinion read in full | 93 findings marked wrong, 293 missing, 136 cosmetic. 512 records named no nation; 72 still name none, because the opinion concerns none or does not settle which. |
| Lower federal and state cases | 204 opinions sampled and read in full | 69 records (34%) have a finding and 35 (17%) have one marked wrong. 21 (10%) are not Indian law cases. |
| State statutes | 200 sections read in full; all 12,501 texts compared by script | Edition year wrong in 37 of 200, stored text wrong in 9 of 200. |
| Oklahoma compact filings | 1,059 compared by script, 94 read in full | 16 of 60 sampled records (27%) have a finding. None fixed yet. |
| Treaties and agreements (696) | 251 read in full, 445 unread | 45 nation links on profiles look wrong and at least 106 look missing. None changed yet. |
| Statutes at Large records (2,867) | Compared by script | 200 titles wrong or cut, 43 law numbers, 10 dates and 8 pages wrong. |
| Congressional documents | Dates compared by script | 664 carried January 1 as a placeholder. |
| State jurisdiction facts on nation pages | All 762 facts, for all 581 federally recognized nations | 35 wrong (4.6%), 24 missing. |
| Constitution facts on nation pages | 6,236 facts compared with their quotations; 10 constitutions read in full | Under 2% wrong. About 60 nations rest on an older text than one the project holds. |
| Federal Register, agency, claims, people and reference records | Partly compared by script | No error rate. No sample was read. |

## What changed

- 625 Supreme Court records now name the nations and subjects found by reading the opinions ([readings](../supreme-court-readings/README.md)). The site shows those nations as Unverified.
- Six cases no longer link or list a nation that a script cut out of a longer word, such as "First Nation" from "First National Bank".
- The other changes are in the commit for each collection. Each one names its script, and the scripts can be run again.

## Not done

- Lower court cases still get their nations from the caption alone. A better matcher is drafted. Tested on 165 cases a reader read, it reached 83% precision at 56% recall, against 20% recall for the caption alone. It is not applied.
- 445 treaties and agreements are unread.
- Nothing was sampled among executive orders, regulations, gaming compacts, hearings, Interior decisions, opinions of the Attorney General, the Solicitor's opinions, stories, or most biographies.
- The other findings on Supreme Court records, such as Justices who took no part, are listed in the readings and not yet applied.
