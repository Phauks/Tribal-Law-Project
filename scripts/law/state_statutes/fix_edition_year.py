"""Correct the edition year in the citations of nine states' statute records.

The sweep of November 27, 2026 cited these codes as (2025), but the official text it read already held the laws of the 2026
session: Arizona's site says it is updated through the 2026 regular session, Delaware's through October 1, 2026, North Dakota's
through the 2026 special session, South Carolina's through the 2026 session; Kansas, North Carolina, Rhode Island, Vermont and
Virginia print 2026 session laws in their history lines or say the 2026 session is included. The adapters now carry 2026. This changes the
same year in the records already written (`state_law.citation` and the notes' first sentence) and in the code outlines, as text, so
nothing else in a file moves. Running it again changes nothing.

  python3 scripts/law/state_statutes/fix_edition_year.py
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PREFIXES = {'az': 'arizona-revised-statutes', 'de': 'delaware-code', 'ks': 'kansas-statutes-annotated', 'nc': 'north-carolina-general-statutes',
            'nd': 'north-dakota-century-code', 'ri': 'rhode-island-general-laws', 'sc': 'south-carolina-code', 'va': 'code-of-virginia',
            'vt': 'vermont-statutes'}
CITED = re.compile(r"(?m)^((?:  citation:|notes:) .*?§§? ?[^()\n]*?)\(2025\)")


def main() -> None:
    for code, prefix in PREFIXES.items():
        changed = 0
        for path in sorted((ROOT / 'content/sources').glob(f'*/{prefix}-*.yaml')):
            text = path.read_text()
            if 'kind: state-statute\n' not in text or 'by: scripts/law/state_statutes/run.py' not in text:
                continue
            fixed = CITED.sub(r'\1(2026)', text)
            if fixed != text:
                path.write_text(fixed)
                changed += 1
        outline = ROOT / f'content/law/state-codes/{code}.json'
        text = outline.read_text()
        outline.write_text(text.replace('"edition":2025', '"edition":2026', 1))
        print(f'{code.upper()}: {changed} records')


if __name__ == '__main__':
    main()
