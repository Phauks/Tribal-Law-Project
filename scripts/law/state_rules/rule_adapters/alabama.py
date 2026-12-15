"""Alabama: the Alabama Administrative Code, read from the Legislative Services Agency's code site (admincode.alaleg.gov), through
the service its pages load every rule from (admincode.alaleg.gov/api/graphql). The service answers only the site's own stored
queries, named by the hash the site's script carries, and only requests marked the way the site's script marks them
(x-requested-with: XMLHttpRequest); Trevor approved reading it that way on Dec. 15, 2026, as he had for the Code of Alabama's
service on Dec. 3. The site has no robots.txt and its pages say robots "all". One call lists the agencies, one per agency lists
its chapters, and one per chapter gives every rule's text, authority and history."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import time
import unicodedata
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

SITE = 'https://admincode.alaleg.gov'
SERVICE = SITE + '/api/graphql'
PAGE = SITE + '/administrative-code/'
# The site's stored queries, by the hash its script (main.<build>.js) gives each; a new build may change them.
STORED = {'agencySortTitles': '97eb45e3d6371acfc256baecb90e51f2074a00c5', 'publicCode': 'c52429b25c0c23d9715df4c725c8d9770207fedb'}
GONE = re.compile(r'^\[?\(?(?:Repealed|Superseded|Transferred|Renumbered|Expired|Reserved|Obsolete|Rescinded)\b', re.I)
# The first date the history line gives a rule effect: "Effective June 1, 1989", "Filed July 26, 1999; effective August 30, 1999".
FIRST = re.compile(r'\b[Ee]ffective:?\s+([A-Z][a-z]+)\.? (\d{1,2}),? (\d{4})')
MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']


def plain(fragment: str) -> str:
    """The text of an HTML fragment, in Unicode Normalization Form C (a few rules decompose their accents)."""
    fragment = re.sub(r'</(?:p|div|li|tr|h\d)>|<br\s*/?>', ' ', fragment or '')
    return clean(unicodedata.normalize('NFC', html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ')))


def natural(number: str) -> list:
    return [(0, int(part), '') if part.isdigit() else (1, 0, part) for part in re.split(r'(\d+)', number) if part]


class Alabama(Rules):
    STATE = 'AL'
    NAME = 'Alabama'
    CODE_NAME = 'Alabama Administrative Code'
    CODE_SHORT = 'Ala. Admin. Code r.'
    AUTHOR = 'Alabama Legislative Services Agency'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'alabama-administrative-code'
    SOURCE_NOTE = ("Text read from the Alabama Legislative Services Agency's Alabama Administrative Code site (admincode.alaleg.gov) "
                   'on Dec. 15, 2026.')
    WORKERS = 2
    NATION_NAMES = ('Poarch', 'Muscogee', 'MOWA', 'Choctaw', 'Cherokee', 'Chickasaw', 'Echota', 'Ma-Chis', 'Piqua', 'Cher-O-Creek',
                    'Ani-Yun-Wiya', 'Star Clan')
    PLACE_NAMES = ('Choctaw County', 'Cherokee County', 'Chickasaw State Park', 'City of Chickasaw', 'Chickasaw, Alabama',
                   'Choctawhatchee', 'Cherokee Rock Village', 'Choctaw Point', 'Chickasaw Creek', 'Choctaw National Wildlife Refuge')

    def short_citation(self, number: str) -> str:
        """"810-1-1-.05" -> "Ala. Admin. Code r. 810-1-1-.05"."""
        return f'{self.CODE_SHORT} {number}'

    @staticmethod
    def ask(operation: str, variables: dict) -> dict:
        body = json.dumps({'operationName': operation, 'variables': variables,
                           'extensions': {'persistedQuery': {'version': 1, 'sha256Hash': STORED[operation]}}}).encode()
        headers = {'User-Agent': USER_AGENT, 'Content-Type': 'application/json', 'Accept': 'application/json',
                   'x-requested-with': 'XMLHttpRequest', 'Origin': SITE, 'Referer': SITE + '/administrative-code'}
        for attempt in range(5):
            try:
                request = urllib.request.Request(SERVICE, data=body, headers=headers, method='POST')
                answer = json.loads(urllib.request.urlopen(request, timeout=120).read())
                if answer.get('errors'):
                    raise RuntimeError(f"AL {operation} {variables}: {answer['errors']}")
                return answer['data']
            except Exception:
                if attempt == 4:
                    raise
                time.sleep((2, 4, 8, 16)[attempt])
        raise RuntimeError('unreachable')

    def fetch(self, raw: Path) -> None:
        (raw / 'agencies').mkdir(parents=True, exist_ok=True)
        (raw / 'chapters').mkdir(parents=True, exist_ok=True)
        listing = raw / 'agencies.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.ask('agencySortTitles', {})['agencies'], indent=1))
        agencies = [row for row in json.loads(listing.read_text()) if row.get('shown')]

        def save(kind: str, number: str) -> str | None:
            path = raw / kind / f'{number}.json'
            if path.exists():
                return None
            try:
                document = self.ask('publicCode', {'number': number})['document']
            except Exception as error:
                return f'{number}: {error}'
            path.write_text(json.dumps(document))
            time.sleep(0.5)
            return None

        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            failed = [error for error in pool.map(lambda row: save('agencies', row['controlNumber']), agencies) if error]
        chapters = []
        for row in agencies:
            path = raw / 'agencies' / f"{row['controlNumber']}.json"
            if path.exists():
                chapters += [chapter['idText'] for chapter in (json.loads(path.read_text()) or {}).get('chapters') or []]
        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for done, error in enumerate(pool.map(lambda number: save('chapters', number), chapters), 1):
                if error:
                    failed.append(error)
                if done % 200 == 0:
                    print(f'  {done} of {len(chapters)} chapters', flush=True)
        print(f'AL: {len(agencies)} agencies, {len(chapters)} chapters, {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        agencies = sorted((row for row in json.loads((raw / 'agencies.json').read_text()) if row.get('shown')),
                          key=lambda row: natural(row['controlNumber']))
        seen = set()
        for agency_row in agencies:
            agency = json.loads((raw / 'agencies' / f"{agency_row['controlNumber']}.json").read_text()) or {}
            agency_name = clean(agency.get('title') or agency_row.get('sortableTitle') or '')
            for listed in agency.get('chapters') or []:
                path = raw / 'chapters' / f"{listed['idText']}.json"
                if not path.exists():
                    raise SystemExit(f"AL chapter {listed['idText']} was not downloaded: run fetch again")
                chapter = json.loads(path.read_text()) or {}
                title_name = f"{agency_row['controlNumber']} {agency_name} / Chapter {listed['idText']} - {clean(listed.get('title') or '')}"
                for rule in chapter.get('rules') or []:
                    number = rule['idText'].strip()
                    if number in seen:
                        continue
                    seen.add(number)
                    heading = plain(rule.get('title'))
                    text = plain(rule.get('description'))
                    authority = plain(rule.get('authority'))
                    history = clean(' '.join(part for part in (f'Authority: {authority}' if authority else '', plain(rule.get('history')))
                                             if part))
                    repealed = re.search(r'\((?:Repealed|Transferred|Renumbered)\b[^)]*\)\s*$', heading, re.I)
                    status = 'repealed' if repealed or GONE.match(heading) or GONE.match(plain(rule.get('description')).strip('() ')) or not text else 'live'
                    enacted = None
                    found = FIRST.search(rule.get('history') or '')
                    if found and found.group(1).lower() in MONTHS:
                        enacted = [int(found.group(3)), MONTHS.index(found.group(1).lower()) + 1, int(found.group(2))]
                    yield Section(number=number, heading=heading, text=text, url=PAGE + number, title=listed['idText'],
                                  title_name=title_name, history=history, status=status, act='', enacted=enacted)


ADAPTER = Alabama()
