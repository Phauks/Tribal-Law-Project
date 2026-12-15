"""Nebraska: the Nebraska Administrative Code, read from the Secretary of State's rules and regulations site (rules.nebraska.gov),
a script application whose own service (rules.nebraska.gov/api) it reads too: the list of titles (api/title/) and each title's
chapters (api/chapter/GetByTitleId/<id>), each with the chapter's text in HTML and the name of its PDF. robots.txt allows
everything. The code is cited by title: section numbers are `<title>:<chapter>-<section>`, cited "<title> Neb. Admin. Code §
<chapter>-<section>"."""
from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://rules.nebraska.gov'
API = SITE + '/api'


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))

DOCUMENT = API + '/fileStorage/GetAsByteArray/{}/{}'
REPEALED, DRAFT = 3, 4  # the site's record statuses: 1 new, 2 amended, 3 repealed, 4 draft, 5 emergency renewed
# A section opens a paragraph with its three-digit number, then a period or its catchline in capitals or title case: "001. SCOPE",
# "001 Definitions", "001 – LICENSES AND FEES", "00 1 . PURPOSE" (a spacing slip), "REG-1-001 NATURE OF THE SALES TAX", "15-001 MUSIC LICENSING AGENCIES".
# A subsection ("001.01") is part of its section.
START = re.compile(r'^(?:REG-\d+-|\d+-)?(\d\s?\d\s?\d)(?:\s?\.(?!\s?\d)|\s+[–—-]\s+|(?=\s+[A-Z(]))\s*(.*)$')
HISTORY = re.compile(r'^\((?:Sections?|Neb\. Rev\. Stat\.|Statutory Authority|Authority)\b.*\d{4}\.?\)\.?$')
SOURCE = re.compile(r'^(?:Source|Statutory Authority|History)\s*:\s*(.*)$')


def paragraphs(fragment: str) -> list[str]:
    fragment = re.sub(r'\s+', ' ', fragment)
    fragment = re.sub(r'(?i)</p>|<br\s*/?>|</h\d>|</li>|</tr>|</div>', '\n', fragment)
    fragment = re.sub(r'(?i)</td>', ' ', fragment)
    return [line for line in (text_of(part) for part in fragment.split('\n')) if line]


def chapter_order(row: dict) -> tuple:
    number = row.get('chapterNumber') or ''
    return (0 if number else 1, [int(part) if part.isdigit() else 0 for part in re.findall(r'\d+', number)], number, row.get('appendixNumber') or '')


def catchline(text: str) -> bool:
    """Capitals or title case: most of the longer words start with a capital letter."""
    words = [word for word in re.findall(r"[A-Za-z][A-Za-z'’-]*", text) if len(word) > 3]
    if not words:
        return bool(text.strip()) and text.strip().isupper()
    return sum(word[0].isupper() for word in words) / len(words) >= 0.75


def split_number(number: str) -> tuple[str, str]:
    title, section = number.split(':', 1)
    return title, section


class Nebraska(Rules):
    STATE = 'NE'
    NAME = 'Nebraska'
    CODE_NAME = 'Nebraska Administrative Code'
    CODE_SHORT = 'Neb. Admin. Code'
    AUTHOR = 'Nebraska Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'nebraska-administrative-code'
    SOURCE_NOTE = "Text read from the Nebraska Secretary of State's rules and regulations site (rules.nebraska.gov), the chapter in force, on Dec. 15, 2026."
    NATION_NAMES = ('Omaha Tribe', 'Omaha Nation', 'Winnebago', 'Ho-Chunk', 'Ponca', 'Santee', 'Sioux', 'Lakota', 'Dakota', 'Pawnee',
                    'Sac and Fox', 'Iowa Tribe', 'Otoe')
    PLACE_NAMES = ('Sioux County', 'Dakota County', 'Dakota City', 'South Dakota', 'North Dakota', 'Sioux City', 'Sioux Falls',
                   'Pawnee County', 'Pawnee City', 'Otoe County', 'village of Winnebago', 'Village of Winnebago', 'Ponca State Park',
                   'city of Ponca', 'City of Ponca', 'Ponca Creek', 'Big Sioux', 'Pawnee Lake')
    CITE_VOLUME = True
    WORKERS = 4

    def short_citation(self, number: str) -> str:
        title, section = split_number(number)
        if '-' not in section:  # a chapter printed without numbered sections, read whole
            return f'{title} {self.CODE_SHORT} ch. {section.removeprefix("app. ")}' if not section.startswith('app.') else f'{title} {self.CODE_SHORT} {section}'
        return f'{title} {self.CODE_SHORT} § {section}'

    def key(self, number: str) -> str:
        title, section = split_number(number)
        slug = lambda text: re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
        return f'{self.KEY_PREFIX}-title-{slug(title)}-{slug(section)}'

    def citation_parts(self, row: dict) -> dict:
        title, section = split_number(row['number'])
        return {'volume': title, 'section': section}

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'titles.json'
        if not listing.exists():
            listing.write_bytes(self.get(API + '/title/'))
        titles = json.loads(listing.read_text())['output']
        failed = self.download_all((f"{API}/chapter/GetByTitleId/{title['id']}", raw / 'titles' / f"{title['id']}.json") for title in titles)
        print(f'NE: {len(titles)} titles, {len(failed)} failed', *failed[:10])
        # A chapter or appendix the site prints only as a PDF.
        pairs = []
        for row in self.chapters(raw):
            if row['recordStatusId'] not in (REPEALED, DRAFT) and len(text_of(row.get('chapterHtml') or '')) < 100 and row.get('pdfBlobName'):
                pairs.append((DOCUMENT.format(row.get('pdfContainerName') or 'chapter-pdfs', urllib.parse.quote(row['pdfBlobName'])),
                              raw / 'pdfs' / row['pdfBlobName']))
        failed = self.download_all(dict(pairs).items())
        print(f'NE: {len(set(pairs))} chapters only in PDF, {len(failed)} failed', *failed[:10])

    def chapters(self, raw: Path) -> list[dict]:
        """Every chapter and appendix record, in title and chapter order, once each."""
        titles = sorted(json.loads((raw / 'titles.json').read_text())['output'], key=lambda title: title['titleNumber'])
        rows, seen = [], set()
        for title in titles:
            path = raw / 'titles' / f"{title['id']}.json"
            if not path.exists():
                raise SystemExit(f"NE title {title['titleNumber']} was not downloaded: run fetch again")
            for row in sorted(json.loads(path.read_text()).get('output') or [], key=chapter_order):
                if row['id'] in seen:
                    continue
                seen.add(row['id'])
                rows.append({**row, 'title': title})
        return rows

    def pdf_text(self, path: Path) -> str:
        cache = path.with_suffix('.txt')
        if not cache.exists():
            cache.write_text(subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'], capture_output=True, text=True).stdout)
        return cache.read_text()

    def parse(self, raw: Path) -> Iterator[Section]:
        """A chapter printed twice (an expired emergency chapter and the chapter adopted after it, 172 NAC 86 and 238 NAC 1) keeps
        the chapter in force, the permanent one before an emergency one."""
        kept: dict[str, tuple] = {}
        for rank, section in self.sections(raw):
            if section.number not in kept or rank < kept[section.number][0]:
                kept[section.number] = (rank, section)
        yield from (section for _, section in kept.values())

    def sections(self, raw: Path) -> Iterator[tuple]:
        for row in self.chapters(raw):
            title, status_id = row['title'], row['recordStatusId']
            chapter = (row.get('chapterNumber') or '').strip()
            appendix = (row.get('appendixNumber') or '').strip()
            if status_id == DRAFT or not (chapter or appendix or row.get('pdfBlobName') or (row.get('chapterHtml') or '').strip()):
                continue
            if status_id == REPEALED:
                continue  # a repealed chapter keeps no text, only its number
            lines = paragraphs(row.get('chapterHtml') or '')
            if len(' '.join(lines)) < 100 and row.get('pdfBlobName') and (raw / 'pdfs' / row['pdfBlobName']).exists():
                lines = [clean(line) for line in self.pdf_text(raw / 'pdfs' / row['pdfBlobName']).splitlines() if line.strip()]
            if not chapter and not appendix:  # a record whose number the site left blank: the text's own "CHAPTER 86"
                printed = next((re.match(r'^CHAPTER\s+(\d+)\b', line, re.I) for line in lines[:5] if re.match(r'^CHAPTER\s+\d+\b', line, re.I)), None)
                chapter = printed.group(1) if printed else ''
                if not chapter and row.get('isEmergency'):
                    continue  # 238 NAC 1's emergency chapter of 2025, a scan with no text, replaced by the chapter of July 6, 2026
            number_base = f"{title['titleNumber']}:{chapter}" if chapter else f"{title['titleNumber']}:app. {appendix or 'A'}"
            name = (row.get('chapterName') or '').strip()
            name = '' if name in ('null', 'None') else name
            title_name = f"Title {title['titleNumber']} - {title['titleName'].strip()}; " + (f'Chapter {chapter}' if chapter else f'Appendix {appendix}') + (f' - {name}' if name else '')
            url = DOCUMENT.format(row.get('pdfContainerName') or 'chapter-pdfs', urllib.parse.quote(row['pdfBlobName'])) if row.get('pdfBlobName') else SITE
            # An emergency chapter past its end date has expired.
            end = (row.get('effectiveEndDate') or '')[:10]
            expired = bool(row.get('isEmergency') and end and end < self.RETRIEVED)
            rank = (0 if not expired else 2) + (1 if row.get('isEmergency') else 0)
            # The chapter's heading lines come before its first section.
            # The section starts are the longest run of candidate lines whose numbers rise by 1 to 100 at each step, so that a
            # stray "500." or "301 Centennial Mall South" in a section's text is not taken for a start.
            candidates = []
            for index, line in enumerate(lines):
                match = START.match(line) if chapter else None
                if match:
                    candidates.append((index, int(re.sub(r'\s', '', match.group(1))), match))
            best: list[int] = []
            chain = [[i] for i in range(len(candidates))]
            for i in range(len(candidates)):
                for j in range(i):
                    if 0 < candidates[i][1] - candidates[j][1] <= 100 and len(chain[j]) + 1 > len(chain[i]):
                        chain[i] = chain[j] + [i]
                if len(chain[i]) > len(best):
                    best = chain[i]
            starts = {candidates[i][0]: candidates[i][2] for i in best}
            sections, current = [], None
            for index, line in enumerate(lines):
                if index in starts:
                    match = starts[index]
                    current = {'number': re.sub(r'\s', '', match.group(1)), 'lines': [match.group(2)], 'history': []}
                    sections.append(current)
                elif current is not None:
                    source = SOURCE.match(line)
                    if source or HISTORY.match(line):
                        current['history'].append(source.group(1) if source else line.strip('()'))
                    else:
                        current['lines'].append(line)
            if not sections:  # no numbered sections: the chapter (or appendix) is read whole
                body = [line for line in lines if not re.match(r'^(?:TITLE|CHAPTER)\b', line, re.I)]
                sections = [{'number': '', 'lines': body, 'history': []}]
            for section in sections:
                number = f"{number_base}-{section['number']}" if section['number'] else number_base
                lead = section['lines'][0] if section['lines'] else ''
                heading, rest = '', lead
                # A catchline is short and set in capitals or title case, and ends at a period, colon or dash ("ELIGIBILITY
                # REQUIREMENTS . The following ..."); a section that opens straight into its text has none.
                split = re.match(r'^(.{1,160}?)\s?(?:[.:]|\s[–—-])(?:\s+|$)(.*)$', lead)
                subsection = r'^\s*' + section['number'] + r'\.\d'
                after = split.group(2) if split else ''
                if section['number'] and split and (catchline(split.group(1)) and (after or len(section['lines']) > 1)
                                                    or re.match(subsection, after or (section['lines'][1] if len(section['lines']) > 1 else ''))):
                    heading, rest = split.group(1).strip(), split.group(2)
                elif section['number'] and catchline(lead) and len(lead) <= 160:
                    heading, rest = lead, ''
                elif not section['number']:
                    heading = name.title() if name.isupper() else name
                text = clean(' '.join([rest] + section['lines'][1:]))
                status = 'live' if text or heading else 'missing'  # 129 NAC's appendices are scanned pages with no text
                if expired or re.match(r'^\[?(?:Repealed|Reserved|Transferred)\b', text or heading, re.I) and len(text) < 300:
                    status = 'repealed'
                effective = (row.get('effectiveDate') or '')[:10]
                yield rank, Section(number=number, heading=heading.title() if heading.isupper() else heading, text=text, url=url,
                              title=f"{title['titleNumber']}:{chapter or 'app. ' + appendix}", title_name=title_name,
                              history='; '.join(section['history']), status=status,
                              act=f"{title['titleNumber']} NAC {chapter} ({effective})" if chapter and effective else '',
                              extra={'chapter_effective': effective})


ADAPTER = Nebraska()
