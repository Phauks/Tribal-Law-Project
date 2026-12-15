"""Louisiana: the Louisiana Administrative Code, read from the Office of the State Register's Word file of each title (or of a title's
volume or part), listed on its Louisiana Administrative Code page (doa.la.gov/doa/osr/louisiana-administrative-code/). The host has no
robots.txt and its website disclaimer sets no terms on reading. The files mark every heading with a paragraph style (Part, Chapter,
Section, AuthorityNote, HistoricalNote), which the parser follows. There is no page for one section, so each record links to the
Word file its section was read from (the address changes when the State Register posts a new edition of the file)."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import zipfile
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://www.doa.la.gov'
PAGE = SITE + '/doa/osr/louisiana-administrative-code/'
SECTION = re.compile(r'^§§?\s*(\d+[A-Z]?(?:\.\d+)*(?:\.?\s*[-–]\s*\d+[A-Z]?(?:\.\d+)*)?)\.?\s*(.*)$')
REGISTER = re.compile(r'\bLR (\d+):(\d+)(?:[^()]*?)\((?:([A-Z][a-z]+)\.?\s+)?(?:\d{1,2},\s*)?(\d{4})\)')
MONTHS = {name: number for number, name in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                                      'September', 'October', 'November', 'December'), 1)}
GONE = re.compile(r'^\[?(?:Repealed|Reserved|Expired|Transferred|Renumbered|Recodified|Vacated|Moved)\b', re.I)


def paragraphs(path: Path) -> list[tuple[str, str]]:
    xml = zipfile.ZipFile(path).read('word/document.xml').decode('utf-8', 'replace')
    out = []
    for paragraph in re.findall(r'<w:p[ >].*?</w:p>', xml, re.S):
        paragraph = re.sub(r'<w:(?:tab|br|cr)\b[^>]*/>', '<w:t> </w:t>', paragraph)
        text = clean(html.unescape(''.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>', paragraph))).replace('\xa0', ' '))
        style = re.search(r'<w:pStyle w:val="([^"]+)"', paragraph)
        if text:
            out.append((style.group(1) if style else '', text))
    return out


class Louisiana(Rules):
    STATE = 'LA'
    NAME = 'Louisiana'
    CODE_NAME = 'Louisiana Administrative Code'
    CODE_SHORT = 'La. Admin. Code'
    AUTHOR = 'Louisiana Office of the State Register'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'louisiana-administrative-code'
    SOURCE_NOTE = ("Text read from the Louisiana Office of the State Register's Word file of the section's title of the Louisiana "
                   'Administrative Code (doa.la.gov/doa/osr/louisiana-administrative-code) on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Chitimacha', 'Coushatta', 'Tunica', 'Biloxi', 'Choctaw', 'Houma', 'Caddo', 'Adai', 'Clifton Choctaw', 'Atakapa',
                    'Ishak', 'Natchitoches', 'Opelousas', 'Avoyel', 'Bayougoula', 'Washa', 'Chawasha', 'Pointe-au-Chien', 'Grand Caillou', 'Dulac')
    PLACE_NAMES = ('Caddo Parish', 'parish of Caddo', 'Parish of Caddo', 'Caddo Lake', 'Caddo-Bossier', 'Natchitoches Parish', 'parish of Natchitoches',
                   'Parish of Natchitoches', 'city of Natchitoches', 'City of Natchitoches', 'Natchitoches Parish School', 'city of Opelousas',
                   'city of Houma', 'Avoyelles', 'Tunica-Biloxi Indian Reservation Road', 'Biloxi Marsh', 'Coushatta, Louisiana', 'town of Coushatta',
                   'Town of Coushatta', 'Bayou Lafourche', 'Pointe-au-Chien Wildlife', 'Caddo Levee', 'Ouachita', 'Tensas',
                   'Atchafalaya', 'Catahoula', 'Tangipahoa', 'Natchitoches Parish Port')

    def short_citation(self, number: str) -> str:
        """"33:I.101" (the code's own "LAC 33:I.101") -> "La. Admin. Code tit. 33, pt. I, § 101"."""
        match = re.match(r'^(\d+):([IVXLC]+)\.(.+)$', number)
        if match:
            return f'{self.CODE_SHORT} tit. {match.group(1)}, pt. {match.group(2)}, § {match.group(3)}'
        match = re.match(r'^(\d+):(.+)$', number)
        return f'{self.CODE_SHORT} tit. {match.group(1)}, § {match.group(2)}' if match else f'{self.CODE_SHORT} § {number}'

    def contents(self) -> list[dict]:
        page = self.get(PAGE).decode('utf-8', 'replace')
        files, seen = [], set()
        for href, label in re.findall(r'<a [^>]*href="(/media/[^"]+\.docx)"[^>]*>(.*?)</a>', page, re.S):
            label = clean(html.unescape(re.sub(r'<[^>]+>', ' ', label)))
            if href in seen:
                continue  # Title 35 and Title 46:XLI share one file
            seen.add(href)
            files.append({'href': href, 'label': label})
        return files

    @staticmethod
    def local(raw: Path, entry: dict) -> Path:
        return raw / 'titles' / urllib.parse.unquote(entry['href']).rsplit('/', 1)[1]

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        files = json.loads(listing.read_text())
        names = [self.local(raw, entry).name for entry in files]
        if len(set(names)) != len(names):
            raise SystemExit('LA: two files share a name; give local() the folder too')
        failed = self.download_all((SITE + entry['href'], self.local(raw, entry)) for entry in files)
        bad = [entry['href'] for entry in files if self.local(raw, entry).exists() and not zipfile.is_zipfile(self.local(raw, entry))]
        print(f'LA: {len(files)} Word files; {len(failed)} failed, {len(bad)} not Word files', *(failed + bad)[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for entry in json.loads((raw / 'contents.json').read_text()):
            path = self.local(raw, entry)
            if not path.exists():
                raise SystemExit(f"LA file {entry['href']} was not downloaded: run fetch again")
            for section in self.split(paragraphs(path), SITE + entry['href'], entry['label']):
                if section.number in seen:
                    continue
                seen.add(section.number)
                yield section

    def split(self, lines: list[tuple[str, str]], url: str, label: str = '') -> Iterator[Section]:
        # The file's label ("Title 33:III, Environmental Quality: Air") names its title when no Title1 paragraph does.
        named = re.match(r'^Title (\d+)(?::([IVXLC]+))?,?\s*(.*)$', label)
        title, title_name = (named.group(1), named.group(3)) if named else ('', '')
        part, part_name, chapter, subchapter = (named.group(2) or '') if named else '', '', '', ''
        sections = []  # [number, heading, text, authority/history, division names]
        in_notes = False
        for style, text in lines:
            if style in ('Part', 'TOCPart'):  # a part's head is styled Part, or TOCPart when its table of contents follows it
                match = re.match(r'^Part\.?\s+([IVXLC]+)\b\.?\s*(.*)$', text)
                if match:
                    part, part_name, chapter, subchapter = match.group(1), match.group(2), '', ''
                    if sections:
                        sections[-1][5] = True
                    continue
            if style.startswith('TOC') or style in ('Header', 'Footer'):
                continue
            if style == 'Title1':
                match = re.match(r'^Title\s+(\d+)', text)
                title = match.group(1) if match else title
                continue
            if style == 'Title2':
                title_name = text.title() if text.isupper() else text
                continue
            if style in ('Chapter', 'Subchapter', 'Subpart'):
                if re.match(r'^Subchapter\b', text):
                    subchapter = text
                else:
                    chapter, subchapter = text, ''
                in_notes = False
                if sections:
                    sections[-1][5] = True  # a section's text ends at the next heading
                continue
            head = SECTION.match(text) if style == 'Section' or (not style and text.startswith('§')) else None
            if style == 'Section' and head:
                number = re.sub(r'\.?\s*[-–]\s*', '-', head.group(1))
                names = [f'Title {title}: {title_name}' if title else '', f'Part {part}. {part_name}' if part else '', chapter, subchapter]
                sections.append([f'{title}:{part}.{number}' if part else f'{title}:{number}', head.group(2).strip(), [], [],
                                 ' / '.join(name for name in names if name), False])
                in_notes = False
                continue
            if not sections or sections[-1][5]:
                continue
            if style in ('AuthorityNote', 'HistoricalNote') or re.match(r'^(?:AUTHORITY|HISTORICAL) NOTE:', text):
                sections[-1][3].append(text)
                in_notes = True
                continue
            if in_notes:
                # Text after a section's notes, before the next heading, is an editor's note or a stray line: not the rule's.
                continue
            sections[-1][2].append(text)
        for number, heading, text_lines, notes, names, _ in sections:
            text = ' '.join(text_lines)
            history = ' '.join(notes)
            historical = ' '.join(note for note in notes if note.startswith('HISTORICAL'))
            first = REGISTER.search(historical)
            enacted = None
            if first:
                enacted = [int(first.group(4))] + ([MONTHS[first.group(3)]] if first.group(3) in MONTHS else [])
            status = 'repealed' if GONE.match(heading) or not text or '-' in number.rsplit('.', 1)[-1] else 'live'
            yield Section(number=number, heading=heading.rstrip('.'), text=text, url=url, title=number.rsplit('.', 1)[0] if '.' in number else number.split(':')[0],
                          title_name=names, history=history, status=status,
                          act=f'LR {first.group(1)}:{first.group(2)}' if first else '', enacted=enacted)


ADAPTER = Louisiana()
