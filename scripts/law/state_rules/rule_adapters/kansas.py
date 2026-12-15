"""Kansas: the Kansas Administrative Regulations, read from the Secretary of State's regulations site, rules.ks.gov (the Secretary of
State's own pages, sos.ks.gov/publications, send readers there; its printed volumes stop at 2022). The site is a script page over a
public service (rules.ks.gov/api/policy-library-public): the collection's sections are its agencies and their articles, each
article lists its regulations, each regulation names its current version's HTML document, which ends with the authority and history
line in parentheses. Revoked and transferred regulations are listed but carry no text and are not fetched. robots.txt allows every
path. Records link to the regulation's page on the site."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

SITE = 'https://rules.ks.gov'
API = SITE + '/api/policy-library-public'
COLLECTION = '0ae1e448-f5a1-4e09-9d6d-a488ac7c284a'  # "Kansas Administrative Regulations"
PAGE = SITE + '/browse/collections/' + COLLECTION + '/policies/{}'
MONTHS = {name: number for number, name in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
DATE = r'(Jan|Feb|March|April|May|June|July|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2}),\s+(\d{4})'
# The first adoption in the history line: "effective May 1, 1979", "effective, T-87-26, Oct. 1, 1986"; else its first date.
EFFECTIVE = re.compile(r'\beffective,?\s+(?:[TE]-[0-9-]+,\s+)?' + DATE)
ANY_DATE = re.compile(DATE)


def text_of(fragment: str) -> str:
    fragment = re.sub(r'</(?:p|div|td|th|tr|li|h\d)>|<br\s*/?>', ' ', fragment, flags=re.I)
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def order(number: str) -> list:
    return [int(part) if part.isdigit() else part for part in re.findall(r'\d+|[A-Za-z]+', number)]


class Kansas(Rules):
    STATE = 'KS'
    NAME = 'Kansas'
    CODE_NAME = 'Kansas Administrative Regulations'
    CODE_SHORT = 'Kan. Admin. Regs.'
    AUTHOR = 'Kansas Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'kansas-administrative-regulations'
    SOURCE_NOTE = "Text read from the Kansas Secretary of State's Kansas Administrative Regulations site (rules.ks.gov) on Dec. 15, 2026."
    NATION_NAMES = ('Kickapoo', 'Potawatomi', 'Prairie Band', 'Iowa Tribe', 'Sac and Fox', 'Kaw Nation', 'Kanza', 'Wyandot Nation', 'Delaware Tribe',
                    'Shawnee Tribe', 'Haskell Indian')
    PLACE_NAMES = ('Wyandotte County', 'Shawnee County', 'Pottawatomie County', 'Osage County', 'Cherokee County', 'Kiowa County', 'Comanche County',
                   'Cheyenne County', 'Miami County', 'Ottawa County', 'Wichita County', 'Shawnee Mission', 'city of Shawnee', 'City of Shawnee',
                   'Kickapoo township', 'Kickapoo Township', 'Kansas City', 'Osage City', 'city of Ottawa', 'City of Ottawa', 'Ottawa University',
                   'Arkansas City', 'Cheyenne Bottoms', 'Indian Hills', 'Indian Creek')
    WORKERS = 4

    @staticmethod
    def get(url: str, tries: int = 5, timeout: int = 90) -> bytes:
        """The base class's get(), with an Accept header: the document service answers 406 to a request that has none."""
        for attempt in range(tries):
            try:
                request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': '*/*'})
                return urllib.request.urlopen(request, timeout=timeout).read()
            except urllib.error.HTTPError as error:
                if error.code in (401, 403, 404, 406, 410) or attempt == tries - 1:
                    raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
            except Exception:
                if attempt == tries - 1:
                    raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
        raise RuntimeError('unreachable')

    def json(self, path: Path, url: str) -> dict:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.get(url))
        return json.loads(path.read_text())

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        top = self.json(raw / 'collection.json', f'{API}/collections/{COLLECTION}/sections')
        agencies = [section['uuid'] for section in top['childSections']]

        def folder(uuid):
            try:
                return self.json(raw / 'sections' / f'{uuid}.json', f'{API}/collections/{COLLECTION}/sections/{uuid}')
            except Exception:
                return None

        failed, articles = [], []
        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for uuid, found in zip(agencies, pool.map(folder, agencies)):
                if found is None:
                    failed.append(uuid)
                else:
                    articles += [child['uuid'] for child in found['childSections']]
            # Articles may hold further folders (parts); walk down until only regulations are left.
            policies, todo = [], articles
            while todo:
                next_level = []
                for uuid, found in zip(todo, pool.map(folder, todo)):
                    if found is None:
                        failed.append(uuid)
                        continue
                    next_level += [child['uuid'] for child in found['childSections']]
                    policies += [child for child in found['childPolicies'] if child.get('effectiveStatus') == 'EFFECTIVE']
                todo = next_level
        print(f'KS: {len(agencies)} agencies, {len(articles)} articles, {len(policies)} regulations in effect', flush=True)

        def policy(child):
            uuid = child['uuid']
            try:
                found = self.json(raw / 'policies' / f'{uuid}.json', f'{API}/collections/{COLLECTION}/policies/{uuid}')['policy']
                path = raw / 'texts' / f'{uuid}.html'
                if not path.exists():
                    current = [version for version in found['policyVersions'] if version['uuid'] == found.get('currentVersionUuid')]
                    document = (current or found['policyVersions'])[0].get('accessibleHtmlDocument')
                    if not document:
                        return f'{uuid} (no HTML document)'
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(self.get(SITE + document['contentUrl']))
                return None
            except Exception as error:
                return f'{uuid} ({error})'

        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for done, result in enumerate(pool.map(policy, policies), 1):
                if result:
                    failed.append(result)
                if done % 500 == 0:
                    print(f'  {done} of {len(policies)} regulations', flush=True)
        print(f'KS: {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        top = json.loads((raw / 'collection.json').read_text())
        seen = set()

        def walk(uuid: str, names: list[str]) -> Iterator[Section]:
            found = json.loads((raw / 'sections' / f'{uuid}.json').read_text())
            label = found['name']
            kind = (found.get('sectionType') or '').lower()
            if kind == 'agency':
                label = f"Agency {found['sectionId']}: {label}"
            elif kind:
                label = f"{found.get('sectionType')} {found['sectionId']}: {label}"
            names = names + [label]
            for child in sorted(found['childPolicies'], key=lambda child: order(child.get('sectionId') or '')):
                yield self.regulation(raw, child, names, found)
            for child in found['childSections']:
                yield from walk(child['uuid'], names)

        for agency in top['childSections']:
            for section in walk(agency['uuid'], []):
                if section.number in seen:
                    continue
                seen.add(section.number)
                yield section

    def regulation(self, raw: Path, child: dict, names: list[str], folder: dict) -> Section:
        uuid = child['uuid']
        fields = {field['key']: field.get('value') for field in child.get('policyFields', [])}
        number = fields.get('citation_id') or child.get('sectionId')
        heading = (fields.get('name') or child.get('name') or '').strip()
        chapter = '-'.join(number.split('-')[:2])
        title_name = ' / '.join(names)
        if child.get('effectiveStatus') != 'EFFECTIVE':
            return Section(number=number, heading=heading.rstrip('.'), text='', url=PAGE.format(uuid), title=chapter,
                           title_name=title_name, status='repealed',
                           extra={'substatus': ','.join(child.get('substatuses') or [])})
        path = raw / 'texts' / f'{uuid}.html'
        if not path.exists():
            raise SystemExit(f'KS regulation {number} was not downloaded: run fetch again')
        page = path.read_text(errors='replace')
        body = page.split('<div id="documentBody">', 1)[-1]
        body = re.split(r'</div>\s*</body>', body)[0]
        # Every block of the body in order (paragraphs, lists, tables, leader lines): the caption lines and the authentication
        # mark are dropped, the history line in parentheses kept apart.
        body = re.sub(r'<p class="(?:Title|Agency|Article|Regulation)">.*?</p>', ' ', body, flags=re.S)
        blocks = [text_of(block) for block in re.split(r'(?=<p\b)|</p>', body)]
        text_parts, history = [], ''
        for words in blocks:
            if not words or re.match(r'^\*+ Authenticated Kansas Administrative Regulation \*+$', words):
                continue
            if re.match(r'^\(Authorized by\b|^\(Authorized and implementing\b|^\(Implementing\b', words) and words.endswith(')'):
                history = words
                continue
            # The history line printed at the end of the last paragraph rather than as its own.
            tail = re.search(r'\s(\((?:Authorized by|Authorized and implementing|Implementing)\b[^()]*(?:\([^()]*\)[^()]*)*\))$', words)
            if tail and not history:
                history = tail.group(1)
                words = words[:tail.start()].strip()
            text_parts.append(words)
        text = clean(' '.join(text_parts))
        first = EFFECTIVE.search(history) or ANY_DATE.search(history)
        enacted = None
        if first:
            enacted = [int(first.group(3)), MONTHS[first.group(1).lower()[:3]], int(first.group(2))]
        if not text and len(heading.split()) > 12:
            # Some older regulations have no catchline: the whole rule is printed where the catchline goes.
            text = heading
        status = 'live'
        last_event = history.rstrip(').').split(';')[-1].strip().lower()
        if not text or re.match(r'^(?:Revoked|Rejected|Reserved|Transferred|Expired)\b', f'{heading} {text}'.strip(), re.I) or \
                re.match(r'^(?:This|These) regulations? shall be revoked on\b', heading) or re.match(r'^(?:revoked|rejected)\b', last_event) or \
                re.match(r'^(?:[0-9a-z-]+\.?\s+(?:to [0-9a-z-]+\s+)?)?(?:Reserved|Not in active use)\b', text):
            status = 'repealed'
        notes = fields.get('editors_notes')
        return Section(number=number, heading=heading.rstrip('.'), text=text, url=PAGE.format(uuid), title=chapter, title_name=title_name,
                       history=history, status=status, act=f'effective {enacted[0]}-{enacted[1]:02d}-{enacted[2]:02d}' if enacted else '',
                       enacted=enacted, extra={'editors_notes': notes} if notes else {})


ADAPTER = Kansas()
