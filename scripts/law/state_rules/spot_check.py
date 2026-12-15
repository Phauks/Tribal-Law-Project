"""The state statutes spot check (scripts/law/state_statutes/spot_check.py) over the rules sweep's batches.

  python3 scripts/law/state_rules/spot_check.py WA
  python3 scripts/law/state_rules/spot_check.py WA --misses
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'state_statutes'))

import spot_check  # noqa: E402

if __name__ == '__main__':
    sys.argv[1:1] = ['--body', 'rules'] if '--body' not in sys.argv else []
    sys.exit(spot_check.main())
