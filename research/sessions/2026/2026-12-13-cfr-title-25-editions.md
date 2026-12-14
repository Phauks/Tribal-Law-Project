---
id: 2026-12-13-cfr-title-25-editions
date: '2026-12-13'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session wrote scripts/law/cfr_title_25_editions.py, listed every annual edition of Title 25 of the Code of Federal Regulations on GovInfo, stored the volumes and wrote one record per volume.
- kind: legal-database
  name: GovInfo (Code of Federal Regulations, annual edition)
  detail: Package summaries from the GovInfo API (api.govinfo.gov/packages/CFR-<year>-title25-vol<n>/summary) for 1996 through 2025, volumes 1 to 3, and each volume's PDF (www.govinfo.gov/content/pkg/CFR-<year>-title25-vol<n>/pdf/CFR-<year>-title25-vol<n>.pdf). The parts each volume holds were read from its cover.
purpose: 'Trevor approved acquiring every gap in the corpus gap audit on Dec. 13, 2026 (research/analyses/2026-12-13-corpus-gaps.md). This session took gap rank 4, the earlier editions of 25 C.F.R., for the years GovInfo holds.'
queries:
- Which annual editions of 25 C.F.R. GovInfo holds, and in how many volumes
sources_added: []
limits: 'Every record is Unverified. GovInfo holds Title 25 from the 1997 edition on (the 1996 edition is not there). Editions from 1938 to 1969 are at the Library of Congress and those from 1970 to 1996 only in paid services; neither was collected. The records describe whole volumes; no part-by-part split of past editions was made.'
---

# Past editions of 25 C.F.R.

GovInfo holds 29 annual editions of Title 25 (Indians), each revised as of April 1: 1997 through 2008 in one volume, and 2009 through 2025 in two (parts 1 to 299, and parts 300 to the end). That is 46 volumes, 153 MB in all.

Each volume is stored whole under `code-of-federal-regulations/<year>/CFR-<year>-title25-vol<n>.pdf`, next to the 2025 part copies, and has one record: `cfr-25-<year>-edition` for the one-volume years and `cfr-25-<year>-edition-volume-<n>` from 2009. The current text stays on the part records (`cfr-25-part-<n>`); these records show how the regulations read on a past date. The download list is `research/acquisition/cfr-title-25/manifest.csv`.

Running it again:

```
python3 scripts/law/cfr_title_25_editions.py fetch --work DIR
python3 scripts/law/cfr_title_25_editions.py file --work DIR
python3 scripts/law/cfr_title_25_editions.py records
```
