"""Ask each address once, with the project's honest user agent, and say what came back: the status, the size, whether the answer
is a bot challenge, and the robots.txt lines that apply to every agent. Run from a cloud session and from a GitHub runner (the
state rules fetch job) to see which states' administrative code sites a script can reach, and from where.

  python3 scripts/law/state_rules/probe.py research/state-rules/fetch-request.json out/probe.tsv
"""
from __future__ import annotations

import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = 'TribalLawProject/1.0 (research archive)'
CHALLENGE = ('Just a moment', 'cf-challenge', '_cf_chl_opt', 'Access Denied', 'Request Rejected', 'captcha', 'Incapsula')


def ask(url: str, timeout: int = 40) -> tuple[str, int, str]:
    try:
        request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            body = answer.read(400_000)
            return str(answer.status), len(body), body[:4000].decode('utf-8', 'replace')
    except urllib.error.HTTPError as error:
        body = error.read(4000) if error.fp else b''
        return str(error.code), len(body), body.decode('utf-8', 'replace')
    except Exception as error:  # noqa: BLE001 - the probe reports every failure as a row
        return type(error).__name__, 0, str(error)[:200]


def robots(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    status, _, text = ask(f'{parts.scheme}://{parts.netloc}/robots.txt', timeout=20)
    if status != '200':
        return f'robots.txt {status}'
    lines, applies = [], False
    for line in text.splitlines():
        line = line.split('#')[0].strip()
        if line.lower().startswith('user-agent:'):
            applies = line.split(':', 1)[1].strip() == '*'
        elif applies and line.lower().startswith(('disallow:', 'crawl-delay:', 'allow:')):
            lines.append(line)
    return '; '.join(lines)[:400]


def main() -> int:
    request = json.loads(open(sys.argv[1]).read())
    rows = []
    for state, url in request.get('probe', []):
        status, size, head = ask(url)
        challenge = next((mark for mark in CHALLENGE if mark.lower() in head.lower()), '')
        rows.append({'state': state, 'url': url, 'status': status, 'bytes': size, 'challenge': challenge, 'robots': robots(url)})
        print(state, status, size, challenge, url, flush=True)
    # grab: keep the whole answer for each address, so a session that cannot reach the host can read its pages' structure.
    folder = Path(sys.argv[2]).parent / 'grab'
    for index, url in enumerate(request.get('grab', [])):
        folder.mkdir(parents=True, exist_ok=True)
        try:
            body = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': USER_AGENT}), timeout=60).read()
        except Exception as error:  # noqa: BLE001 - recorded, not raised
            body = f'{type(error).__name__}: {error}'.encode()
        (folder / f'{index:03d}.bin').write_bytes(body)
        (folder / f'{index:03d}.url').write_text(url)
        time.sleep(6)
    with open(sys.argv[2], 'w', newline='') as file:
        writer = csv.DictWriter(file, ['state', 'url', 'status', 'bytes', 'challenge', 'robots'], delimiter='\t')
        writer.writeheader()
        writer.writerows(rows)
    return 0


if __name__ == '__main__':
    sys.exit(main())
