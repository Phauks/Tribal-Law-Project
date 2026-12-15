"""New Mexico: the New Mexico Administrative Code, read from the State Records Center and Archives (srca.nm.gov), which publishes
it. Each title's page on srca.nm.gov (robots.txt allows everything) shows the title's chapters from the Commission's RealFile document
store, which the page reads from prod-rf-lambda.rtssaas.com: GetWidgetFiles lists a folder's chapters and parts, and every part is
filed there as an HTML file (and a PDF) at a public address, PublicFiles/<account>/<file id>/<name>. The adapter reads the same
listing the page reads, then each part's HTML file. A part holds its sections one after another, each followed by its bracketed
history note ("[8.10.2.7 NMAC - Rp, 8.10.2.7 NMAC, 3/31/2010; A, 9/29/2015]"); the part's own history ("HISTORY OF 8.10.2 NMAC")
closes it and is left out. Three parts are filed as PDFs only (5.7.25, 6.64.14, 8.14.19) and are read from them. Each record links to
its part's HTML file in the store, the file the title page's "Open File" opens (the address changes when a new version is filed).
Checked Dec. 15, 2026: of the 39,217 section numbers the parts' own history notes name, all but 33 were split out (misprints in the
files: "8.10.1.18" heading a section of part 8.10.2, notes citing the wrong section)."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://www.srca.nm.gov'
TITLES = SITE + '/nmac-home/nmac-titles/'
LAMBDA = 'https://prod-rf-lambda.rtssaas.com/'
WIDGET = re.compile(r'<div class="rf-table"[^>]*data-account-guid="([^"]+)"[^>]*data-folder-id="([^"]+)"[^>]*data-widget-id="([^"]+)"')
PART_FILE = re.compile(r'^(\d{2})\.(\d{3})\.(\d{4})([a-z]?)\s*\.(html?|pdf)$', re.I)
DATE = re.compile(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def part_number(name: str) -> str:
    """'08.010.0002.html' -> '8.10.2'; '04.010.0019a.html' -> '4.10.19a'."""
    match = PART_FILE.match(name)
    return f'{int(match.group(1))}.{int(match.group(2))}.{int(match.group(3))}{match.group(4).lower()}'


def part_files(contents: dict) -> dict:
    """Each part's file, {part number: file entry}: its HTML file, or its PDF when the store holds no HTML file for it. Attachments
    filed beside a part (appendices and forms, "13.009.0015.19.pdf", "17.012.0720 - pg 88-115.pdf") are not parts. Part 19.15.26 is filed twice, as
    .htm and .html."""
    parts = {}
    for file in contents['files']:
        match = PART_FILE.match(file['name'])
        if not match:
            continue
        number = part_number(file['name'])
        is_html = match.group(5).lower() != 'pdf'
        held = parts.get(number)
        held_html = bool(held) and not held['name'].lower().endswith('.pdf')
        if not held or (is_html and not held_html) or (is_html == held_html and (file.get('uploaded') or 0) > (held.get('uploaded') or 0)):
            parts[number] = file  # the HTML file before the PDF; of two, the one filed last
    return parts


def number_order(number: str) -> list:
    return [(int(part) if part.isdigit() else 0, part) for part in re.findall(r'\d+|[A-Za-z]+', number)]


def year_of(text: str) -> int:
    year = int(text)
    return year if year > 100 else (2000 + year if year < 50 else 1900 + year)


def lines_of(path: Path) -> list[str]:
    """A part's paragraphs, one a line, from its HTML file (Word's HTML) or, when it has none, its PDF."""
    if path.suffix.lower() == '.pdf':
        text = subprocess.run(['pdftotext', '-enc', 'UTF-8', str(path), '-'], capture_output=True, check=True).stdout.decode('utf-8', 'replace')
        return [line for line in (clean(line.replace('\xa0', ' ')) for line in text.splitlines()) if line]
    data = path.read_bytes()
    charset = re.search(rb'charset=["\']?([\w-]+)', data[:4000])
    page = data.decode(charset.group(1).decode() if charset else 'cp1252', 'replace')
    body = page[page.lower().find('<body'):] if '<body' in page.lower() else page
    body = re.sub(r'<!--.*?-->', ' ', body, flags=re.S)
    body = re.sub(r'\s+', ' ', body)
    body = re.sub(r'(?i)</?(?:p|div|tr|li|h\d|br|table|td)\b[^>]*>', '\n', body)
    body = html.unescape(re.sub(r'<[^>]+>', '', body)).replace('\xa0', ' ')
    return [line for line in (clean(line) for line in body.split('\n')) if line]


ABBREVIATION = re.compile(r'(?:\b[A-Za-z]|\bNo|\bDept|\bSt|\bInc|\bCo|\bU\.S|\bvs?)$')


def split_heading(first: str, more: bool) -> tuple[str, str]:
    """'DEFINITIONS: In this part ...' -> ('DEFINITIONS', 'In this part ...'): the catchline runs to the first colon or full stop
    (a few are bracketed, "[ADMINISTRATION OF OATHS:]"). A line with neither is the catchline when it is in capitals or the text
    starts on the next line (`more`)."""
    for mark in re.finditer(r'[:.](?=[\s\]]|$)', first):
        if mark.start() > 400:
            break
        if mark.group(0) == '.' and ABBREVIATION.search(first[:mark.start()]):
            continue
        heading, rest = first[:mark.start()].strip(), first[mark.end():].strip()
        if heading.startswith('[') and rest.startswith(']'):
            heading, rest = heading[1:], rest[1:].strip()
        return heading, rest
    if first and len(first) <= 400 and (more or not re.search(r'[a-z]', first)):
        return first.strip(), ''
    return '', first.strip()


class NewMexico(Rules):
    STATE = 'NM'
    NAME = 'New Mexico'
    CODE_NAME = 'New Mexico Administrative Code'
    CODE_SHORT = 'N.M. Code R.'
    AUTHOR = 'New Mexico State Records Center and Archives'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'new-mexico-administrative-code'
    SOURCE_NOTE = ("Text read from the New Mexico State Records Center and Archives' file of the part (srca.nm.gov, New Mexico "
                   "Administrative Code) on Dec. 15, 2026.")
    WORKERS = 4
    NATION_NAMES = ('Navajo', 'Diné', 'Apache', 'Jicarilla', 'Mescalero', 'Fort Sill Apache', 'Acoma', 'Cochiti', 'Isleta', 'Jemez',
                    'Laguna', 'Nambé', 'Nambe', 'Ohkay Owingeh', 'San Juan Pueblo', 'Picuris', 'Pojoaque', 'Sandia', 'San Felipe',
                    'San Ildefonso', 'Santa Ana', 'Santa Clara', 'Santo Domingo', 'Kewa', 'Taos Pueblo', 'Tesuque', 'Zia', 'Zuni',
                    'Ute Mountain', 'Chapter house', 'chapters of the Navajo')
    PLACE_NAMES = ('Taos county', 'county of Taos', 'town of Taos', 'Taos Ski Valley', 'Jemez Springs', 'Jemez River', 'Jemez Mountains',
                   'Sandia Mountains', 'Sandia National Laboratories', 'Sandia Peak', 'Sandia Crest', 'Sandia Park', 'Cochiti Lake',
                   'Cochiti Dam', 'Zuni Mountains', 'Navajo Dam', 'Navajo Lake', 'Navajo Reservoir', 'Navajo Mine', 'Apache Creek',
                   'Apache Canyon', 'Laguna Vista', 'Isleta Boulevard', 'Santa Clara Canyon', 'Mescalero Sands', 'Pojoaque Valley',
                   'Pojoaque Valley school', 'Nambe Lake')

    def short_citation(self, number: str) -> str:
        return f'N.M. Code R. § {number}'

    @staticmethod
    def file_url(account: str, file: dict) -> str:
        return LAMBDA + f"PublicFiles/{account}/{file['id']}/{urllib.parse.quote(file['name'])}"

    def folder(self, widget: dict, folder_id: str) -> dict:
        query = urllib.parse.urlencode({'widgetId': widget['widget'], 'folderId': folder_id, 'rootFolderId': widget['root'],
                                        'accountGUID': widget['account']})
        answer = json.loads(self.get(LAMBDA + 'GetWidgetFiles?' + query))
        if answer.get('status') != 'ok':
            raise RuntimeError(f'GetWidgetFiles {folder_id}: {answer.get("message")}')
        return answer['data']

    def title_contents(self, url: str) -> dict:
        page = self.get(url).decode('utf-8', 'replace')
        found = WIDGET.search(page)
        if not found:
            raise RuntimeError(f'no RealFile table on {url}')
        widget = {'account': found.group(1), 'root': found.group(2), 'widget': found.group(3)}
        name = re.search(r'<h3>(.*?)</h3>', page, re.S)
        files, todo, folders = [], [(widget['root'], [])], []
        while todo:
            folder_id, path = todo.pop(0)
            data = self.folder(widget, folder_id)
            for item in data['folders']:
                todo.append((item['folderId'], path + [item['name']]))
                folders.append(path + [item['name']])
            for item in data['files']:
                files.append({'name': item['name'], 'id': (item.get('linkGUID') if (item.get('isShortcut') or {}).get('data') == [1]
                                                           and item.get('linkGUID') else item['fileId']),
                              'heading': item['metadata'].get('5') or '', 'uploaded': item.get('uploaded'), 'folders': path})
        return {'url': url, 'name': text_of(name.group(1)) if name else '', 'widget': widget, 'folders': folders, 'files': files}

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            page = self.get(TITLES).decode('utf-8', 'replace')
            urls = sorted(set(re.findall(r'href="(https://www\.srca\.nm\.gov/nmac-home/nmac-titles/title-\d+-[^"/]*/)"', page)),
                          key=lambda url: int(re.search(r'title-(\d+)', url).group(1)))
            titles = {}
            with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
                for url, contents in zip(urls, pool.map(self.title_contents, urls)):
                    title = re.search(r'title-(\d+)', url).group(1)
                    titles[title] = contents
                    print(f"NM: title {title}: {len(contents['folders'])} folders, {len(contents['files'])} files", flush=True)
            listing.write_text(json.dumps(titles, indent=1))
        titles = json.loads(listing.read_text())
        pairs = []
        for title, contents in titles.items():
            account = contents['widget']['account']
            for file in part_files(contents).values():
                pairs.append((self.file_url(account, file), raw / 'parts' / file['name'].replace(' ', '')))
        failed = self.download_all(pairs)
        print(f'NM: {len(titles)} titles, {len(pairs)} part files; {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        titles = json.loads((raw / 'contents.json').read_text())
        for title in sorted(titles, key=int):
            contents = titles[title]
            account = contents['widget']['account']
            parts = part_files(contents)
            if not contents['name']:  # title 6's page prints its name in no <h3>: take it from the page's address
                slug = re.search(r'title-\d+-([^/]+)', contents['url']).group(1).split('-')
                contents['name'] = ' '.join(word if word in ('and', 'of', 'the') else word.capitalize() for word in slug)
            for number in sorted(parts, key=number_order):
                file = parts[number]
                path = raw / 'parts' / file['name'].replace(' ', '')
                if not path.exists():
                    raise SystemExit(f'NM part {number} was not downloaded: run fetch again')
                chapter = file['folders'][0] if file['folders'] else ''
                name = '; '.join(filter(None, [f"Title {title}: {contents['name']}" if contents['name'] else f'Title {title}',
                                               clean(chapter), f"Part {number.rsplit('.', 1)[1]}: {clean(file['heading'])}"]))
                yield from self.part_sections(number, lines_of(path), self.file_url(account, file), name)

    def part_sections(self, part: str, lines: list[str], url: str, name: str) -> Iterator[Section]:
        # A section starts on a line that opens with the part's number and one more ("8.10.2.7 DEFINITIONS:"); a line that opens
        # with a citation ("8.10.2.7 NMAC applies ...", "8.10.2.7 NMAC]") does not, but a catchline may begin with the word
        # ("1.24.10.8 NMAC STRUCTURE AND IDENTIFICATION:").
        start = re.compile(r'^' + re.escape(part) + r'\.(\d+[A-Za-z]?(?:\.\d+)?)(?![\d.]\d)(?!\.?\s*(?:NMAC\b(?!\s+[A-Z]{2})|\]|,|;|\)))\.?\s*(.*)$')
        cited = re.compile(r'^\[\s*(?:[^\[\]]*?;\s*)?' + re.escape(part) + r'\.(\d+[A-Za-z]?)\s+NMAC\b')
        note_start = re.compile(r'^\[\s*(?:\d|' + re.escape(part) + r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d'
                                r'|Recompiled|Rn\b|Rp\b|N,)')
        sections, current, seen = [], None, set()

        def tidy(line: str) -> str:
            line = re.sub(r'^(\d+\.)\s(\d+\.)\s?(\d+)', r'\1\2\3', line)  # "3.2. 303.3", "6.61.7. 1" as printed
            return re.sub(r'^(\d+\.\d+\.\d+[A-Za-z]?\.)\s(\d)', r'\1\2', line)

        lines = [tidy(line) for line in lines]
        index = 0
        while index < len(lines):
            line = lines[index]
            index += 1
            if re.match(r'^HISTORY\s+[O0]F\b', line, re.I):
                break
            found = start.match(line)
            if found and found.group(1) not in seen:
                seen.add(found.group(1))
                first = found.group(2)
                if not first and index < len(lines) and not start.match(lines[index]) and not note_start.match(lines[index]):
                    first = lines[index]  # the number printed on a line of its own
                    index += 1
                current = {'number': f'{part}.{found.group(1)}', 'first': first, 'body': [], 'history': [], 'closed': None}
                sections.append(current)
                continue
            if current is None:
                continue
            if note_start.match(line) or (line.startswith('[') and 'NMAC' in line and DATE.search(line)):
                note = line
                # a note printed over two paragraphs runs to its bracket; one whose bracket was left off ends at the next
                # section or note
                while ']' not in note and index < len(lines) and len(note) < 600 and not start.match(lines[index]) \
                        and not note_start.match(lines[index]) and not re.match(r'^HISTORY\s+[O0]F\b', lines[index], re.I):
                    note += ' ' + lines[index]
                    index += 1
                other = cited.match(note)
                if other and current['closed'] is not None and other.group(1) not in seen and current['body'][current['closed']:]:
                    # the lines since the last section's own note are a section whose first line was misprinted
                    # ("8.10.1.18 REACH NEW MEXICO ..." in part 8.10.2): its own note names it
                    orphan = current['body'][current['closed']:]
                    del current['body'][current['closed']:]
                    seen.add(other.group(1))
                    current = {'number': f'{part}.{other.group(1)}', 'first': re.sub(r'^\d+(?:\.\s?\d+[A-Za-z]?)+\.?\s*', '', orphan[0]),
                               'body': orphan[1:], 'history': [], 'closed': None}
                    sections.append(current)
                current['history'].append(note)
                if current['closed'] is None:
                    current['closed'] = len(current['body'])
            else:
                current['body'].append(line)
        agency = ''
        for entry in sections:
            heading, rest = split_heading(entry['first'], bool(entry['body']))
            if re.match(r'^(?:[-–]|to\b|through\b|and\b)', entry['first']):
                heading, rest = '', entry['first']  # "8.10.2.8 - 9 [Reserved]": a run of reserved numbers
            text = clean(' '.join(([rest] if rest else []) + entry['body']))
            tail = re.search(r'\s*(\[?\s*' + re.escape(entry['number']) + r'\s+NMAC\b[^\[\]]{0,120}?\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\]?|\[[^\[\]]*'
                             r'\d{1,2}[-/]\d{1,2}[-/]\d{2,4}[^\[\]]*\])\s*$', text)
            if tail:  # a history note printed in the text's last paragraph, or without its brackets
                entry['history'].insert(0, tail.group(1))
                text = text[:tail.start()].strip()
            if entry['number'] == f'{part}.1' and heading.upper().startswith('ISSUING AGENCY'):
                agency = text.split(',')[0].rstrip('.')
            history = ' '.join(entry['history'])
            dates = DATE.findall(history)
            first = dates[0] if dates else None
            status = 'live'
            gone = r'(?:Reserved|Repealed|Expired|Recompiled|Renumbered|Transferred)'
            if not text or len(text) < 200 and (re.search(r'^\[?' + gone + r'\b', heading, re.I) or re.search(r'\[\s*' + gone, f'{heading} {text}', re.I)
                                                or re.match(r'^(?:[-–]\s*[\d.]+\s*)?\[?' + gone + r'\b', text, re.I)):
                status = 'repealed'
            enacted = [year_of(first[2]), int(first[0]), int(first[1])] if first else None
            yield Section(number=entry['number'], heading=heading, text=text, url=url, title=part,
                          title_name=name + (f'; issuing agency: {agency}' if agency else ''), history=history, status=status,
                          act=f'{part} NMAC, {first[0]}/{first[1]}/{first[2]}' if first else '', enacted=enacted)


ADAPTER = NewMexico()
