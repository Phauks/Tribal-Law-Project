"""North Dakota: the North Dakota Century Code, read from the Legislative Branch's chapter PDFs (ndlegis.gov/cencode/t<title>c<chapter>.pdf),
listed with every section's number and name on its Century Code page. The PDFs print no source notes, so the records carry no
enactment year and the near sample is drawn only from sections printed next to a strong hit."""
from __future__ import annotations

import html
import json
import re
import subprocess
from pathlib import Path
from typing import Iterator

from adapters.base import State
from core import Section, clean

SITE = 'https://ndlegis.gov'
INDEX = SITE + '/general-information/north-dakota-century-code'


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace('‑', '-'))


ENUMERATOR = re.compile(r'^(?:\d{1,3}\.|[a-z]\.|\(\d{1,3}\)|\([a-z]{1,4}\))\s')


def level_of(name: str) -> list[str]:
    """["Chapter", "1-01", "General Principles and Definitions"] from "Chapter 1-01 - General Principles and Definitions"."""
    match = re.match(r'^(Title|Chapter)\s+(\S+)\s+-\s+(.*)$', name.strip())
    return [match.group(1), match.group(2), match.group(3).strip()] if match else ['Chapter', '', name.strip()]


class NorthDakota(State):
    STATE = 'ND'
    NAME = 'North Dakota'
    CODE_NAME = 'North Dakota Century Code'
    CODE_SHORT = 'N.D. Cent. Code'
    AUTHOR = 'North Dakota Legislative Branch'
    EDITION = 2025
    RETRIEVED = '2026-11-27'
    KEY_PREFIX = 'north-dakota-century-code'
    SOURCE_NOTE = "Text read from the North Dakota Legislative Branch's PDF of the section's chapter of the Century Code (ndlegis.gov/cencode) on Nov. 27, 2026."
    NATION_NAMES = ('Sioux', 'Lakota', 'Dakota Sioux', 'Nakota', 'Mandan', 'Hidatsa', 'Arikara', 'Three Affiliated', 'Turtle Mountain',
                    'Chippewa', 'Ojibwe', 'Standing Rock', 'Spirit Lake', 'Sisseton', 'Wahpeton Oyate', 'Fort Berthold', 'Trenton Indian')
    PLACE_NAMES = ('Sioux County', 'Sioux Falls', 'Big Sioux', 'Mandan city', 'city of Mandan', 'City of Mandan', 'Lake Sakakawea',
                   'Turtle Mountain Community College', 'Spirit Lake Casino', 'city of Wahpeton', 'City of Wahpeton', 'Mandan, North Dakota')
    WORKERS = 6

    REFERENCE = (r'\bsections? (\d+(?:\.\d+)?-\d+(?:\.\d+)?-\d+(?:\.\d+)?)\b', '')

    def printed_label(self, number: str) -> str:
        return number

    def layout_text(self, path: Path) -> str:
        """The PDF's text with its layout kept (pdftotext -layout), which shows where paragraphs start: a paragraph's first line is
        indented, a plain paragraph's later lines sit at the margin, and a numbered paragraph's later lines hang under its words."""
        cache = path.with_suffix('.layout.txt')
        if not cache.exists():
            cache.write_text(subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'], capture_output=True, text=True).stdout)
        return re.sub(r'\n\s*Page No\. \d+\s*\n', '\n', cache.read_text()).replace('\f', '\n')

    @staticmethod
    def paragraphs_of(lines: list[str]) -> list[str]:
        out: list[list[str]] = []
        hanging, previous = None, ''
        for line in lines:
            if not line.strip():
                continue
            indent = len(line) - len(line.lstrip(' '))
            words = line.strip()
            numbered = ENUMERATOR.match(words)
            # A line at the same indent as a full line before it goes on that paragraph (a paragraph inside a numbered one).
            runs_on = indent == len(previous) - len(previous.lstrip(' ')) and len(previous.rstrip()) >= 55 and not previous.rstrip().endswith(":")
            if numbered or not out or (indent > 0 and (hanging is None or indent <= hanging) and not runs_on):
                out.append([words])
                hanging = indent if numbered else hanging if hanging is not None and indent > 0 else None
            else:
                out[-1].append(words)
            previous = line
        return [clean(' '.join(each)) for each in out]

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        index = raw / 'index.html'
        if not index.exists():
            index.write_bytes(self.get(INDEX))
        pdfs = list(dict.fromkeys(re.findall(r'href="(/cencode/t[0-9a-z.-]+\.pdf)', index.read_text(errors='replace'))))
        failed = self.download_all((SITE + pdf, raw / 'pdfs' / pdf.rsplit('/', 1)[1]) for pdf in pdfs)
        print(f'ND: {len(pdfs)} chapter PDFs, {len(failed)} failed', *failed[:10])

    def listing(self, raw: Path) -> list[dict]:
        page = (raw / 'index.html').read_text(errors='replace')
        rows, title_name, chapter_name = [], '', ''
        for match in re.finditer(r'<h2>(.*?)</h2>|<h3>(.*?)</h3>|<td class="no-wrap"><a href="(/cencode/[^"#]+)#nameddest=([^"]+)">([^<]+)</a></td>\s*<td>(.*?)</td>', page, re.S):
            if match.group(1):
                title_name = text_of(match.group(1))
            elif match.group(2):
                chapter_name = text_of(match.group(2))
            else:
                rows.append({'pdf': match.group(3), 'dest': match.group(4), 'number': text_of(match.group(5)), 'heading': text_of(match.group(6)),
                             'title_name': f'{title_name} / {chapter_name}', 'chapter': chapter_name.split(' - ')[0].replace('Chapter ', '')})
        return rows

    def pdf_text(self, path: Path) -> str:
        cache = path.with_suffix('.txt')
        if not cache.exists():
            cache.write_text(subprocess.run(['pdftotext', '-enc', 'UTF-8', str(path), '-'], capture_output=True, text=True).stdout)
        text = cache.read_text()
        return re.sub(r'\n\s*Page No\. \d+\s*\n', '\n', text).replace('\f', '\n')

    def parse(self, raw: Path) -> Iterator[Section]:
        rows = self.listing(raw)
        by_pdf: dict[str, list[dict]] = {}
        for row in rows:
            by_pdf.setdefault(row['pdf'], []).append(row)
        seen = set()
        for pdf, members in by_pdf.items():
            path = raw / 'pdfs' / pdf.rsplit('/', 1)[1]
            if not path.exists():
                raise SystemExit(f'ND chapter {pdf} was not downloaded: run fetch again')
            text = self.pdf_text(path)
            layout = self.layout_text(path)
            layout_starts, at = [], 0
            for row in members:
                match = re.compile(r'(?:^|\n)[ ]*' + re.escape(row['number']) + r'\.\s').search(layout, at)
                layout_starts.append(match.start() if match else None)
                if match:
                    at = match.end()
            # Find each listed section's start in order, so a number quoted inside another section is not taken for a start.
            starts, at = [], 0
            for row in members:
                match = re.compile(r'(?:^|\n)\s*' + re.escape(row['number']) + r'\.\s').search(text, at)
                starts.append(match.start() if match else None)
                if match:
                    at = match.end()
            for index, row in enumerate(members):
                if row['number'] in seen:
                    continue
                seen.add(row['number'])
                start = starts[index]
                later = [s for s in starts[index + 1:] if s is not None]
                body = text[start:later[0] if later else len(text)] if start is not None else ''
                body = clean(body)
                body = re.sub(r'^' + re.escape(row['number']) + r'\.\s*', '', body)
                heading = row['heading'].rstrip('.').strip()
                # The PDF prints the catchline first; take it off by its length in words (the PDF's line breaks fall anywhere).
                words = len(heading.replace('-', ' - ').split())
                lead = body.split()
                if heading and lead:
                    cut = 0
                    for count in range(max(1, words - 3), min(len(lead), words + 6) + 1):
                        if lead[count - 1].endswith('.') and re.sub(r'\W', '', ' '.join(lead[:count])).lower().startswith(re.sub(r'\W', '', heading).lower()[:40]):
                            cut = count
                            break
                    body = ' '.join(lead[cut:])
                gone = r'^\[?(?:Repealed|Superseded|Transferred|Renumbered|Expired|Omitted|Obsolete|Reserved|Effective through)\b'
                status = 'live'
                if re.match(gone, heading, re.I) or re.match(r'^(?:Repealed|Superseded|Renumbered|Transferred)\b', body, re.I) and len(body) < 400:
                    status = 'repealed'
                elif not body:
                    status = 'missing'
                lines = []
                if layout_starts[index] is not None and body:
                    after = [each for each in layout_starts[index + 1:] if each is not None]
                    chunk = layout[layout_starts[index]:after[0] if after else len(layout)]
                    # The first paragraph is the number and catchline.
                    lines = self.paragraphs_of(chunk.strip('\n').split('\n'))[1:]
                title_label, _, chapter_label = row['title_name'].partition(' / ')
                path = [level_of(title_label), level_of(chapter_label)]
                url = f"{SITE}{pdf}#nameddest={row['dest']}"
                yield Section(number=row['number'], heading=heading, text=body, url=url, title=row['chapter'], title_name=row['title_name'],
                              status=status, lines=lines, path=path)


ADAPTER = NorthDakota()
