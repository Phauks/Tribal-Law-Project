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
| Treaties and agreements (695) | Every text read in full, as far as the stored or linked copy holds it | 296 records gave only a year or the wrong day. About 100 nation links on profiles disagree with the reading and about 165 look missing. Some 35 stored copies leave out a page of the treaty or hold another text. |
| Statutes at Large records (2,867) | Compared by script | 200 titles wrong or cut, 43 law numbers, 10 dates and 8 pages wrong. |
| Congressional documents | Dates compared by script | 664 carried January 1 as a placeholder. |
| State jurisdiction facts on nation pages | All 762 facts, for all 581 federally recognized nations | 35 wrong (4.6%), 24 missing. |
| Constitution facts on nation pages | 6,236 facts compared with their quotations; 10 constitutions read in full | Under 2% wrong. About 60 nations rest on an older text than one the project holds. |
| Federal Register, agency, claims, people and reference records | Partly compared by script | No error rate. No sample was read. |

## What changed

- 625 Supreme Court records now name the nations and subjects found by reading the opinions ([readings](../supreme-court-readings/README.md)). The site shows those nations as Unverified.
- 296 treaties and agreements now give the day they were signed. Eight treaties came off nation profiles because the text shows the nation's people weren't a party, and eleven were added where the text names the nation or band.
- Six cases no longer link or list a nation that a script cut out of a longer word, such as "First Nation" from "First National Bank".
- The other changes are in the commit for each collection. Each one names its script, and the scripts can be run again.

## Not done

- Lower court cases still get their nations from the caption alone. A better matcher is drafted. Tested on 165 cases a reader read, it reached 83% precision at 56% recall, against 20% recall for the caption alone. It is not applied.
- Most treaty links that a reading disagrees with. They turn on which nations descend from a historic one, so a person should decide ([readings](../treaty-readings/README.md)).
- The missing pages of about 35 treaties and agreements, listed in the readings.
- Nothing was sampled among executive orders, regulations, gaming compacts, hearings, Interior decisions, opinions of the Attorney General, the Solicitor's opinions, stories, or most biographies.
- The other findings on Supreme Court records, such as Justices who took no part, are listed in the readings and not yet applied.

## Update, Jan. 1, 2027

Since the first part, readings reached every treaty and agreement (696) and the nations named in lower court cases (6,568 records changed), gaming compacts (1,167), Interior decisions and executive orders (pull requests #887, #890, #896 and #903). On Jan. 1, one reader, Claude Haiku, read small random samples of five collections that had none, each document whole. Every mistake it reported was checked against the source before anything changed.

| Collection | Read | Records with a real mistake | What was wrong, and what was done |
| --- | --- | --- | --- |
| Repatriation notices (6,936) | 24 | 3 | Each left out a nation the notice names. The notices' PDFs print in three columns, and the text taken from them split names and mixed in neighboring notices. All 6,936 were matched again in GovInfo's text edition, which holds one notice in one column: 2,145 records were corrected, with 3,342 nations added and 723 that the notice does not name taken off. |
| Biographies, mostly treaty signers (1,731) | 20 | 2 | A Lummi signer of the Treaty of Point Elliott was listed for the Suquamish. All 34 signers of that treaty with a page were, whatever tribe it prints beside the name (12 Stat. 930-932); each now has its own. A Cherokee chief's 1816 signature was dated Sept. 14; it stands on the council's ratification of Oct. 4 (7 Stat. 149). Five others were the same. |
| Stories | 10 | 0 | |
| State and federal regulations (6,452) | 13 | 1 | An Iowa rule's notes printed "{date}" where a date belonged. All 99 Iowa rules did; the phrase is gone. Two more state pages gave no readable text and were not counted. |
| Hearings (1,042) | 5 | 5 | None listed the nations that testified, and only 68 of all 1,042 listed any. `scripts/law/hearing_witness_nations.py` now reads each hearing's table of contents, which names its witnesses and statements: 692 records gained 2,263 nations. Two of the five also list a bill that the hearing only mentions; not fixed. |

The samples are small, so the rates are rough: 3 mistakes in 24 fits a true rate anywhere from about 3% to 32% (an exact 95% interval). Hearings longer than 260,000 characters were left out of the draw, so the longest hearings are untested. "Oneida Nation of New York" had been matched to the Oneida Nation in Wisconsin; `research/repatriation/names-in-notices.csv` now holds about 100 earlier and misprinted names, each with a notice that shows it.

Still open:

- A nation only talked about in a hearing, and not in its table of contents, is not listed.
- The stored page for solicitor opinion M-33615 runs on into later opinions.
- A Florida rule's title differs between the state's rule page and the chapter file it was read from (62-602.360).

The 275 corrected records held back from pull request #903 (259 Indian Claims Commission opinions, 15 executive orders and proclamations and one letter), and 252 of the notices, had no archived copy, which the record check asks for first. For 50 opinions the Wayback Machine holds a 2006 capture of the library's earlier address that is the same file, byte for byte. For the rest the archive listed is this site's own public copy, after `scripts/captures/list_own_copies.py` downloaded it and found the SHA-256 the record gives. Ten records link to items in the Internet Archive, which the record check now counts as archived.

## The January 2027 collections

The Interior consultations, the reform and policy records, the congressional committee documents and the signed treaty photographs collected on Jan. 1 were checked the same day, and the first three were read in full and connected to nations, subjects, topics and laws: [Checking and connecting the documents collected in January 2027](../sessions/2027/2027-01-01-connecting-collected-documents.md).
