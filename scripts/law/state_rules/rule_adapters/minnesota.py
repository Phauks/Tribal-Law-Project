"""Minnesota: the Minnesota Rules, read from the Revisor of Statutes' full-text chapter pages (revisor.mn.gov/rules/<chapter>/full),
listed on its numerical table of chapters (revisor.mn.gov/rules/numerical/). robots.txt closes only the search result pages."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from adapters.minnesota import title_case
from core import Section, clean
from rule_adapters.base import Rules

BASE = 'https://www.revisor.mn.gov/rules/'
ROW = re.compile(r'<td class="rule_main_table_short"><a href="/rules/([0-9A-Z]+)/">[^<]*</a></td>\s*'
                 r'<td class="rule_main_table_long">(.*?)</td>\s*<td class="rule_main_table_long">(.*?)</td>', re.S)
START = re.compile(r'<div class="part" id="rule\.([0-9A-Z.]+)">')
TRAILER = re.compile(r'<div class="(?:stat_auth|history|published|note)" id="rule\.\.')
REGISTER = re.compile(r'(\d+) SR (\d+)')
GONE = re.compile(r'^\[?(?:Repealed|Renumbered|Expired|Obsolete|Reserved|Transferred|Vacated|Removed)\b', re.I)


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


class Minnesota(Rules):
    STATE = 'MN'
    NAME = 'Minnesota'
    CODE_NAME = 'Minnesota Rules'
    CODE_SHORT = 'Minn. R.'
    AUTHOR = 'Minnesota Office of the Revisor of Statutes'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'minnesota-rules'
    SOURCE_NOTE = "Text read from the Minnesota Revisor of Statutes' full-text chapter page for the rule part (revisor.mn.gov/rules) on Dec. 15, 2026."
    NATION_NAMES = ('Ojibwe', 'Ojibwa', 'Chippewa', 'Anishinaabe', 'Dakota', 'Mdewakanton', 'Sioux', 'Mille Lacs Band', 'Leech Lake Band',
                    'Red Lake Band', 'Red Lake Nation', 'White Earth', 'Fond du Lac Band', 'Grand Portage Band', 'Bois Forte', 'Nett Lake',
                    'Prairie Island', 'Shakopee', 'Lower Sioux', 'Upper Sioux', 'Winnebago', 'Ho-Chunk')
    PLACE_NAMES = ('North Dakota', 'South Dakota', 'Dakota County', 'Dakota Territory', 'Sioux Falls', 'Big Sioux', 'Sioux City', 'Chippewa County',
                   'Chippewa River', 'Chippewa National Forest', 'Chippewa Falls', 'Shakopee Public Utilities', 'city of Shakopee', 'City of Shakopee',
                   'Shakopee School', 'Winnebago County', 'Prairie Island Nuclear', 'Prairie Island nuclear', 'Prairie Island Generating',
                   'Prairie Island generating', 'Prairie Island plant')
    WORKERS = 5

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'chapters.json'
        if not listing.exists():
            page = self.get(BASE + 'numerical/').decode('utf-8', 'replace')
            chapters = {}
            for chapter, name, agency in ROW.findall(page):
                chapters.setdefault(chapter, {'name': text_of(name), 'agency': text_of(agency)})
            listing.write_text(json.dumps(chapters, indent=0))
            print(f'MN: {len(chapters)} chapters listed')
        chapters = json.loads(listing.read_text())
        failed = self.download_all((f'{BASE}{chapter}/full', raw / 'chapters' / f'{chapter}.html') for chapter in chapters)
        print(f'MN: {len(chapters)} chapters, {len(failed)} failed', *failed[:10])


    def parse(self, raw: Path) -> Iterator[Section]:
        """A number the Revisor used again after a renumbering prints more than once in its chapter (1305.1009: twice as
        "[Renumbered ...]", then the part in force): the part in force is kept, else the first."""
        kept: dict[str, Section] = {}
        for section in self.parts(raw):
            if section.number not in kept or kept[section.number].status != 'live' and section.status == 'live':
                kept[section.number] = section
        yield from kept.values()

    def parts(self, raw: Path) -> Iterator[Section]:
        for chapter in json.loads((raw / 'chapters.json').read_text()):
            path = raw / 'chapters' / f'{chapter}.html'
            if not path.exists():
                raise SystemExit(f'MN chapter {chapter} was not downloaded: run fetch again')
            page = path.read_text(errors='replace')
            name = re.search(r'<h2 class="chapter_no">(.*?)</h2>', page, re.S)
            agency = re.search(r'<h3 class="agency">(.*?)</h3>', page, re.S)
            chapter_name = title_case(re.sub(r'^CHAPTER [0-9A-Z]+,?\s*', '', text_of(name.group(1)))) if name else ''
            title_name = f'Chapter {chapter}: {chapter_name}' + (f' ({title_case(text_of(agency.group(1)))})' if agency else '')
            starts = list(START.finditer(page))
            for index, start in enumerate(starts):
                number = start.group(1)
                end = starts[index + 1].start() if index + 1 < len(starts) else page.find('</main>', start.end())
                chunk = page[start.end():end]
                trailer = TRAILER.search(chunk)
                body = chunk[:trailer.start()] if trailer else chunk
                history_match = re.search(r'<div class="history" id="rule\.\.history">\s*<h2>History: </h2>(.*?)</div>', chunk, re.S)
                history = text_of(history_match.group(1)) if history_match else ''
                head = re.search(r'<h1 class="headnote[^"]*">(.*?)</h1>', body, re.S)
                heading = text_of(head.group(1)) if head else ''
                heading = re.sub(r'^' + re.escape(number) + r'\s*', '', heading).rstrip('.').strip()
                text = text_of(re.sub(r'<a [^>]*class="permalink"[^>]*>.*?</a>', ' ', body[head.end():] if head else body))
                status = 'live'
                if 'headnote repealed' in (head.group(0) if head else '') or GONE.match(heading) or GONE.match(text) or not text:
                    status = 'repealed'
                elif 'class="subp repealed"' in body and 'class="subp"' not in body:
                    status = 'repealed'  # every subpart repealed
                register = REGISTER.search(history)
                yield Section(number=number, heading=title_case(heading) if heading.isupper() else heading, text=text, url=BASE + number,
                              title=chapter, title_name=title_name, history=history, status=status,
                              act=f'{register.group(1)} SR {register.group(2)}' if register else '')


ADAPTER = Minnesota()
