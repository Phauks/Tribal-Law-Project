"""Alaska: the Alaska Statutes, read from the Legislature's print view of each title
(akleg.gov/basis/statutes.asp?media=print&secStart=<title>&secEnd=<title>.99.999). The print view has no history lines."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from adapters.base import State
from core import Section, clean

BASE = 'https://www.akleg.gov/basis/statutes.asp'
TITLES = [1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36,
          37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47]


def text_of(fragment: str) -> str:
    fragment = re.sub(r'<br\s*/?>', ' ', fragment, flags=re.I)
    # A link or bold run sits inside the words ("AS 25.25.308</a>(b)"): it leaves no space; any other tag does.
    fragment = re.sub(r'</?(?:a|b|i|u|em|strong|span|font)\b[^>]*>', '', fragment, flags=re.I)
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def lines_of(fragment: str) -> list[str]:
    """The section's paragraphs: the print view ends each with a line break."""
    return [line for line in (text_of(piece) for piece in re.split(r'<br\s*/?>', fragment, flags=re.I)) if line]


def level(kind: str, name: str) -> list[str]:
    """["Chapter", "25", "Uniform Interstate Family Support Act"] from "Chapter 25. Uniform Interstate Family Support Act"."""
    match = re.match(rf'{kind}\s+([0-9A-Z]+)\.\s*(.*)$', name)
    return [kind, match.group(1), match.group(2).strip()] if match else [kind, '', name]


class Alaska(State):
    STATE = 'AK'
    NAME = 'Alaska'
    CODE_NAME = 'Alaska Statutes'
    CODE_SHORT = 'Alaska Stat.'
    AUTHOR = 'Alaska State Legislature'
    EDITION = 2025
    RETRIEVED = '2026-11-27'
    KEY_PREFIX = 'alaska-statutes'
    REFERENCE = (r'\bAS (\d{2}\.\d{2}\.\d{3})\b', 'https://www.akleg.gov/basis/statutes.asp#{number}')
    SOURCE_NOTE = "Text read from the Alaska State Legislature's print view of the Alaska Statutes 2025 (akleg.gov/basis/statutes.asp) on Nov. 27, 2026."
    NATION_NAMES = ('Tlingit', 'Haida', 'Tsimshian', 'Metlakatla', 'Annette Island', 'Athabascan', 'Athabaskan', 'Yupik', "Yup'ik", 'Inupiat',
                    'Inupiaq', 'Aleut', 'Alutiiq', 'Eyak', 'Gwich', 'Native village', 'Native corporation', 'Native corporations',
                    'regional corporation', 'village corporation', 'Alaska Native Claims Settlement', 'ANCSA', 'Eskimo')
    PLACE_NAMES = ('Haida Gwaii', 'Aleutian Islands', 'Aleutians East', 'Aleutians West', 'Aleutian Chain', 'Aleutian', 'Annette Island Reserve airport')
    WORKERS = 3

    def printed_label(self, number: str) -> str:
        return f'Sec. {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        (raw / 'titles.json').write_text(json.dumps(TITLES))
        failed = self.download_all((f'{BASE}?media=print&secStart={title}&secEnd={title}.99.999', raw / 'titles' / f'{title:02d}.html')
                                   for title in TITLES)
        print(f'AK: {len(TITLES)} titles, {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for title in json.loads((raw / 'titles.json').read_text()):
            page = (raw / 'titles' / f'{title:02d}.html').read_bytes().decode('windows-1252', 'replace')
            title_name, chapter_name, article_name = '', '', ''
            fresh_article = False
            pieces = re.split(r'(<b>(?:<a name="[0-9.]+">\s*</a>)?(?:<h[5-7]>.*?</h[5-7]>|Secs?\.\s*[0-9A-Z.]+.*?</b>))', page, flags=re.S)
            current = None

            def finish():
                if current is None:
                    return None
                number, heading, names, body, path = current
                text = text_of(body)
                gone = r'^\[?(?:Repealed|Renumbered|Reserved|Expired|Omitted)\b'
                # "Participation in Manpower Development and Training Act. [Repealed, § 1 ch 103 SLA 1968.]": the note ends the heading.
                status = ('repealed' if re.match(gone, heading, re.I) or re.search(r'\[(?:Repealed|Renumbered)\b', heading, re.I)
                          or re.match(r'^\[(?:Repealed|Renumbered)', text, re.I) else ('reserved' if not text else 'live'))
                return Section(number=number, heading=heading, text=text, url=f'{BASE}#{number}', title='.'.join(number.split('.')[:2]),
                               title_name=names, status=status, lines=lines_of(body), path=path)

            for index, piece in enumerate(pieces):
                if index % 2 == 0:
                    if current is not None:
                        current[3] += piece
                    continue
                head = re.search(r'<h([5-7])>(.*?)</h\1>', piece, re.S)
                if head:
                    name = text_of(head.group(2)).rstrip('.')
                    if head.group(1) == '5':
                        title_name, chapter_name, article_name = name, '', ''
                    elif head.group(1) == '6':
                        # The print view sometimes heads a chapter's first article just before the chapter ("Article 1. …",
                        # then "Chapter 15. …"): an article with no section under it yet belongs to the new chapter.
                        chapter_name, article_name = name, (article_name if fresh_article else '')
                    else:
                        article_name = name
                    fresh_article = head.group(1) == '7'
                    continue
                fresh_article = False
                section = finish()
                if section and section.number not in seen:
                    seen.add(section.number)
                    yield section
                names = ' / '.join(name for name in (title_name, chapter_name, article_name) if name)
                path = [level(kind, name) for kind, name in (('Title', title_name), ('Chapter', chapter_name), ('Article', article_name)) if name]
                # A run the code prints as one line, "Secs. 25.25.010 – 25.25.100. [Repealed, § 21 ch 57 SLA 1995.]": its first and
                # last numbers, both repealed, so the outline shows the run; its words no longer run into the section before.
                run = re.search(r'Secs\.\s*([0-9A-Z.]+?)\s*[^0-9A-Z\s]+\s*([0-9A-Z.]+?)\.\s+(.*?)</b>', piece, re.S)
                if run:
                    current = None
                    for number in dict.fromkeys((run.group(1), run.group(2))):
                        if number not in seen:
                            seen.add(number)
                            note = text_of(run.group(3))
                            yield Section(number=number, heading=note, text=note, url=f'{BASE}#{run.group(1)}', title='.'.join(number.split('.')[:2]),
                                          title_name=names, status='repealed', lines=[note], path=path)
                    continue
                match = re.search(r'Sec\.\s*([0-9A-Z.]+?)\.\s+(.*?)</b>', piece, re.S)
                heading = text_of(match.group(2)).rstrip('.') if match else ''
                current = [match.group(1), heading, names, '', path] if match else None
            section = finish()
            if section and section.number not in seen:
                yield section


ADAPTER = Alaska()
