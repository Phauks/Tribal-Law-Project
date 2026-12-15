# State rules sweep

Corpus gap 18 (docs/data-roadmap.md, "Gaps to a full corpus"): the Indian law in each state's administrative code. The sweep is the state statutes pipeline (`scripts/law/state_statutes/`, whose README explains every step) run with `--body rules`: the same keyword pass, blind reading pools, review and merge, and the same record writer. Only three things differ:

- the adapters are in `rule_adapters/`, one module per state, each a `Rules` subclass (`rule_adapters/base.py`) named `ADAPTER`; `rule_adapters/__init__.py` already lists every jurisdiction's module name, so a new state needs only its module;
- the lists go in `research/state-rules/<state>/` and the work folder defaults to `/tmp/state-rules/<state>/` (or `STATE_RULES_WORK`);
- the readers see every rule whole, never an excerpt (Trevor, Dec. 14, 2026: no document is cut for a model's reading), and follow `research/state-rules/reading-instructions.md` through `research/state-rules/reader-prompt.md`.

Records are kind `state-regulation`, link only, Unverified, with the same `state_law` block (relevance and Indigo Book citation) as the statutes; the site lists them as the State Regulations collection under State law.

```
python3 scripts/law/state_rules/run.py fetch WA
python3 scripts/law/state_rules/run.py parse WA
python3 scripts/law/state_rules/run.py batches WA
python3 scripts/law/state_rules/spot_check.py WA
python3 scripts/law/state_rules/run.py review WA
python3 scripts/law/state_rules/run.py merge WA
python3 scripts/law/state_rules/run.py write WA
```

## Writing an adapter

Fill in the class attributes and `fetch(raw)` and `parse(raw)` as for a statutes adapter. The `Rules` base adds the record facts (kind, writer, rights note, research session) and a `get()` that names the project honestly (`TribalLawProject/1.0 (research archive)`) and backs off 2, 4, 8, 16 and 60 seconds; use it, not a browser's user agent. The state's statutes adapter (`scripts/law/state_statutes/adapters/<state>.py`) already has its nations' names and the place names to take out; copy them.

For each section yield a `core.Section` with: `number` as the code prints it; `heading`; `text`, the whole rule without its history note; `url`, the official page for the rule (or its chapter's page or PDF when there is none for one rule); `title`, the chapter or part it sits in, and `title_name`, the agency and chapter names as the code prints them; `history`, the source note; `status` (`live`, or `repealed` for repealed, reserved, expired or transferred rules, which are not read); `act`, the rule-making order (register number) that first adopted it, so the readers' recall pool can find its siblings; and `enacted`, the date of that first adoption when the note gives it.

Before fetching, read the host's robots.txt and terms of use. Do not read a site whose robots.txt disallows the pages you need, or whose terms forbid automated reading (LexisNexis, Westlaw, Justia and the like), and never work around a bot challenge (research/acquisition/playbook.md). Check the split against the code's own table of contents: a section count far from the code's is a parsing bug.

## States

| State | Adapter | Source |
| --- | --- | --- |
| Washington | `rule_adapters/washington.py` | The Code Reviser's file share, lawfilesext.leg.wa.gov/law/WAC, one HTML file per section in force; records link to the section's page on app.leg.wa.gov/WAC |
