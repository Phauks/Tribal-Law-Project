# Readings of the Interior Department's printed decisions

`2026-12-24-readings.jsonl` holds one line for each of the 533 decisions, opinions, instructions and circulars that `scripts/law/interior_decisions.py` cut from the printed volumes of *Decisions of the Department of the Interior*. On December 24, 2026, AI readers (Claude Haiku) read the whole text of each one and wrote down its caption, subject heading, date, number and signer, the nations it concerns and how sure they are, the peoples they could not match to one nation, and any other decision that shares its scanned pages. A child's name is never written down.

`page-images.json` holds what the images of the printed pages settled. The scans' text drops and misreads digits, so every date was compared with the printed line, and so was every caption that differed from its record. The images corrected 36 of the readers' dates and 36 captions. The file also lists:

- `same_decision_as`: 26 decisions the project already had from another printing (the Board of Indian Appeals' own files, or the Solicitor's opinions of 1917-1974) and 11 that Interior's scans of volumes 23 and 24 hold twice.
- `not_a_decision`: a blank form printed with a circular.
- `party_is_a_child`: two decisions whose party is a child, which the project does not show (decision record 0057).
- `nations_not_named`: two matches left out because the decision names only a village corporation, not the village.

`scripts/law/apply_interior_readings.py` puts all this into the records. No person has checked the matches, so the records stay Unverified.
