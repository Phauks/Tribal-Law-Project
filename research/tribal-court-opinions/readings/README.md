# Readings of the Tribal court opinions

On Dec. 23 and 24, 2026, Claude, an AI model, read the 2,368 opinions in `../opinions.csv` in full and filled in one form for each. 112 of them are printed in both reporters and were read once, so there are 2,256 readings. These files hold what can be public. Everything here is Unverified: no person has checked it.

## Files

- `readings.csv`: 1,317 readings, one row each. It has the court, date, judges, case type, disposition, topics, the question, the holding, what custom did in the case and how it was proved, any dispute resolution process, and how the court treated federal law, state law and other nations' law. `other_copy_key` is the same opinion in the other reporter.
- `citations.csv`: the laws and cases those opinions rest on or deal with, and how each was used (followed, distinguished, overruled and so on). `cited_copy_key` is filled in when we hold the cited opinion. Tribal court cases are cited without a title, because the title of a family case can name a child.
- `corrections.csv`: places where the opinion shows that `../opinions.csv` has the wrong court, date, name or docket number, or that the document is not an opinion. `certainty` is `shown by the opinion` or `likely`. `made` is `yes` for the 217 corrections made in `../opinions.csv` on Jan. 1, 2027: 142 courts, 64 dates, 8 case names and 3 docket numbers, each checked again against the opinion's text. A name changes only after the opinion is checked under the privacy review (decision record 0057). The other 5 are only listed: documents that are not opinions, because `../opinions.csv` has no column for that. `on_file` is the value the Caselaw Access Project gives.

The analysis drawn from the readings is in [`research/analyses/tribal-court-opinions/`](../../analyses/tribal-court-opinions/README.md).

## What is left out

939 readings are not here. They are of opinions with names replaced or held for review, opinions about children, families or protected people, and opinions in which a reader saw any private detail. A script tested these files against every name, number and address on the private review list. When an opinion is held or taken down, delete its row from each file.

## Limits

- The readers chose the case type, topics and other labels from fixed lists. Another reader could choose differently.
- `citations.csv` lists the main authorities, not every citation. A missing row does not mean that no later opinion cites a case.
- 142 of the corrections are to the court. Most are Navajo opinions from before December 1985, when the Court of Appeals was the highest court. The Caselaw Access Project files them under the Supreme Court.
- 26 of the corrections made are `likely`, not certain, and some corrected dates give only the year or the month, because the opinion does not show the day.
- Many scans have slips. A holding is a summary; read the opinion before relying on it.
