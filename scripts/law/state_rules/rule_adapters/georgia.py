"""Georgia: the Rules and Regulations of the State of Georgia, read from the Secretary of State's PDF of each department's rules
(rules.sos.ga.gov/Download_pdf.aspx?st=GASOS&year=<year>&dept=Departments&pdf=<department>), listed on its Download page. The site
(published for the Secretary of State by Fastcase) asks robots in robots.txt for `Crawl-delay: 2` and closes, among other paths, every
address with "-." in it under /gac/, which is every rule's page; the Download page and its PDFs are open, so only they are read, one
request every two seconds. Each record still links to the rule's page (rules.sos.ga.gov/gac/<rule>), which a reader opens; it is not
fetched."""
from __future__ import annotations

import html
import json
import re
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://rules.sos.ga.gov'
DOWNLOADS = SITE + '/Download_pdf.aspx'
CRAWL_DELAY = 2
RULE = re.compile(r'^Rule (\d+(?:-\d+)*-\.\d+[A-Za-z0-9]*(?:\.\d+)*)\.?\s*(.*)$')  # "Rule 40-13-3-.07.1"
DIVISION = re.compile(r'^\s*((?:Chapter|Subchapter|Subject|Part)\s+\d[0-9A-Za-z.\-]*\.?)\s*(.*)$')
DATE = re.compile(r'(?:F\.|filed)\s+([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),\s*(\d{4});\s*eff\.\s+([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),\s*(\d{4})')
MONTHS = {name[:3]: number for number, name in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                                          'September', 'October', 'November', 'December'), 1)}
GONE = re.compile(r'^\[?(?:Repealed|Reserved|Expired|Transferred|Renumbered|Recodified)\b', re.I)


def norm(value: str) -> str:
    return re.sub(r'[\W_]+', '', value).lower()


def contents_headings(lines: list[str]) -> dict[str, str]:
    """The department's table of contents: rule number -> heading, a long heading's next lines joined to it."""
    headings, last = {}, None
    for line in lines:
        bare = line.strip()
        if line.startswith('ADMINISTRATIVE HISTORY'):  # the contents' own entry for it is indented
            break
        entry = RULE.match(bare)
        if entry:
            last = entry.group(1)
            headings.setdefault(last, entry.group(2))
        elif DIVISION.match(bare) or not bare or bare == 'ADMINISTRATIVE HISTORY':
            last = None
        elif last:
            headings[last] = f'{headings[last]} {bare}'
    return {number: clean(heading).rstrip('.') for number, heading in headings.items()}


def cut_heading(joined: str, heading: str) -> tuple[str, str] | None:
    """Where the contents' heading ends in the rule's head and the text runs on after it: (heading, text); None if not yet."""
    want = norm(heading)
    if not want:
        return None
    count = 0
    for position, char in enumerate(joined):
        if norm(char):
            count += 1
            if count == len(want):
                return joined[:position + 1].strip(), joined[position + 1:].lstrip(' .').strip()
    return None


def month(name: str) -> int:
    return MONTHS.get(name[:3].title(), 0)


class Georgia(Rules):
    STATE = 'GA'
    NAME = 'Georgia'
    CODE_NAME = 'Rules and Regulations of the State of Georgia'
    CODE_SHORT = 'Ga. Comp. R. & Regs.'
    AUTHOR = 'Georgia Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'rules-and-regulations-of-the-state-of-georgia'
    SOURCE_NOTE = ("Text read from the Georgia Secretary of State's PDF of the rule's department of the Rules and Regulations of the State "
                   'of Georgia (rules.sos.ga.gov), current through rules filed Dec. 4, 2026, on Dec. 15, 2026.')
    WORKERS = 1
    NATION_NAMES = ('Cherokee', 'Creek', 'Muscogee', 'Muskogee', 'Yamacraw', 'Yuchi', 'Euchee', 'Hitchiti', 'Seminole', 'New Echota')
    PLACE_NAMES = ('Cherokee County', 'county of Cherokee', 'Cherokee counties', 'Muscogee County', 'county of Muscogee',
                   'Seminole County', 'county of Seminole', 'Creek Road', 'Cherokee Rose', 'Indian Springs', 'Indian Creek',
                   'Lake Seminole', 'Chattahoochee', 'Ocmulgee', 'Oconee', 'Etowah', 'Tallulah', 'Coweta', 'Catoosa')

    def short_citation(self, number: str) -> str:
        """"45-1-.01" -> "Ga. Comp. R. & Regs. 45-1-.01" (Bluebook form)."""
        return f'{self.CODE_SHORT} {number}'

    _last = 0.0

    def polite(self, url: str, timeout: int = 300) -> bytes:
        wait = Georgia._last + CRAWL_DELAY - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return self.get(url, timeout=timeout)
        finally:
            Georgia._last = time.monotonic()

    def contents(self) -> list[dict]:
        page = self.polite(DOWNLOADS).decode('utf-8', 'replace')
        departments = []
        for query in dict.fromkeys(re.findall(r'href="(\?st=GASOS&amp;year=\d+&amp;dept=Departments&amp;pdf=[^"]+)"', page)):
            query = html.unescape(query)
            name = urllib.parse.parse_qs(query[1:])['pdf'][0]
            number = re.match(r'Department (\d+)', name)
            departments.append({'department': number.group(1) if number else name, 'name': name,
                                'url': DOWNLOADS + '?' + urllib.parse.urlencode(urllib.parse.parse_qsl(query[1:]), quote_via=urllib.parse.quote)})
        return departments

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        departments = json.loads(listing.read_text())
        failed = []
        for department in departments:
            path = raw / 'pdf' / f"{department['department']}.pdf"
            if path.exists():
                continue
            try:
                data = self.polite(department['url'])
            except Exception:
                failed.append(department['url'])
                continue
            if not data.startswith(b'%PDF'):
                failed.append(department['url'] + ' (not a PDF)')
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        print(f'GA: {len(departments)} departments; {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for department in json.loads((raw / 'contents.json').read_text()):
            path = raw / 'pdf' / f"{department['department']}.pdf"
            if not path.exists():
                raise SystemExit(f"GA department {department['department']} was not downloaded: run fetch again")
            text = subprocess.run(['pdftotext', '-layout', str(path), '-'], capture_output=True, check=True).stdout.decode('utf-8', 'replace')
            for section in self.split(text, department):
                if section.number in seen:
                    continue
                seen.add(section.number)
                yield section

    @staticmethod
    def heading_end(rule: list, heading: str) -> None:
        """A heading with no blank line after it, or with the text on its own line: end it where the contents' heading ends."""
        joined = clean(' '.join(rule[1]))
        if not heading or not norm(joined) or not (norm(heading).startswith(norm(joined)) or norm(joined).startswith(norm(heading))):
            return
        cut = cut_heading(joined, heading)
        if cut:
            rule[1] = [cut[0]]
            if cut[1]:
                rule[2].append(cut[1])
            rule[5] = 'text'

    def split(self, text: str, department: dict) -> Iterator[Section]:
        name = re.sub(r'^Department \d+\s*', '', department['name'])
        name = f"Department {department['department']}. {name.title() if name.isupper() else name}"
        lines = text.replace('\f', '').splitlines()  # a page break falls inside a rule, its text or its history
        listed = contents_headings(lines)
        rules = []  # [number, heading lines, text lines, history lines, division, state]
        divisions = {}
        started, previous, naming = False, '', ''
        for line in lines:
            bare = line.strip()
            before, previous = previous, bare
            if not started:
                # The table of contents and the abbreviations come first; the rules start after the history's citation line.
                if bare.startswith('Cite as') and 'ADMINISTRATIVE HISTORY' in bare:
                    started = True
                continue
            # A rule's head starts at the margin, after a blank line or a chapter's head; the contents' entries are indented.
            head = RULE.match(line)
            if head and (not before or DIVISION.match(before) or not rules or rules[-1][5] in ('after', 'history', 'notes')):
                rules.append([head.group(1), [head.group(2)], [], [], ' / '.join(v for v in divisions.values() if v), 'heading'])
                naming = ''
                self.heading_end(rules[-1], listed.get(head.group(1), ''))
                continue
            division = DIVISION.match(line)
            if division and len(bare) < 300 and (not rules or rules[-1][5] in ('after', 'history')):
                kind = division.group(1).split()[0]
                if kind == 'Chapter':
                    divisions = {}
                divisions[kind] = clean(f'{division.group(1)} {division.group(2)}')
                naming = kind  # a long name runs on to the next lines, up to the first rule
                if rules:
                    rules[-1][5] = 'after'
                continue
            if naming:
                if bare and not RULE.match(line):
                    divisions[naming] = clean(f'{divisions[naming]} {bare}')
                    continue
                naming = ''
            if not rules:
                continue
            rule = rules[-1]
            if rule[5] == 'heading':
                if bare.startswith('Cite as '):  # a rule with no text: its heading, then its notes
                    rule[5] = 'notes'
                    continue
                if bare:
                    rule[1].append(bare)
                    self.heading_end(rule, listed.get(rule[0], ''))
                    continue
                rule[5] = 'text'
                continue
            if bare.startswith('Cite as '):
                rule[5] = 'notes'
                continue
            if rule[5] in ('notes', 'history'):
                if re.match(r'^(?:Authority|History)[.:]', bare):
                    rule[5] = 'history'
                    rule[3].append(bare)
                elif rule[5] == 'history' and bare:
                    rule[3].append(bare)
                elif not bare and rule[5] == 'history':
                    rule[5] = 'after'
                continue
            if rule[5] == 'after':
                continue
            if bare:
                rule[2].append(bare)
        for number, heading_lines, text_lines, history_lines, division_name, _ in rules:
            heading = clean(' '.join(heading_lines)).rstrip('.')
            body = clean(' '.join(text_lines))
            history = clean(' '.join(history_lines))
            dates = DATE.search(history.split('History.', 1)[-1])
            enacted = [int(dates.group(6)), month(dates.group(4)), int(dates.group(5))] if dates else None
            filed = f'{dates.group(3)}-{month(dates.group(1)):02d}-{int(dates.group(2)):02d}' if dates else ''
            chapter = number.rsplit('-.', 1)[0]
            status = 'repealed' if GONE.match(heading) or re.search(r'\b(?:Repealed|Reserved)$', heading) or not body else 'live'
            yield Section(number=number, heading=heading, text=body, url=f'{SITE}/gac/{number}', title=chapter,
                          title_name=f'{name}' + (f' / {division_name}' if division_name else ''), history=history, status=status,
                          act=f'{chapter} f. {filed}' if filed else '', enacted=enacted)


ADAPTER = Georgia()
