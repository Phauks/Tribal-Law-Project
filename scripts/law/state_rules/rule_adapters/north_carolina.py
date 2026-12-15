"""North Carolina: the North Carolina Administrative Code, read from the Office of Administrative Hearings' code pages
(reports.oah.state.nc.us/ncac.asp), which list every title, chapter and rule, and the one HTML file it publishes for each rule (or
for a run of rules repealed together). The host has no robots.txt; nc.gov's terms let anyone copy its documents for noncommercial
use. Its HTTPS port resets connections from the cloud, so the same files are read over plain HTTP; records link to the HTTPS
address."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

HOST = 'reports.oah.state.nc.us'
SITE = f'http://{HOST}'
LINK = f'https://{HOST}'
BROWSE = SITE + '/ncac.asp'
# A rule's head: "15A NCAC 10B .0503 HEADING". Small capitals print as "ncac"; the source also has "2 NCAC", "15 A NCAC", "2H",
# "13F. 1703", "NCAC .14L" and "130" (for 13O), which are put right from the file's own name where they can be. Rules repealed
# before 1980 have two-digit numbers ("15A NCAC 03G .01").
RULE_HEAD = re.compile(r'^(\d{1,2}\s?[A-Z]?)\s+NCAC\.?\s*\.?(\d{1,3}[A-Z]{0,2})\s*\.\s*(\d{4}[A-Z]?|\d{2})\b\s*(.*)$', re.I)
UTILITIES_HEAD = re.compile(r'^R(\d+[A-Z]?)\s*-\s*(\d+(?:\.\d+)?[A-Z]?)\s+(.*)$')  # the Utilities Commission's own rules, 04 NCAC 11 R1-01
CONDUCT_HEAD = re.compile(r'^(\d{1,2})\s+NCAC\s+(\d{1,2})\s+Rule\s+(\d+)\.(\d+(?:-\d+)?)\s+(.*)$', re.I)  # the State Bar's Rule 1.15-1
FILE_NAME = re.compile(r'(\d{2}[a-z]?) ncac (\d{2}[a-z]{0,2}) ?(\.\d{4}[a-z]?)\.html$')
DATE = re.compile(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*(\d{4})')
MONTHS = {name: number for number, name in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                                      'September', 'October', 'November', 'December'), 1)}


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace('‑', '-'))


def browse_url(folder: str) -> str:
    return BROWSE + '?folderName=' + urllib.parse.quote(folder)


def file_url(path: str, base: str = SITE) -> str:
    return base + urllib.parse.quote(path)


class NorthCarolina(Rules):
    STATE = 'NC'
    NAME = 'North Carolina'
    CODE_NAME = 'North Carolina Administrative Code'
    CODE_SHORT = 'N.C. Admin. Code'
    AUTHOR = 'North Carolina Office of Administrative Hearings'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'north-carolina-administrative-code'
    SOURCE_NOTE = ("Text read from the North Carolina Office of Administrative Hearings' file of the rule "
                   '(reports.oah.state.nc.us/ncac) on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Cherokee', 'Eastern Band', 'Lumbee', 'Haliwa-Saponi', 'Saponi', 'Coharie', 'Meherrin', 'Waccamaw Siouan', 'Waccamaw-Siouan',
                    'Sappony', 'Occaneechi', 'Tuscarora', 'Croatan')
    PLACE_NAMES = ('Cherokee County', 'Cherokee County Board', 'town of Cherokee', 'Cherokee, North Carolina', 'Tuscarora Road', 'Waccamaw River',
                   'Lake Waccamaw', 'Town of Lake Waccamaw', 'Coharie Creek', 'Meherrin River', 'Eno River', 'Catawba County', 'Catawba River',
                   'Catawba College', 'Catawba Valley', 'Pasquotank County', 'Pasquotank River', 'Currituck County', 'Currituck Sound',
                   'Hatteras', 'Roanoke Island', 'Roanoke River', 'Roanoke Rapids', 'Chowan County', 'Chowan River', 'Chowan University',
                   'Perquimans County', 'Watauga County', 'Yadkin County', 'Yadkin River', 'Cheoah', 'Nantahala', 'Swannanoa', 'Tuckasegee',
                   'Hiwassee', 'Oconaluftee')

    def short_citation(self, number: str) -> str:
        """"01 NCAC 15 .0202" -> "1 N.C. Admin. Code 15.0202" (Bluebook form)."""
        match = re.match(r'^(\d+[A-Z]?)\s+NCAC\s+(\d+[A-Z]*)\s+(\.\S+|R\S+|Rule \S+)$', number)
        if not match:
            return f'{self.CODE_SHORT} {number}'
        title, chapter, rule = match.groups()
        space = ' ' if rule.startswith('R') else ''  # "4 N.C. Admin. Code 11 R1-01", "27 N.C. Admin. Code 2 Rule 1.1"
        return f"{title.lstrip('0') or '0'} {self.CODE_SHORT} {chapter.lstrip('0') or '0'}{space}{rule}"

    def links(self, folder: str) -> list[str]:
        page = self.get(browse_url(folder)).decode('cp1252', 'replace')
        page = re.sub(r'(?s)<script.*?</script>', '', page)
        return [html.unescape(href) for href in re.findall(r'href="([^"]+)"', page)]

    def title_contents(self, title: str) -> tuple[str, list[dict]]:
        chapters = []
        for href in self.links(title):
            if not href.startswith('ncac.asp?folderName='):
                continue
            folder = href.split('=', 1)[1]
            if folder.count('\\') != 2 or not folder.startswith(title + '\\'):
                continue
            files = [href for href in self.links(folder) if href.startswith('/ncac/') and href.lower().endswith('.html')]
            rules = [f for f in files if not f.lower().endswith(' rules.html')]
            chapters.append({'folder': folder, 'rules': list(dict.fromkeys(rules))})
        return title, chapters

    def contents(self) -> list[dict]:
        page = self.get(BROWSE).decode('cp1252', 'replace')
        titles = list(dict.fromkeys(html.unescape(folder) for folder in re.findall(r'href="ncac\.asp\?folderName=([^"]+)"', page)))
        out = []
        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for title, chapters in pool.map(self.title_contents, titles):
                print(f'NC: {title}: {len(chapters)} chapters, {sum(len(c["rules"]) for c in chapters)} rule files', flush=True)
                out.append({'title': title, 'chapters': chapters})
        return out

    @staticmethod
    def local(raw: Path, path: str) -> Path:
        return raw / 'rules' / re.sub(r'[^A-Za-z0-9.\-]+', '_', path.strip('/'))[:240]

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents()))
        contents = json.loads(listing.read_text())
        pairs = [(file_url(rule), self.local(raw, rule)) for title in contents for chapter in title['chapters'] for rule in chapter['rules']]
        failed = self.download_all(pairs)
        chapters = sum(len(title['chapters']) for title in contents)
        print(f'NC: {len(contents)} titles, {chapters} chapters, {len(pairs)} rule files; {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        contents = json.loads((raw / 'contents.json').read_text())
        kept = {}  # number -> section; where two files print the same number, the one with text wins
        for title in contents:
            title_name = re.sub(r'^\\', '', title['title'])
            for chapter in title['chapters']:
                chapter_name = chapter['folder'].split('\\')[-1]
                name = f'{title_name}; {chapter_name}'
                for rule in chapter['rules']:
                    path = self.local(raw, rule)
                    if not path.exists():
                        raise SystemExit(f'NC rule file {rule} was not downloaded: run fetch again')
                    for section in self.split(path.read_bytes().decode('cp1252', 'replace'), file_url(rule, LINK), name, rule):
                        if section.number not in kept or (section.text and not kept[section.number].text):
                            kept[section.number] = section
        yield from kept.values()

    @staticmethod
    def number(title: str, chapter: str, rule: str, path: str) -> tuple[str, str]:
        """The rule's number in one form ("02 NCAC 34 .0301", "15A NCAC 02H .1059"), and its chapter."""
        title = re.sub(r'\s', '', title).upper().zfill(3 if re.search(r'[A-Z]$', title.upper()) else 2)
        chapter = chapter.upper()
        digits = re.match(r'\d+', chapter).group()
        chapter = digits.zfill(2) + chapter[len(digits):]
        named = FILE_NAME.search(path.lower())
        if named and named.group(3) == '.' + rule.lower() and (named.group(1).upper(), named.group(2).upper()) != (title, chapter):
            title, chapter = named.group(1).upper(), named.group(2).upper()  # a misprinted head in a file named for one rule
        return f'{title} NCAC {chapter} .{rule.upper()}', chapter

    def split(self, page: str, url: str, name: str, path: str = '') -> Iterator[Section]:
        body = re.search(r'(?s)<body[^>]*>(.*)</body>', page)
        paragraphs = []
        for cls, fragment in re.findall(r'(?s)<p\b([^>]*)>(.*?)</p>', body.group(1) if body else page):
            kind = re.search(r'class=["\']?(\w+)', cls)
            text = text_of(fragment)
            if text:
                paragraphs.append((kind.group(1) if kind else '', text))
        rules = []  # [number, heading, chapter, text lines, history lines]
        in_history = False
        for kind, text in paragraphs:
            head = RULE_HEAD.match(text)
            # A rule's head is styled "Rule", or is a citation and a heading in capitals; a paragraph of text can start with a
            # rule's citation too.
            capitals = head and re.search(r'[A-Z]{3}', head.group(4)) and head.group(4).isupper() and len(text) < 250
            if head and (kind.lower() == 'rule' or not rules or in_history or capitals) and len(text) < 400:
                number, chapter = self.number(head.group(1), head.group(2), head.group(3), path)
                rules.append([number, head.group(4).strip(), chapter, [], []])
                in_history = False
                continue
            head = UTILITIES_HEAD.match(text) if '04 ncac 11 r' in path.lower() else None
            if head and (kind.lower() == 'rule' or not rules or in_history) and len(text) < 400:
                rules.append([f'04 NCAC 11 R{head.group(1)}-{head.group(2)}', head.group(3).strip(), '11', [], []])
                in_history = False
                continue
            head = CONDUCT_HEAD.match(text)
            if head and (kind.lower() == 'rule' or not rules or in_history) and len(text) < 400:
                minor = re.sub(r'^0(?=\d)', '', head.group(4))  # "Rule 1.01" is Rule 1.1; "Rule 1.10" stays
                chapter = head.group(2).zfill(2)
                rules.append([f'{head.group(1).zfill(2)} NCAC {chapter} Rule {head.group(3)}.{minor}', head.group(5).strip(), chapter, [], []])
                in_history = False
                continue
            if not rules:
                continue
            if re.match(r'^History Note\s*:', text, re.I) or kind.lower() == 'history':
                in_history = True
                rules[-1][4].append(re.sub(r'^History Note\s*:\s*', '', text, flags=re.I))
                continue
            if in_history or kind.lower().startswith('historyafter'):
                in_history = True
                rules[-1][4].append(text)
                continue
            if not rules[-1][3] and not rules[-1][1] and kind.lower() == 'rule':
                rules[-1][1] = text
                continue
            rules[-1][3].append(text)
        # A run of rules sharing one history note (repealed together) prints the note once, after the last of them.
        shared = []
        for rule in reversed(rules):
            if rule[4]:
                shared = rule[4]
            elif not rule[3]:
                rule[4] = shared
        for number, heading, chapter, lines, history_lines in rules:
            text = ' '.join(lines)
            history = ' '.join(history_lines)
            dates = DATE.findall(history)
            first = None
            effective = re.search(r'\bEff\.\s*' + DATE.pattern, history)
            if effective:
                first = (int(effective.group(3)), MONTHS[effective.group(1)], int(effective.group(2)))
            elif dates:
                first = min((int(y), MONTHS[m], int(d)) for m, d, y in dates)
            gone = re.search(r'\b(?:Repealed|Expired|Transferred|Recodified|Recodifed)\b[^;]*\bEff\b|\bRepealed\b|\bExpired\b', history)
            status = 'live'
            if not text or re.match(r'^\(?(?:Repealed|Reserved|Expired|Transferred|Recodified|Rescinded)\b', heading, re.I):
                status = 'repealed'
            elif gone and re.match(r'^(?:Rule (?:is )?)?(?:Repealed|Expired|Transferred|Recodified)\b', text, re.I):
                status = 'repealed'
            yield Section(number=number, heading=heading.title() if heading.isupper() else heading, text=text, url=url,
                          title=f"{number.split(' NCAC ')[0]} NCAC {chapter}", title_name=name, history=history, status=status,
                          act=f"{number.split(' NCAC ')[0]} NCAC {chapter} eff. {first[0]}-{first[1]:02d}-{first[2]:02d}" if first else '',
                          enacted=list(first) if first else None)


ADAPTER = NorthCarolina()
