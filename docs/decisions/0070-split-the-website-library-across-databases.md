# 0070. Split the website's copy of the source library across seven databases

- **Status:** Accepted
- **Date:** 2026-12-17
- **Extends:** decision record [0051](0051-search-the-source-documents-through-a-private-full-text-library.md) (the workspace's Source library page reads a copy of the library in D1, kept current from change files in the bucket)

## Context

Cloudflare D1 holds at most 10 GB in one database, and the limit cannot be raised. The website's copy of the library, `tribal-law-project-library`, reached 5.8 GB and stopped taking changes on Dec. 3, 2026 at 77,019 documents, while the library itself grew to 118,132 documents (about 10.4 billion characters) once the corpus acquisition work landed the Federal Register, the Serial Set and the congressional floor debate. The whole library needs about 20 GB in D1, twice the limit. On Dec. 17, 2026, shown a split by collection and its cost, Trevor Goldsmith approved splitting the copy across several databases with the full text of the floor debate kept.

## Decision

- **One database for each part of the library.** Seven databases: cases and nation law (the default for anything not named elsewhere), federal law and agency decisions, congressional documents, the Serial Set to serial 2499 with the American State Papers, the Serial Set from serial 2500 with the Commissioner of Indian Affairs reports, floor debate to 1979, and floor debate from 1980. `site/src/lib/source-library-sections.json` names them and the bucket folders each holds, and both the build script and the website read it. The Serial Set with those papers and reports needs about 5.5 GB, so it takes two databases where the first plan gave it one, which is why there are seven, not six.
- **Search asks every database at once.** A search runs in each database in parallel and the results are merged best first by the same full-text score; a kind-of-source filter that one database holds asks only that one.
- **Changes go to their database.** Each build writes each database's changes since the build that database holds, under `_library/d1/<section>/` in the bucket, and the hourly run applies them for every database, going on past one that fails.
- **Load a new database once with D1's import.** Each database was loaded from the build of Dec. 17, 2026 with D1's import API, then marked loaded so later builds write only changes.

## Consequences

- The seven databases hold 20.0 GB in all (2.5 to 3.8 GB each), leaving room in each to grow. At D1's price of $0.75 a GB-month past the 5 GB included, storage costs about $11.30 a month, plus about $4.40 a month while the old database is kept.
- The old database, `tribal-law-project-library`, is no longer bound. It stays until the lead author says to delete it.
- A search makes seven queries instead of one. They run in parallel, so a search takes about as long as the slowest database.
- A new collection whose folder no section names goes to the cases database; a collection large enough to need its own goes in the sections file, and its documents move with the next whole load of the databases it touches.

## Sources

- Cloudflare, [D1 limits](https://developers.cloudflare.com/d1/platform/limits/) (10 GB a database on Workers Paid, not raisable).
- Cloudflare, [D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/) (5 GB included, then $0.75 a GB-month).
- Cloudflare, [Import and export data](https://developers.cloudflare.com/d1/best-practices/import-export-data/).
