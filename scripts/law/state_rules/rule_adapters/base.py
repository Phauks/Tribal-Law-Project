"""The port every state rules adapter fills: the statutes sweep's `State` with the rules sweep's record facts and an honest
user agent (research/acquisition/playbook.md, section 3)."""
from __future__ import annotations

import time
import urllib.error
import urllib.request

from adapters.base import State

USER_AGENT = 'TribalLawProject/1.0 (research archive)'


class Rules(State):
    KIND = 'state-regulation'
    WRITER = 'scripts/law/state_rules/run.py'
    FOUND_BY = 'the state rules sweep'
    LAW_NAME = 'Indian law'
    CHECK_BY = "the rules sweep's keyword pass"
    SESSION = '2026-12-15-state-rules-sweep'
    RIGHTS_NOTE = ('Official state administrative rules are edicts of government and not copyrightable (Georgia v. Public.Resource.Org, '
                   'Inc., 590 U.S. 255 (2020)). Linked, not served: state agency law stays link only.')

    @staticmethod
    def get(url: str, tries: int = 5, timeout: int = 90) -> bytes:
        for attempt in range(tries):
            try:
                request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
                return urllib.request.urlopen(request, timeout=timeout).read()
            except urllib.error.HTTPError as error:
                if error.code in (401, 403, 404, 410) or attempt == tries - 1:
                    raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
            except Exception:
                if attempt == tries - 1:
                    raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
        raise RuntimeError('unreachable')
