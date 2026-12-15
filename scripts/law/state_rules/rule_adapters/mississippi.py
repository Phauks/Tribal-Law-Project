"""Mississippi: the Mississippi Administrative Code, read from the Secretary of State's PDF of each part (sos.ms.gov/adminsearch/ACCode),
listed agency by agency by the code search's own service (AdminSearchService.asmx/CodeSearch, the call the search page makes when
an agency is chosen). Each part's PDF prints the title and part, then each chapter and each rule ("Rule 1.1 Heading. Text"), each
rule followed by its source note ("Source: Miss. Code Ann. ..."). The site's robots.txt closes only Drupal's admin, user and search
paths; its disclaimer forbids only unlawful use and getting around its security."""
from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

SITE = 'https://www.sos.ms.gov/adminsearch/'
SEARCH = SITE + 'AdminSearchService.asmx/CodeSearch'
PDF = SITE + 'ACCode/'

TITLE = re.compile(r'^\s*Title\s+(\d+)\s*[:.\-\u2013]?\s*(.*)$', re.I)
SUBPART = re.compile(r'^\s*(?:Part\s+\S+\s*[:,]?\s*)?Sub-?part\s+([0-9A-Z]+)\b\s*[:.\-\u2013]?\s*(.*)$', re.I)
CHAPTER = re.compile(r'^\s*(?:Part\s+\S+\s*[:,]?\s*)?(?:Sub-?part\s+\S+\s*[:,]?\s*)?Chapter\s+([0-9]+[A-Z]?)\b(?!\s*[,;)(]|\s+(?:of|and|through|to|or|in|shall|is|are|was)\b)\s*[:.\-\u2013]?\s*(.*)$', re.I)
RULE = re.compile(r'^\s{0,20}(?:Rule|RULE)\s+(\d+[A-Z]?(?:\.\d+[A-Z]?)+(?:-\d+)?)(?![\d(])\s*[:.]?(?:\s+(.*))?$')
TOC = re.compile(r'\.{4,}|\s{3,}(?:page\s*)?\d{1,4}\s*$|\u2026{2,}', re.I)
SOURCE = re.compile(r'^\s*(?:Sources?|Authority|History)\s*:', re.I)
HISTORY = re.compile(r'\(\s*(?:Adopted|Amended|Revised|Repealed|Formerly|Eff\.|Effective)\b[^()]*(?:\([^()]*\)[^()]*)*\)\.?', re.I)
GONE = re.compile(r'^[\[(]?\s*(?:Repealed|Reserved|Rescinded|Expired|Transferred|Deleted|Omitted)\b', re.I)
ADOPTED = re.compile(r'Adopted[:\s]+(\d{1,2})/(\d{1,2})/(\d{2,4})', re.I)
NUMBERED = re.compile(r'^\s{0,10}(\d{3,5})(?:\.)?\s{2,}([A-Z\u201c"(].*)$')
OUTLINE = re.compile(r"^\s{0,6}[IVXL]+\.\s+[A-Z][A-Z ,&'\u2019/()-]{3,}$")
HEADING_LINE = re.compile(r'^\s*(?:(?:Title|Part)\s+[0-9A-Z]+\s*(?:[:\-\u2013]|$)|Sub-?chapter\s+[0-9A-Z]+\s*(?:[:.\-\u2013]|[A-Z ,&]+$|$))', re.I)
ADOPTED_NAMED = re.compile(r'Adopted[:\s]+(?:effective\s+)?([A-Z][a-z]+)\.?\s+(\d{1,2}),\s+(\d{4})', re.I)
MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
FOOT = re.compile(r'\s*(?:Page\s+)?\d{1,4}(?:\s+of\s+\d+)?\s*')


def page_lines(text: str) -> list[str]:
    """pdftotext's lines without the page numbers printed alone at each page's foot."""
    return [line for line in text.replace('\f', '\n').splitlines() if not FOOT.fullmatch(line)]


def split_heading(rest: str) -> tuple[str, str]:
    """The catchline printed after a rule's number, and the text that follows it on the line."""
    rest = rest.strip()
    if not rest:
        return '', ''
    columns = re.split(r'\s{3,}', rest, maxsplit=1)
    if len(columns) == 2 and len(columns[0].split()) <= 14 and not columns[0].rstrip().endswith(','):
        return columns[0].strip().rstrip('.:').strip(), columns[1].strip()
    stop = re.search(r'(?<![A-Z]\.[A-Z])(?<!\b[A-Z])(?<!\bNo)(?<!\bSec)(?<!\bvs)(?<!\bInc)\.(?:\s|$)', rest)
    if stop and len(rest[:stop.start()].split()) <= 14:
        return rest[:stop.start()].strip(), rest[stop.end():].strip()
    if len(rest.split()) <= 10 and not rest.endswith((',', ';')) and not re.match(r'(?:The|A|An|All|Any|Each|No|If|When|In)\b', rest):
        return rest.rstrip(':').strip(), ''
    return '', rest


class Mississippi(Rules):
    STATE = 'MS'
    NAME = 'Mississippi'
    CODE_NAME = 'Mississippi Administrative Code'
    CODE_SHORT = 'Miss. Admin. Code'
    AUTHOR = 'Mississippi Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'mississippi-administrative-code'
    SOURCE_NOTE = "Text read from the Mississippi Secretary of State's PDF of the part in the Mississippi Administrative Code (sos.ms.gov/adminsearch) on Dec. 15, 2026."
    WORKERS = 4
    NATION_NAMES = ('Choctaw', 'Chickasaw', 'Natchez Nation', 'Natchez Tribe', 'Natchez Indians', 'Tunica-Biloxi', 'Biloxi Tribe',
                    'Houma Nation', 'Houma Tribe')
    PLACE_NAMES = ('Choctaw County', 'Chickasaw County', 'Natchez Trace', 'Tunica County', 'Tunica Resorts', 'Tunica Cutoff',
                   'town of Tunica', 'city of Natchez', 'Chickasaw Road', 'Choctaw Road')

    def search(self, agency: str) -> str:
        body = json.dumps({'tmpSubject': '', 'tmpAgency': agency, 'tmpPartRange1': '', 'tmpPartRange2': '', 'tmpRuleSum': '',
                           'tmpOrder': 'PartNo', 'tmpOrderDirec': 'Ascending', 'tmpSearchDate1': '', 'tmpSearchDate2': '',
                           'tmpDateType': '0'}).encode()
        request = urllib.request.Request(SEARCH, data=body, headers={'User-Agent': USER_AGENT, 'Content-Type': 'application/json; charset=utf-8'})
        return json.loads(urllib.request.urlopen(request, timeout=90).read())['d']

    def contents(self) -> list[dict]:
        """Every part the code search lists, agency by agency, in the search page's order of agencies."""
        page = self.get(SITE).decode('utf-8', 'replace')
        agencies = html.unescape(re.search(r'id="agenciesDelim" value="([^"]*)"', page).group(1))
        parts = []
        for entry in agencies.split('^'):
            agency_id, subject, name = (entry.split('~') + ['', ''])[:3]
            if not name.strip():
                continue
            answer = self.search(agency_id)
            rows = answer.rsplit('|', 1)[0]
            for row in filter(None, rows.split('^')):
                fields = row.split('~')
                parts.append({'agency_id': agency_id, 'subject': subject, 'agency': fields[0].strip(), 'part': fields[1].strip(),
                              'amended': fields[2].strip(), 'effective': fields[3].strip(), 'name': fields[4].strip(),
                              'system': fields[6].strip(), 'file': fields[7].strip()})
            print(f'MS: {name.strip()}: {answer.rsplit("|", 1)[-1]} parts', flush=True)
        return parts

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        parts = json.loads(listing.read_text())
        files = sorted({part['file'] for part in parts if part['file'].lower().endswith('.pdf')})
        failed = self.download_all((PDF + file, raw / 'pdfs' / file) for file in files)
        bad = [file for file in files if (raw / 'pdfs' / file).exists() and not (raw / 'pdfs' / file).read_bytes()[:5] == b'%PDF-']
        missing = [part for part in parts if not part['file'].lower().endswith('.pdf')]
        print(f'MS: {len(parts)} parts listed, {len(files)} PDFs, {len(failed)} failed, {len(bad)} not PDFs, '
              f'{len(missing)} listed with no file:', *[f"{p['agency']} part {p['part']}" for p in missing], *failed[:10], *bad[:10])

    def text(self, raw: Path, file: str) -> str:
        cache = raw / 'text' / (file[:-4] + '.txt')
        if not cache.exists():
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(raw / 'pdfs' / file), '-'],
                                            capture_output=True, text=True).stdout)
        return cache.read_text()

    def parse(self, raw: Path) -> Iterator[Section]:
        parts = json.loads((raw / 'contents.json').read_text())
        parts.sort(key=lambda p: (int(p['subject'] or 0), int(p['part']) if p['part'].isdigit() else 0, p['part']))
        for part in parts:
            if not part['file'].lower().endswith('.pdf'):
                continue
            yield from self.part_sections(part, page_lines(self.text(raw, part['file'])))

    def part_sections(self, part: dict, lines: list[str]) -> Iterator[Section]:
        """Split one part into its rules ("Rule 1.1 ..."), or, in a part that prints no rule numbers (manuals, plans, curriculum
        frameworks), into its chapters, or, with no chapters either, keep the part whole."""
        title, number = part['subject'], part['part']
        title_name = ''
        for line in lines[:12]:
            found = TITLE.match(line)
            if found and found.group(1) == title:
                title_name = clean(found.group(2)).strip(' :.-')
                break
        part_name = clean(part['name']) or f'Part {number}'
        base = f"Title {title}{': ' + title_name if title_name else ''}; {part_name if part_name.lower().startswith('part') else f'Part {number}: {part_name}'}"
        names = {'agency': part['agency'].title(), 'base': base}
        url = PDF + part['file']
        if sum(1 for line in lines if RULE.match(line) and not TOC.search(line)) >= 1:
            yield from self.rule_sections(part, lines, names, url)
        elif self.numbered(lines):
            yield from self.rule_sections(part, lines, names, url, numbered=True)
        else:
            yield from self.chapter_sections(part, lines, names, url)

    @staticmethod
    def numbered(lines: list[str]) -> bool:
        """Whether a part prints numbered paragraphs ("100   Purpose", "101   This Regulation ...") in place of rule numbers: at
        least five, nearly all rising, starting in the first part of the document."""
        found = [(i, int(m.group(1))) for i, m in ((i, NUMBERED.match(line)) for i, line in enumerate(lines) if not TOC.search(line)) if m]
        numbers = [n for _, n in found]
        rising = sum(1 for a, b in zip(numbers, numbers[1:]) if b > a)
        # Rows of a table of codes ("155   Algebra I (7-12)") late in a document are not its paragraphs.
        return len(numbers) >= 5 and rising >= 0.85 * (len(numbers) - 1) and found[0][0] < 0.4 * len(lines)

    @staticmethod
    def body(lines: list[str]) -> tuple[str, str]:
        """The rule's text and its history: the source notes ("Source: ...") and adoption notes ("(Adopted: ...; Amended: ...)")."""
        text, notes, in_note = [], [], False
        for line in lines:
            if SOURCE.match(line):
                in_note = True
                notes.append(line.strip())
                continue
            if in_note:
                if line.strip() and not re.match(r'\s{20,}', line) and len(notes[-1]) < 600 and not RULE.match(line):
                    notes[-1] += ' ' + line.strip()
                    if re.search(r'[.)]\s*$', line) and not re.search(r'\b(?:and|§|Sections?|Ann\.)\s*$', line):
                        in_note = False
                    continue
                in_note = False
            text.append(line)
        joined = clean(' '.join(text))
        adopted = [clean(m.group(0)) for m in HISTORY.finditer(joined)]
        joined = clean(HISTORY.sub(' ', joined))
        return joined, ' '.join(adopted + [clean(n) for n in notes])

    def pieces(self, part: dict, number: str, heading: str, lines: list[str], names: dict, chapter: str, url: str) -> Iterator[Section]:
        """A unit of more than 20,000 words (a manual printed as one part or chapter, with no rule numbers) is split at its own
        top-level headings ("IV.   COMMUNITY INVOLVEMENT"), which the manuals restart in each of their volumes, so the pieces are
        numbered in order after a slash ("18-6:ch1/12"); each piece is cited as the unit it sits in."""
        heads = [i for i, line in enumerate(lines) if OUTLINE.match(line) and not TOC.search(line)]
        if sum(len(line.split()) for line in lines) <= 20000 or len(heads) < 3:
            section = self.make(part, number, heading, lines, names, chapter, url)
            if section:
                yield section
            return
        bounds = [0] + heads if heads[0] > 0 else heads
        for k, start in enumerate(bounds, 1):
            end = bounds[k] if k < len(bounds) else len(lines)
            found = OUTLINE.match(lines[start])
            piece_heading = clean(found.group(0)) if found else heading
            section = self.make(part, f'{number}/{k}', piece_heading, lines[start + (1 if found else 0):end], names, chapter, url)
            if section:
                yield section

    def make(self, part: dict, number: str, heading: str, lines: list[str], names: dict, chapter: str, url: str) -> Section | None:
        text, history = self.body(lines)
        gone = bool(GONE.match(heading) or GONE.match(text) or re.search(r'\b(?:Repealed|Reserved|Rescinded)\b', heading, re.I))
        if not text and not gone:
            if len(heading.split()) <= 6:
                return None  # a table of contents' entry, or a heading over numbered subrules, which are read on their own
            text, heading = heading + '.', ''  # a one-sentence rule ("Rule 2.9 "EFS" means an effective financing statement.")
        status = 'repealed' if gone else 'live'
        enacted = None
        first = ADOPTED.search(history)
        if first:
            year = int(first.group(3))
            year = year if year > 100 else (2000 + year if year < 50 else 1900 + year)
            enacted = [year, int(first.group(1)), int(first.group(2))]
        else:
            named = ADOPTED_NAMED.search(history)
            if named and named.group(1).lower()[:3] in MONTHS:
                enacted = [int(named.group(3)), MONTHS[named.group(1).lower()[:3]], int(named.group(2))]
        title_name = f"{names['agency']}; {names['base']}" + (f'; {chapter}' if chapter else '')
        return Section(number=number, heading=heading, text=text, url=url, title=f"{part['subject']}-{part['part']}",
                       title_name=title_name, history=history, status=status, act=f"{part['subject']}-{part['part']}", enacted=enacted)

    def rule_sections(self, part: dict, lines: list[str], names: dict, url: str, numbered: bool = False) -> Iterator[Section]:
        """Split a part at its rules ("Rule 1.1 Heading. Text"), or, with numbered=True, at its numbered paragraphs ("101   Text"),
        which some agencies print in place of rule numbers and which restart in each chapter (so they are numbered <chapter>.<n>).
        Chapter and subpart headings are kept as names, not text; the part's opening, and lines between a heading and the next rule,
        go with the rule that follows."""
        prefix = f"{part['subject']}-{part['part']}"
        chapter, chapter_number, subpart = '', '', ''
        current = None  # [rule number, heading, lines, chapter, subpart]
        out, orphans = [], []
        for line in lines:
            marker = (NUMBERED if numbered else RULE).match(line)
            if TOC.search(line) and (marker or CHAPTER.match(line) or SUBPART.match(line)):
                continue
            found_subpart = SUBPART.match(line) if len(line.strip()) < 120 else None
            found_chapter = CHAPTER.match(line) if len(line.strip()) < 120 else None
            if marker:
                if current:
                    out.append(current)
                heading, rest = split_heading(marker.group(2) or '')
                rule = marker.group(1)
                if numbered and chapter_number:
                    rule = f'{chapter_number}.{rule}'
                current = [rule, heading, orphans + ([rest] if rest else []), chapter, subpart]
                orphans = []
                continue
            if found_chapter:
                if current:
                    out.append(current)
                    current = None
                name = clean(found_chapter.group(2)).strip(' :.-\u2013')
                chapter_number = found_chapter.group(1).lstrip('0') or '0'
                chapter = f'Chapter {found_chapter.group(1)}' + (f': {name}' if name else '')
                continue
            if found_subpart:
                if current:
                    out.append(current)
                    current = None
                subpart = found_subpart.group(1)
                continue
            if len(line.strip()) < 100 and HEADING_LINE.match(line):
                continue  # a title, part or subchapter heading, not a rule's text
            if current:
                current[2].append(line)
            else:
                orphans.append(line)  # the part's opening, or a chapter's, goes with the rule that follows it
        if current:
            out.append(current)
        if orphans and out:
            out[-1][2].extend(orphans)
        # A rule printed twice in one part is a table of contents' entry (which some parts print without page numbers) and then the
        # rule itself: an entry with no text is dropped and the rest are read as one rule. Rules numbered alike in different
        # subparts stay apart, numbered by subpart.
        groups: dict[str, list] = {}
        for position, entry in enumerate(out):
            groups.setdefault(entry[0], []).append([position] + entry)
        final = []
        for rule, entries in groups.items():
            if len(entries) > 1:
                entries = [e for e in entries if clean(' '.join(e[3]))] or entries[-1:]
            subparts = [e[5] for e in entries]
            if len(entries) > 1 and all(subparts) and len(set(subparts)) == len(subparts):
                final += [(e[0], f'{prefix}:sp{e[5]}-{rule}', e[2], e[3], e[4]) for e in entries]
            else:
                heading = max((e[2] for e in entries), key=len)
                final.append((entries[0][0], f'{prefix}:{rule}', heading, [line for e in entries for line in e[3]], entries[-1][4]))
        for _, number, heading, body, chapter_name in sorted(final, key=lambda f: f[0]):
            yield from self.pieces(part, number, heading, body, names, chapter_name, url)

    def chapter_sections(self, part: dict, lines: list[str], names: dict, url: str) -> Iterator[Section]:
        prefix = f"{part['subject']}-{part['part']}"
        order, chunks, current = [], {}, ''
        for line in lines:
            found = CHAPTER.match(line)
            if found and not TOC.search(line) and len(line.strip()) < 160:
                key = found.group(1).lstrip('0') or '0'
                if key not in chunks:
                    order.append(key)
                    name = clean(found.group(2)).strip(' :.-\u2013')
                    chunks[key] = [f'Chapter {found.group(1)}' + (f': {name}' if name else ''), []]
                current = key
                continue
            if current:
                chunks[current][1].append(line)
            else:
                chunks.setdefault('', ['', []])[1].append(line)
        if not order:
            yield from self.pieces(part, prefix, clean(part['name']), chunks.get('', ['', []])[1], names, '', url)
            return
        # The part's opening (its title lines and any table of contents) goes with its first chapter, so nothing is lost.
        if '' in chunks:
            chunks[order[0]][1][:0] = chunks[''][1]
        for key in order:
            name, body = chunks[key]
            heading = re.sub(r'^Chapter \S+:?\s*', '', name)
            yield from self.pieces(part, f'{prefix}:ch{key}', heading, body, names, name, url)

    def short_citation(self, number: str) -> str:
        # "13-1:1.1" (Title 13, Part 1, Rule 1.1) is cited "13 Miss. Admin. Code Pt. 1, R. 1.1"; a part printed without rule numbers
        # is split by chapter ("18-13:ch1", "18 Miss. Admin. Code Pt. 13, ch. 1") or kept whole ("18-13").
        title_part, _, rest = number.split('/')[0].partition(':')
        title, part = title_part.split('-', 1)
        if not rest:
            return f'{title} {self.CODE_SHORT} Pt. {part}'
        if rest.startswith('ch'):
            return f'{title} {self.CODE_SHORT} Pt. {part}, ch. {rest[2:]}'
        if rest.startswith('sp'):
            subpart, rule = rest[2:].split('-', 1)
            return f'{title} {self.CODE_SHORT} Pt. {part}, Subpt. {subpart}, R. {rule}'
        return f'{title} {self.CODE_SHORT} Pt. {part}, R. {rest}'


ADAPTER = Mississippi()
