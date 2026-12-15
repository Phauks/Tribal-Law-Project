"""Nevada: the Nevada Administrative Code, read from the Legislative Counsel Bureau's whole-chapter pages
(leg.state.nv.us/NAC/NAC-<chapter>.html), listed on its table of chapters (NAC/Chapters.html). robots.txt closes only reports,
exhibits, opinions and a few applications to robots. The pages are printed like the statutes' (adapters/nevada.py in the statutes
sweep): each section opens at an anchor (NAC233ASec010), with its number, catchline and authority, "(NRS 233A.050)", then the text,
then the source note. The authority goes with the source note in the history line, and the Reviser's notes are left out."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

BASE = 'https://www.leg.state.nv.us/NAC/'


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace(' ', ' ').replace('\xa0', ' '))


def year_of(text: str) -> int:
    year = int(text)
    return year if year > 100 else (2000 + year if year < 50 else 1900 + year)


class Nevada(Rules):
    STATE = 'NV'
    NAME = 'Nevada'
    CODE_NAME = 'Nevada Administrative Code'
    CODE_SHORT = 'Nev. Admin. Code'
    AUTHOR = 'Legislative Counsel Bureau of Nevada'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'nevada-administrative-code'
    SOURCE_NOTE = "Text read from the Nevada Legislative Counsel Bureau's chapter page for the section (leg.state.nv.us/NAC) on Dec. 15, 2026."
    WORKERS = 4
    NATION_NAMES = ('Paiute', 'Shoshone', 'Washoe Tribe', 'Washoe Indian', 'Goshute', 'Pyramid Lake', 'Walker River', 'Moapa', 'Duck Valley',
                    'Te-Moak', 'Ely Shoshone', 'Yerington', 'Fallon Paiute', 'Reno-Sparks Indian', 'Las Vegas Paiute', 'Summit Lake', 'Winnemucca Indian',
                    'Lovelock Paiute', 'Fort McDermitt', 'Duckwater', 'Yomba', 'Timbisha')
    PLACE_NAMES = ('Washoe County', 'Washoe County School District', 'Washoe Valley', 'Washoe Lake', 'Shoshone County', 'Walker River Basin',
                   'Walker Lake', 'Pyramid Lake Highway', 'city of Yerington', 'City of Yerington', 'Winnemucca Lake', 'City of Winnemucca',
                   'city of Winnemucca', 'Moapa Valley', 'Moapa Valley Water District', 'Lovelock')

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'chapters.json'
        if not listing.exists():
            index = self.get(BASE + 'Chapters.html').decode('windows-1252', 'replace')
            listing.write_text(json.dumps(list(dict.fromkeys(re.findall(r'href="NAC-([0-9A-Z]+)\.html"', index)))))
        chapters = json.loads(listing.read_text())
        failed = self.download_all((f'{BASE}NAC-{chapter}.html', raw / 'chapters' / f'{chapter}.html') for chapter in chapters)
        print(f'NV: {len(chapters)} chapters, {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        for chapter in json.loads((raw / 'chapters.json').read_text()):
            path = raw / 'chapters' / f'{chapter}.html'
            if not path.exists():
                raise SystemExit(f'NV chapter {chapter} was not downloaded: run fetch again')
            page = path.read_bytes().decode('windows-1252', 'replace')
            name_match = re.search(r'<p class="Chapter"[^>]*>(.*?)</p>', page, re.S)
            name = re.sub(r'^Chapter [0-9A-Z]+ - ', '', text_of(name_match.group(1)), flags=re.I) if name_match else ''
            parts = re.split(r'<a\s+name="?(NAC\w+Sec[0-9A-Za-z]+)"?\s*></a>', page)
            for index in range(1, len(parts) - 1, 2):
                anchor, block = parts[index], parts[index + 1]
                block = re.split(r'<p class="(?:DocHeading\d?|COHead\d?|Chapter|Article)"', block)[0]
                space = r'(?:&#8194;|&nbsp;|\s|\u2002|</?span[^>]*>)*'
                number_match = re.search(r'NAC' + space + r'([0-9A-Z]+\.[0-9A-Za-z.]*[0-9A-Za-z])' + space + r'</span>', block)
                if not number_match:
                    continue
                number = clean(number_match.group(1))
                lead = re.search(r'<span\s+class="NACLead">(.*?)</span>', block, re.S)
                heading = text_of(lead.group(1)).rstrip('.') if lead else ''
                notes = re.findall(r'<p class="(?:NACSource|SourceNote)"[^>]*>(.*?)</p>', block, re.S)
                source = ' '.join(text_of(note) for note in notes)
                body = re.split(r'<p class="(?:NACSource|SourceNote|NACReview|NoteToBill|Note)\w*"', block)[0]
                body = re.sub(r'<span\s+class="oldLang">.*?</span>\s*</span>\s*</span>', ' ', body, flags=re.S)
                body = re.sub(r'<span\s+class="NACSection">.*?</span>', ' ', body, count=1, flags=re.S)
                body = re.sub(r'<span\s+class="NACLead">.*?</span>', ' ', body, count=1, flags=re.S)
                body = re.sub(r'</(?:p|td|tr)>', ' ', body)
                text = text_of(body)
                text = re.sub(r'^NAC\s*' + re.escape(number) + r'\s*', '', text)
                found = re.match(r'^\(\s*((?:NRS|Nev\. Const\.|Ch\.|Chapter|Section|Sections|Art\.|Article|§|\d)[^()]*(?:\([^()]*\)[^()]*)*)\)\s*', text)
                authority = f'({found.group(1).strip()})' if found else ''  # "(NRS 233A.050)", the authority printed after the catchline
                text = text[found.end():] if found else text
                history = clean(f'{authority} {source}') if authority else source
                act, enacted = '', None
                regulation = re.search(r'\b(R\d{3}-\d{2})\b', source)
                old = re.search(r'\[([^,\]]+),[^\]]*?eff\. (\d{1,2})-(\d{1,2})-(\d{2,4})', source)
                added = re.search(r'Added to NAC by (.+?)(?:,? by (R\d{3}-\d{2}))?, eff\. (\d{1,2})-(\d{1,2})-(\d{2,4})', source)
                if old and (not added or old.start() < added.start()):
                    act, enacted = f'{old.group(1)}, eff. {old.group(2)}-{old.group(3)}-{old.group(4)}', [year_of(old.group(4)), int(old.group(2)), int(old.group(3))]
                elif added:
                    act = added.group(2) or f'{added.group(1)}, eff. {added.group(3)}-{added.group(4)}-{added.group(5)}'
                    enacted = [year_of(added.group(5)), int(added.group(3)), int(added.group(4))]
                elif regulation:
                    act = regulation.group(1)
                dead = r'^\[?(?:Repealed|Renumbered|Replaced|Expired|Superseded|Reserved)\b'
                status = 'repealed' if re.match(dead, heading, re.I) or re.match(dead, text, re.I) or not text else 'live'
                yield Section(number=number, heading=heading, text=text, url=f'{BASE}NAC-{chapter}.html#{anchor}', title=chapter,
                              title_name=f'NAC chapter {chapter.lstrip("0") or "0"}: {name.title()}' if name else f'NAC chapter {chapter}',
                              history=history, status=status, act=act, enacted=enacted)


ADAPTER = Nevada()
