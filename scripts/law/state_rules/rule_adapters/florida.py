"""Florida: the Florida Administrative Code, read from the Department of State's Florida Administrative Rules site (flrules.org): its
browse page lists the departments, each department's page its divisions, each division's page its chapters (chapters printed in grey,
without a link, are no longer in force), and each chapter's page links the Word file of the whole chapter as in force
(gateway/readFile.asp?...&type=4&file=<chapter>.doc). robots.txt closes only a few named notices. The Word 97 files are turned into
text with LibreOffice (soffice --convert-to txt) after they are fetched. Each record links to the rule's page
(gateway/ruleNo.asp?id=<rule>)."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://flrules.org'
RULE_PAGE = 'https://www.flrules.org/gateway/ruleNo.asp?id={}'
HEAD = re.compile(r'^(\d+[A-Z]*\d*-\d+[A-Z]?\.\d+[A-Z0-9]*)\s+(.+)$')
HISTORY = re.compile(r'^(?:(?:Rulemaking|Specific) Authority\b|Rulemaking Authority|Law Implemented\b|History[-–—‒‐‑]\s*(?:New|Revised|Amended|Formerly)|History\s*[-–—‒‐‑])')
LATE_HISTORY = re.compile(r'(?:\bRule\w{0,6}\s?Authority|\bSpecific Authority|\bLaw Implemented)\b')
FIRST = re.compile(r'History\s*[-–—‒‐‑]\s*(?:New|Revised|Repromulgated|Adopted|Promulgated)\s+(\d{1,2})-(\d{1,2})-(\d{2,4})')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def chapter_key(chapter: str) -> list:
    return [(0, int(part), '') if part.isdigit() else (1, 0, part) for part in re.findall(r'\d+|[A-Z]+', chapter)]


class Florida(Rules):
    STATE = 'FL'
    NAME = 'Florida'
    CODE_NAME = 'Florida Administrative Code'
    CODE_SHORT = 'Fla. Admin. Code Ann. r.'
    AUTHOR = 'Florida Department of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'florida-administrative-code'
    SOURCE_NOTE = ("Text read from the Florida Department of State's Word file of the rule's chapter of the Florida Administrative Code "
                   '(flrules.org) on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Seminole', 'Seminoles', 'Miccosukee', 'Muscogee', 'Creek Indians', 'Poarch')
    PLACE_NAMES = ('Seminole County', 'City of Seminole', 'city of Seminole', 'Seminole State College', 'Seminole Community College',
                   'Seminole Boulevard', 'Lake Seminole', 'Seminole-Orange', 'Indian River', 'Indian River County', 'Indian River Lagoon',
                   'Indian River State College', 'Indian Rocks Beach', 'Indian Creek', 'Indian Harbour Beach', 'Indian Shores',
                   'Indian Key', 'Indian Prairie', 'Indian Trail', 'Lake Miccosukee')

    def short_citation(self, number: str) -> str:
        """"1-1.008" -> "Fla. Admin. Code Ann. r. 1-1.008" (Bluebook form)."""
        return f'{self.CODE_SHORT} {number}'

    def page(self, url: str) -> str:
        return self.get(url).decode('cp1252', 'replace')

    def division(self, url: str) -> list[dict]:
        page = self.page(url)
        return [{'chapter': chapter, 'name': text_of(name)} for chapter, name in
                re.findall(r'href="/gateway/ChapterHome\.asp\?Chapter=([^"]+)">[^<]*</a></TD><TD class="results">(.*?)</TD>', page, re.S)]

    def chapter_file(self, chapter: dict) -> dict:
        page = self.page(f"{SITE}/gateway/ChapterHome.asp?Chapter={chapter['chapter']}")
        link = re.search(r'href="(/gateway/readFile\.asp\?[^"]*type=4[^"]*)"', page)
        return dict(chapter, file=SITE + html.unescape(link.group(1)) if link else '')

    def contents(self) -> list[dict]:
        browse = self.page(SITE + '/gateway/Browse.asp')
        departments = list(dict.fromkeys(re.findall(r'href="/gateway/Department\.asp\?toType=&DeptID=(\d+)"', browse)))
        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            pages = list(pool.map(lambda d: self.page(f'{SITE}/gateway/Department.asp?toType=&DeptID={d}'), departments))
            divisions = list(dict.fromkeys(d for page in pages for d in re.findall(r'href="/gateway/Division\.asp\?DivID=(\d+)"', page)))
            chapters = [c for cs in pool.map(lambda d: self.division(f'{SITE}/gateway/Division.asp?DivID={d}'), divisions) for c in cs]
            chapters = list({c['chapter']: c for c in chapters}.values())
            print(f'FL: {len(departments)} departments, {len(divisions)} divisions, {len(chapters)} chapters in force', flush=True)
            chapters = list(pool.map(self.chapter_file, chapters))
        return sorted(chapters, key=lambda c: chapter_key(c['chapter']))

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        chapters = json.loads(listing.read_text())
        failed = self.download_all((c['file'], raw / 'doc' / f"{c['chapter']}.doc") for c in chapters if c['file'])
        missing = [c['chapter'] for c in chapters if not c['file']]
        # Word 97 to text, in batches, for the chapters not yet turned.
        todo = [raw / 'doc' / f"{c['chapter']}.doc" for c in chapters
                if (raw / 'doc' / f"{c['chapter']}.doc").exists() and not (raw / 'text' / f"{c['chapter']}.txt").exists()]
        (raw / 'text').mkdir(exist_ok=True)
        for start in range(0, len(todo), 200):
            with tempfile.TemporaryDirectory() as profile:
                subprocess.run(['soffice', f'-env:UserInstallation=file://{profile}', '--headless', '--convert-to', 'txt:Text (encoded):UTF8',
                                '--outdir', str(raw / 'text'), *map(str, todo[start:start + 200])], capture_output=True, timeout=3600)
        unturned = [c['chapter'] for c in chapters if c['file'] and not (raw / 'text' / f"{c['chapter']}.txt").exists()]
        print(f'FL: {len(chapters)} chapters; {len(failed)} failed, {len(missing)} with no chapter file, {len(unturned)} not turned to text',
              *(failed + missing + unturned)[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for chapter in json.loads((raw / 'contents.json').read_text()):
            if not chapter['file']:
                continue
            path = raw / 'text' / f"{chapter['chapter']}.txt"
            if not path.exists():
                raise SystemExit(f"FL chapter {chapter['chapter']} has no text: run fetch again")
            for section in self.split(path.read_text(encoding='utf-8-sig', errors='replace'), chapter):
                if section.number in seen:
                    continue
                seen.add(section.number)
                yield section

    def split(self, text: str, chapter: dict) -> Iterator[Section]:
        lines = [line.rstrip() for line in text.splitlines()]
        listed = {}  # the chapter's own contents: number -> name, with "(Repealed)" and the like
        rules = []   # [number, heading, text lines, history lines]
        name = chapter['name'].title() if chapter['name'].isupper() else chapter['name']
        for line in lines:
            bare = line.strip()
            if not bare:
                continue
            if '\t' in line and not rules:
                number, _, label = bare.partition('\t')
                if re.fullmatch(r'\d+[A-Z]*\d*-\d+[A-Z]?\.\d+[A-Z0-9]*', number.strip()):
                    listed[number.strip()] = clean(label)
                    continue
            head = HEAD.match(clean(bare))
            # The contents misprint a number now and then ("5B-45.006" in chapter 5B-43): the rule's own head is taken then.
            misprinted = {number.split('.', 1)[1] for number in listed if not number.startswith(chapter['chapter'] + '.')}
            if head and head.group(1).startswith(chapter['chapter'] + '.') and len(bare) < 400 \
                    and (head.group(1) in listed or not listed or head.group(1).split('.', 1)[1] in misprinted):
                rules.append([head.group(1), head.group(2).rstrip('.'), [], []])
                continue
            if not rules:
                continue
            # A history note misspelt ("RulemakingAuthority", "Rulemaing Authority") or run on after the last line of text.
            noted = None if HISTORY.match(bare) or rules[-1][3] else LATE_HISTORY.search(bare)
            if noted and re.search(r'\bHistory\s*[-–—‒‐‑]', bare[noted.start():]):
                if noted.start():
                    rules[-1][2].append(clean(bare[:noted.start()]))
                rules[-1][3].append(clean(bare[noted.start():]))
                continue
            if HISTORY.match(bare) or (rules[-1][3] and not rules[-1][3][-1].endswith('.')):
                rules[-1][3].append(clean(bare))
                continue
            if rules[-1][3]:
                continue  # after a rule's history note, before the next rule: an editor's note
            rules[-1][2].append(clean(bare))
        # A rule repealed or moved is often only named in the chapter's contents, "6A-3.030 Sizes and ... (Repealed)".
        printed = {rule[0] for rule in rules}
        for number, label in listed.items():
            if number not in printed and number.startswith(chapter['chapter'] + '.'):
                gone = re.search(r'\s*\((?:Repealed|Transferred|Renumbered|Expired|Reserved)\b.*$', label)
                rules.append([number, label[:gone.start()] if gone else label, [], []])
        rules.sort(key=lambda rule: [int(part) if part.isdigit() else part for part in re.findall(r'\d+|\D+', rule[0].split('.', 1)[1])])
        for number, heading, text_lines, history_lines in rules:
            body = ' '.join(text_lines)
            history = ' '.join(history_lines)
            label = listed.get(number, '')
            first = FIRST.search(history)
            enacted = None
            if first:
                year = int(first.group(3))
                if year < 100:
                    year += 2000 if year < 30 else 1900
                enacted = [year, int(first.group(1)), int(first.group(2))]
            gone = re.search(r'\((?:Repealed|Transferred|Renumbered|Expired|Reserved)\b', label) or re.search(r'\bRepealed\s+\d{1,2}-\d{1,2}-\d{2,4}\.?$', history)
            status = 'repealed' if gone or not body else 'live'
            yield Section(number=number, heading=heading, text=body, url=RULE_PAGE.format(number), title=chapter['chapter'],
                          title_name=f"Chapter {chapter['chapter']}: {name}", history=history, status=status,
                          act=f"{chapter['chapter']} new {enacted[0]}-{enacted[1]:02d}-{enacted[2]:02d}" if enacted else '', enacted=enacted)


ADAPTER = Florida()
