"""District of Columbia: the D.C. Municipal Regulations (DCMR), read from the Office of Documents and Administrative Issuances'
site (dcregs.dc.gov). Each title's page (Common/DCMR/ChapterList.aspx?TitleNum=<n>) lists its chapters; each chapter's page
(RuleList.aspx?ChapterNum=<chapter>) lists its sections with the latest codified version's text as a Word file (RuleList.aspx?
DownloadFile=<id>), which ends with the section's AUTHORITY and SOURCE notes; those notes are its history. The site's robots.txt
closes only Drupal's administrative and search paths and sets no content signal. The DCMR's numbered titles are 1 and 3 to 31
(lettered subtitles such as 10-A and 22-B are listed under their title); the chapter lists of titles 2, 12 and 13 are empty.

Sections are numbered "<title>-<section>" ("1-100"), as the site names them, and cited "D.C. Mun. Regs. tit. 1, § 100"."""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://dcregs.dc.gov/Common/DCMR/'
TITLES = [str(n) for n in range(1, 32)]
NOTE = re.compile(r'^\s*(AUTHORITY|SOURCE|EDITOR\'?S NOTE|NOTE)\s*:', re.I | re.M)
MONTHS = {m: i for i, m in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
                                      'October', 'November', 'December'), 1)}
# A Register citation in a source note: "Final Rulemaking published at 57 DCR 1234 (March 5, 2010)".
REGISTER = re.compile(r'(\d+) DCR (\d+)(?:,\s*\d+)?\s*\((' + '|'.join(MONTHS) + r')\.? (\d{1,2}),? (\d{4})\)')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def number_order(number: str) -> list:
    return [(int(part) if part.isdigit() else 0, part) for part in re.findall(r'\d+|[A-Z]+', number)]


class DistrictOfColumbia(Rules):
    STATE = 'DC'
    NAME = 'District of Columbia'
    CODE_NAME = 'District of Columbia Municipal Regulations'
    CODE_SHORT = 'D.C. Mun. Regs.'
    AUTHOR = 'District of Columbia Office of Documents and Administrative Issuances'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'district-of-columbia-municipal-regulations'
    SOURCE_NOTE = ("Text read from the latest codified version of the section on the D.C. Office of Documents and Administrative "
                   'Issuances site (dcregs.dc.gov) on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Piscataway', 'Nacotchtank', 'Anacostan', 'Powhatan')
    PLACE_NAMES = ('Anacostia', 'Piscataway Park', 'Indian Head')

    def short_citation(self, number: str) -> str:
        title, section = number.split('-', 1)
        return f'{self.CODE_SHORT} tit. {title}, § {section}'

    def contents(self, raw: Path) -> list[dict]:
        self.download_all([(SITE + f'ChapterList.aspx?TitleNum={title}', raw / 'titles' / f'{title}.html') for title in TITLES])
        chapters = []
        for title in TITLES:
            page = (raw / 'titles' / f'{title}.html').read_text(errors='replace')
            heading = re.search(r'<span id="MainContent_lblChaptHeading">(.*?)</span>', page, re.S)
            title_name = text_of(heading.group(1)) if heading else ''
            numbers = re.findall(r'id="MainContent_rpt_ChaptList_lnkFile_(\d+)"[^>]*>([^<]+)</a>', page)
            names = dict(re.findall(r'id="MainContent_rpt_ChaptList_lblRegCat_(\d+)">([^<]*)</span>', page))
            for index, number in numbers:
                chapters.append({'title': title, 'title_name': title_name, 'chapter': text_of(number), 'name': text_of(names.get(index, ''))})
        self.download_all([(SITE + 'RuleList.aspx?ChapterNum=' + urllib.parse.quote(c['chapter']), raw / 'chapters' / f"{c['chapter']}.html")
                           for c in chapters])
        sections, seen = [], set()
        for chapter in chapters:
            path = raw / 'chapters' / f"{chapter['chapter']}.html"
            if not path.exists():
                raise SystemExit(f"DC chapter {chapter['chapter']} was not downloaded: run fetch again")
            page = path.read_text(errors='replace')
            for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S):
                number = re.search(r'id="MainContent_rpt_ruleList_lnkFile_\d+"[^>]*>([^<]+)</a>', row)
                if not number or text_of(number.group(1)) in seen:
                    continue
                file = re.search(r'DownloadFile=(\{?[0-9A-Fa-f-]+\}?)', row)
                heading = re.search(r'id="MainContent_rpt_ruleList_lblRegCat_\d+">(.*?)</span>', row, re.S)
                effective = re.search(r'id="MainContent_rpt_ruleList_Label2_\d+">(.*?)</span>', row, re.S)
                seen.add(text_of(number.group(1)))
                sections.append({'title': chapter['title'], 'title_name': chapter['title_name'], 'chapter': chapter['chapter'],
                                 'chapter_name': chapter['name'], 'number': text_of(number.group(1)),
                                 'heading': text_of(heading.group(1)) if heading else '', 'file': file.group(1) if file else '',
                                 'effective': text_of(effective.group(1)) if effective else ''})
        return sections

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(raw), indent=1))
        sections = json.loads(listing.read_text())
        failed = self.download_all([(SITE + 'RuleList.aspx?DownloadFile=' + urllib.parse.quote(s['file']), raw / 'docs' / f"{s['number']}.doc")
                                    for s in sections if s['file']])
        self.convert(raw)
        print(f"DC: {len(sections)} sections, {sum(1 for s in sections if not s['file'])} with no text file; {len(failed)} failed", *failed[:10])

    @staticmethod
    def convert(raw: Path) -> None:
        """Word files to text (LibreOffice, a hundred at a time)."""
        todo = [p for p in sorted((raw / 'docs').glob('*.doc')) if not p.with_suffix('.txt').exists()]
        for start in range(0, len(todo), 100):
            with tempfile.TemporaryDirectory() as profile:
                subprocess.run(['soffice', f'-env:UserInstallation=file://{profile}', '--headless', '--convert-to', 'txt:Text (encoded):UTF8',
                                '--outdir', str(raw / 'docs'), *map(str, todo[start:start + 100])], capture_output=True, timeout=3600)
            if (start // 100) % 10 == 0:
                print(f'  {min(start + 100, len(todo))} of {len(todo)} Word files converted', flush=True)

    def parse(self, raw: Path) -> Iterator[Section]:
        sections = json.loads((raw / 'contents.json').read_text())
        unread = []
        for entry in sorted(sections, key=lambda s: number_order(s['number'])):
            path = raw / 'docs' / f"{entry['number']}.txt"
            whole = path.read_text(errors='replace').lstrip('﻿') if path.exists() else ''
            if entry['file'] and not path.exists():
                unread.append(entry['number'])
            lines = whole.split('\n')
            # The first line repeats the number and heading ("100\tGENERAL PROVISIONS").
            # A few contents entries leave the title off the number ("2200" in chapter 29-22); put it back.
            number = entry['number'] if '-' in entry['number'] else f"{entry['title']}-{entry['number']}"
            section = number.split('-', 1)[1]
            if lines and re.match(r'\s*' + re.escape(section) + r'\b', lines[0]):
                lines = lines[1:]
            body = '\n'.join(lines)
            note = NOTE.search(body)
            text, history = (body[:note.start()], body[note.start():]) if note else (body, '')
            text, history = clean(text), clean(history)
            heading = entry['heading']
            status = 'repealed' if re.search(r'\b(?:REPEALED|RESERVED|EXPIRED|RECODIFIED)\b|\[Repealed\]|\[Reserved\]', heading, re.I) \
                or re.match(r'\[?(?:REPEALED|RESERVED|Repealed|Reserved)\b', text) or not text else 'live'
            first = REGISTER.search(history)
            yield Section(number=number, heading=heading, text=text,
                          url=SITE + 'SectionList.aspx?SectionNumber=' + urllib.parse.quote(number),
                          title=entry['chapter'], title_name=f"Title {entry['title']} {entry['title_name']}; Chapter {entry['chapter']} {entry['chapter_name']}",
                          history=history, status=status,
                          act=f'{first.group(1)} DCR {first.group(2)}' if first else '',
                          enacted=[int(first.group(5)), MONTHS[first.group(3)], int(first.group(4))] if first else None)
        if unread:
            print(f'DC: {len(unread)} sections whose text file was not converted:', *unread[:20])


ADAPTER = DistrictOfColumbia()
