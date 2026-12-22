"""Hawaii: the Hawaii Revised Statutes, read from the State Legislature's page for each section, found by walking its folder
listings (data.capitol.hawaii.gov/hrscurrent/<volume>/HRS<chapter>/HRS_<chapter>-<section>.htm). capitol.hawaii.gov refuses
cloud addresses; its data host serves the same files. Only the Revised Statutes' chapter folders are read: the volume's copies of
the United States Constitution, the Organic Act, the Admission Act, the state constitution and the Hawaiian Homes Commission Act,
1920 (a federal act the project holds as its own record) are left out.

Native Hawaiians are Native people, not a tribe: the readers are told so, and the records say "Native Hawaiian", never "tribe"."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import time
from pathlib import Path
from typing import Iterator

from adapters.base import State
from core import name_case, Section, clean

SITE = 'https://data.capitol.hawaii.gov'
ROOT = SITE + '/hrscurrent/'
# The first session law in the bracketed source note: "[L 1892, c 57, §5; am ...]", "[L Sp 1993, c 1, pt of §2]".
LAW = re.compile(r'^L (?:Sp |2d Sp |3d Sp )?(\d{4}), c (\d+)')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace('\u2011', '-'))


def number_of(name: str) -> str:
    """HRS_0006E-0043_0005.htm -> 6E-43.5; HRS_0010-0014_0005_0005.htm -> 10-14.55"""
    match = re.match(r'HRS_0*([0-9]+[A-Z]*)-([0-9A-Z_]+)\.htm$', name)
    if not match:
        return ''
    # Each digit after the decimal point has its own group: HRS_0010-0014_0005_0005 is 10-14.55 and HRS_0046-0015_0000_0001 is 46-15.01.
    head, *decimals = match.group(2).split('_')
    return f"{match.group(1)}-{head.lstrip('0') or '0'}" + ('.' + ''.join(part.lstrip('0') or '0' for part in decimals) if decimals else '')


class Hawaii(State):
    STATE = 'HI'
    NAME = 'Hawaii'
    CODE_NAME = 'Hawaii Revised Statutes'
    CODE_SHORT = 'Haw. Rev. Stat.'
    AUTHOR = 'Hawaii State Legislature'
    EDITION = 2025
    RETRIEVED = '2026-11-27'
    KEY_PREFIX = 'hawaii-revised-statutes'
    SOURCE_NOTE = "Text read from the Hawaii State Legislature's page for the section in the Hawaii Revised Statutes (data.capitol.hawaii.gov/hrscurrent) on Nov. 27, 2026."
    # Native Hawaiian terms, not nation names (there are no federally recognized tribes in Hawaii).
    NATION_NAMES = ('Hawaiian', 'Hawaiians', 'kanaka maoli', 'kanaka ʻōiwi', 'aboriginal', 'Office of Hawaiian Affairs', 'Hawaiian home lands',
                    'Hawaiian Homes', 'iwi kupuna', 'kuleana', "ali`i", 'aliʻi', 'Kamehameha Schools', 'public land trust', 'ceded lands',
                    'native tenants', 'traditional and customary', 'Papahānaumokuākea', 'Kahoolawe', "Kaho`olawe", 'Hawaiian Kingdom', 'Kingdom of Hawaii',
                    'Hawaiian language', "`ōlelo Hawai`i", 'ʻōlelo Hawaiʻi', 'Native Hawaiian Roll', 'hula', 'heiau', 'loko i`a', 'ahupua`a', 'ahupuaʻa')
    PLACE_NAMES = ('Hawaiian Electric', 'Hawaiian Islands', 'Hawaiian Telcom', 'Hawaiian Airlines', 'Hawaiian Standard Time', 'Hawaiian waters',
                   'Hawaiian Archipelago', 'Hawaiian archipelago', 'Hawaiian Volcano', 'Hawaiian Tel', 'Hawaiian Humane', 'Hawaiian Ocean View',
                   'Northwestern Hawaiian Islands', 'Hawaiian Acres', 'Hawaiian Paradise Park', 'Hawaiian Beaches', 'Hawaiian Gardens')
    WORKERS = 4
    LAW_NAME = 'Native Hawaiian or Indian law'  # records' notes say this, not "Indian law": Native Hawaiians are not a tribe

    def listing_links(self, url: str, raw: Path | None = None) -> list[str]:
        cache = raw / 'listings' / (re.sub(r'[^A-Za-z0-9]+', '_', url[len(ROOT):]) or 'root') if raw else None
        if cache and cache.exists():
            page = cache.read_text()
        else:
            for attempt in range(6):
                try:
                    page = self.get(url).decode('utf-8', 'replace')
                    break
                except Exception:
                    if attempt == 5:
                        raise
                    time.sleep(10 * (attempt + 1))
            if cache:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(page)
        return [SITE + href for href in re.findall(r'HREF="(/hrscurrent/[^"]+)"', page, re.I) if href.startswith(url[len(SITE):]) and href != url[len(SITE):]]

    REFERENCE = (r'\bsections? (\d+[A-Z]?-\d+(?:\.\d+)?[A-Z]?)\b', '')

    def printed_label(self, number: str) -> str:
        return f'§{number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'sections.json'
        if not listing.exists():
            volumes = [link for link in self.listing_links(ROOT, raw) if re.search(r'/Vol\d+_[^/]+/$', link)]
            with concurrent.futures.ThreadPoolExecutor(3) as pool:
                folders = [link for links in pool.map(lambda url: self.listing_links(url, raw), volumes) for link in links if re.search(r'/HRS\d+[A-Z]*/$', link)]
                rows = []
                for folder, links in zip(folders, pool.map(lambda url: self.listing_links(url, raw), folders)):
                    chapter = [link for link in links if re.search(r'HRS_[0-9A-Z]+-\.htm$', link)]
                    for link in links:
                        name = link.rsplit('/', 1)[1]
                        if number_of(name):
                            rows.append({'url': link, 'number': number_of(name), 'chapter_page': chapter[0] if chapter else ''})
            listing.write_text(json.dumps(rows))
            print(f'HI: {len(volumes)} volumes, {len(folders)} chapters, {len(rows)} sections')
        rows = json.loads(listing.read_text())
        pages = {row['chapter_page'] for row in rows if row['chapter_page']}
        failed = self.download_all([(row['url'], self.path(raw, row['url'])) for row in rows] + [(page, self.path(raw, page)) for page in pages])
        print(f'HI: {len(rows)} sections, {len(failed)} failed', *failed[:10])

    @staticmethod
    def path(raw: Path, url: str) -> Path:
        return raw / 'pages' / url.rsplit('/', 1)[1]

    def chapter_name(self, raw: Path, url: str, cache: dict) -> str:
        return self.chapter_outline(raw, url, cache)[0]

    def chapter_outline(self, raw: Path, url: str, cache: dict) -> tuple[str, dict[str, list[str]]]:
        """The chapter's name ("Chapter 90 State Policy Concerning the Utilization of Volunteer Services") and the part each of its
        sections is in, from the chapter's contents page: "CHAPTER 10", its name (which can wrap onto a second line), then the
        sections, under "Part I. General Provisions" headings where the chapter has parts."""
        if url not in cache:
            path = self.path(raw, url)
            name, parts_of = '', {}
            if path.exists():
                page = path.read_text(errors='replace')
                body = page[page.find('<body'):]
                lines = [text_of(p) for p in re.findall(r'<p[^>]*>(.*?)</p>', body, re.S)]
                lines = [line for line in lines if line]
                # A chapter number used twice prints the repealed chapter first: "CHAPTER 14 [OLD]" ... "CHAPTER 14 [NEW]".
                heads = [i for i, line in enumerate(lines) if re.match(r'^\[?CHAPTER\s+[0-9A-Z]+\]?(?:\s*\[NEW\])?$', line, re.I)]
                stop = lambda line: line.lower() == 'section' or re.match(r'^\[?\d+[A-Z]?-\d', line) or re.match(r'^(?:Part|Subpart|Article)\s+[IVXLC0-9]+[A-Z]?\.|^Preamble$|^[A-Z]\.\s', line, re.I)
                if heads:
                    at = heads[-1]
                    words = []
                    for line in lines[at + 1:at + 4]:
                        if stop(line):
                            break
                        words.append(line.strip('[]'))
                    number = re.search(r'CHAPTER\s+([0-9A-Z]+)', lines[at], re.I).group(1).upper()
                    joined = ' '.join(word.upper() if word.islower() else word for word in words)
                    # A name in capitals ("STATE WATER CODE"), or in capitals and then mixed case where it wraps ("... COVERED OFFENDERS AND
                    # Public Access to Registration Information"): each run of capitals is cased as a name.
                    joined = name_case(joined) if joined == joined.upper() else re.sub(r"[A-Z][A-Z'`.-]*(?:[ ,;]+[A-Z][A-Z'`.-]*)+", lambda run: name_case(run.group(0)), joined)
                    name = f"Chapter {number} {joined}".strip()
                    part = None
                    for index, line in enumerate(lines[at + 1:], at + 1):
                        found = re.match(r'^Part\s+([IVXLC]+[A-Z]?)\.\s*(.*)$', line)
                        if found:
                            title = found.group(2)
                            # A long part name wraps onto the next line or two, before the sections' "Section" heading or the first section.
                            for following in lines[index + 1:index + 5]:
                                if stop(following):
                                    break
                                title = f"{title}{'' if title.endswith('--') else ' '}{following}"
                            part = ['Part', found.group(1), name_case(title.strip('[]'))]
                            continue
                        section = re.match(r'^\[?(\d+[A-Z]?-[0-9.]+[A-Z]?)\]?\s', line)
                        if section and part:
                            parts_of[section.group(1)] = part
            cache[url] = (name, parts_of)
        return cache[url]

    def parse(self, raw: Path) -> Iterator[Section]:
        seen, names = set(), {}
        for row in json.loads((raw / 'sections.json').read_text()):
            number = number_of(row['url'].rsplit('/', 1)[1])  # not the listing's: its numbers came from an earlier, wrong reading of decimals
            if number in seen:
                continue
            seen.add(number)
            path = self.path(raw, row['url'])
            if not path.exists():
                raise SystemExit(f"HI section {row['url']} was not downloaded: run fetch again")
            page = path.read_text(errors='replace')
            body = page[page.find('<body'):]
            # A section page can open with its part's heading and that part's notes; the section starts at the first "§" paragraph
            # (or "[§...]", the code's mark for a section the revisor numbered) and ends at its own notes.
            paragraphs = re.findall(r'<p([^>]*)>(.*?)</p>', body, re.S)
            first = next((i for i, (a, p) in enumerate(paragraphs) if 'XNotes' not in a and re.match(r'^\[?§', text_of(p))), None)
            if first is None:
                continue
            own = []
            for attributes, p in paragraphs[first:]:
                if 'XNotes' in attributes:
                    break
                own.append(p)
            bold = text_of(' '.join(re.findall(r'<b>(.*?)</b>', own[0], re.S)))
            # The number can be split by markup ("§9</b>2-7.5"), so match it with spaces allowed between its characters.
            lead = re.compile(r'^\[?§\s*' + r'\s*'.join(map(re.escape, number)) + r'\s*\]?\s*')
            text = ' '.join(text_of(p) for p in own)
            rest = lead.sub('', text)
            heading = lead.sub('', bold).strip()
            if not heading or not rest.startswith(heading[:20]):
                match = re.match(r'^(.*?\.)(?:\s|$)', rest)
                heading = match.group(1) if match else ''
            text = rest[len(heading):].strip() if rest.startswith(heading) else rest
            history = ''
            source = re.search(r'\[([^\[\]]*)\]\s*$', text)
            if source and re.match(r'^(?:L |RL |PC |CC |HRS |RLH |Gen\. Laws|\w+ \d{4})', source.group(1)):
                history = source.group(1)
                text = text[:source.start()].strip()
            heading = heading.rstrip('.').strip()
            # The paragraphs as printed, without the number, catchline and source note that the text leaves out too.
            lines = [text_of(p) for p in own]
            lines = [line for line in lines if line]
            if lines and text:
                at = lines[0].find(text[:40])
                lines[0] = lines[0][at:] if at >= 0 else lines[0]
            if lines and history:
                lines[-1] = re.sub(r'\s*\[' + re.escape(history) + r'\]\s*$', '', lines[-1]).strip()
                if not lines[-1]:
                    lines.pop()
            gone = r'^\[?(?:REPEALED|Repealed|Reserved|Renumbered|Transferred|Expired|Obsolete)\b'
            status = 'repealed' if re.match(gone, heading) or re.search(r'\bREPEALED\b', heading) or (re.match(gone, text, re.I) and len(text) < 300) else ('reserved' if not text else 'live')
            law = LAW.search(history)
            chapter = number.split('-')[0]
            chapter_name = (self.chapter_name(raw, row['chapter_page'], names) if row['chapter_page'] else '') or f'Chapter {chapter}'
            yield Section(number=number, heading=heading, text=text, url=row['url'], title=chapter, lines=lines,
                          path=[['Chapter', chapter, re.sub(r'^Chapter\s+\S+\s*', '', chapter_name).strip()]]
                          + ([part] if (part := (self.chapter_outline(raw, row['chapter_page'], names)[1] if row['chapter_page'] else {}).get(number)) else []),
                          title_name=chapter_name,
                          history=history, status=status, act=f'{law.group(1)}-{law.group(2)}' if law else '',
                          enacted=[int(law.group(1))] if law else None)


ADAPTER = Hawaii()
