"""New Mexico: the New Mexico Statutes Annotated 1978, read from the chapter PDFs that the New Mexico Compilation Commission
publishes on NMOneSource (nmonesource.com), its free official site.

NMOneSource answers scripts with a check that it is "for people, not programs", so the PDFs are saved one chapter at a time in a
person's browser and copied into `raw/pdfs/` as nmsa-chapter-<chapter>.pdf. fetch() only checks that every chapter is there and
lists the ones that are not, with the page to save each from.

Each chapter PDF prints a section as its number and catchline, the text, a "History:" line and then the publisher's ANNOTATIONS
(notes, cross references, case notes). Only the number, catchline, text and history line are kept. The site has no stable
address for one section, so each record links to its chapter's page."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Iterator

from adapters.base import State
from core import Section, clean

SITE = 'https://nmonesource.com'
# Chapter -> NMOneSource item number, from the site's list of chapters (nmonesource.com/nmos/nmsa/en/nav_alpha.do), Dec. 13, 2026.
CHAPTERS = {
    '1': 4351, '2': 4359, '3': 4362, '4': 4372, '5': 4376, '6': 4381, '7': 4340, '8': 4354, '9': 4357, '10': 4364, '11': 4370,
    '12': 4374, '13': 4378, '14': 4383, '15': 4387, '16': 4390, '17': 4341, '18': 4346, '19': 4350, '20': 4356, '21': 4361,
    '22': 4368, '22A': 4377, '23': 4380, '24': 4384, '24A': 18973, '25': 4391, '26': 4355, '27': 4358, '28': 4365, '29': 4367,
    '30': 4371, '31': 4379, '32': 4385, '32A': 4389, '33': 4396, '34': 4399, '35': 4360, '36': 4363, '37': 4366, '38': 4369,
    '39': 4373, '40': 4375, '41': 4382, '42': 4386, '42A': 4392, '43': 4395, '44': 4388, '45': 4393, '46': 4401, '46A': 4405,
    '46B': 4406, '47': 4408, '48': 4413, '49': 4416, '50': 4420, '51': 4425, '52': 4394, '53': 4400, '54': 4404, '55': 4411,
    '56': 4418, '57': 4423, '58': 4426, '59': 4435, '59A': 4438, '60': 4443, '61': 4397, '62': 4407, '63': 4412, '64': 4414,
    '65': 4417, '66': 4422, '67': 4429, '68': 4434, '69': 4437, '70': 4440, '71': 4398, '72': 4402, '73': 4409, '74': 4415,
    '75': 4421, '76': 4424, '77': 4427,
}
NUMBER = r'\d+[A-Z]?-\d+[A-Z]?-\d+(?:\.\d+)?[A-Z]?'
START = re.compile(rf'^({NUMBER})\.\s+(.*)$')
ARTICLE = re.compile(r'^ARTICLE (\d+[A-Z]?)\s*$')
HISTORY = re.compile(r'^History:\s*(.*)$')
NOTES = re.compile(r'^\s*ANNOTATIONS\s*$')
GONE = re.compile(r'^\[?(?:These sections (?:were|are)|This section (?:was|is)|Repealed|Recompiled|Renumbered|Transferred|Expired|Reserved|Omitted|Obsolete|Superseded)\b', re.I)
LAWS = re.compile(r'(?:Laws|enacted by) (\d{4})(?:-\d{2,4})?(?:\s*\([^)]*\))?,\s*(?:ch\.\s*(\d+[A-Z]?)|p\.\s*(\d+))', re.I)


class NewMexico(State):
    STATE = 'NM'
    NAME = 'New Mexico'
    CODE_NAME = 'New Mexico Statutes Annotated 1978'
    CODE_SHORT = 'N.M. Stat. Ann.'
    AUTHOR = 'New Mexico Compilation Commission'
    EDITION = 2026
    RETRIEVED = '2026-12-13'
    KEY_PREFIX = 'new-mexico-statutes'
    SOURCE_NOTE = ("Text read from the New Mexico Compilation Commission's PDF of the section's chapter of the New Mexico Statutes "
                   "Annotated 1978 on NMOneSource (nmonesource.com) on Dec. 13, 2026; the publisher's annotations are left out.")
    NATION_NAMES = ('Navajo', 'Diné', 'Apache', 'Jicarilla', 'Mescalero', 'Fort Sill Apache', 'Acoma', 'Cochiti', 'Isleta', 'Jemez',
                    'Laguna', 'Nambé', 'Nambe', 'Ohkay Owingeh', 'San Juan Pueblo', 'Picuris', 'Pojoaque', 'Sandia', 'San Felipe',
                    'San Ildefonso', 'Santa Ana', 'Santa Clara', 'Santo Domingo', 'Kewa', 'Taos Pueblo', 'Tesuque', 'Zia', 'Zuni',
                    'Ute Mountain', 'Chapter house', 'chapters of the Navajo')
    PLACE_NAMES = ('Taos county', 'county of Taos', 'town of Taos', 'Taos Ski Valley', 'Jemez Springs', 'Jemez River', 'Jemez Mountains',
                   'Sandia Mountains', 'Sandia National Laboratories', 'Sandia Peak', 'Sandia Crest', 'Sandia Park', 'Cochiti Lake',
                   'Cochiti Dam', 'Zuni Mountains', 'Navajo Dam', 'Navajo Lake', 'Navajo Reservoir', 'Navajo Mine', 'Apache Creek',
                   'Apache Canyon', 'Laguna Vista', 'Isleta Boulevard', 'Santa Clara Canyon', 'Mescalero Sands', 'Pojoaque Valley',
                   'Pojoaque Valley school', 'Nambe Lake')
    WORKERS = 1

    def page_of(self, chapter: str) -> str:
        return f'{SITE}/nmos/nmsa/en/item/{CHAPTERS[chapter]}/index.do'

    def fetch(self, raw: Path) -> None:
        missing = [chapter for chapter in CHAPTERS if not (raw / 'pdfs' / f'nmsa-chapter-{chapter}.pdf').exists()]
        print(f'NM: {len(CHAPTERS) - len(missing)} of {len(CHAPTERS)} chapter PDFs in {raw / "pdfs"}')
        for chapter in missing:
            print(f'  missing chapter {chapter}: save the PDF from {self.page_of(chapter)} as nmsa-chapter-{chapter}.pdf')

    def lines(self, path: Path) -> list[str]:
        cache = path.with_suffix('.txt')
        if not cache.exists():
            cache.write_text(subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'], capture_output=True, text=True,
                                            check=True).stdout)
        return cache.read_text().replace('\f', '\n').split('\n')

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for chapter in CHAPTERS:
            path = raw / 'pdfs' / f'nmsa-chapter-{chapter}.pdf'
            if not path.exists():
                raise SystemExit(f'NM chapter {chapter} is missing: run fetch to list what to save')
            chapter_name, article, article_name = '', '', ''
            url = self.page_of(chapter)
            current = None  # dict: number, heading lines, heading done, text lines, history, label
            state = 'none'  # chapter-head, article-head, heading, text, history, notes
            lines = self.lines(path)

            def finish(item):
                if item is None or item['number'] in seen:
                    return None
                seen.add(item['number'])
                heading = clean(' '.join(item['heading'])).rstrip('.').strip()
                text = clean(' '.join(item['text']))
                history = clean(' '.join(item['history']))
                status = 'repealed' if GONE.match(heading) or (GONE.match(text) and len(text) < 300) else ('live' if text else 'reserved')
                act, enacted = '', None
                laws = LAWS.search(history)
                if laws:
                    act = f'{laws.group(1)}-{laws.group(2)}' if laws.group(2) else f'{laws.group(1)}-p{laws.group(3)}'
                    enacted = [int(laws.group(1))]
                return Section(number=item['number'], heading=heading, text=text, url=url, title=chapter, title_name=item['label'],
                               history=history, status=status, act=act, enacted=enacted)

            for index, line in enumerate(lines):
                stripped = line.strip()
                if index < 6 and not chapter_name and stripped.upper().startswith('CHAPTER'):
                    state = 'chapter-head'
                    continue
                if state == 'chapter-head' and stripped:
                    chapter_name, state = stripped, 'none'
                    continue
                article_match = ARTICLE.match(line)
                if article_match:
                    article, state = article_match.group(1), 'article-head'
                    continue
                if state == 'article-head' and stripped:
                    article_name, state = stripped, 'none'
                    continue
                start = START.match(line)
                if start:
                    section = finish(current)
                    if section:
                        yield section
                    label = ' / '.join(part for part in (f'Chapter {chapter} - {chapter_name}' if chapter_name else f'Chapter {chapter}',
                                                         f'Article {article} - {article_name}' if article else '') if part)
                    heading = start.group(2).strip()
                    current = {'number': start.group(1), 'heading': [heading], 'text': [], 'history': [], 'label': label}
                    state = 'text' if heading.endswith('.') else 'heading'
                    continue
                if current is None:
                    continue
                if NOTES.match(line):
                    state = 'notes'
                    continue
                history = HISTORY.match(stripped)
                if history and state in ('heading', 'text'):
                    current['history'].append(history.group(1))
                    state = 'history'
                    continue
                if state == 'heading':
                    if not stripped:
                        state = 'text'
                    elif line.startswith(' '):
                        state = 'text'
                        current['text'].append(stripped)
                    else:
                        current['heading'].append(stripped)
                        if stripped.endswith('.'):
                            state = 'text'
                elif state == 'text':
                    if stripped:
                        current['text'].append(stripped)
                elif state == 'history':
                    if stripped:
                        current['history'].append(stripped)
                    else:
                        state = 'notes'
            section = finish(current)
            if section:
                yield section


ADAPTER = NewMexico()
