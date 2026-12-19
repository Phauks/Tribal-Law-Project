"""West Virginia: the West Virginia Code, read from the Legislature's code site (code.wvlegislature.gov).

Each chapter's page lists its articles, and each article's page has a "Display all Article N Sections" button that asks the
site for every section of the article at once (a POST to the site's own admin-ajax.php with action get_all_sections). The
download saves the 140-odd chapter pages and one such answer per article, so it takes about 2,500 requests in all rather
than one per section. Section numbers are `<chapter>-<article>-<section>` ("1-1-1", "5A-3-10a"), as the code prints them,
and each section has its own page (code.wvlegislature.gov/<number>/). The site prints no history lines."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterator

from adapters.base import USER_AGENT, State
from core import Section, clean

SITE = 'https://code.wvlegislature.gov'
CHAPTER_LINK = re.compile(r"<loc>https://code\.wvlegislature\.gov/([0-9]+[A-Z]*)/</loc>")
CHAPTER_HEAD = re.compile(r"<h3[^>]*>\s*CHAPTER\s+([0-9]+[A-Z]*)\.\s*(.*?)</h3>", re.S)
ARTICLE_HEAD = re.compile(r"class='art-head'[^>]*><a href='/([0-9]+[A-Z]*)-([0-9]+[A-Z]*)/'>(.*?)</a>", re.S)
BLOCK = re.compile(r'<(h[2-4]|p)\b[^>]*>(.*?)</\1>', re.S)
# "§1-1-1. Counties ...", "§17-1-18.\"State.\"", "§11-2-5(56). Salaries ...", and a few printed with an en dash ("§7–8-14.").
HEAD = re.compile(r'^§\s*([0-9]+[A-Za-z]*-[0-9]+[A-Za-z]*-[0-9]+[A-Za-z]*(?:\.[0-9]+[A-Za-z]*)?(?:\([0-9]+\))?)\.?\s*(.*)$')
GONE = re.compile(r'^\s*\[?(?:Repealed|Reserved|Recodified|Renumbered|Transferred|Expired|Omitted|Deleted|Void)\b', re.I)


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace('﻿', ''))


def name_case(text: str) -> str:
    """"THE STATE AND ITS SUBDIVISIONS" -> "The State and Its Subdivisions"."""
    small = {'and', 'or', 'of', 'the', 'to', 'in', 'for', 'on', 'by', 'a', 'an', 'at', 'with'}
    words = text.rstrip('.').lower().split()
    return ' '.join(word if i and word in small else word[:1].upper() + word[1:] for i, word in enumerate(words))


class WestVirginia(State):
    STATE = 'WV'
    NAME = 'West Virginia'
    CODE_NAME = 'West Virginia Code'
    CODE_SHORT = 'W. Va. Code'
    AUTHOR = 'West Virginia Legislature'
    EDITION = 2026
    RETRIEVED = '2026-12-13'
    KEY_PREFIX = 'west-virginia-statutes'
    SOURCE_NOTE = "Text read from the West Virginia Legislature's online West Virginia Code (code.wvlegislature.gov) on Dec. 13, 2026."
    NATION_NAMES = ('Shawnee', 'Cherokee', 'Lenape', 'Delaware Indian', 'Delaware Nation', 'Mingo', 'Seneca', 'Tuscarora',
                    'Haudenosaunee', 'Iroquois', 'Adena', 'Monongahela culture')
    PLACE_NAMES = ('Mingo County', 'county of Mingo', 'Mingo counties', 'Mingo and', 'Seneca Rocks', 'Seneca State Forest',
                   'Seneca Trail', 'Seneca Caverns', 'Shawnee Lake', 'Shawnee Park', 'Cherokee Falls', 'Indian Creek',
                   'Indian Mills', 'Indian Run', 'Adena Mound')
    WORKERS = 1
    PAUSE = 0.5  # seconds between requests: the site is a small WordPress server

    def post(self, data: dict, referer: str, tries: int = 4) -> bytes:
        body = urllib.parse.urlencode(data).encode()
        for attempt in range(tries):
            try:
                request = urllib.request.Request(f'{SITE}/wp-admin/admin-ajax.php', data=body, method='POST', headers={
                    'User-Agent': USER_AGENT, 'X-Requested-With': 'XMLHttpRequest', 'Referer': referer,
                    'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'})
                return urllib.request.urlopen(request, timeout=90).read()
            except Exception:
                if attempt == tries - 1:
                    raise
                time.sleep(5 * (attempt + 1))
        raise RuntimeError('unreachable')

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        sitemap = raw / 'sitemap.xml'
        if not sitemap.exists():
            sitemap.write_bytes(self.get(f'{SITE}/sitemap.xml'))
        chapters = list(dict.fromkeys(CHAPTER_LINK.findall(sitemap.read_text())))
        failed = []
        for chapter in chapters:
            path = raw / 'chapters' / f'{chapter}.html'
            if path.exists():
                continue
            try:
                data = self.get(f'{SITE}/{chapter}/')
            except Exception:
                failed.append(chapter)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            time.sleep(self.PAUSE)
        print(f'WV: {len(chapters)} chapters, {len(failed)} chapter pages failed', *failed, flush=True)
        articles = [(c, a) for c in chapters if (raw / 'chapters' / f'{c}.html').exists()
                    for c2, a, _ in ARTICLE_HEAD.findall((raw / 'chapters' / f'{c}.html').read_text(errors='replace')) if c2 == c]
        done = 0
        for chapter, article in articles:
            path = raw / 'articles' / f'{chapter}-{article}.json'
            if path.exists():
                continue
            try:
                data = self.post({'action': 'get_all_sections', 'chp': chapter, 'art': article}, f'{SITE}/{chapter}-{article}/')
                json.loads(data)
            except Exception:
                failed.append(f'{chapter}-{article}')
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            done += 1
            if done % 100 == 0:
                print(f'  {done} articles saved', flush=True)
            time.sleep(self.PAUSE)
        print(f'WV: {len(articles)} articles, {len(failed)} failed', *failed[:40], flush=True)
        # Some sections are missing from their article's combined answer: save each of those from its own page.
        listed = [u for u in re.findall(r'<loc>https://code\.wvlegislature\.gov/([^<]+)/</loc>', sitemap.read_text()) if u.count('-') >= 2]
        got = {section.number.upper() for section in self.parse(raw)}
        missing = [number for number in listed if number.upper() not in got]
        failed = []
        for number in missing:
            path = raw / 'sections' / f'{number}.html'
            if path.exists():
                continue
            try:
                data = self.get(f'{SITE}/{number}/')
            except Exception:
                failed.append(number)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            time.sleep(self.PAUSE)
        print(f'WV: {len(missing)} sections missing from the combined answers, {len(failed)} failed', *failed[:40], flush=True)

    # The code numbers sections within articles (§1-1-1 is chapter 1, article 1): the side column lists the article.
    UNIT = ('Article',)
    REFERENCE = (r'§\s?(\d+[A-Z]?-\d+[A-Z]?-\d+[a-z]?(?:\.\d+)?)\b', SITE + '/{number}/')

    def printed_label(self, number: str) -> str:
        return f'§{number}'

    def parse(self, raw: Path) -> Iterator[Section]:
        seen, titles, outline = set(), {}, {}
        chapters = list(dict.fromkeys(CHAPTER_LINK.findall((raw / 'sitemap.xml').read_text())))
        for chapter in chapters:
            page_path = raw / 'chapters' / f'{chapter}.html'
            if not page_path.exists():
                continue
            page = page_path.read_text(errors='replace')
            head = CHAPTER_HEAD.search(page)
            chapter_name = name_case(text_of(head.group(2))) if head else ''
            for c2, article, article_head in ARTICLE_HEAD.findall(page):
                if c2 != chapter:
                    continue
                path = raw / 'articles' / f'{chapter}-{article}.json'
                if not path.exists():
                    continue
                article_name = name_case(re.sub(r'^ARTICLE\s+[0-9]+[A-Z]*\.\s*', '', text_of(article_head), flags=re.I))
                title_name = f'Chapter {chapter}: {chapter_name} / Article {article}: {article_name}'
                titles[f'{chapter}-{article}'] = title_name
                answer = json.loads(path.read_text()).get('html') or ''
                levels = [['Chapter', chapter, chapter_name], ['Article', article, article_name]]
                outline[f'{chapter}-{article}'] = levels
                for number, heading, text, lines in self.split(answer, f'{chapter}-{article}-'):
                    if number.upper() in seen:
                        continue
                    seen.add(number.upper())
                    yield self.section(number, heading, text, chapter, article, title_name, lines, levels)
        # A few sections are left out of their article's combined answer; each was saved from its own page.
        for path in sorted((raw / 'sections').glob('*.html')) if (raw / 'sections').exists() else []:
            page = path.read_text(errors='replace')
            body = re.search(r"<div class='sectiontext[^']*'>(.*?)</div>", page, re.S)
            chapter, article = path.stem.split('-')[:2]
            for number, heading, text, lines in self.split(body.group(1) if body else '', f'{chapter}-{article}-'):
                if number.upper() in seen or number.upper() != path.stem.upper():
                    continue
                seen.add(number.upper())
                yield self.section(number, heading, text, chapter, article, titles.get(f'{chapter}-{article}', ''), lines,
                                   outline.get(f'{chapter}-{article}', [['Chapter', chapter, ''], ['Article', article, '']]))

    @staticmethod
    def split(answer: str, prefix: str) -> Iterator[tuple[str, str, str, list[str]]]:
        """Split an article's combined answer into (number, heading, text). A section's head is usually an <h4>
        ("§1-1-1. Counties comprising state of West Virginia."), but some articles print it as an <h2> or as a paragraph,
        with the heading in the same paragraph or none at all ("§31-1-1." and then "Repealed.")."""
        current, parts = None, []
        for block in BLOCK.finditer(answer):
            line = text_of(block.group(2))
            # Mend the slips some heads carry: a stray "0" before the §, an en dash or a space inside the number.
            mended = re.sub(r'^0(?=§)', '', line)
            mended = re.sub(r'(?<=[0-9A-Za-z])[\u2013\u2014](?=[0-9])', '-', mended)
            mended = re.sub(r'^(§\s*[0-9]+[A-Za-z]*-[0-9]+[A-Za-z]*-)\s+(?=[0-9])', r'\1', mended)
            head = HEAD.match(mended)
            if head and head.group(1).upper().startswith(prefix.upper()) and len(line) < 1000:
                if current:
                    yield current[0], current[1], clean(' '.join(parts)), [clean(part) for part in parts]
                chapter, article, rest = head.group(1).rstrip('.').split('-', 2)
                current, parts = (f'{chapter.upper()}-{article.upper()}-{rest}', (head.group(2) or '').rstrip('.').strip()), []
            elif current and line and block.group(1) == 'p':
                # Headings (h2 to h4) that are not a section's head are part and subpart titles ("PART 5. TEMPORARY RELIEF ...").
                parts.append(line)
        if current:
            yield current[0], current[1], clean(' '.join(parts)), [clean(part) for part in parts]

    @staticmethod
    def section(number, heading, text, chapter, article, title_name, lines, levels) -> Section:
        status = 'live'
        if GONE.match(heading) or GONE.match(text[:40]) or not text:
            status = 'reserved' if heading.lower().startswith('reserved') else 'repealed'
        return Section(number=number, heading=heading, text=text, url=f'{SITE}/{number}/', status=status,
                       title=f'{chapter}-{article}', title_name=title_name, lines=lines, path=levels)

ADAPTER = WestVirginia()
