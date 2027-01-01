# Supreme Court readings

`2026-12-23-readings.jsonl` holds one line for each of the 631 Supreme Court cases in the project. On December 23, 2026, AI readers read every opinion in each case from start to finish, including concurrences and dissents, and wrote down:

- `nations`: each Native nation the case concerns, with its role, the name the opinion uses, the page, the words that name it, and how sure the reader is.
- `not_linked`: peoples and groups the opinion names that match no one nation today, with the reason.
- `issues`: each place where the record differs from the report, with the page. `severity` is `wrong`, `missing` or `cosmetic`.
- `background`, `question`, `holding`, `outcome`, `pinpoints`, `subjects` and `native_connection`: a draft summary. These are drafts. No person has checked them, and the site doesn't show them.

`scripts/caselaw/apply_supreme_court_readings.py` puts the nations and subjects into the records. The site shows each nation it adds as Unverified until a person checks it.
