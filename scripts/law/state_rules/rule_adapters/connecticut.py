"""Connecticut: the Regulations of Connecticut State Agencies, read from the Secretary of the State's eRegulations System
(eregulations.ct.gov/eRegsPortal). Each title's page lists its subject matters (the regulations under one statute, by agency), and
each subject matter has a full HTML version (Browse/RCSA/Title_<t>Subtitle_<subject>_HTML/) that prints its table of contents and then
every section ("Sec. 1-1h-4. Requirements for issuance") with its source note in parentheses at the end ("(Effective August 27, 1992;
Amended August 31, 2006)"). The page carries that HTML as a JSON string in the page's script. The parser checks every subject
matter's split against its own table of contents. The host has no robots.txt."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://eregulations.ct.gov'
BROWSE = SITE + '/eRegsPortal/Browse/RCSA'
SECTION_PAGE = BROWSE + '/Title_{}Subtitle_{}Section_{}/'
SOURCE = re.compile(r'^\((?:[^()]|\([^()]*\))*\b(?:Effective|Adopted|Amended|Repealed|Transferred|Renumbered|Added|Approved|Filed|Emergency)\b(?:[^()]|\([^()]*\))*\)\.?$', re.I)
NOTE = re.compile(r'^(?:Notes?:|Editor\'s Note|\((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}\)$)')
MONTHS = {m: i for i, m in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
                                      'October', 'November', 'December'), 1)}


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace(' ', ' ').replace(' ', ' '))


def page_json(page: str) -> dict:
    start = page.find('var jsonData')
    return json.loads(page[page.index('{', start):page.index('};', start) + 1])


def title_order(name: str) -> list:
    return [(int(part) if part.isdigit() else 0, part) for part in re.findall(r'\d+|[a-z]+', name)]


class Connecticut(Rules):
    STATE = 'CT'
    NAME = 'Connecticut'
    CODE_NAME = 'Regulations of Connecticut State Agencies'
    CODE_SHORT = 'Conn. Agencies Regs.'
    AUTHOR = 'Connecticut Secretary of the State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'regulations-of-connecticut-state-agencies'
    SOURCE_NOTE = ("Text read from the Connecticut Secretary of the State's eRegulations System, full version of the subject matter "
                   '(eregulations.ct.gov/eRegsPortal), on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Mashantucket', 'Pequot', 'Mohegan', 'Schaghticoke', 'Paugussett', 'Golden Hill', 'Paucatuck', 'Nipmuc', 'Quinnipiac', 'Mohican')
    PLACE_NAMES = ('Pequot Avenue', 'Pequot River', 'Mohegan Avenue', 'Mohegan-Pequot Bridge', 'Mohegan Pequot Bridge', 'Quinnipiac University',
                   'Quinnipiac River', 'Quinnipiac Valley', 'Quinnipiack Valley', 'Quinnipiac College', 'Pequotsepos', 'Indian Neck', 'Indian River',
                   'Indian Hill', 'Indian Well', 'Indian Lake', 'Indian Field', 'Golden Hill Road', 'Golden Hill Street')

    def contents(self) -> dict:
        titles = page_json(self.get(BROWSE).decode('utf-8', 'replace'))['Titles']
        subjects = []
        for title in titles:
            data = page_json(self.get(f"{BROWSE}/Title_{title['TitleNumber']}/").decode('utf-8', 'replace'))

            def walk(node, agency=''):
                for entry in node.get('SubjectMatters') or []:
                    if entry.get('SubjectMatterDisplayTitle'):
                        subjects.append({'title': title['TitleNumber'], 'title_name': title['TitleText'], 'agency': entry.get('Agency') or agency,
                                         'subject': entry['SubjectMatterDisplayTitle'], 'name': entry.get('SubjectMatterTitle') or '',
                                         'begin': entry.get('BeginSection'), 'end': entry.get('EndSection')})
                    walk(entry, entry.get('Agency') or agency)
            walk(data)
            print(f"CT: title {title['TitleNumber']}: {len(subjects)} subject matters so far", flush=True)
        return {'titles': titles, 'subjects': subjects}

    @staticmethod
    def file_name(subject: dict) -> str:
        return re.sub(r'[^A-Za-z0-9.-]+', '_', f"{subject['title']}__{subject['subject']}") + '.html'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        contents = json.loads(listing.read_text())
        pairs = [(f"{BROWSE}/Title_{s['title']}Subtitle_{urllib.parse.quote(s['subject'])}_HTML/", raw / 'subjects' / self.file_name(s))
                 for s in contents['subjects']]
        failed = self.download_all(pairs)
        print(f"CT: {len(contents['titles'])} titles, {len(contents['subjects'])} subject matters; {len(failed)} failed", *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        contents = json.loads((raw / 'contents.json').read_text())
        seen, mismatches = set(), []
        subjects = sorted(contents['subjects'], key=lambda s: (title_order(s['title']), title_order(s['subject'])))
        for subject in subjects:
            path = raw / 'subjects' / self.file_name(subject)
            if not path.exists():
                raise SystemExit(f"CT subject matter {subject['subject']} was not downloaded: run fetch again")
            key = (subject['title'], subject['subject'])
            if key in seen:
                continue
            seen.add(key)
            page = path.read_text(errors='replace')
            match = re.search(r'"Html":"((?:[^"\\]|\\.)*)"', page)
            body = json.loads('"' + match.group(1) + '"').replace('\\"', '"') if match else ''
            body = body[body.find('<div id="htmlBody">'):] if '<div id="htmlBody">' in body else body
            listed = len(re.findall(r'<p[^>]*>\s*Sec\.(?:&#x2002;|\s)', body.split('<h1', 1)[0]))
            name = f"{subject['title_name']}; {subject['agency']}; {subject['name']} (§§ {subject['begin']}—{subject['end']})"
            blocks = re.split(r'(?=<h1[^>]*>\s*Secs?\.)', body)[1:]
            for block in blocks:
                head = re.match(r'<h1[^>]*>(.*?)</h1>', block, re.S)
                head_text = text_of(head.group(1))
                number_match = re.match(r'Secs?\.\s*([0-9A-Za-z.()\-—–]+?)\.?\s+(.*)$', head_text)
                if not number_match:
                    number_match = re.match(r'Secs?\.\s*(\S+)\s*(.*)$', head_text)
                number, heading = number_match.group(1).rstrip('.'), number_match.group(2).strip()
                rest = block[head.end():]
                rest = re.split(r'<h1', rest)[0]
                rest = re.sub(r'<p[^>]*>\s*<a href="#Contents">Return to Table of Contents</a>\s*</p>', '', rest)
                paragraphs = [text_of(p) for p in re.split(r'</?p\b[^>]*>', rest)]
                paragraphs = [p for p in paragraphs if p]
                history = []
                # The source note, and any editor's notes after it ("Notes: For 2014 repeal, see ...", "(June 11, 2014)").
                while paragraphs and (SOURCE.match(paragraphs[-1]) or NOTE.match(paragraphs[-1])):
                    last = paragraphs.pop()
                    if SOURCE.match(last):
                        history.insert(0, last)
                text = clean(' '.join(paragraphs))
                history_text = ' '.join(history)
                status = 'live'
                if re.search(r'\((?:Repealed|Transferred|Reserved|Expired)\)\s*$', heading) or re.match(r'(?:Repealed|Transferred|Reserved|Expired)\b', heading) \
                        or re.match(r'(?:Repealed|Transferred|Reserved|Expired)\b[^.]{0,40}\d{4}\.', text) or not text:
                    status = 'repealed'
                heading = re.sub(r'\s*\((?:Repealed|Transferred|Reserved|Expired)\)\s*$', '', heading).strip()
                date = re.search(r'(' + '|'.join(MONTHS) + r')\s+(\d{1,2}),\s+(\d{4})', history_text)
                link_number = number.replace('—', '-').replace('–', '-')
                yield Section(number=number, heading=heading, text=text,
                              url=SECTION_PAGE.format(subject['title'], urllib.parse.quote(subject['subject']), urllib.parse.quote(link_number)),
                              title=subject['subject'], title_name=name, history=history_text, status=status,
                              act=subject['subject'] + ':' + (date.group(0) if date else ''),
                              enacted=[int(date.group(3)), MONTHS[date.group(1)], int(date.group(2))] if date else None)
            if listed != len(blocks):
                mismatches.append(f"{subject['subject']}: contents {listed}, split {len(blocks)}")
        if mismatches:
            print(f'CT: {len(mismatches)} subject matters split differently from their contents:', *mismatches[:20], sep='\n  ')


ADAPTER = Connecticut()
