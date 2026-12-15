"""Virginia: the Virginia Administrative Code, read from the Division of Legislative Automated Systems' Virginia Law site
(law.lis.virginia.gov): each title's expanded contents (admincodeexpand/title<t>) list its agencies and chapters, and each chapter's
full-text page (admincodefull/title<t>/agency<a>/chapter<c>) prints all its sections. robots.txt asks every robot for
`Crawl-delay: 10`, so the adapter asks for one page every ten seconds on one worker. Chapters the contents mark "[Removed]" are not
fetched. Each record links to the section's own page (admincode/title<t>/agency<a>/chapter<c>/section<s>/).

At ten seconds a page the whole code (1,246 chapters in force on Dec. 15, 2026, and 25 contents pages) takes about three and a half hours, longer than a cloud session's background
commands live; set VA_RULES_LIMIT to fetch only the first N chapters (a test), or run the fetch on a GitHub runner."""
from __future__ import annotations

import html
import json
import os
import re
import time
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://law.lis.virginia.gov'
CRAWL_DELAY = 10
MONTHS = {name: number for number, name in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                                      'September', 'October', 'November', 'December'), 1)}
REGISTER = re.compile(r'Virginia Register\s+Volume (\d+), Issue (\d+), eff\. ([A-Z][a-z]+) (\d{1,2}), (\d{4})')
GONE = re.compile(r'^\[?(?:Repealed|Reserved|Expired|Transferred|Renumbered|Recodified|Removed|Not set out)\b', re.I)


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def number_key(number: str) -> list:
    return [int(part) if part.isdigit() else part for part in re.findall(r'\d+|[A-Za-z]+', number)]


class Virginia(Rules):
    STATE = 'VA'
    NAME = 'Virginia'
    CODE_NAME = 'Virginia Administrative Code'
    CODE_SHORT = 'Va. Admin. Code'
    AUTHOR = 'Virginia Code Commission'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'virginia-administrative-code'
    SOURCE_NOTE = ("Text read from the Virginia Division of Legislative Automated Systems' full-text page of the section's chapter of the "
                   'Virginia Administrative Code (law.lis.virginia.gov/admincode) on Dec. 15, 2026.')
    WORKERS = 1
    NATION_NAMES = ('Pamunkey', 'Mattaponi', 'Chickahominy', 'Rappahannock Tribe', 'Rappahannock Indian', 'Monacan', 'Nansemond', 'Nottoway',
                    'Cheroenhaka', 'Patawomeck', 'Upper Mattaponi', 'Powhatan Confederacy')
    PLACE_NAMES = ('Pamunkey River', 'Mattaponi River', 'Chickahominy River', 'Rappahannock River', 'Rappahannock County', 'Rappahannock Community College',
                   'Rappahannock-Rapidan', 'Rappahannock Area', 'Rappahannock Electric', 'Nansemond River', 'Nottoway County', 'Nottoway River',
                   'Powhatan County', 'Appomattox', 'Chesapeake', 'Occoquan', 'Potomac', 'Shenandoah', 'Accomack', 'Chickahominy Parkway',
                   'Upper Rappahannock', 'Middle Peninsula', 'Northern Neck')

    def short_citation(self, number: str) -> str:
        """"1VAC20-20-10" -> "1 Va. Admin. Code 20-20-10" (Bluebook form)."""
        match = re.match(r'^(\d+)VAC(.+)$', number)
        return f'{match.group(1)} {self.CODE_SHORT} {match.group(2)}' if match else f'{self.CODE_SHORT} {number}'

    _last = 0.0

    def polite(self, url: str) -> bytes:
        """One request every CRAWL_DELAY seconds, as robots.txt asks."""
        wait = self._last + CRAWL_DELAY - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return self.get(url)
        finally:
            Virginia._last = time.monotonic()

    def contents(self) -> list[dict]:
        front = self.polite(SITE + '/admincode/').decode('utf-8', 'replace')
        titles = list(dict.fromkeys(re.findall(r"href='/admincode/title(\d+)/'", front)))
        chapters = []
        for title in titles:
            page = self.polite(f'{SITE}/admincodeexpand/title{title}').decode('utf-8', 'replace')
            title_name = re.search(r"<h2>(Title \d+\.[^<]*)</h2>", page) or re.search(r'>(Title \d+\.[^<]*)<', page)
            agency_name = ''
            for kind, href, label, name in re.findall(r"<dt( class='child')?><a href='([^']+)'>([^<]+)</a></dt><dd(?: class='child')?>(.*?)</dd>", page, re.S):
                name = text_of(name)
                if not kind:
                    agency_name = f'{text_of(label)}. {name}'
                    continue
                match = re.match(r'/admincode/title(\d+)/agency(\d+)/chapter(\d+[A-Za-z]?)/', href)
                if match:
                    chapters.append({'title': match.group(1), 'agency': match.group(2), 'chapter': match.group(3), 'name': name,
                                     'agency_name': agency_name, 'title_name': text_of(title_name.group(1)) if title_name else f'Title {title}',
                                     'removed': bool(re.search(r'\[(?:Removed|Repealed)\]\s*$', name))})
            print(f'VA: title {title}: {sum(1 for c in chapters if c["title"] == title)} chapters', flush=True)
        return chapters

    @staticmethod
    def local(raw: Path, chapter: dict) -> Path:
        return raw / 'chapters' / f"{chapter['title']}-{chapter['agency']}-{chapter['chapter']}.html"

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        chapters = [chapter for chapter in json.loads(listing.read_text()) if not chapter['removed']]
        limit = int(os.environ.get('VA_RULES_LIMIT', '0') or 0)
        todo = [chapter for chapter in chapters if not self.local(raw, chapter).exists()]
        if limit:
            todo = todo[:limit]
        print(f'VA: {len(chapters)} chapters in force, {len(todo)} to fetch, about {len(todo) * CRAWL_DELAY / 3600:.1f} hours', flush=True)
        failed = []
        for done, chapter in enumerate(todo, 1):
            url = f"{SITE}/admincodefull/title{chapter['title']}/agency{chapter['agency']}/chapter{chapter['chapter']}"
            try:
                data = self.polite(url)
            except Exception:
                failed.append(url)
                continue
            path = self.local(raw, chapter)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            if done % 50 == 0:
                print(f'  {done} of {len(todo)} downloaded', flush=True)
        print(f'VA: {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        chapters = [chapter for chapter in json.loads((raw / 'contents.json').read_text()) if not chapter['removed']]
        missing = [chapter for chapter in chapters if not self.local(raw, chapter).exists()]
        if missing and not os.environ.get('VA_RULES_LIMIT'):
            raise SystemExit(f'VA: {len(missing)} chapters were not downloaded: run fetch again')
        seen = set()
        for chapter in chapters:
            path = self.local(raw, chapter)
            if not path.exists():
                continue
            for section in self.split(path.read_text(errors='replace'), chapter):
                if section.number in seen:
                    continue
                seen.add(section.number)
                yield section

    def split(self, page: str, chapter: dict) -> Iterator[Section]:
        body = re.search(r"<article id='admincode'>(.*?)</article>", page, re.S)
        if not body:
            return
        name = f"{chapter['title_name']}; {chapter['agency_name']}; Chapter {chapter['chapter']}. {chapter['name']}"
        sections = []  # [number, heading, text paragraphs, authority, history]
        part, sink = '', False
        for cls, fragment in re.findall(r'<(?:p|h\d)(?:\s+class=["\']?(\w+)["\']?)?[^>]*>(.*?)</(?:p|h\d)>', body.group(1), re.S):
            text = text_of(fragment)
            if not text:
                continue
            if cls == 'vacno':
                match = re.match(r'^(\d+VAC[0-9A-Za-z]+-[0-9A-Za-z]+-[0-9A-Za-z.:]+?)\.?\s+(.*)$', text) or re.match(r'^(\d+VAC\S+?)\.?$', text)
                if match:
                    heading = match.group(2) if match.lastindex and match.lastindex >= 2 else ''
                    sections.append([match.group(1), re.sub(r'\.+$', '', heading), [], [], [], part])
                    sink = False
                    continue
                # "Forms (1VAC20-20)" and "Documents Incorporated by Reference (1VAC20-20)": lists of linked files, not rules.
                sink = True
                continue
            if not sections or sink:
                continue
            if cls == 'auth':
                if text != 'Statutory Authority':
                    sections[-1][3].append(text)
                continue
            if cls == 'history':
                if text != 'Historical Notes':
                    sections[-1][4].append(text)
                continue
            if cls in ('part', 'article', 'subpart'):
                part = text
                continue
            sections[-1][2].append(text)
        for number, heading, paragraphs, authority, history_lines, part_name in sections:
            text = ' '.join(paragraphs)
            history = ' '.join(history_lines)
            first = REGISTER.search(history)
            enacted = [int(first.group(5)), MONTHS.get(first.group(3), 0), int(first.group(4))] if first else None
            years = re.findall(r'\b(1[89]\d\d|20\d\d)\b', history)
            if not enacted and years:
                enacted = [int(min(years))]
            status = 'repealed' if GONE.match(heading) or not text else 'live'
            title, agency, chapter_number, section = re.match(r'^(\d+)VAC([0-9A-Za-z]+)-([0-9A-Za-z]+)-(.+)$', number).groups()
            yield Section(number=number, heading=heading, text=text,
                          url=f'{SITE}/admincode/title{title}/agency{agency}/chapter{chapter_number}/section{section}/',
                          title=f'{title}VAC{agency}-{chapter_number}', title_name=name + (f' / {part_name}' if part_name else ''),
                          history=history, status=status,
                          act=f'Va. Reg. {first.group(1)}:{first.group(2)}' if first else '', enacted=enacted)


ADAPTER = Virginia()
