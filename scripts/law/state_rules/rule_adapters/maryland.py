"""Maryland: the Code of Maryland Regulations (COMAR), read from the Division of State Documents' own bulk release of COMAR in XML,
the GitHub repository maryland-dsd/law-xml-codified (branch current-cc-by-nc-sa, the current publication). The Division's COMAR site
(regs.maryland.gov, run on the Open Law Library platform) asks readers "Please do not scrape. Instead, bulk download" and links
this repository, so nothing is read from the site itself; records link to each regulation's page there. The current release is
licensed CC BY-NC-SA 4.0 by the State (a CC0 copy trails it by 180 days); the project's use is noncommercial and link only.

The XML holds one file per chapter (comar/<title>/<subtitle>/<chapter>.xml), with each regulation a <section> ("Regulation .01")
and the chapter's authority and administrative history as annotations on the chapter. Subtitle 01.01 holds the Governor's executive
orders, one file per year, each order a <section type="eo">, numbered 01.01.<year>.<order>. Quoted statute text inside an order
(<include>) is part of the order, not a regulation of its own."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Iterator

from lxml import etree

from core import Section, clean
from rule_adapters.base import Rules

REPOSITORY = 'https://github.com/maryland-dsd/law-xml-codified.git'
BRANCH = 'current-cc-by-nc-sa'
PAGE = 'https://regs.maryland.gov/us/md/exec/comar/{}'
NS = '{https://open.law/schemas/library}'
REGISTER = re.compile(r'\((\d+):(\d+) Md\. R\. (\d+)\)')
MONTHS = {m: i for i, m in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
                                      'October', 'November', 'December'), 1)}


def order(name: str) -> list:
    return [(int(part) if part.isdigit() else 0, part) for part in re.findall(r'\d+|[A-Z]+', name)]


def words(element) -> str:
    """The text of an element without its annotations, each block on its own."""
    parts = []

    def walk(node):
        if not isinstance(node.tag, str) or node.tag == NS + 'annotations':
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        if node.tag in (NS + 'text', NS + 'num', NS + 'heading', NS + 'td', NS + 'th', NS + 'p', NS + 'br', NS + 'aftertext'):
            parts.append(' ')

    walk(element)
    return clean(''.join(parts))


def history_lines(element) -> list[tuple[str, str]]:
    """The displayed history annotations directly on an element: (text, effective date)."""
    lines = []
    for annotations in element.findall(NS + 'annotations'):
        for annotation in annotations.findall(NS + 'annotation'):
            if annotation.get('type') == 'History' and annotation.get('display') != 'false':
                text = clean(''.join(annotation.itertext()))
                if text:
                    lines.append((text, annotation.get('effective') or annotation.get('eff') or ''))
    return lines


class Maryland(Rules):
    STATE = 'MD'
    NAME = 'Maryland'
    CODE_NAME = 'Code of Maryland Regulations'
    CODE_SHORT = 'Md. Code Regs.'
    AUTHOR = 'Maryland Division of State Documents'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'code-of-maryland-regulations'
    SOURCE_NOTE = ("Text read from the Maryland Division of State Documents' XML release of COMAR (github.com/maryland-dsd/law-xml-codified, "
                   'publication of Dec. 10, 2026) on Dec. 15, 2026.')
    NATION_NAMES = ('Piscataway', 'Nanticoke', 'Accohannock', 'Pocomoke Indian', 'Assateague People', 'Youghiogheny', 'Susquehannock', 'Lenape')
    PLACE_NAMES = ('Nanticoke River', 'Pocomoke River', 'Pocomoke City', 'Piscataway Creek', 'Piscataway Park', 'Youghiogheny River', 'Indian Head',
                   'Indian Creek', 'Indian Springs', 'Assateague Island', 'Susquehanna', 'Patuxent', 'Choptank', 'Wicomico', 'Potomac')

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        folder = raw / 'law-xml-codified'
        if not folder.exists():
            subprocess.run(['git', 'clone', '-q', '--depth', '1', '--branch', BRANCH, REPOSITORY, str(folder)], check=True)
        head = subprocess.run(['git', '-C', str(folder), 'log', '-1', '--format=%H %cs'], capture_output=True, text=True).stdout.strip()
        chapters = [p for p in (folder / 'us/md/exec/comar').glob('*/*/*.xml') if p.name != 'index.xml']
        print(f'MD: {len(chapters)} chapter files at commit {head}')

    @staticmethod
    def heading_of(path: Path) -> str:
        if not path.exists():
            return ''
        return clean(etree.parse(str(path)).getroot().findtext(NS + 'heading') or '')

    def parse(self, raw: Path) -> Iterator[Section]:
        comar = raw / 'law-xml-codified/us/md/exec/comar'
        for title in sorted((p for p in comar.iterdir() if p.is_dir()), key=lambda p: order(p.name)):
            title_name = self.heading_of(title / 'index.xml')
            for subtitle in sorted((p for p in title.iterdir() if p.is_dir()), key=lambda p: order(p.name)):
                subtitle_name = self.heading_of(subtitle / 'index.xml')
                for path in sorted((p for p in subtitle.glob('*.xml') if p.name != 'index.xml'), key=lambda p: order(p.stem)):
                    root = etree.parse(str(path)).getroot()
                    chapter = f'{title.name}.{subtitle.name}.{path.stem}'
                    chapter_name = clean(root.findtext(NS + 'heading') or root.findtext(NS + 'prefix') or '')
                    name = f'Title {title.name} {title_name}; Subtitle {subtitle.name} {subtitle_name}; Chapter {path.stem} {chapter_name}'
                    chapter_history = history_lines(root)
                    for section in root.iter(NS + 'section'):
                        if section.findtext(NS + 'prefix') not in ('Regulation', 'Executive Order'):
                            continue
                        if any(a.tag == NS + 'include' for a in section.iterancestors()):
                            continue
                        number = f"{chapter}{clean(section.findtext(NS + 'num') or '')}"
                        heading = clean(section.findtext(NS + 'heading') or '').rstrip('.')
                        body = [words(child) for child in section if isinstance(child.tag, str)
                                and child.tag not in (NS + 'prefix', NS + 'num', NS + 'heading', NS + 'annotations')]
                        text = clean(' '.join(body))
                        own = history_lines(section)
                        history = own + chapter_history
                        status = 'repealed' if re.search(r'\bRepealed\b', heading) and len(text.split()) < 15 or not text else 'live'
                        lines = ' '.join(line for line, _ in (chapter_history or own))
                        cite = REGISTER.search(lines) or REGISTER.search(' '.join(line for line, _ in history))
                        act = f'{cite.group(1)}:{cite.group(2)} Md. R. {cite.group(3)}' if cite else ''
                        date = re.search(r'(' + '|'.join(MONTHS) + r') (\d{1,2}), (\d{4})', lines)
                        enacted = [int(date.group(3)), MONTHS[date.group(1)], int(date.group(2))] if date else None
                        yield Section(number=number, heading=heading, text=text, url=PAGE.format(number), title=chapter, title_name=name,
                                      history=' '.join(line for line, _ in history), status=status, act=act, enacted=enacted)


ADAPTER = Maryland()
