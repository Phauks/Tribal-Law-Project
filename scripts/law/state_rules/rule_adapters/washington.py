"""Washington: the Washington Administrative Code, read from the Code Reviser's file share (lawfilesext.leg.wa.gov/law/WAC), which
holds one HTML file for every section in force, in a folder for each title and chapter. The share has no robots.txt; the
Legislature's code pages (app.leg.wa.gov), which every record links to, ask robots to stay away (`Disallow: /`), so nothing is
read from there."""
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

SHARE = 'https://lawfilesext.leg.wa.gov'
ROOT_FOLDER = '/law/WAC/'
PAGE = 'https://app.leg.wa.gov/WAC/default.aspx?cite={}'
FIELD = '<!-- field: {} -->(.*?)<!-- field: -->'
FILING = re.compile(r'WSR (\d{2})-(\d{2})-(\d{3}), § [0-9A-Z-]+, filed (\d{1,2})/(\d{1,2})/(\d{2})')


def bare(name: str) -> str:
    """A number as the share's folder and file names print it ("WAC  16 - 06 -150") without the spaces and the "WAC"."""
    return re.sub(r'\s+', '', name).removeprefix('WAC')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)))


def chapter_order(chapter: str) -> list:
    return [(int(part) if part.isdigit() else 0, part) for part in re.findall(r'\d+|[A-Z]+', chapter)]


class Washington(Rules):
    STATE = 'WA'
    NAME = 'Washington'
    CODE_NAME = 'Washington Administrative Code'
    CODE_SHORT = 'Wash. Admin. Code'
    AUTHOR = 'Washington State Code Reviser'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'washington-administrative-code'
    SOURCE_NOTE = "Text read from the Washington State Code Reviser's file of the section (lawfilesext.leg.wa.gov/law/WAC) on Dec. 15, 2026."
    WORKERS = 6
    NATION_NAMES = ('Yakama', 'Colville', 'Lummi', 'Tulalip', 'Puyallup', 'Muckleshoot', 'Makah', 'Quinault', 'Swinomish', 'Nisqually',
                    'Squaxin', 'Skokomish', 'Snoqualmie', 'Suquamish', 'Stillaguamish', 'Kalispel', 'Nooksack', 'Quileute', 'Samish',
                    'Sauk-Suiattle', 'Shoalwater', 'Cowlitz', 'Elwha', "S'Klallam", 'Klallam', 'Spokane Tribe', 'Chehalis Tribes', 'Hoh')
    PLACE_NAMES = ('Spokane County', 'Kalispel Street', 'Chehalis River', 'city of Chehalis', 'Skokomish River', 'Nisqually River',
                   'Puyallup River', 'Snoqualmie Pass', 'Snoqualmie River', 'city of Snoqualmie', 'city of Puyallup', 'Cowlitz County',
                   'Cowlitz River', 'Hoh River', 'Quinault River', 'Elwha River', 'Stillaguamish River', 'Nooksack River',
                   'Nisqually Reach', 'Lummi Bay', 'Makah Bay', 'Quinault Lake', 'Lake Quinault', 'Snoqualmie Valley',
                   'allotment procedures')

    def listing(self, folder: str) -> list[str]:
        page = self.get(SHARE + folder).decode('utf-8', 'replace')
        return re.findall(r'HREF="([^"]+)"', page, re.I)

    def contents(self) -> dict:
        """Every title, chapter and section file on the share: {titles: {title: file}, chapters: {chapter: {file, sections}}}."""
        titles, chapters = {}, {}
        title_folders = [href for href in self.listing(ROOT_FOLDER) if href.endswith('TITLE/')]
        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for title, found_title, found_chapters in pool.map(self.title_contents, title_folders):
                if found_title:
                    titles[title] = found_title
                chapters.update(found_chapters)
                print(f'WA: title {title}: {len(found_chapters)} chapters', flush=True)
        return {'titles': titles, 'chapters': chapters}

    def title_contents(self, folder: str) -> tuple[str, str, dict]:
        title = bare(urllib.parse.unquote(folder).rstrip('/').rsplit('/', 1)[1].replace('TITLE', ''))
        title_file, chapters = '', {}
        for href in self.listing(folder):
            name = urllib.parse.unquote(href).rstrip('/').rsplit('/', 1)[1]
            if href.endswith('TITLE/'):
                files = [f for f in self.listing(href) if f.lower().endswith('.htm')]
                if files:
                    title_file = files[0]
            elif href.endswith('CHAPTER/'):
                chapter = bare(name.replace('CHAPTER', ''))
                files = [f for f in self.listing(href) if f.lower().endswith('.htm')]
                whole = [f for f in files if f.upper().endswith('CHAPTER.HTM')]
                sections = {}
                for file in files:
                    if file in whole:
                        continue
                    number = bare(urllib.parse.unquote(file).rsplit('/', 1)[1][:-4])
                    sections[number] = file
                chapters[chapter] = {'title': title, 'file': whole[0] if whole else '', 'sections': sections}
        return title, title_file, chapters

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents()))
        contents = json.loads(listing.read_text())
        pairs = [(SHARE + file, raw / 'titles' / f'{title}.htm') for title, file in contents['titles'].items()]
        for chapter, entry in contents['chapters'].items():
            if entry['file']:
                pairs.append((SHARE + entry['file'], raw / 'chapters' / f'{chapter}.htm'))
            pairs += [(SHARE + file, raw / 'sections' / chapter / f'{number}.htm') for number, file in entry['sections'].items()]
        failed = self.download_all(pairs)
        sections = sum(len(entry['sections']) for entry in contents['chapters'].values())
        print(f"WA: {len(contents['titles'])} titles, {len(contents['chapters'])} chapters, {sections} sections; {len(failed)} failed", *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        contents = json.loads((raw / 'contents.json').read_text())
        title_names = {}
        for title in contents['titles']:
            path = raw / 'titles' / f'{title}.htm'
            caption = re.search(FIELD.format('CaptionsTitles'), path.read_text(errors='replace'), re.S) if path.exists() else None
            title_names[title] = text_of(caption.group(1)).title() if caption else ''
        for chapter in sorted(contents['chapters'], key=chapter_order):
            entry = contents['chapters'][chapter]
            path = raw / 'chapters' / f'{chapter}.htm'
            caption = re.search(FIELD.format('CaptionsTitles'), path.read_text(errors='replace'), re.S) if path.exists() else None
            chapter_name = text_of(caption.group(1)).capitalize() if caption else ''
            title_name = title_names.get(entry['title'], '')
            name = f"Title {entry['title']} WAC{': ' + title_name if title_name else ''}; chapter {chapter} WAC{': ' + chapter_name if chapter_name else ''}"
            for number in sorted(entry['sections'], key=chapter_order):
                path = raw / 'sections' / chapter / f'{number}.htm'
                if not path.exists():
                    raise SystemExit(f'WA section {number} was not downloaded: run fetch again')
                page = path.read_text(errors='replace')
                heading = re.search(FIELD.format('CaptionsTitles'), page, re.S)
                body = re.search(r'<!-- field: Text -->(.*?)<!-- TextEnd -->', page, re.S) or re.search(FIELD.format('Text'), page, re.S)
                history = re.search(FIELD.format('History'), page, re.S)
                heading_text = text_of(heading.group(1)) if heading else ''
                text = text_of(re.sub(r'</(?:div|p|tr|li)>', ' ', body.group(1))) if body else ''
                history_text = text_of(history.group(1)) if history else ''
                filings = FILING.findall(history_text)
                first = filings[-1] if filings else None
                status = 'live'
                if re.match(r'^\[?(?:Repealed|Recodified|Decodified|Expired|Reserved)\b', f'{heading_text} {text}'.strip(), re.I) or not text:
                    status = 'repealed'
                year = None
                if first:
                    short = int(first[5])
                    year = (2000 if short < 50 else 1900) + short
                yield Section(number=number, heading=heading_text, text=text, url=PAGE.format(number), title=chapter, title_name=name,
                              history=f'[{history_text}]' if history_text else '', status=status,
                              act=f'WSR {first[0]}-{first[1]}-{first[2]}' if first else '',
                              enacted=[year, int(first[3]), int(first[4])] if first else None)


ADAPTER = Washington()
