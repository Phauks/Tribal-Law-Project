"""Missouri: the Code of State Regulations, read from the Secretary of State's chapter PDFs (sos.mo.gov/adrules/csr/current), listed
on each title's page. Each chapter PDF opens with its own table of contents, which lists every rule the chapter prints; the parser
finds each listed rule's heading in the body in that order, so the split is checked against the code's own contents. Larger chapters
are printed in more than one PDF (named with a letter after the chapter); the Secretary's special notices (files ending SN or
"spnotice") hold no rules. The site's robots.txt closes only business-entity, image-conversion and death-certificate paths."""
from __future__ import annotations

import html
import json
import re
import subprocess
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://www.sos.mo.gov'
TITLE_PAGE = SITE + '/adrules/csr/current/{0}csr/{0}csr'
TITLES = range(1, 24)
LINK = re.compile(r'<a href="([^"]*adrules/csr/current/[^"]+\.pdf)"([^>]*)>(.*?)</a>([^<]*)', re.I | re.S)
MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
TOP, HEIGHT = 62, 686  # the page area below the running head and above the running foot (letter pages, 792 points high)
LEADER = re.compile(r'(?:\.\s{0,3}){4,}\s*\d+\s*$', re.M)
AUTHORITY = re.compile(r'\bAUTHORITY(?:\s*:|\s+(?=[Ss]ections?\b|[Cc]hapters?\b|[Aa]rt(?:icle|\.)|RSMo\b|Mo\. Const|§|\d))')
PUBLISHER_NOTE = re.compile(r"(?:PUBLISHER|EDITOR)[’']S NOTE:.*?(?:printed here\.|(?=\(\d+\)|$))", re.S | re.I)
# "Original rule filed Dec. 29, 1975, effective Jan. 8, 1976."
ORIGINAL = re.compile(r'Original rule filed ([A-Z][a-z]+\.?) (\d{1,2}), (\d{4})(?:, effective ([A-Z][a-z]+\.?) (\d{1,2}), (\d{4}))?')


WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
PAGE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', re.S)


def columns_text(pdf: Path) -> str:
    """The PDF's words in reading order. The CSR prints two or three columns a page (pdftotext's own reading order sometimes
    runs a rule's source note into the middle of its text), so each page's gutters are found from where no words lie, the lines
    between full-width lines (headings, wide tables) are read column by column, and the running head and foot are left out."""
    out = subprocess.run(['pdftotext', '-bbox', '-enc', 'UTF-8', str(pdf), '-'], capture_output=True, text=True).stdout
    pages = []
    for width, height, body in PAGE.findall(out):
        width, height = float(width), float(height)
        words = [(float(a), float(b), float(c), float(d), html.unescape(w)) for a, b, c, d, w in WORD.findall(body)]
        words = [w for w in words if w[1] >= TOP * height / 792 and w[3] <= (TOP + HEIGHT) * height / 792]
        if not words:
            pages.append('')
            continue
        words.sort(key=lambda w: (round(w[1]), w[0]))
        lines: list = []
        for word in words:
            if lines and abs(lines[-1][0] - word[1]) < 2.5:
                lines[-1][1].append(word)
            else:
                lines.append([word[1], [word]])
        cover = [0] * (int(width) + 2)
        for _, line in lines:
            for word in line:
                for x in range(int(word[0]), min(int(word[2]) + 1, len(cover))):
                    cover[x] += 1
        peak = max(cover) or 1
        gutters, run = [], None
        for x in range(int(width * 0.18), int(width * 0.82)):
            low = cover[x] <= peak * 0.06
            if low and run is None:
                run = x
            if not low and run is not None:
                if x - run >= 4:
                    gutters.append((run + x) / 2)
                run = None
        bounds: list[float] = []
        for gutter in gutters:
            if not bounds or gutter - bounds[-1] > 60:
                bounds.append(gutter)
        text: list[str] = []
        block: list = []

        def flush():
            for column in range(len(bounds) + 1):
                for _, line in block:
                    part = [w for w in line if sum(1 for b in bounds if w[0] >= b) == column]
                    if part:
                        text.append(' '.join(w[4] for w in sorted(part)))
            block.clear()

        for y, line in lines:
            if any(w[0] < b < w[2] for w in line for b in bounds):
                flush()
                text.append(' '.join(w[4] for w in sorted(line)))
            else:
                block.append((y, line))
        flush()
        pages.append(re.sub(r'(\w)-\n([a-z])', r'\1\2', '\n'.join(text)))
    return '\f'.join(pages)


def month_number(name: str) -> int:
    return MONTHS.get(name.lower().rstrip('.')[:3], 0)


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


class Missouri(Rules):
    STATE = 'MO'
    NAME = 'Missouri'
    CODE_NAME = 'Missouri Code of State Regulations'
    CODE_SHORT = 'Mo. Code Regs. Ann. tit.'
    AUTHOR = 'Missouri Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'missouri-code-of-state-regulations'
    SOURCE_NOTE = "Text read from the Missouri Secretary of State's PDF of the chapter in the Code of State Regulations (sos.mo.gov/adrules/csr) on Dec. 15, 2026."
    WORKERS = 4
    NATION_NAMES = ('Osage Nation', 'Osage Tribe', 'Missouria', 'Otoe', 'Ioway', 'Shawnee Tribe', 'Delaware Nation', 'Kickapoo', 'Sac and Fox', 'Quapaw')
    PLACE_NAMES = ('Osage Beach', 'Osage County', 'Osage River', 'Lake of the Ozarks', 'Shawnee Bend', 'Miami County', 'Kansas City', 'Cherokee Place',
                   'Seneca', 'Neosho', 'Indian Creek', 'Indian Trail', 'Arrow Rock', 'Sac River', 'Pemiscot')

    def short_citation(self, number: str) -> str:
        # "1 CSR 10-1.010" is cited "Mo. Code Regs. Ann. tit. 1, § 10-1.010".
        title, rest = number.split(' CSR ')
        return f'{self.CODE_SHORT} {title}, § {rest}'

    def contents(self) -> list[dict]:
        files, seen = [], set()
        for title in TITLES:
            url = TITLE_PAGE.format(title) if title != 23 else SITE + '/adrules/csr/current/23csr'
            page = self.get(url).decode('utf-8', 'replace')
            name = re.search(r'<h2[^>]*>(?:<a[^>]*></a>)?\s*(Title [^<]+)</h2>', page)
            divisions = [(m.start(), text_of(m.group(1))) for m in re.finditer(r'<h3[^>]*>(.*?)</h3>', page, re.S)]
            for link in LINK.finditer(page):
                href, attributes, words, after = link.groups()
                aria = re.search(r'aria-label="([^"]*)"', attributes)
                division = [heading for start, heading in divisions if start < link.start()]
                label = aria.group(1) if aria else f"{division[-1] if division else ''} | {text_of(words)} {text_of(after)}"
                href = 'https:' + href if href.startswith('//') else href if href.startswith('http') else SITE + href
                file = href.rsplit('/', 1)[1]
                if file.lower() in seen:
                    continue
                seen.add(file.lower())
                files.append({'title': title, 'title_name': text_of(name.group(1)) if name else f'Title {title}', 'url': href,
                              'file': file, 'label': text_of(label or '')})
        return files

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        files = json.loads(listing.read_text())
        failed = self.download_all([(f['url'], raw / 'pdf' / f['file'].replace('%20', ' ')) for f in files])
        print(f'MO: {len(files)} chapter files; {len(failed)} failed', *failed[:10])
        # A large chapter is printed in segments: the title page links the first ("19c30-40a.pdf"), whose "Next Section" button
        # leads to the next ("19c30-40b.pdf"). Ask for each next letter until the site has none.
        segments_path = raw / 'segments.json'
        segments = json.loads(segments_path.read_text()) if segments_path.exists() else {}
        for entry in files:
            first = re.match(r'(.*\d)a\.pdf$', entry['file'], re.I)
            if not first or entry['file'] in segments:
                continue
            found = []
            for letter in 'bcdefghijklmnopqrstuvwxyz':
                url = entry['url'][:-len(entry['file'])] + f'{first.group(1)}{letter}.pdf'
                path = raw / 'pdf' / f'{first.group(1)}{letter}.pdf'
                if not path.exists():
                    try:
                        data = self.get(url)
                    except Exception:
                        break
                    if not data.startswith(b'%PDF'):
                        break
                    path.write_bytes(data)
                found.append({'file': path.name, 'url': url})
            segments[entry['file']] = found
            segments_path.write_text(json.dumps(segments, indent=1))
        print(f'MO: {sum(len(v) for v in segments.values())} further segments of {len(segments)} segmented chapters')

    @staticmethod
    def texts(pdf: Path) -> tuple[str, str]:
        """The PDF's text twice: laid out (for the contents pages) and in reading order, column by column, without the running
        heads and feet."""
        cache = pdf.with_suffix('.cols.txt')
        layout_cache = pdf.with_suffix('.layout.txt')
        if not cache.exists():
            cache.write_text(columns_text(pdf))
        if not layout_cache.exists():
            layout_cache.write_text(subprocess.run(['pdftotext', '-enc', 'UTF-8', '-layout', '-l', '6', str(pdf), '-'],
                                                   capture_output=True, text=True).stdout)
        return layout_cache.read_text().replace('\u200b', ''), cache.read_text().replace('\u200b', '')

    @staticmethod
    def listed(layout: str) -> list[tuple[str, str]]:
        """The chapter's own table of contents: (rule number, heading) for every rule it lists, in order."""
        entries, current = [], None
        for page in layout.split('\f'):
            if not LEADER.search(page):
                if entries:
                    break
                continue
            for line in page.splitlines():
                start = re.match(r'\s*(\d+ CSR \d+-\d+\.\d+[0-9A-Za-z]*)\s+(.*)$', line)
                if start:
                    current = [start.group(1), start.group(2)]
                    entries.append(current)
                elif current and line.strip() and not LEADER.search(current[1]) and not re.match(r'\s*(?:Title|Page)\s*$', line.strip()):
                    current[1] += ' ' + line.strip()
        return [(number, clean(LEADER.sub('', heading))) for number, heading in entries]

    def parse(self, raw: Path) -> Iterator[Section]:
        files = json.loads((raw / 'contents.json').read_text())
        seen, missing, unlisted = set(), [], []
        segments = json.loads((raw / 'segments.json').read_text()) if (raw / 'segments.json').exists() else {}
        for entry in sorted(files, key=lambda f: [(int(p) if p.isdigit() else 0, p) for p in re.findall(r'\d+|[a-z]+', f['file'].lower())]):
            pdf = raw / 'pdf' / entry['file'].replace('%20', ' ')
            if not pdf.exists():
                raise SystemExit(f"MO file {entry['file']} was not downloaded: run fetch again")
            layout, body = self.texts(pdf)
            rules = self.listed(layout)
            if not rules:
                unlisted.append(entry['file'])
                continue
            # The body begins after the contents pages.
            pages = layout.split('\f')
            skip = 0
            while skip < len(pages) and not LEADER.search(pages[skip]):
                skip += 1
            while skip < len(pages) and LEADER.search(pages[skip]):
                skip += 1
            body = '\n'.join(body.split('\f')[skip:])
            # The chapter's further segments, and where each begins in the body.
            pieces = [(0, entry['url'])]
            for segment in segments.get(entry['file'], []):
                pieces.append((len(body) + 1, segment['url']))
                body += '\n' + self.texts(raw / 'pdf' / segment['file'])[1].replace('\f', '\n')
            # Each listed rule's heading in the body: its number at the start of a line, followed by the heading's first word
            # (pdftotext may order the short entries of a two- or three-column page out of turn, so positions are sorted after).
            starts = []
            for number, heading in rules:
                first = re.escape(heading.split()[0]) if heading.split() else ''
                # A cross-reference may also start a line with the number and heading ("3 CSR 10-11.181 Turkey Hunting, and ..."):
                # the rule's own heading is the one its PURPOSE follows, when one does.
                candidates = list(re.compile(r'^' + re.escape(number) + r'\s+' + first, re.M).finditer(body)) if first else []
                purposed = [c for c in candidates if 'PURPOSE' in body[c.end():c.end() + 500]]
                found = (purposed or candidates or [None])[0] or re.compile(r'^' + re.escape(number) + r'\b', re.M).search(body)
                if not found and first:
                    # A heading whose title number or "CSR" the PDF's text lost or set on the line before ("190-11.010 Subordinated").
                    rest = re.escape(number.split(' CSR ')[1])
                    found = re.compile(r'^\s*(?:[\d ]*\s*CSR\s+)?' + rest + r'\s+' + first, re.M).search(body)
                if not found:
                    if re.search(r'\((?i:Rescinded|Moved|Transferred|Expired|Terminated)\b', heading) and number not in seen:
                        # Listed as rescinded or moved, with no entry of its own in the body: kept as the contents list it.
                        seen.add(number)
                        yield Section(number=number, heading=re.sub(r'\s*\((?i:Rescinded|Moved|Transferred|Expired|Terminated)\b[^)]*\)', '', heading),
                                      text='', url=entry['url'], title=number.split('.')[0], title_name=entry['title_name'], status='repealed',
                                      extra={'file': entry['file']})
                    else:
                        missing.append(f"{number} ({entry['file']})")
                    continue
                starts.append((found.start(), number, heading))
            starts.sort()
            label = entry['label']
            division = label.split('|')[0].strip().title() if '|' in label else ''
            chapter_name = label.split('|')[1].strip() if '|' in label else label
            for index, (start, number, heading) in enumerate(starts):
                if number in seen:
                    continue
                seen.add(number)
                end = starts[index + 1][0] if index + 1 < len(starts) else len(body)
                block = body[start:end]
                block = re.sub(r'^' + re.escape(number) + r'\s*', '', block)
                # The heading as the body prints it, across lines.
                # The heading as the body prints it, across lines (letters and digits compared, since a hyphen or space may differ).
                wanted = re.sub(r'[^0-9A-Za-z]', '', re.sub(r'\((?i:Rescinded|Moved|Transferred|Expired|Terminated)[^)]*\)', '', heading))
                index, matched = 0, 0
                while index < len(block) and matched < len(wanted):
                    if block[index].isalnum():
                        if block[index] != wanted[matched]:
                            break
                        matched += 1
                    index += 1
                if wanted and matched == len(wanted):
                    block = block[index:]
                block = clean(block)
                block = re.sub(r'^\((?i:Rescinded|Moved|Transferred|Expired|Terminated)[^)]*\)\s*', '', block)
                notes = list(AUTHORITY.finditer(block))
                if notes:
                    text, history = block[:notes[-1].start()], block[notes[-1].start():].strip()
                elif re.match(r'(?:Emergency rule|Original rule|This rule) (?:was )?(?:originally )?filed', block):
                    text, history = '', block  # an emergency rule that expired: only its source note is printed
                else:
                    text, history = block, ''
                text = clean(PUBLISHER_NOTE.sub(' ', text))
                status = 'repealed' if re.search(r'\((?i:Rescinded|Moved|Transferred|Expired|Terminated)\b', heading) or not text else 'live'
                heading = re.sub(r'\s*\((?i:Rescinded|Moved|Transferred|Expired|Terminated)\b[^)]*\)', '', heading).strip()
                filed = ORIGINAL.search(history)
                act, enacted = '', None
                if filed:
                    act = f"{number.split('.')[0]} filed {filed.group(1)} {filed.group(2)}, {filed.group(3)}"
                    month = month_number(filed.group(4)) if filed.group(4) else month_number(filed.group(1))
                    year = int(filed.group(6) or filed.group(3))
                    day = int(filed.group(5) or filed.group(2))
                    enacted = [year, month, day] if month else [year]
                url = [piece_url for piece_start, piece_url in pieces if piece_start <= start][-1]
                yield Section(number=number, heading=heading, text=text, url=url,
                              title=number.split('.')[0], title_name=f"{entry['title_name']}; {division}; {chapter_name}",
                              history=history, status=status, act=act, enacted=enacted, extra={'file': entry['file']})
        print(f'MO: {len(seen)} rules; {len(missing)} listed rules not found in the body:', *missing)
        print(f'MO: {len(unlisted)} files with no table of contents (special notices):', *unlisted[:15])


ADAPTER = Missouri()
