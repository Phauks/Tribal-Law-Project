"""Iowa: the Iowa Administrative Code, read from the Legislative Services Agency's files on legis.iowa.gov. The agency listing
(law/administrativeRules/agencies) names each agency and the code's publication date; each agency's chapter listing links every
chapter's file, and each chapter's rule listing links every rule's own PDF, which each record links to. The chapter file the
listing calls "RTF" is a Word document (DOCX), read here; the PDF is the official form. robots.txt closes only /chambers/."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://www.legis.iowa.gov'
# A rule's first paragraph: "7—2500.1(17A) Definitions. As used in ...", "441—79.1(249A) Principles ...", "641—1.3 Reserved."
RULE = re.compile(r'^(\d*)\s*[—–-]\s*(\d+\.\d+)(?:\s*(to|and|through)\s*[—–-]?\s*(\d+\.\d+))?(?:\s*\(([^)]*)\))?\s*(.*)$', re.S)
GONE = re.compile(r'^(?:This rule is not adopted|Rescinded|Repealed|Reserved|Transferred|Renumbered|Expired|Omitted|Superseded)\b', re.I)
# The first filing in a rule's source note: "[ARC 0190D, IAB 4/1/26, effective 5/6/26]".
ARC = re.compile(r'ARC (\d+[A-Z]), IAB (\d{1,2})/(\d{1,2})/(\d{2})')


def as_docx(path: Path, raw: Path) -> Path:
    """The chapter's Word file. A few chapters are served as real RTF: LibreOffice turns those into a Word file once."""
    if zipfile.is_zipfile(path):
        return path
    converted = raw / 'converted' / path.parent.name / path.name
    if not converted.exists():
        converted.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / (path.stem + '.rtf')
            shutil.copy(path, source)
            subprocess.run(['soffice', '--headless', '--convert-to', 'docx', '--outdir', folder, str(source)], check=True,
                           capture_output=True, timeout=300)
            shutil.copy(Path(folder) / (path.stem + '.docx'), converted)
    return converted


def paragraphs(path: Path) -> list[str]:
    """The text of each paragraph of a chapter's Word file, in order (table cells too)."""
    document = zipfile.ZipFile(path).read('word/document.xml').decode('utf-8')
    found = []
    for paragraph in re.findall(r'<w:p[ >].*?</w:p>|<w:p/>', document, re.S):
        paragraph = re.sub(r'<w:(?:tab|br|cr)/>', '<w:t> </w:t>', paragraph)
        text = ''.join(re.findall(r'<w:t(?: [^>]*)?>([^<]*)</w:t>', paragraph))
        text = clean(html.unescape(text).replace('\xa0', ' '))
        if text:
            found.append(text)
    return found


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


class Iowa(Rules):
    STATE = 'IA'
    NAME = 'Iowa'
    CODE_NAME = 'Iowa Administrative Code'
    CODE_SHORT = 'Iowa Admin. Code'
    AUTHOR = 'Iowa Legislative Services Agency'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'iowa-administrative-code'
    SOURCE_NOTE = ("Text read from the Iowa Legislative Services Agency's file of the chapter in the Iowa Administrative Code of "
                   "{date} (legis.iowa.gov/law/administrativeRules) on Dec. 15, 2026.")
    NATION_NAMES = ('Meskwaki', 'Sac and Fox', 'Mesquakie', 'Tama Settlement', 'Omaha Tribe', 'Winnebago Tribe', 'Ho-Chunk', 'Ioway', 'Iowa Tribe',
                    'Ponca Tribe', 'Indian settlement')
    PLACE_NAMES = ('Sac County', 'Sac City', 'Winnebago County', 'Pottawattamie County', 'Pottawatomie County', 'Sioux County', 'Sioux City',
                   'Sioux Center', 'Cherokee County', 'Ida County', 'Osceola County', 'Black Hawk County', 'Black Hawk', 'Keokuk County',
                   'Keokuk', 'Wapello County', 'Mahaska County', 'Appanoose County', 'Poweshiek County', 'Winneshiek County', 'Tama County',
                   'city of Tama', 'Tama city', 'Indianola', 'Indian Creek', 'Big Sioux', 'Little Sioux', 'Iowa River', 'Iowa City',
                   'Ottumwa', 'Muscatine', 'Decorah', 'Oskaloosa', 'Cherokee', 'Missouri River')
    WORKERS = 4

    def short_citation(self, number: str) -> str:
        """7-2500.1 -> Iowa Admin. Code r. 7-2500.1"""
        return f'{self.CODE_SHORT} r. {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'agencies.json'
        if not listing.exists():
            page = self.get(SITE + '/law/administrativeRules/agencies').decode('utf-8', 'replace')
            date = re.search(r'chapters\?agency=\d+&pubDate=([0-9-]+)', page).group(1)
            agencies = {}
            for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S):
                link = re.search(r'chapters\?agency=(\d+)&', row)
                cell = re.search(r'<td class="level(\d)">(.*?)</td>', row, re.S)
                if link and cell:
                    agencies[link.group(1)] = {'name': text_of(cell.group(2)), 'level': int(cell.group(1))}
            listing.write_text(json.dumps({'date': date, 'agencies': agencies}))
        listed = json.loads(listing.read_text())
        date = listed['date']
        failed = self.download_all((f'{SITE}/law/administrativeRules/chapters?agency={agency}&pubDate={date}', raw / 'agencies' / f'{agency}.html')
                                   for agency in listed['agencies'])
        pairs = []
        for agency in listed['agencies']:
            path = raw / 'agencies' / f'{agency}.html'
            if not path.exists():
                continue
            for chapter in dict.fromkeys(re.findall(rf'rules\?agency={agency}&chapter=([0-9A-Za-z]+)&', path.read_text(errors='replace'))):
                pairs.append((f'{SITE}/law/administrativeRules/rules?agency={agency}&chapter={chapter}&pubDate={date}',
                              raw / 'rules' / agency / f'{chapter}.html'))
                pairs.append((f'{SITE}/docs/iac/chapter/{date}.{agency}.{chapter}.rtf', raw / 'chapters' / agency / f'{chapter}.docx'))
        failed += self.download_all(pairs)
        print(f"IA: {len(listed['agencies'])} agencies, {len(pairs) // 2} chapters, {len(failed)} failed", *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        listed = json.loads((raw / 'agencies.json').read_text())
        date = listed['date']
        month, day, year = date.split('-')
        self.SOURCE_NOTE = self.SOURCE_NOTE.format(date=f'{int(month)}/{int(day)}/{year}')
        seen = set()
        parent = ''
        for agency, facts in listed['agencies'].items():
            if facts['level'] == 0:
                parent = facts['name']
            agency_name = facts['name'] if facts['level'] == 0 or not parent else f"{parent} / {facts['name']}"
            path = raw / 'agencies' / f'{agency}.html'
            chapters = dict.fromkeys(re.findall(rf'rules\?agency={agency}&chapter=([0-9A-Za-z]+)&', path.read_text(errors='replace')))
            for chapter in chapters:
                rules_page = (raw / 'rules' / agency / f'{chapter}.html').read_text(errors='replace')
                links = {}
                for row in re.findall(r'<tr[^>]*>(.*?)</tr>', rules_page, re.S):
                    cite = re.search(r'<td>\s*(\d+)\.([0-9A-Za-z]+\.[0-9A-Za-z]+)\s+([^<]*)</td>', row)
                    pdf = re.search(r'href="(/docs/iac/rule/[^"]+\.pdf)"', row)
                    if cite:
                        links[f'{cite.group(1)}-{cite.group(2)}'] = (SITE + pdf.group(1) if pdf else '', text_of(cite.group(3)))
                docx = raw / 'chapters' / agency / f'{chapter}.docx'
                yield from self.chapter(paragraphs(as_docx(docx, raw)), agency, chapter, agency_name, links, seen)

    def chapter(self, lines: list[str], agency: str, chapter: str, agency_name: str, links: dict, seen: set) -> Iterator[Section]:
        chapter_name, division = '', ''
        current = None

        def finish():
            if current is None:
                return None
            number, heading, body, notes, statutes = current
            text = clean(' '.join(body))
            history = clean(' '.join(notes))
            first = ARC.search(history)
            enacted = None
            if first:
                short = int(first.group(4))
                enacted = [(2000 if short < 50 else 1900) + short, int(first.group(2)), int(first.group(3))]
            status = 'repealed' if not text or GONE.match(heading) or GONE.match(text) else 'live'
            names = ' / '.join(part for part in (agency_name, f'Chapter {chapter}' + (f' {chapter_name}' if chapter_name else ''), division) if part)
            url = links.get(number, ('', ''))[0] or f'{SITE}/law/administrativeRules/rules?agency={agency}&chapter={chapter}'
            return Section(number=number, heading=heading, text=text, url=url, title=f'{agency}-{chapter}', title_name=names,
                           history=history, status=status, act=f'ARC {first.group(1)}' if first else '', enacted=enacted,
                           extra={'statutes': statutes} if statutes else {})

        for index, line in enumerate(lines):
            match = RULE.match(line)
            # The agency number is misprinted now and then ("1371—3.4" for 371—3.4, "—38.1 to —38.11 Reserved." for 191—38.1 ...).
            printed = match.group(1) if match else None
            if match and printed in (agency, '', '1' + agency) and match.group(2).split('.')[0] == chapter:
                section = finish()
                if section and section.number not in seen:
                    seen.add(section.number)
                    yield section
                current = None
                rest = match.group(6).strip()
                if match.group(3):
                    # "161—3.7 to 3.11 Reserved.", "11—1.5 and 1.6Reserved.": one entry for each number, none read.
                    first, last = (int(part) for part in (match.group(2).split('.')[1], match.group(4).split('.')[1]))
                    numbers = range(first, last + 1) if match.group(3) != 'and' else (first, last)
                    for item in numbers:
                        number = f'{agency}-{chapter}.{item}'
                        if number not in seen:
                            seen.add(number)
                            yield Section(number=number, heading=rest.rstrip('.'), text='', title=f'{agency}-{chapter}',
                                          url=links.get(number, ('', ''))[0] or f'{SITE}/law/administrativeRules/rules?agency={agency}&chapter={chapter}',
                                          title_name=f'{agency_name} / Chapter {chapter}', status='repealed')
                    continue
                number = f'{agency}-{match.group(2)}'
                listed = links.get(number, ('', ''))[1].rstrip('.').strip()
                if listed and rest.startswith(listed):
                    heading, first_text = listed, rest[len(listed):].lstrip('.').strip()
                else:
                    # The catchline runs to its first period followed by a space and more text (or to the end): "Definitions. As used ...".
                    split = re.match(r'^(.*?\.)(?:\s+(.*))?$', rest, re.S)
                    heading, first_text = (split.group(1).rstrip('.').strip(), split.group(2) or '') if split else (rest, '')
                current = [number, heading, [first_text] if first_text else [], [], match.group(5) or '']
                continue
            if current is None:
                if re.match(r'^CHAPTER \S+$', line, re.I):
                    continue
                if not chapter_name and line.isupper():
                    chapter_name = line.title()
                continue
            if re.match(r'^\[.*\]$', line, re.S):
                if line.startswith('[Filed'):
                    # The chapter's own filing list follows its last rule.
                    section = finish()
                    if section and section.number not in seen:
                        seen.add(section.number)
                        yield section
                    current = None
                    continue
                current[3].append(line)
                continue
            if re.match(r'^(?:This|These) rules? (?:is|are) intended to implement\b', line):
                current[3].insert(0, line)
                continue
            if re.match(r'^DIVISION [IVXLC]+$', line) or (line.isupper() and len(line) < 120 and re.match(r'^DIVISION\b', line)):
                division = line
                continue
            current[2].append(line)
        section = finish()
        if section and section.number not in seen:
            seen.add(section.number)
            yield section


ADAPTER = Iowa()
