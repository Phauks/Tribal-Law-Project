"""Delaware: the Delaware Administrative Code, read from the Registrar of Regulations' site (regulations.delaware.gov/AdminCode).
The site is a script application; its pages load the code from the site's own data service at regulations.delaware.gov/api/AdminCode
(the address the page's config.json names): `titles` lists the titles, `title` (posted with the title's page address) gives each
title's tree of departments, divisions and regulations, and `regulation` (posted with the regulation's page address) gives the
regulation's whole text as HTML. The host has no robots.txt (the address answers with the application's page).

A regulation is read whole, as the code prints it: its numbered sections ("1.0 Purpose", "2.0 Definitions") are parts of it, and
its source notes ("2 DE Reg. 2046 (05/01/99)") are printed after the sections they amend; those notes are taken out of the text and
kept as its history. Regulations are numbered as the Bluebook cites them, title, unit and regulation ("1-100-101", cited
"1-100-101 Del. Admin. Code"). Units that only point to a regulation printed under another title or unit are not read twice."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

SITE = 'https://regulations.delaware.gov'
API = SITE + '/api/AdminCode/'
# A source note: "2 DE Reg. 2046 (05/01/99)", "25 DE Reg. 623 (12/01/21) (Final)".
SOURCE = re.compile(r'\b(\d+) DE Reg\. (\d+) \((\d{1,2})/(\d{1,2})/(\d{2,4})\)(?:\s*\((?:Final|Prop\.?|Emer\.?|Emergency)\))?', re.I)


def text_of(fragment: str) -> str:
    fragment = re.sub(r'(?is)<script\b.*?</script>|<style\b.*?</style>', ' ', fragment)
    fragment = re.sub(r'<(?:p|div|br|tr|li|h\d)\b[^>]*>', '\n', fragment)
    return html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ')


class Delaware(Rules):
    STATE = 'DE'
    NAME = 'Delaware'
    CODE_NAME = 'Delaware Administrative Code'
    CODE_SHORT = 'Del. Admin. Code'
    AUTHOR = 'Delaware Registrar of Regulations'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'delaware-administrative-code'
    SOURCE_NOTE = ("Text read from the Delaware Registrar of Regulations' Administrative Code (regulations.delaware.gov/AdminCode) "
                   'on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Nanticoke', 'Lenape', 'Lenni-Lenape', 'Delaware Tribe', 'Delaware Nation')
    PLACE_NAMES = ('Nanticoke River', 'Nanticoke Hundred', 'Indian River', 'Indian River School District', 'Indian River Inlet',
                   'Indian River Bay', 'Indian River Hundred', 'Lenape Trail')

    def short_citation(self, number: str) -> str:
        return f'{number} {self.CODE_SHORT}'

    @staticmethod
    def post(endpoint: str, address: str) -> bytes:
        body = json.dumps({'regulationUrl': address}).encode()
        for attempt in range(5):
            try:
                request = urllib.request.Request(API + endpoint, data=body,
                                                 headers={'User-Agent': USER_AGENT, 'Content-Type': 'application/json'})
                return urllib.request.urlopen(request, timeout=90).read()
            except Exception:
                if attempt == 4:
                    raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
        raise RuntimeError('unreachable')

    def contents(self) -> list[dict]:
        regulations = []
        for title in json.loads(self.get(API + 'titles')):
            tree = json.loads(self.post('title', title['publicSiteRegulationUniqueUrl']))

            def walk(units, parents):
                for unit in units or []:
                    if unit.get('publicSiteRegulationUniqueUrl'):
                        parent = parents[-1] if parents else None
                        regulations.append({'title': title['titleNumber'], 'title_name': title['regulationName'],
                                            'parents': [p['regulationDisplay'] for p in parents],
                                            'unit': parent['regulationNumber'] if parent else '', 'number': unit['regulationNumber'],
                                            'name': unit['regulationName'], 'address': unit['publicSiteRegulationUniqueUrl'],
                                            'repealed': unit.get('isRepealed', False), 'link': unit.get('isLinkUnit', False),
                                            'html': unit.get('hasHtml', False)})
                    walk(unit.get('units'), parents + [unit])
            walk(tree['regulatoryUnits'], [])
            print(f"DE: {title['regulationName']}: {len(regulations)} regulations so far", flush=True)
        return regulations

    @staticmethod
    def file_name(regulation: dict) -> str:
        return re.sub(r'[^A-Za-z0-9.-]+', '_', regulation['address'].strip('/')) + '.json'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        regulations = json.loads(listing.read_text())
        todo = [r for r in regulations if not r['link'] and r['html'] and not (raw / 'regulations' / self.file_name(r)).exists()]
        (raw / 'regulations').mkdir(exist_ok=True)
        failed = []

        def one(regulation):
            try:
                (raw / 'regulations' / self.file_name(regulation)).write_bytes(self.post('regulation', regulation['address']))
            except Exception:
                return regulation['address']
            return None

        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for done, result in enumerate(pool.map(one, todo), 1):
                if result:
                    failed.append(result)
                if done % 100 == 0:
                    print(f'  {done} of {len(todo)} downloaded', flush=True)
        print(f'DE: {len(regulations)} regulations listed; {len(failed)} failed', *failed[:10])

    def number(self, regulation: dict) -> str:
        # A few regulations print no number ("Uniform Controlled Substances Act Regulations"): the last part of their address names them.
        own = regulation['number'] or regulation['address'].rstrip('/').rsplit('/', 1)[1]
        unit = regulation['unit']
        return f"{regulation['title']}-{unit}-{own}" if unit else f"{regulation['title']}-{own}"

    def parse(self, raw: Path) -> Iterator[Section]:
        regulations = json.loads((raw / 'contents.json').read_text())
        seen = set()
        for regulation in regulations:
            if regulation['link']:
                continue
            number = self.number(regulation)
            if number in seen:
                continue
            seen.add(number)
            path = raw / 'regulations' / self.file_name(regulation)
            text, history = '', []
            if regulation['html']:
                if not path.exists():
                    raise SystemExit(f"DE regulation {regulation['address']} was not downloaded: run fetch again")
                body = json.loads(path.read_text()).get('htmlBody') or ''
                lines = [clean(line) for line in text_of(body).split('\n')]
                lines = [line for line in lines if line]
                # The regulation's own name heads the text (after its unit's): drop those heading lines.
                kept = []
                for line in lines:
                    notes = SOURCE.findall(line)
                    rest = clean(SOURCE.sub(' ', line))
                    if notes and not re.sub(r'[\s;,.]', '', rest):
                        history.append(line)
                        continue
                    kept.append(line)
                # The title's, units' and regulation's own names head the text: drop the lines up to the regulation's name.
                own = re.compile(r'^' + re.escape(regulation['number'] or regulation['name']) + r'\b')
                for index, line in enumerate(kept[:8]):
                    if own.match(line) and len(line) < 300:
                        kept = kept[index + 1:]
                        break
                text = clean(' '.join(kept))
            name = clean(re.sub(r'\[(?:Repealed|Expired)[^\]]*\]', '', regulation['name']))
            status = 'repealed' if regulation['repealed'] or re.search(r'\b(?:Repealed|Expired|Reserved)\b', regulation['name']) or not text else 'live'
            notes = [SOURCE.search(line) for line in history]
            dated = []
            for note in notes:
                if note:
                    year = int(note.group(5))
                    year = year if year > 100 else (1900 + year if year > 50 else 2000 + year)
                    dated.append(([year, int(note.group(3)), int(note.group(4))], f'{note.group(1)} DE Reg. {note.group(2)}'))
            first = min(dated) if dated else None
            yield Section(number=number, heading=name, text=text, url=SITE + regulation['address'],
                          title=f"{regulation['title']}-{regulation['unit']}" if regulation['unit'] else regulation['title'],
                          title_name='; '.join([regulation['title_name']] + regulation['parents']),
                          history=' '.join(history), status=status, act=first[1] if first else '', enacted=first[0] if first else None)


ADAPTER = Delaware()
