"""North Dakota: the North Dakota Administrative Code, read from the Legislative Branch's chapter PDFs
(ndlegis.gov/information/acdata/pdf/<chapter>.pdf), listed by title, article and chapter on its Administrative Code page
(ndlegis.gov/agency-rules/north-dakota-administrative-code). robots.txt closes only the site's own machinery and search."""
from __future__ import annotations

import html
import json
import re
import subprocess
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://ndlegis.gov'
INDEX = SITE + '/agency-rules/north-dakota-administrative-code'
ENTRY = re.compile(r'<h2>(.*?)</h2>|<h3>(.*?)</h3>|<a class="no-items" href="(/information/acdata/pdf/[^"]+\.pdf)">(.*?)</a>'
                   r'|<td class="no-wrap"><a href="(/information/acdata/pdf/[^"]+\.pdf)">([^<]+)</a></td>\s*<td>(.*?)</td>', re.S)

NUMBER = r'\d+(?:\.\d+)?-\d+(?:\.\d+)?-\d+(?:\.\d+)?-\d+(?:\.\d+)?'
# A section opens a line, set in by at most five spaces or after a blank line, with its number and a period ("75-02-02.1-39.1
# Income" once lacks the period). A number that only wraps to the head of a line deeper within a paragraph ("... under
# section\n      33.1-24-05-252.") is not a start.
START = r'(?m)^(?:[ \t]{{0,5}}|(?<=\n\n)[ \t]*){}(?:\.(?=\s)|[ \t]+(?=[A-Z][^\n]*\.[ \t]*$))'
# A row of the chapter's list; a slip in its number ("108 01-01-13", "54-03.2-03-.03.1") is mended from the text's own start below.
TOC_ROW = re.compile(r'^(\d+[ .-][0-9.-]*\d)\s+(\S.*)$')
GONE = re.compile(r'^\[?(?:Repealed|Superseded|Transferred|Renumbered|Expired|Reserved|Obsolete|Invalid|Void)\b', re.I)
NOTE = re.compile(r'^\s*(?:History|General Authority|Law Implemented)\s*:', re.M)  # a "Note:" before them is the rule's own
DATE = re.compile(r'([A-Z][a-z]+)\.? (\d{1,2}), (\d{4})')
MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace('‑', '-'))


class NorthDakota(Rules):
    STATE = 'ND'
    NAME = 'North Dakota'
    CODE_NAME = 'North Dakota Administrative Code'
    CODE_SHORT = 'N.D. Admin. Code'
    AUTHOR = 'North Dakota Legislative Branch'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'north-dakota-administrative-code'
    SOURCE_NOTE = "Text read from the North Dakota Legislative Branch's PDF of the rule's chapter of the Administrative Code (ndlegis.gov/information/acdata) on Dec. 15, 2026."
    NATION_NAMES = ('Sioux', 'Lakota', 'Dakota Sioux', 'Nakota', 'Mandan', 'Hidatsa', 'Arikara', 'Three Affiliated', 'Turtle Mountain',
                    'Chippewa', 'Ojibwe', 'Standing Rock', 'Spirit Lake', 'Sisseton', 'Wahpeton Oyate', 'Fort Berthold', 'Trenton Indian')
    PLACE_NAMES = ('Sioux County', 'Sioux Falls', 'Big Sioux', 'Mandan city', 'city of Mandan', 'City of Mandan', 'Lake Sakakawea',
                   'Turtle Mountain Community College', 'Spirit Lake Casino', 'city of Wahpeton', 'City of Wahpeton', 'Mandan, North Dakota')
    WORKERS = 5

    def listing(self, raw: Path) -> list[dict]:
        """Every PDF the code page links, in code order, with its title's and article's names."""
        page = (raw / 'index.html').read_text(errors='replace')
        rows, title_name, article_name = [], '', ''
        for match in ENTRY.finditer(page):
            if match.group(1):
                title_name, article_name = text_of(match.group(1)), ''
            elif match.group(2):
                article_name = text_of(match.group(2))
            elif match.group(3):
                rows.append({'pdf': match.group(3), 'number': match.group(3).rsplit('/', 1)[1][:-4], 'name': text_of(match.group(4)),
                             'title_name': title_name, 'article_name': article_name, 'kind': 'empty'})
            else:
                rows.append({'pdf': match.group(5), 'number': text_of(match.group(6)), 'name': text_of(match.group(7)),
                             'title_name': title_name, 'article_name': article_name, 'kind': 'chapter'})
        return rows

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        index = raw / 'index.html'
        if not index.exists():
            index.write_bytes(self.get(INDEX))
        rows = self.listing(raw)
        pdfs = list(dict.fromkeys(row['pdf'] for row in rows))
        failed = self.download_all((SITE + pdf, raw / 'pdfs' / pdf.rsplit('/', 1)[1]) for pdf in pdfs)
        print(f"ND: {sum(row['kind'] == 'chapter' for row in rows)} chapters, {len(pdfs)} PDFs, {len(failed)} failed", *failed[:10])


    def pdf_text(self, path: Path) -> str:
        """The PDF's text in its printed layout, without the page numbers at the foot of each page."""
        cache = path.with_suffix('.txt')
        if not cache.exists():
            cache.write_text(subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'], capture_output=True, text=True).stdout)
        text = re.sub(r'\n[ \t]*\d+[ \t]*\n?(?=\f|$)', '\n', cache.read_text())
        return text.replace('\f', '\n').replace('\u2011', '-')

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for row in self.listing(raw):
            if row['kind'] != 'chapter':
                continue
            path = raw / 'pdfs' / row['pdf'].rsplit('/', 1)[1]
            if not path.exists():
                raise SystemExit(f"ND chapter {row['number']} was not downloaded: run fetch again")
            text = '\n\n' + self.pdf_text(path)
            lines = text.split('\n')
            # The chapter's own list of sections, after the line "Section"; a long name wraps onto an indented line.
            listed, names, at, toc_end = [], {}, None, 0
            for index, line in enumerate(lines):
                if at is None:
                    if line.strip() == 'Section':
                        at = index
                    continue
                match = TOC_ROW.match(line.rstrip())  # a row starts the line; an indented line continues a long name
                if match:
                    listed.append(match.group(1))
                    names[match.group(1)] = match.group(2).strip()
                elif line.strip() and listed and line.startswith(' ') and not re.match(r'^\s*' + NUMBER + r'\.', line):
                    names[listed[-1]] += ' ' + line.strip()
                elif line.strip() or not listed:
                    if listed:
                        toc_end = len('\n'.join(lines[:index]))
                        break
            if not listed:  # no list: every line that opens with a section number of this chapter
                listed = list(dict.fromkeys(re.findall(r'(?m)^\s*(' + re.escape(row['number']) + r'-\d+(?:\.\d+)?)\.\s', text)))
            starts, cursor = [], toc_end
            for number in listed:
                match = re.compile(START.format(re.escape(number))).search(text, cursor)
                starts.append(match if match else None)
                if match:
                    cursor = match.end()
            # A slip in the list ("37-05-00-01" for the 37-05-01-01 the text prints): a listed number not found takes, in order, the
            # numbered starts the text prints between its found neighbours.
            index = 0
            while index < len(listed):
                if starts[index]:
                    index += 1
                    continue
                end = index
                while end < len(listed) and not starts[end]:
                    end += 1
                low = starts[index - 1].end() if index else toc_end
                high = starts[end].start() if end < len(listed) else len(text)
                found = [m for m in re.finditer(START.format('(' + NUMBER + ')'), text[:high]) if m.start() >= low
                         and m.group(1) not in listed]
                if len(found) == end - index:
                    for offset, match in enumerate(found):
                        names[match.group(1)] = names.get(listed[index + offset], '')
                        listed[index + offset], starts[index + offset] = match.group(1), match
                index = end
            title_name = f"{row['title_name']} / {row['article_name']} / Chapter {row['number']} - {row['name']}"
            for index, number in enumerate(listed):
                if number in seen:
                    continue
                seen.add(number)
                start = starts[index]
                later = [m.start() for m in starts[index + 1:] if m]
                chunk = text[start.end():later[0] if later else len(text)] if start else ''
                listed_name = clean(names.get(number, ''))
                # The catchline runs from the number to the first blank line.
                head, _, body = chunk.strip('\n').partition('\n\n')
                heading = clean(head)
                if len(heading) > 300 or not heading.endswith(('.', ']')):
                    heading, body = listed_name, chunk
                heading = re.sub(r'\.$', '', heading).strip()
                notes = NOTE.search(body)
                rule = clean(body[:notes.start()] if notes else body)
                history = ''
                found = re.search(r'(?ms)^\s*History\s*:(.*?)(?=^\s*(?:General Authority|Law Implemented|Note|Editor\'s Note)\s*:|\Z)', body)
                if found:
                    history = clean(found.group(1))
                status = 'live'
                if not start:
                    status = 'missing'
                elif GONE.match(heading) or GONE.match(rule) or '[Repealed]' in listed_name or not rule:
                    status = 'repealed'
                act, enacted = '', None
                first = DATE.search(history)
                # "Effective July 1, 2013; amended ..." gives the first adoption; "Amended effective ..." only a later change.
                if first and first.group(1).lower() in MONTHS and re.match(r'^Effective\b', history, re.I):
                    act = f'effective {first.group(3)}-{MONTHS.index(first.group(1).lower()) + 1:02d}-{int(first.group(2)):02d}'
                    enacted = [int(first.group(3)), MONTHS.index(first.group(1).lower()) + 1, int(first.group(2))]
                yield Section(number=number, heading=heading, text=rule, url=SITE + row['pdf'], title=row['number'], title_name=title_name,
                              history=history, status=status, act=act, enacted=enacted)


ADAPTER = NorthDakota()
