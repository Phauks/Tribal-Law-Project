"""Indiana: the Indiana Code, read from the General Assembly's code files (iga.in.gov/ic/<year>/Title_<n>.html).

The General Assembly's code page (iga.in.gov/laws/<year>/ic/titles/<n>) is a script application that cloud sessions cannot load,
but it reads each whole title from a plain HTML file, and those files answer cloud sessions. Each title file prints the title,
article, chapter and section heads as `<div class="...">` blocks with the citation as the id ("1-1-1-2"), the section's text as
paragraphs, and its history line in italics ("As added by P.L.1-1990, SEC.1. Amended by ..."). The recodification notes
(`<p class="derivation">`) are the editors', not the law, and are left out. Repealed sections are not printed. Section numbers
are `<title>-<article>-<chapter>-<section>` ("1-1-1-2"), cited "Ind. Code § 1-1-1-2". Each record links to the section on the
code page."""
from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path
from typing import Iterator

from adapters.base import State
from core import Section, clean

SITE = 'https://iga.in.gov'
YEAR = 2026
# The titles the code page lists (Title 7 was replaced by Title 7.1).
TITLES = [str(n) for n in range(1, 7)] + ['7.1'] + [str(n) for n in range(8, 37)]
HEAD = re.compile(r'<div class="(title|article|chapter|section)" id="([^"]+)"[^>]*>(.*?)<div style="clear: both;"></div></div>', re.S)
PARAGRAPH = re.compile(r'<p\b([^>]*)>(.*?)</p>', re.S)
HISTORY = re.compile(r'^\s*(?:As added by|As amended by|Formerly:|Amended by|As redesignated by)', re.I)
# The first law the history line names: "As added by P.L.1-1990, SEC.1", "As added by Acts 1981, P.L.1, SEC.1".
LAW = re.compile(r'(?:P\.L\.\s*(\d+)-(\d{4}))|(?:Acts\s+(\d{4})(?:\s*\([^)]*\))?,\s*P\.L\.\s*(\d+))')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def name_case(text: str) -> str:
    """"LAWS GOVERNING THE STATE" -> "Laws Governing the State"; text already in mixed case is kept."""
    if text != text.upper():
        return text
    small = {'and', 'or', 'of', 'the', 'to', 'in', 'for', 'on', 'by', 'a', 'an', 'at', 'with'}
    words = text.lower().split()
    return ' '.join(word if i and word in small else word[:1].upper() + word[1:] for i, word in enumerate(words))


class Indiana(State):
    STATE = 'IN'
    NAME = 'Indiana'
    CODE_NAME = 'Indiana Code'
    CODE_SHORT = 'Ind. Code'
    AUTHOR = 'Indiana General Assembly'
    EDITION = YEAR
    RETRIEVED = '2026-12-14'
    KEY_PREFIX = 'indiana-statutes'
    SOURCE_NOTE = ("Text read from the Indiana General Assembly's 2026 Indiana Code title file (iga.in.gov/ic/2026) on Dec. 14, 2026; "
                   "the recodification notes are left out.")
    NATION_NAMES = ('Miami', 'Potawatomi', 'Pokagon', 'Shawnee', 'Lenape', 'Delaware Indian', 'Delaware Nation', 'Delaware Tribe',
                    'Kickapoo', 'Wea', 'Piankeshaw', 'Wyandot')
    PLACE_NAMES = ('Miami County', 'county of Miami', 'Miami Township', 'Miami University', 'Miami-Dade',
                   'Delaware County', 'county of Delaware', 'Delaware Township', 'Shawnee Township', 'Kickapoo Township',
                   'Wea Township', 'Potawatomi Zoo', 'Potawatomi Wildlife Park', 'Lenape Trail',
                   'Indian Creek', 'Indian Lake', 'Indian Village')
    WORKERS = 1
    PAUSE = 2.0

    REFERENCE = (r'\bIC (\d+(?:\.\d+)?-\d+(?:\.\d+)?-\d+(?:\.\d+)?-\d+(?:\.\d+)?)\b', '')

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} § {number}'

    def printed_label(self, number: str) -> str:
        return f'IC {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        failed = []
        for title in TITLES:
            for kind in ('html', 'json'):
                path = raw / 'titles' / f'Title_{title}.{kind}'
                if path.exists():
                    continue
                try:
                    data = self.get(f'{SITE}/ic/{YEAR}/Title_{title}.{kind}')
                except Exception:
                    failed.append(f'{title}.{kind}')
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                time.sleep(self.PAUSE)
        print(f'IN: {len(TITLES)} titles, {len(failed)} failed', *failed, flush=True)

    def parse(self, raw: Path) -> Iterator[Section]:
        seen: dict[str, Section] = {}
        order: list[str] = []
        for title in TITLES:
            path = raw / 'titles' / f'Title_{title}.html'
            if not path.exists():
                continue
            page = path.read_text(errors='replace')
            names = {'title': '', 'article': '', 'chapter': ''}
            levels: dict[str, list[str]] = {}
            heads = list(HEAD.finditer(page))
            for i, match in enumerate(heads):
                kind, number = match.group(1), match.group(2)
                description = re.search(r'id="shortdescription"[^>]*>(.*?)</span>', match.group(3), re.S)
                name = text_of(description.group(1)) if description else ''
                if kind != 'section':
                    names[kind] = f'{number}: {name_case(name)}'
                    order_of = ('title', 'article', 'chapter')
                    for lower in order_of[order_of.index(kind):]:
                        levels.pop(lower, None)
                    levels[kind] = [kind.title(), number.split('-')[-1], re.sub(r'^(?:TITLE|ARTICLE|CHAPTER|Title|Article|Chapter)\s+[0-9.]+\.?\s*', '', name_case(name)).rstrip('.').strip()]
                    if kind == 'title':
                        names['article'] = names['chapter'] = ''
                    elif kind == 'article':
                        names['chapter'] = ''
                    continue
                end = heads[i + 1].start() if i + 1 < len(heads) else len(page)
                parts, history = [], ''
                for paragraph in PARAGRAPH.finditer(page[match.end():end]):
                    if 'derivation' in paragraph.group(1):
                        continue
                    line = text_of(paragraph.group(2))
                    if not line:
                        continue
                    if HISTORY.match(line):
                        history = line
                    else:
                        parts.append(line)
                text = clean(' '.join(parts))
                # A section printed in two versions (before and after an amendment takes effect) has ids "<number>-a" and "<number>-b".
                version = re.match(r'^(.*\d)-([a-z])$', number)
                if version:
                    number = version.group(1)
                article = '-'.join(number.split('-')[:2])
                title_name = ' / '.join(f'{label} {value}' for label, value in
                                        (('Title', names['title']), ('Article', names['article']), ('Chapter', names['chapter'])) if value)
                if number in seen:
                    # A section printed in two versions (one before and one after an amendment takes effect): judge both.
                    seen[number].text = clean(f'{seen[number].text} [Other version:] {text}')
                    seen[number].lines = seen[number].lines + ['[Other version:]'] + parts
                    continue
                law = LAW.search(history)
                act, enacted = '', None
                if law:
                    year, chapter = (law.group(2), law.group(1)) if law.group(1) else (law.group(3), law.group(4))
                    act, enacted = f'{year}-{chapter}', [int(year)]
                status = 'repealed' if re.match(r'^\s*\[?(?:Repealed|Expired)\]?\.?\s*(?:[(\[].*)?$', name, re.I) or not text else 'live'
                seen[number] = Section(number=number, heading=name.rstrip('.').strip(), text=text,
                                       url=f'{SITE}/laws/{YEAR}/ic/titles/{title}#{number}', title=article, title_name=title_name,
                                       history=history, status=status, act=act, enacted=enacted, lines=parts,
                                       path=[list(levels[kind]) for kind in ('title', 'article', 'chapter') if kind in levels])
                order.append(number)
        for number in order:
            yield seen[number]


ADAPTER = Indiana()
