# Cloudflare names

The lead author renamed the project's Workers in the Cloudflare dashboard on Nov. 26, 2026, and the databases and buckets moved to new ones under the new names the same day. This page lists the names in use.

## Workers

| Worker | Old name | Folder | Wrangler file |
| --- | --- | --- | --- |
| `tribal-law-project-site` | `model-tribal-adr-code` | `site` | `site/wrangler.jsonc` |
| `tribal-law-project-live` | `model-tribal-adr-code-live` | `site/live` | `site/live/wrangler.jsonc` |
| `tribal-law-project-scanner` | `model-tribal-adr-code-scanner` | `site/scanner` | `site/scanner/wrangler.jsonc` |
| `tribal-law-project-wayback` | `model-tribal-adr-code-wayback` | `site/wayback` | `site/wayback/wrangler.jsonc` |
| `tribal-law-project-radar` | none | `site/watch` | `site/watch/wrangler.jsonc` ([source watch](source-watch.md)) |

Each Worker's `name` in its Wrangler file must match the name in the dashboard. When they differ, Workers Builds deploys under the dashboard's name, prints a "Failed to match Worker name" warning and offers a pull request of its own. The rename kept each Worker's build settings, schedules, secrets, Custom Domain (`triballawproject.org`) and the site's bindings to the other three, which Cloudflare rewrote to the new names.

The Wayback Worker's public address moved with it, to `https://tribal-law-project-wayback.trevordgoldsmith.workers.dev`. The old address answers 404 (Cloudflare error 1042).

## Databases and buckets

Cloudflare cannot rename a D1 database or an R2 bucket, so on Nov. 26, 2026 the project moved to new ones under the new names and switched the bindings in one pull request.

| Kind | Name | Old name | Binding | How it was moved |
| --- | --- | --- | --- | --- |
| D1 | `tribal-law-project` (`eeb27102-f50e-40ff-bebd-5347c5c055c7`) | `model-tribal-adr-code` | `database` (site, live, scanner, watch) | Copied on Cloudflare's side: 127 tables, 4,800 rows and all 60 migrations matched, then a catch-up pass for rows written during the switch |
| D1 | `tribal-law-project-library` (`90c5f0f5-6352-459e-a946-b3f18ea97d96`) | `model-tribal-adr-code-library` | `sourceLibrary` (site) until Dec. 17, 2026; deleted that day | Loaded from the change files under `_library/d1/` in the bucket, as the site's hourly run does |
| R2 | `tribal-law-project-files` | `model-tribal-adr-code-sources` | `sourceDocuments` (site, live, scanner, wayback, watch) | R2 data migration (Super Slurper), then a second pass for files written during the switch |
| R2 | `tribal-law-project-mail` | `model-tribal-adr-code-mail` | `mailFiles` (site, scanner) | R2 data migration for mail received during the switch |

Site code reaches them only by binding name, so the switch changed the Wrangler files, the default bucket in the scripts and the Service checks labels, not the site's code. Migrations are applied with `npx wrangler d1 migrations apply database --remote`, which follows the binding.

The old databases (`model-tribal-adr-code`, `model-tribal-adr-code-library`) and buckets (`model-tribal-adr-code-sources`, `model-tribal-adr-code-mail`) were deleted on Nov. 27, 2026, at the lead author's request, once every Worker had moved and the final copies were checked.

### The source library's databases

D1 holds at most 10 GB in one database, so on Dec. 17, 2026 the source library's website copy moved from `tribal-law-project-library` to seven databases, one for each part of the library (`site/src/lib/source-library-sections.json`). Each was loaded once with D1's import from the library build of that day (118,132 documents, 5,030,534 passages, matched against the build). The old database was deleted at the lead author's request on Dec. 17, 2026, once the site had deployed on the seven and its hourly run had read each of them.

| D1 database | Binding (site) | Holds |
| --- | --- | --- |
| `tribal-law-project-library-cases` (`a3c9a999-3881-4e3c-adce-a9e249032905`) | `sourceLibraryCases` | Cases and nation law |
| `tribal-law-project-library-federal-law` (`df6a88fc-32f1-490f-95b1-884d09c2ce18`) | `sourceLibraryFederalLaw` | Federal law and agency decisions |
| `tribal-law-project-library-congress` (`a093a9f1-de1a-4dfa-9450-e24caef2d472`) | `sourceLibraryCongress` | Congressional documents |
| `tribal-law-project-library-serial-set-early` (`86b4494c-4e02-4598-9b9d-61f9d52b2924`) | `sourceLibrarySerialSetEarly` | Serial Set to serial 2499, American State Papers |
| `tribal-law-project-library-serial-set-late` (`19b6d8a4-fcdf-4731-9a80-353112b56c8d`) | `sourceLibrarySerialSetLate` | Serial Set from serial 2500, Commissioner reports |
| `tribal-law-project-library-floor-debate-early` (`cb3992f1-73db-4623-8af9-9407a7b699b7`) | `sourceLibraryFloorDebateEarly` | Floor debate to 1979 |
| `tribal-law-project-library-floor-debate-late` (`a89d9777-327c-4cdf-8ed8-b35cc0555d4b`) | `sourceLibraryFloorDebateLate` | Floor debate from 1980 |

### How the switch went

A temporary module in the Wayback Worker (PR #541, removed afterwards) copied the site's database on Cloudflare's side and loaded the new library database from the change files. The switch (PR #546) merged at 23:43 UTC on Nov. 26. The live, scanner and Wayback Workers deployed on the new bindings at once. The site's own deploys were failing on Cloudflare's 64 MiB Worker size limit, so it stayed on the old database and bucket until the size fix (PR #566) deployed at 01:44 UTC on Nov. 27. Then a catch-up pass copied the 2,563 rows the site had written to the old database in between, and a second R2 data migration with "Skip existing" copied the files written to the old bucket.

## GitHub repository

The lead author renamed the repository from `Phauks/Model-Tribal-ADR-Code` to `Phauks/Tribal-Law-Project` on Nov. 26, 2026. GitHub redirects the old address. The Workers Builds connections are tied to the repository's id, not its name, so all five Workers kept building from `main` after the rename. Links in the site, the schemas' `$id`s, the issue and pull request templates and the citation style name the new repository. Decision records and research notes keep the name they were written with.

Names that are not Cloudflare resources (the npm package names, User-Agent strings, download file names, the token keys of the scheduled run and the mail run, and the authenticator key label) keep `model-tribal-adr-code`. Changing the token keys or the authenticator label would break saved settings and set-up authenticator apps.
