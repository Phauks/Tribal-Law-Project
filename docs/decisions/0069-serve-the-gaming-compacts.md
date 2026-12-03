# 0069. Serve the tribal-state gaming compacts

- **Status:** Accepted
- **Date:** 2026-11-28
- **Extends:** decision record [0031](0031-serve-copies-of-documents-from-the-private-bucket.md) (the site serves its own copies of federal works and nations' governing documents, until a nation asks for a copy to be removed)

## Context

The project keeps 1,200 tribal-state gaming compacts, amendments and extensions, each the PDF the Bureau of Indian Affairs publishes on its gaming compacts list, with the text of each taken from its text layer. They sat in the private bucket under `gaming/compacts/` with redistribution "unknown", and their 1,171 source records carried a "facts only" rights label, so every compact page linked to the Bureau's file and showed no copy. On Nov. 28, 2026, asked whether to host the compacts or keep them as links, Trevor Goldsmith chose to host them, removable on request.

## Decision

- **Serve each compact the Bureau publishes.** The compact PDFs and their texts are served like the project's other copies. A compact is an agreement between a nation and a state that takes effect only when the Secretary of the Interior approves it, or lets it be approved, and the approval is noticed in the Federal Register (25 U.S.C. § 2710(d)(3)(B), (d)(8)). Once in effect it governs gaming on the nation's lands, as law does.
- **On the nations' governing-documents terms.** As with the nations' constitutions and laws under decision record 0031, a nation can ask for a copy to be taken down or redacted, and the project will do so.
- **Records say so.** Each compact record's rights now read `government-edict`, `redistribution: true`, with a note naming this record. The original Bureau address stays the cited source.

## Consequences

- `scripts/law/host_no_copy.py compacts` changed the 2,400 capture index rows under `gaming/compacts/` (1,200 PDFs and 1,200 texts) and the 1,171 compact records. Records with no copy among intergovernmental agreements fell from 1,102 to 56.
- The National Indian Gaming Commission's copies of nations' gaming ordinances (`gaming/ordinances/`) are nations' laws and are not changed by this record.

## Sources

- Indian Gaming Regulatory Act, 25 U.S.C. § 2710(d).
- Bureau of Indian Affairs, Office of Indian Gaming, Gaming Compacts list, https://www.bia.gov/as-ia/oig/gaming-compacts.
