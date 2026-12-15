"""South Carolina: the Code of State Regulations (unannotated), read from the Legislative Services Agency's Word file of each chapter
(scstatehouse.gov/getfile.php?TYPE=CODEOFREGS&CHAPTER=<n>), listed on its Code of Regulations page (scstatehouse.gov/coderegs/
statmast.php); chapter 61, the Department of Environmental Services, comes in parts listed on coderegs/Chapter61Word.php. The page
says the unannotated code "may be copied from this website ... without need for permission"; robots.txt closes only other folders.
The chapters' HTML pages are gone (404), so each record links to the PDF of its chapter (or of its part of chapter 61)."""
from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.parse
import zipfile
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://www.scstatehouse.gov'
MASTER = SITE + '/coderegs/statmast.php'
WORD = SITE + '/getfile.php?TYPE=CODEOFREGS&CHAPTER={}'
RULE = re.compile(r'^(\d{1,3}-\d+(?:\.\d+)*[A-Z]?)\.\s+(.*)$')
REGISTER = re.compile(r'State Register Volume (\d+), Issue No\. (\d+)(?:,[^;.]*?)?,? eff\.? ([A-Z][a-z]+\.? \d{1,2}, \d{4})|SCSR (\d+)-(\d+)(?: Doc\. No\. (\d+))?,? eff\.? ([A-Z][a-z]+\.? \d{1,2}, \d{4})')
MONTHS = {name: number for number, name in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                                      'September', 'October', 'November', 'December'), 1)}
GONE = re.compile(r'^(?:Repealed|Reserved|Deleted|Transferred|Renumbered|Recodified|Expired|Omitted|Vacated)\b', re.I)
DIVISION = re.compile(r'(?:ARTICLE|SUBARTICLE|PART|SUBPART|Article|Subarticle|Part|Subpart)\s+[0-9IVXLA-Z.\-]+')
# A history note; a few print without their "HISTORY:" label.
HISTORY = re.compile(r'^(?:HISTORY:|(?:State Register Volume \d+|SCSR \d+-\d+)\b.{0,300}\beff\b.{0,40}$)')
# A paragraph that starts the rule's own text again after an editor's note.
STRUCTURE = re.compile(r'^(?:HISTORY:|\(Statutory Authority|(?:ARTICLE|SUBARTICLE|PART|SUBPART|Subpart|Part|Section|SECTION|Table|TABLE|Appendix|APPENDIX)\b'
                       r'|[A-Z]\.\s|\(?\d+\)\s|\d+\.\s|\([a-z]{1,3}\)\s|[ivx]+\.\s)')


def paragraphs(path: Path) -> list[str]:
    xml = zipfile.ZipFile(path).read('word/document.xml').decode('utf-8', 'replace')
    out = []
    for paragraph in re.findall(r'<w:p[ >].*?</w:p>', xml, re.S):
        paragraph = re.sub(r'<w:tab/>', '<w:t> </w:t>', paragraph)
        text = clean(html.unescape(''.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>', paragraph))).replace('\xa0', ' '))
        if text:
            out.append(text)
    return out


def pdf_paragraphs(path: Path) -> list[str]:
    """The paragraphs of a chapter PDF: a paragraph's first line is indented, or starts a rule or a history; others go on the one before."""
    text = subprocess.run(['pdftotext', '-layout', str(path), '-'], capture_output=True, check=True).stdout.decode('utf-8', 'replace')
    out = []
    for line in text.replace('\f', '\n').splitlines():
        if not line.strip():
            if out and out[-1]:
                out.append('')
            continue
        bare = clean(line.replace('\u2013', '-').replace('\u2018\u2018', '\u201c').replace('\u2019\u2019', '\u201d'))
        if not out or not out[-1] or line[:1].isspace() or RULE.match(bare) or bare.startswith('HISTORY:'):
            out.append(bare)
        else:
            out[-1] = f'{out[-1]} {bare}'
    return [paragraph for paragraph in out if paragraph]


def date_of(text: str) -> tuple[int, int, int] | None:
    match = re.match(r'([A-Z][a-z]+)\.? (\d{1,2}), (\d{4})', text)
    month = MONTHS.get(match.group(1)) if match else None
    if not month:
        month = next((number for name, number in MONTHS.items() if match and name.startswith(match.group(1))), None)
    return (int(match.group(3)), month, int(match.group(2))) if match and month else None


class SouthCarolina(Rules):
    STATE = 'SC'
    NAME = 'South Carolina'
    CODE_NAME = 'South Carolina Code of Regulations'
    CODE_SHORT = 'S.C. Code Ann. Regs.'
    AUTHOR = 'South Carolina Legislative Council'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'south-carolina-code-of-regulations'
    SOURCE_NOTE = ("Text read from the South Carolina Legislative Services Agency's Word file of the regulation's chapter of the unannotated "
                   'Code of State Regulations (scstatehouse.gov/coderegs), current through State Register Volume 50, Issue 11, on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Catawba', 'Pee Dee', 'Edisto', 'Santee', 'Waccamaw', 'Wassamasaw', 'Beaver Creek', 'Sumter Tribe', 'Chicora', 'Natchez',
                    'Cherokee Indian', 'Yamasee', 'Piedmont American Indian')
    PLACE_NAMES = ('Catawba River', 'Catawba Lake', 'Lake Catawba', 'Catawba-Wateree', 'Catawba Wateree', 'Santee Cooper', 'Santee River',
                   'Santee-Cooper', 'Lake Santee', 'Town of Santee', 'town of Santee', 'Edisto River', 'Edisto Island', 'Edisto Beach',
                   'North Edisto', 'South Edisto', 'Pee Dee River', 'Great Pee Dee', 'Little Pee Dee', 'Pee Dee region', 'Pee Dee Regional',
                   'Waccamaw River', 'Waccamaw Neck', 'Cherokee County', 'Beaver Creek Road', 'Chicora Avenue')

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} {number}'

    def contents(self) -> list[dict]:
        """Every chapter (or part of chapter 61): its name, Word file and PDF."""
        master = re.sub(r'(?s)<!--.*?-->', '', self.get(MASTER).decode('utf-8', 'replace'))
        files = []
        for row in re.findall(r'<tr>(.*?)</tr>', master, re.S):
            name = re.search(r'<td>\s*(CHAPTER\s+(\d+)\s*-\s*[^<]*?)\s*</td>', row)
            if not name:
                continue
            chapter = name.group(2)
            pdf = re.search(r'<td><a href="([^"]+)">PDF</a></td>', row)
            word = re.search(r'<td><a href="([^"]+)">Word</a></td>', row)
            if not word:
                continue
            title = html.unescape(name.group(1))
            if 'getfile' in word.group(1):
                files.append({'chapter': chapter, 'name': title, 'part': '', 'word': WORD.format(chapter),
                              'pdf': SITE + urllib.parse.quote(html.unescape(pdf.group(1))) if pdf else ''})
                continue
            # Chapter 61: a page of Word parts and a page of PDF parts, matched by the regulation numbers in their names.
            words = self.get(urllib.parse.urljoin(MASTER, html.unescape(word.group(1)))).decode('utf-8', 'replace')
            words = re.sub(r'(?s)<!--.*?-->', '', words)  # parts dropped from the list are commented out
            pdfs = self.get(urllib.parse.urljoin(MASTER, html.unescape(pdf.group(1)))).decode('utf-8', 'replace') if pdf else ''
            pdf_parts = {re.sub(r'[^0-9a-z]', '', href.lower().removeprefix('/coderegs/chapter ').removesuffix('.pdf')): href
                         for href in re.findall(r'href="(/coderegs/Chapter [^"]+\.pdf)"', pdfs)}
            for href in dict.fromkeys(re.findall(r'href="(/getfile\.php\?TYPE=CODEOFREGS&(?:amp;)?CHAPTER=\d+&(?:amp;)?LETTER=[^"]+)"', words)):
                href = html.unescape(href)
                letter = href.split('LETTER=', 1)[1]
                key = re.sub(r'[^0-9a-z]', '', (chapter + letter).lower())
                match = pdf_parts.get(key)
                files.append({'chapter': chapter, 'name': title, 'part': letter, 'word': SITE + href,
                              'pdf': SITE + urllib.parse.quote(match) if match else SITE + urllib.parse.quote(html.unescape(pdf.group(1)))})
        return files

    @staticmethod
    def local(raw: Path, entry: dict) -> Path:
        return raw / 'chapters' / (entry['chapter'] + re.sub(r'[^A-Za-z0-9.\-]+', '_', entry['part']) + '.docx')

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        files = json.loads(listing.read_text())
        failed = self.download_all((entry['word'], self.local(raw, entry)) for entry in files)
        # A chapter whose Word file is missing ("File not found": chapter 111) is read from its PDF.
        missing = [entry for entry in files if self.local(raw, entry).exists() and not zipfile.is_zipfile(self.local(raw, entry))]
        failed += self.download_all((entry['pdf'], self.local(raw, entry).with_suffix('.pdf')) for entry in missing if entry['pdf'])
        bad = [entry['word'] for entry in missing if not self.local(raw, entry).with_suffix('.pdf').exists()]
        print(f'SC: {len(files)} Word files ({len({e["chapter"] for e in files})} chapters); {len(failed)} failed, {len(bad)} not Word files',
              *(failed + bad)[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for entry in json.loads((raw / 'contents.json').read_text()):
            path = self.local(raw, entry)
            if not path.exists():
                raise SystemExit(f"SC chapter {entry['chapter']}{entry['part']} was not downloaded: run fetch again")
            chapter_name = re.sub(r'^CHAPTER\s+\d+\s*-\s*', '', entry['name']).strip()
            lines = paragraphs(path) if zipfile.is_zipfile(path) else pdf_paragraphs(path.with_suffix('.pdf'))
            for section in self.split(lines, entry, chapter_name):
                if section.number in seen:
                    continue
                seen.add(section.number)
                yield section

    def split(self, lines: list[str], entry: dict, chapter_name: str) -> Iterator[Section]:
        chapter = entry['chapter']
        rules = []  # [number, heading, text lines, history lines, division]
        division, skipping_note = '', False
        bare = re.compile(rf'{chapter}-\d+(?:\.\d+)*[A-Z]?')
        printed = {head.group(1) for head in map(RULE.match, lines) if head}
        merged, index = [], 0
        while index < len(lines):
            line = lines[index]
            # A number alone on a line, its name on the next: a table of contents lists a run of them; a rule's head prints one.
            if bare.fullmatch(line):
                in_run = (index + 2 < len(lines) and bare.fullmatch(lines[index + 2])) or (index >= 2 and bare.fullmatch(lines[index - 2]))
                if in_run:
                    index += 2
                    continue
                # A table's cell can hold a bare number too: take it as a head only for a number printed nowhere else as one.
                if (index + 1 < len(lines) and line not in printed and re.match(r'^[A-Z][a-z]', lines[index + 1])
                        and not RULE.match(lines[index + 1]) and len(lines[index + 1]) < 300):
                    merged.append(f'{line}. {lines[index + 1]}')
                    index += 2
                    continue
            merged.append(line)
            index += 1
        # A division head (ARTICLE 2 and its name) goes in the text of the rule before it until a rule's head follows it: then it
        # heads the chapter's next rules; when text follows instead, it was a part inside the rule (a large regulation's SUBPART).
        tentative, expecting_name = None, False
        for line in merged:
            head = RULE.match(line)
            if head and head.group(1).split('-')[0] == chapter:
                skipping_note = False
                if tentative:
                    rule_index, start, name = tentative
                    if rule_index is not None:
                        del rules[rule_index][2][start:]
                    division, tentative = name, None
                expecting_name = False
                heading, rest = head.group(2).strip(), []
                # A few heads run on into the rule's text ("8-904. IFC Section 315.3.3 Equipment rooms. Material shall not ...").
                cut = re.search(r'\.\s*(?=[A-Z][a-z])', heading[20:]) if len(heading) > 160 else None
                if cut:
                    heading, rest = heading[:20 + cut.start()], [heading[20 + cut.end():]]
                rules.append([head.group(1), heading, rest, [], division])
                continue
            if DIVISION.fullmatch(line):
                if tentative:  # a subarticle under its article
                    tentative = (tentative[0], tentative[1], f'{tentative[2]} / {line}')
                else:
                    tentative = (len(rules) - 1 if rules else None, len(rules[-1][2]) if rules else 0, line)
                expecting_name = True
                if rules:
                    rules[-1][2].append(line)
                continue
            if expecting_name and len(line) < 200 and not STRUCTURE.match(line):
                tentative = (tentative[0], tentative[1], f'{tentative[2]} {line}')
                expecting_name = False
                if rules:
                    rules[-1][2].append(line)
                continue
            expecting_name = False
            if re.match(r'^Editor[’\']?s Note\b', line, re.I):
                skipping_note = True
                continue
            if skipping_note:
                # The note runs until the rule's own text or history starts again.
                if not STRUCTURE.match(line) and not HISTORY.match(line):
                    continue
                skipping_note = False
            if not rules:
                continue
            if line.startswith('(Statutory Authority') and (tentative or not rules[-1][2]):
                continue
            tentative = None
            if HISTORY.match(line):
                rules[-1][3].append(line.removeprefix('HISTORY:').strip())
                continue
            rules[-1][2].append(line)
        # A table of contents can print a rule's head in full ("62-900.111. Military Mobilization."): keep the copy with the text.
        best = {}
        for rule in rules:
            if rule[0] not in best or len(' '.join(rule[2] + rule[3])) > len(' '.join(best[rule[0]][2] + best[rule[0]][3])):
                best[rule[0]] = rule
        rules = [rule for rule in rules if best[rule[0]] is rule]
        for position, (number, heading, text_lines, history_lines, division_name) in enumerate(rules):
            text = ' '.join(text_lines)
            if not text and not history_lines and position + 1 < len(rules) and rules[position + 1][0].startswith(number + '.'):
                continue  # a heading over its numbered parts (19-101 over 19-101.01), not a rule of its own
            history = ' '.join(history_lines)
            registers = REGISTER.findall(history)
            act, first = '', None
            if registers:
                volume, issue, when, sr_volume, sr_issue, document, sr_when = registers[0]
                act = f'S.C. Reg. {volume}-{issue}' if volume else f'S.C. Reg. {sr_volume}-{sr_issue}'
                first = date_of(when or sr_when)
            status = 'live'
            if GONE.match(heading) or not text:
                status = 'repealed'
            yield Section(number=number, heading=heading.rstrip('.'), text=text, url=entry['pdf'] or entry['word'], title=f'Chapter {chapter}',
                          title_name=f'Chapter {chapter}: {chapter_name.title() if chapter_name.isupper() else chapter_name}'
                          + (f' / {division_name}' if division_name else ''),
                          history=history, status=status, act=act, enacted=list(first) if first else None)


ADAPTER = SouthCarolina()
