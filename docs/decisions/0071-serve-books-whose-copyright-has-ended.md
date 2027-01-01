# 0071. Serve books and periodicals whose copyright has ended

- **Status:** Accepted
- **Date:** 2027-01-01
- **Extends:** decision record [0031](0031-serve-copies-of-documents-from-the-private-bucket.md), which left books out because they are under copyright

## Context

Decision record 0031 lists "books and other works under copyright" among the files the site never serves, and `docs/public-copies.md` shortened that to "books". Many of the books and periodicals on Indian law and policy are old enough that no one holds a copyright in them. On Jan. 1, 2027, Trevor Goldsmith asked, "Do books have an end date for copyright that allows us to host materials?", and, shown eleven sources that depend on the answer, wrote, "We should attempt to get all of these."

Copyright in a United States book does end, and when depends on the year it was published. The reading below is the project's analysis, not legal advice.

- **Published through 1931:** ended. The longest term for a work published before 1978 is 95 years, and every term runs to the end of its calendar year, so works of 1931 opened on Jan. 1, 2027, and another year opens each January (17 U.S.C. §§ 304, 305).
- **Published 1932 to 1963:** ended unless the copyright was renewed in its 28th year (17 U.S.C. § 304(a); Copyright Office Circular 15a).
- **Published 1964 on:** still in copyright if published with the notice the law then required.
- **Works of the United States government:** never had a copyright (17 U.S.C. § 105).

## Decision

- **Serve a book or periodical when its copyright has ended or never existed.** Its record says which rule applies in `rights.basis_note`, with `basis: public-domain` or `us-government-work`.
- **For 1932 to 1963, look up the renewal first.** The record names the list searched and what was searched for. With no renewal found under the title, the author or the publisher, the work is served. A work whose search was not done or is doubtful stays private.
- **Everything else stays as it was.** Books still in copyright, and theses and manuscripts that were never published, whose terms follow the author's life (17 U.S.C. §§ 302, 303), stay private unless an open license or a permission covers them.
- **An ended copyright is not the only question.** A book that describes ceremonies, burials, sacred places or private people is held back for review even when anyone may copy it ([charter, commitment 5](../charter.md#5-cultural-knowledge-and-restricted-material)), and a nation can ask for any copy to be taken down, as under 0031.

## Consequences

- `scripts/law/internet_archive_volumes.py` stores such volumes from reviewed lists, and each list's `redistribution` column carries this decision.
- Each January the works of one more year can be served.

## Sources

- 17 U.S.C. §§ 105, 302, 303, 304, 305.
- U.S. Copyright Office, Circular 15a, *Duration of Copyright*, https://www.copyright.gov/circs/circ15a.pdf.
