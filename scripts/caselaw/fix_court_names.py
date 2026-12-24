#!/usr/bin/env python3
"""Correct two court names the Caselaw Access Project's volumes give wrongly, in the records already written.

Volumes of 2017 to 2019 name one court "nited States District Court for the District of New Mexico" (the first letter
is lost) and another "Supreme Court of the Republic of Hawaii" (the court of 1894 to 1898) for opinions of the State's
Supreme Court. The Dec. 23, 2026 review of the court opinions found 17 records with the first and 3 with the second.
scripts/caselaw/state_court_opinions.py (court_title) now corrects both for new records; this script corrects the
records, and the lists in research/, in place. Running it again changes nothing.

    python3 scripts/caselaw/fix_court_names.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "caselaw"))
import state_court_opinions as opinions  # noqa: E402

LOST_LETTER = re.compile(r"(?<!U)nited States District Court for the District of New Mexico")
REPUBLIC = "Supreme Court of the Republic of Hawaii"


def corrected(text: str, year: int) -> str:
    text = LOST_LETTER.sub("United States District Court for the District of New Mexico", text)
    return text.replace(REPUBLIC, opinions.court_title(REPUBLIC, year=year))


def main() -> None:
    changed = 0
    for path in sorted(opinions.SOURCES.glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        if not (LOST_LETTER.search(text) or REPUBLIC in text) or "scripts/caselaw/state_court_opinions.py" not in text:
            continue
        year = int(re.search(r"issued:\n\s+date-parts:\n\s+- - (\d{4})", text).group(1))
        new = corrected(text, year)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
    for name in ("federal-court-opinions", "state-court-opinions"):
        path = ROOT / "research" / name / "records.csv"
        lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)  # keeps the lists' own line endings
        new_lines = [corrected(line, int(found.group(1))) if (found := re.search(r",(\d{4})(?:-\d\d)*,", line)) else line for line in lines]
        if new_lines != lines:
            path.write_bytes("".join(new_lines).encode("utf-8"))
    print(changed, "records corrected")


if __name__ == "__main__":
    main()
