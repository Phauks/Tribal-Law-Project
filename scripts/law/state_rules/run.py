"""Run the state rules sweep: the state statutes pipeline (scripts/law/state_statutes/run.py) read over a state's administrative
code. Same steps, same arguments; see README.md in this folder.

  python3 scripts/law/state_rules/run.py fetch WA
  python3 scripts/law/state_rules/run.py parse WA
  python3 scripts/law/state_rules/run.py batches WA
  python3 scripts/law/state_rules/spot_check.py WA
  python3 scripts/law/state_rules/run.py review WA
  python3 scripts/law/state_rules/run.py merge WA
  python3 scripts/law/state_rules/run.py write WA [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

STATUTES = Path(__file__).resolve().parents[1] / 'state_statutes'
sys.path.insert(0, str(STATUTES))

import run as pipeline  # noqa: E402

if __name__ == '__main__':
    sys.argv[1:1] = ['--body', 'rules'] if '--body' not in sys.argv else []
    sys.exit(pipeline.main())
