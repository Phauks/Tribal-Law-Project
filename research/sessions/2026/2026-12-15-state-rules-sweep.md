---
id: 2026-12-15-state-rules-sweep
date: '2026-12-15'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session extended the state statutes pipeline (scripts/law/state_statutes/) with a rules body (scripts/law/state_rules/), wrote the Washington adapter, probed every state's official administrative code host from the cloud and from GitHub's runners, read the spot-check samples and every strong hit a reader called none, and settled verdicts in research/state-rules/<state>/settled.json. Helper sessions (Claude) wrote the other states' adapters. Smaller Claude models (Haiku) read every keyword hit and the recall samples blind to their pool, each rule whole, and gave each a core, incidental or none verdict.
- kind: page-fetch
  name: Official state administrative codes
  detail: Each state's official online administrative code, read by script with the agent "TribalLawProject/1.0 (research archive)", on Dec. 15, 2026 (Pacific time). The host, route and robots.txt reading for each state are in scripts/law/state_rules/README.md and in research/state-rules/<state>/sweep.json.
purpose: 'Gap 18 of the corpus gap list (research/analyses/2026-12-13-corpus-gaps.md): state agency law. Trevor asked on Dec. 15, 2026 to begin on state agency law.'
queries:
- Which rules of each state's administrative code are Indian law, labeled core or incidental, by the state statutes sweep's method
- How well the keyword pass finds them, measured on random samples of the other rules
sources_added: []
limits: 'Reader verdicts are Unverified until a person checks them. Recall rests on samples of non-hits near a strong hit and of other non-hits. Each record links to the rule on the state''s official site and is not served (state agency law stays link only). Rules in force only. States whose official code is only on LexisNexis or Westlaw, or whose host refuses scripts or forbids them by its terms or robots.txt, are not read (listed below).'
---

# State rules sweep

The state rules sweep reads each state's administrative code with the state statutes sweep's method (research/sessions/2026/2026-11-27-state-statutes-sweep.md): a keyword pass splits the code into strong hits, weak-only hits, near non-hits and other non-hits; small-model readers read every hit and samples of the non-hits blind to their pool; the session reads a sample of their verdicts and every strong hit they called none. One change: the readers see every rule whole, never an excerpt (Trevor, Dec. 14, 2026: no document is cut for a model's reading), from a plain-text rendering wrapped at 120 characters that they page through 200 lines at a time (`scripts/law/state_rules/reading_text.py`). The reading instructions are research/state-rules/reading-instructions.md and the reader prompt, with each state's note, is research/state-rules/reader-prompt.md.

| State | Rules in force | Strong hits | Weak-only hits | Indian law rules | Core | Incidental | Recall-sample misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Minnesota | 15,602 | 147 | 248 | 210 | 45 | 165 | 0 of 600 |
| South Dakota | 19,950 | 113 | 206 | 174 | 38 | 136 | 1 of 600 |
| North Dakota | 11,487 | 88 | 115 | 135 | 36 | 99 | 2 of 600 |
| Montana | 13,784 | 252 | 254 | 354 | 64 | 290 | 3 of 600 |
| Nebraska | 11,953 | 99 | 130 | 126 | 22 | 104 | 0 of 600 |
| New Mexico | 42,784 | 637 | 551 | 933 | 230 | 703 | 1 of 600 |
| Wyoming | 13,474 | 73 | 194 | 125 | 8 | 117 | 0 of 600 |
| Nevada | 30,729 | 128 | 241 | 153 | 69 | 84 | 0 of 600 |

## Settled verdicts

New Mexico: 12.2.7.6 NMAC, the objective of the rule on comparative price advertising for Native American jewelry, which a reader called none, is core like the rest of its part.

The other strong hits the readers called none were read again and the readers were right: race categories in workforce and statistics forms, reservation lines used only to draw hunting units, water segments and road closures, "IHS" meaning the International Hearing Society or intensive home services, and "BIA" in a bare list of abbreviations.
