"""Alabama: the Code of Alabama 1975, read from the Legislature's own data service (alaleg.gov/graphql), the service its code page
(alaleg.gov/code-of-alabama) loads every section's text from. Trevor approved this route on Dec. 3, 2026. The service answers a
page of sections at a time (text, history line and parent), and a page of the titles, chapters and articles they sit in."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Iterator

from adapters.base import USER_AGENT, State
from core import Section, clean, paragraphs

SERVICE = 'https://alaleg.gov/graphql'
PAGE = 'https://alaleg.gov/code-of-alabama?section='
LIMIT = 500
FIELDS = {
    'sections': 'codeId parentId displayId title content history effectiveDate',
    'nodes': 'codeId parentId displayId title type',
}
WHERE = {'sections': 'type: { eq: Section }', 'nodes': 'type: { ne: Section }'}
# Only a session law at the head of the history line is the enactment ("Code 1852, § 1; Acts 1961, No. 87" names an amendment).
ACT = re.compile(r'^\(?\s*(?:Acts? (\d{4})(?:,[^;]*?)?(?:,| ) ?No\. ?(?:\d+-)?(\d+)|Act (\d{4})-(\d+))')
GONE = r'^\[?(?:Repealed|Superseded|Transferred|Renumbered|Expired|Omitted|Obsolete|Reserved)\b'


def plain(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment or '')).replace('\xa0', ' '))


def natural(number: str) -> list:
    return [(0, int(part), '') if part.isdigit() else (1, 0, part) for part in re.split(r'(\d+)', number) if part]


class Alabama(State):
    STATE = 'AL'
    NAME = 'Alabama'
    CODE_NAME = 'Code of Alabama 1975'
    CODE_SHORT = 'Ala. Code'
    AUTHOR = 'Alabama Legislature'
    EDITION = 2026
    RETRIEVED = '2026-12-03'
    KEY_PREFIX = 'code-of-alabama'
    SOURCE_NOTE = "Text read from the Alabama Legislature's Code of Alabama service (alaleg.gov/code-of-alabama) on Dec. 3, 2026."
    NATION_NAMES = ('Poarch', 'Muscogee', 'MOWA', 'Choctaw', 'Cherokee', 'Chickasaw', 'Echota', 'Ma-Chis', 'Piqua', 'Cher-O-Creek',
                    'Ani-Yun-Wiya', 'Star Clan')
    PLACE_NAMES = ('Choctaw County', 'Cherokee County', 'Chickasaw State Park', 'City of Chickasaw', 'Chickasaw, Alabama',
                   'Choctawhatchee', 'Cherokee Rock Village', 'Choctaw Point', 'Chickasaw Creek', 'Choctaw National Wildlife Refuge')
    HELD = {'41-9-708': 'alabama-code-41-9-708'}  # made by hand for the state-recognized tribes' pages (Nov. 21, 2026)
    REFERENCE = (r'\bSections? (\d+[A-Z]?-\d+[A-Z]?-\d+[A-Z]?(?:\.\d+)?)\b', PAGE + '{number}')

    def printed_label(self, number: str) -> str:
        return f'Section {number}'

    @staticmethod
    def ask(query: str) -> dict:
        body = json.dumps({'query': query, 'variables': {}}).encode()
        headers = {'User-Agent': USER_AGENT, 'Content-Type': 'application/json', 'Accept': 'application/json',
                   'x-requested-with': 'XMLHttpRequest', 'Origin': 'https://alaleg.gov', 'Referer': 'https://alaleg.gov/code-of-alabama'}
        for attempt in range(5):
            try:
                request = urllib.request.Request(SERVICE, data=body, headers=headers)
                answer = json.loads(urllib.request.urlopen(request, timeout=180).read())
                if answer.get('errors'):
                    raise RuntimeError(answer['errors'][0].get('message'))
                return answer['data']
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(5 * (attempt + 1))
        raise RuntimeError('unreachable')

    def fetch(self, raw: Path) -> None:
        for kind in ('nodes', 'sections'):
            folder = raw / kind
            folder.mkdir(parents=True, exist_ok=True)
            offset, count = 0, None
            while count is None or offset < count:
                path = folder / f'{offset:06d}.json'
                if path.exists():
                    page = json.loads(path.read_text())
                else:
                    query = (f'query {{ codesOfAlabama(where: {{ {WHERE[kind]} }}, order: ["codeId", "ASC"], limit: {LIMIT}, '
                             f'offset: {offset}) {{ count data {{ {FIELDS[kind]} }} }} }}')
                    page = self.ask(query)['codesOfAlabama']
                    path.write_text(json.dumps(page))
                    time.sleep(1)  # one request at a time, with a pause: keep it polite
                count = page['count']
                offset += LIMIT
            print(f'AL: {count} {kind}', flush=True)

    def parse(self, raw: Path) -> Iterator[Section]:
        nodes = {}
        for path in sorted((raw / 'nodes').glob('*.json')):
            for node in json.loads(path.read_text())['data']:
                nodes[node['codeId']] = node
        sections = {}
        for path in sorted((raw / 'sections').glob('*.json')):
            for item in json.loads(path.read_text())['data']:
                sections.setdefault(item['displayId'], item)

        def trail(parent: str | None) -> list[dict]:
            out = []
            while parent and parent in nodes:
                out.append(nodes[parent])
                parent = nodes[parent]['parentId']
            return out[::-1]

        for number in sorted(sections, key=natural):
            item = sections[number]
            heading = re.sub(rf'^Section {re.escape(number)}\s*', '', (item['title'] or '').strip()).strip().rstrip('.').strip()
            text = plain(item['content'])
            history = plain(item['history']).strip()
            history = history[1:-1].strip() if history.startswith('(') and history.endswith(')') else history
            status = 'live'
            if re.search(r'\bRepealed\b\.?$', heading) or re.match(GONE, heading, re.I) or re.match(GONE, text, re.I):
                status = 'repealed'
                heading = re.sub(r'\s*Repealed\.?$', '', heading)
            elif not text:
                status = 'reserved'
            parents = trail(item['parentId'])
            names = [re.sub(r'\.$', '', (node['title'] or '').strip()) for node in parents]
            # Each level as [kind, number, name]: "Chapter 1 General Provisions." is ["Chapter", "1", "General Provisions"].
            path = [[node['type'], node['displayId'], re.sub(rf'^{node["type"]}\s+{re.escape(node["displayId"])}\.?\s*', '', name)]
                    for node, name in zip(parents, names)]
            chapter = next((node for node in reversed(parents) if node['type'] == 'Chapter'), parents[-1] if parents else None)
            title_number = number.split('-')[0]
            law = ACT.match(history.split(';')[0].strip())
            year, act = None, ''
            if law:
                year = int(law.group(1) or law.group(3))
                act = f'{year}-{law.group(2) or law.group(4)}'
            yield Section(number=number, heading=heading, text=text, url=PAGE + number,
                          title=f"{title_number}-{chapter['displayId']}" if chapter else title_number, title_name=' / '.join(names),
                          history=history, status=status, act=act, enacted=[year] if year else None, lines=paragraphs(item['content']), path=path)


ADAPTER = Alabama()
