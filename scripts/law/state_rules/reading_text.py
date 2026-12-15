"""Write each reading batch as plain text for the readers: batch-NN.txt beside batch-NN.jsonl, one block per rule, its whole text
wrapped at 120 characters, so a reader can page through it 200 lines at a time and see every word of even the longest rule
(a JSON line of a 200,000-character rule is longer than one shell answer can show).

  python3 scripts/law/state_rules/reading_text.py WA      # prints each batch's file, rule count and line count
"""
from __future__ import annotations

import json
import os
import sys
import textwrap
from pathlib import Path


def render(batch: Path) -> tuple[Path, int, int]:
    out, rules = [], 0
    for line in batch.read_text().splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        rules += 1
        out.append(f"===== RULE id={item['id']} | {item['cite']} | {item['title_name']}")
        out.append(f"HEADING: {item['heading']}")
        if item.get('same_law_headings'):
            out.append(f"SAME ORDER: {'; '.join(item['same_law_headings'])}")
        out.extend(textwrap.wrap(item['text'], 120, break_long_words=True, break_on_hyphens=False) or ['(no text)'])
        out.append(f"===== END id={item['id']}")
    path = batch.with_suffix('.txt')
    path.write_text('\n'.join(out) + '\n')
    return path, rules, len(out)


def main() -> int:
    work = Path(os.environ.get('STATE_RULES_WORK', '/tmp/state-rules')) / sys.argv[1].lower() / 'batches'
    for batch in sorted(work.glob('batch-*.jsonl')):
        path, rules, lines = render(batch)
        print(f'{path}\t{rules}\t{lines}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
