"""Kentucky: the Kentucky Administrative Regulations, read from the Legislative Research Commission's page for each regulation
(apps.legislature.ky.gov/law/kar/titles/<title>/<chapter>/<regulation>/), listed on each chapter's page, which each title's page
lists (apps.legislature.ky.gov/law/kar/titles.htm). The host has no robots.txt. A regulation's page prints the regulation as in
force and, hidden, how it read before it was engrossed; only the first is read. Its heading block (RELATES TO, STATUTORY AUTHORITY,
NECESSITY, FUNCTION, AND CONFORMITY) is part of the regulation as printed and is kept in the text; the HISTORY line is not."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://apps.legislature.ky.gov'
TITLES = SITE + '/law/kar/titles.htm'
REG = SITE + '/law/kar/titles/{}/{}/{}/'
# The first filing in a history line: "(011 KAR 003:100. 18 Ky.R. 3541; 414; eff. 8-20-1992; ..."
FIRST = re.compile(r'(\d+) Ky\.R\. (\d+)')
EFFECTIVE = re.compile(r'eff\. (\d{1,2})-(\d{1,2})-(\d{2,4})')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


class Kentucky(Rules):
    STATE = 'KY'
    NAME = 'Kentucky'
    CODE_NAME = 'Kentucky Administrative Regulations'
    CODE_SHORT = 'Ky. Admin. Regs.'
    AUTHOR = 'Kentucky Legislative Research Commission'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'kentucky-administrative-regulations'
    SOURCE_NOTE = ("Text read from the Kentucky Legislative Research Commission's page for the regulation "
                   '(apps.legislature.ky.gov/law/kar) on Dec. 15, 2026.')
    WORKERS = 5
    NATION_NAMES = ('Shawnee', 'Cherokee', 'Chickasaw', 'Yuchi', 'Osage', 'Miami')
    PLACE_NAMES = ('Cherokee Park', 'Shawnee Park', 'Shawnee Golf', 'Chickasaw Park', 'Miami Valley', 'Shawnee State', 'Cherokee Triangle')

    def short_citation(self, number: str) -> str:
        """"11 KAR 3:100" -> "11 Ky. Admin. Regs. 3:100" (Bluebook form)."""
        match = re.match(r'^(\d+) KAR (.+)$', number)
        return f'{match.group(1)} {self.CODE_SHORT} {match.group(2)}' if match else f'{self.CODE_SHORT} {number}'

    def page(self, url: str) -> str:
        return self.get(url).decode('utf-8', 'replace')

    def title_contents(self, title: str) -> list[dict]:
        page = self.page(f'{SITE}/law/kar/titles/{title}/')
        title_name = re.search(r'<h1 class="header">(.*?)</h1>', page, re.S)
        chapters = list(dict.fromkeys(re.findall(r'<li><a href="(\d{3}[A-Z]?)/?"', page)))
        regulations = []
        for chapter in chapters:
            listing = self.page(f'{SITE}/law/kar/titles/{title}/{chapter}/')
            chapter_name = re.search(r'<h1 class="header">(.*?)</h1>', listing, re.S)
            for href, number, name, status in re.findall(
                    r'<li><a href="(/law/kar/titles/[^"]+/)"><div><span class="kar-number">Regulation ([^<]+)</span>.*?'
                    r'<span class="kar-name">(.*?)</span></div><div class="kar-status ([a-z-]+)">', listing, re.S):
                regulations.append({'title': title, 'chapter': chapter, 'regulation': number.strip(), 'href': href, 'name': text_of(name),
                                    'status': status, 'title_name': text_of(title_name.group(1)) if title_name else '',
                                    'chapter_name': text_of(chapter_name.group(1)) if chapter_name else ''})
        return regulations

    def contents(self) -> list[dict]:
        front = self.page(TITLES)
        titles = list(dict.fromkeys(re.findall(r'<a href="(\d{3}[A-Z]?)"', front)))
        out = []
        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for title, regulations in zip(titles, pool.map(self.title_contents, titles)):
                print(f'KY: title {title}: {len(regulations)} regulations', flush=True)
                out += regulations
        return out

    @staticmethod
    def local(raw: Path, entry: dict) -> Path:
        return raw / 'regulations' / entry['title'] / f"{entry['chapter']}-{entry['regulation']}.html"

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents()))
        entries = json.loads(listing.read_text())
        failed = self.download_all((SITE + entry['href'], self.local(raw, entry)) for entry in entries)
        print(f"KY: {len({e['title'] for e in entries})} titles, {len({(e['title'], e['chapter']) for e in entries})} chapters, "
              f'{len(entries)} regulations; {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        kept = {}  # number -> section; a number listed twice (in force and as proposed, or an old and a new emergency) keeps the one in force
        rank = {'live': 0, 'proposed': 2}
        for entry in json.loads((raw / 'contents.json').read_text()):
            path = self.local(raw, entry)
            if not path.exists():
                raise SystemExit(f"KY regulation {entry['href']} was not downloaded: run fetch again")
            section = self.read(path.read_text(errors='replace'), entry)
            if section and (section.number not in kept or rank.get(section.status, 1) < rank.get(kept[section.number].status, 1)):
                kept[section.number] = section
        yield from kept.values()

    def read(self, page: str, entry: dict) -> Section | None:
        current = page.split('id="regular-content"', 1)[-1].split('id="alternate-content"', 1)[0]
        head = re.search(r'<span class="citation-header">(.*?)</span><span class="citation-text">(.*?)</span>', current, re.S)
        number = f"{int(entry['title'])} KAR {int(entry['chapter'])}:{entry['regulation']}"
        if head:
            printed = re.match(r'^0*(\d+[A-Z]?) KAR 0*(\d+[A-Z]?):(\S+?)\.?$', text_of(head.group(1)))
            if printed:
                number = f'{printed.group(1)} KAR {printed.group(2)}:{printed.group(3)}'
        heading = text_of(head.group(2)).rstrip('.') if head else entry['name']
        history = re.search(r'<span class="history-body">(.*?)</span>', current, re.S)
        body = current.split('<!-- History -->', 1)[0]
        if head:
            body = body[head.end():]
        parts = []
        for item_head, item_text in re.findall(r'<h2 class="metadata-item-header">(.*?)</h2><span class="metadata-item-text">(.*?)</span>', body, re.S):
            if text_of(item_text):
                parts.append(f'{text_of(item_head)} {text_of(item_text)}')
        body = re.sub(r'<div class="metadata">.*?</div></div>(?=<section|<div|$)', ' ', body, count=1, flags=re.S)
        body = re.sub(r'<h2 class="metadata-item-header">.*?</h2><span class="metadata-item-text">.*?</span>', ' ', body, flags=re.S)
        body = re.sub(r'</(?:section|p|div|tr|li|h\d)>', ' ', body)
        rest = text_of(body)
        if rest:
            parts.append(rest)
        text = ' '.join(parts)
        history_text = text_of(history.group(1)) if history else ''
        filing = FIRST.search(history_text)
        effective = EFFECTIVE.search(history_text)
        enacted = None
        if effective:
            year = int(effective.group(3))
            if year < 100:
                year += 2000 if year < 50 else 1900
            enacted = [year, int(effective.group(1)), int(effective.group(2))]
        gone = re.search(r'<div class="bold">(?:REPEALED|EXPIRED|INACTIVE|WITHDRAWN|SUPERSEDED)</div>', page)
        # An emergency regulation still in force (no such banner) is kept as 'emergency': it stands for a time beside the
        # regulation it changes, so it is not counted with the code in force.
        live = entry['status'] in ('current', 'active') and not gone
        content = re.sub(r'\b(?:RELATES TO|STATUTORY AUTHORITY|NECESSITY, FUNCTION, AND CONFORMITY|Section \d+\.)\s*:?\s*(?:Not available)?', '', text)
        if not content.strip(' .'):
            live = False
        return Section(number=number, heading=heading, text=text, url=SITE + entry['href'],
                       title=f"{int(entry['title'])} KAR {int(entry['chapter'])}",
                       title_name=f"{entry['title_name']}; {re.sub(r'^Title [^|]*\|\s*', '', entry['chapter_name'])}".strip('; '),
                       history=history_text, status='live' if live else 'proposed' if entry['status'] == 'proposed' else
                       'emergency' if entry['status'] == 'emergency' and not gone else 'repealed',
                       act=f'{filing.group(1)} Ky.R. {filing.group(2)}' if filing else '', enacted=enacted)


ADAPTER = Kentucky()
