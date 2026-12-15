"""Rhode Island: the Rhode Island Code of Regulations (RICR), read from the Secretary of State's rules site (rules.sos.ri.gov). The
Organizations page lists every agency's titles, chapters and subchapters; each subchapter's page lists its parts; each part's page
prints the part's whole text (the agency's Word file as HTML), with the part's filing type, status and effective date, and the list
of its versions ("Adoption - effective from 07/01/2010 to 07/01/2010", ...), which together are its history. A part is read whole,
as the code numbers it ("100-RICR-10-00-1", cited "100-10-00 R.I. Code R. § 1"): its sections ("1.1", "1.2") are parts of it. A part
whose page prints no text is read from the official PDF its page links ("Download Regulation"). The host has no robots.txt."""
from __future__ import annotations

import html
import json
import re
import subprocess
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://rules.sos.ri.gov'
PART = SITE + '/regulations/Part/{}'


def text_of(fragment: str) -> str:
    fragment = re.sub(r'(?is)<script\b.*?</script>|<style\b.*?</style>', ' ', fragment)
    fragment = re.sub(r'<(?:p|div|br|tr|li|h\d|section)\b[^>]*>', '\n', fragment)
    return html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ')


def lines_of(fragment: str) -> list[str]:
    return [clean(line) for line in text_of(fragment).split('\n') if clean(line)]


def part_order(number: str) -> list:
    return [int(part) if part.isdigit() else 0 for part in re.findall(r'\d+', number)]


class RhodeIsland(Rules):
    STATE = 'RI'
    NAME = 'Rhode Island'
    CODE_NAME = 'Rhode Island Code of Regulations'
    CODE_SHORT = 'R.I. Code R.'
    AUTHOR = 'Rhode Island Department of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'rhode-island-code-of-regulations'
    SOURCE_NOTE = "Text read from the Rhode Island Secretary of State's page for the part (rules.sos.ri.gov/regulations) on Dec. 15, 2026."
    WORKERS = 4
    NATION_NAMES = ('Narragansett', 'Wampanoag', 'Niantic', 'Pequot', 'Mohegan')
    PLACE_NAMES = ('Narragansett Bay', 'town of Narragansett', 'Town of Narragansett', 'Narragansett Bay Commission', 'Narragansett Electric',
                   'Narragansett Bay Water Quality', 'Narragansett Pier', 'Narragansett school', 'Narragansett Avenue', 'Pawcatuck', 'Pawtucket',
                   'Woonsocket', 'Wakefield', 'Misquamicut', 'Quonset', 'Weekapaug', 'Mohegan Bluffs', 'Niantic Avenue', 'Narragansett, Rhode Island',
                   'Narragansett Indian Reservation Road')

    def short_citation(self, number: str) -> str:
        # "100-RICR-10-00-1" is cited "100-10-00 R.I. Code R. § 1".
        title, chapter, subchapter, part = re.match(r'(\d+)-RICR-(\d+)-(\d+)-(.+)$', number).groups()
        return f'{title}-{chapter}-{subchapter} {self.CODE_SHORT} § {part}'

    def contents(self) -> list[str]:
        organizations = self.get(SITE + '/organizations').decode('utf-8', 'replace')
        subchapters = sorted(set(re.findall(r'/Organizations/SubChapter/([0-9A-Za-z.-]+)', organizations, re.I)), key=part_order)
        parts = []
        for index, subchapter in enumerate(subchapters, 1):
            page = self.get(f'{SITE}/Organizations/SubChapter/{subchapter}').decode('utf-8', 'replace')
            for part in re.findall(r'/regulations/Part/([0-9A-Za-z.-]+)"', page, re.I):
                if part not in parts:
                    parts.append(part)
            if index % 25 == 0:
                print(f'RI: {index} of {len(subchapters)} subchapters, {len(parts)} parts', flush=True)
        return parts

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(), indent=1))
        parts = json.loads(listing.read_text())
        failed = self.download_all([(PART.format(part), raw / 'parts' / f'{part}.html') for part in parts])
        # Parts whose page prints no text: their official PDF.
        pdfs = []
        for part in parts:
            path = raw / 'parts' / f'{part}.html'
            if path.exists():
                page = path.read_text(errors='replace')
                if not self.body(page):
                    link = re.search(r'href="(https://risos-apa-production-public\.s3\.amazonaws\.com/[^"]+\.pdf)"', page)
                    if link:
                        pdfs.append((link.group(1), raw / 'pdf' / f'{part}.pdf'))
        failed += self.download_all(pdfs)
        print(f'RI: {len(parts)} parts, {len(pdfs)} read from PDF; {len(failed)} failed', *failed[:10])

    @staticmethod
    def body(page: str) -> str:
        start = page.find('id="first"')
        start = page.find('<body>', start) if start >= 0 else -1
        if start < 0:
            return ''
        end = page.find('</body>', start)
        return '\n'.join(lines_of(page[start + 6:end]))

    def parse(self, raw: Path) -> Iterator[Section]:
        parts = sorted(json.loads((raw / 'contents.json').read_text()), key=part_order)
        for part in parts:
            path = raw / 'parts' / f'{part}.html'
            if not path.exists():
                raise SystemExit(f'RI part {part} was not downloaded: run fetch again')
            page = path.read_text(errors='replace')
            second = page[page.find('id="second"'):page.find('id="third"')]
            facts = lines_of(second.split('>', 1)[1] if '>' in second else second)

            def after(label: str, count: int = 1) -> list[str]:
                if label in facts:
                    at = facts.index(label)
                    return facts[at + 1:at + 1 + count]
                return []
            title = after('Title', 2)
            chapter = after('Chapter', 2)
            subchapter = after('Subchapter', 2)
            part_name = (after('Part', 2) + [''])[1] if after('Part', 2) else ''
            number_match = re.search(r'\((\d+-RICR-[0-9A-Za-z.-]+)\)\s*$', part_name)
            number = number_match.group(1) if number_match else f"{part.split('-')[0]}-RICR-{'-'.join(part.split('-')[1:])}"
            heading = re.sub(r'\s*\(\d+-RICR-[^)]*\)\s*$', '', part_name)
            status_text = (after('Regulation Status') or [''])[0]
            effective = (after('Effective') or [''])[0]
            third = page[page.find('id="third"'):page.find('id="site-footer"')]
            versions = []
            for kind, filing, start, end in re.findall(r'(ACTIVE RULE|INACTIVE RULE)\s*\n?\s*([^\n]+?)\s*-\s*effective from\s*(\d{2}/\d{2}/\d{4})\s*to\s*(\S+)',
                                                       '\n'.join(lines_of(third)), re.S):
                versions.append((filing, start, end))
            history = '; '.join(f'{filing} effective {start}' for filing, start, _ in reversed(versions))
            text = self.body(page)
            pdf = raw / 'pdf' / f'{part}.pdf'
            url = PART.format(part)
            if not text and pdf.exists():
                text = subprocess.run(['pdftotext', '-enc', 'UTF-8', str(pdf), '-'], capture_output=True, text=True).stdout
            text = clean(text)
            status = 'live' if status_text.lower() in ('active', '') and text and not re.match(r'(?:Repealed|Reserved)\b', heading) else 'repealed'
            first = versions[-1] if versions else None
            enacted = None
            if first:
                month, day, year = first[1].split('/')
                enacted = [int(year), int(month), int(day)]
            yield Section(number=number, heading=heading, text=text, url=url,
                          title=f"{title[0] if title else ''}-RICR-{chapter[0] if chapter else ''}-{subchapter[0] if subchapter else ''}",
                          title_name=f"Title {' '.join(title)}; Chapter {' '.join(chapter)}; Subchapter {' '.join(subchapter)}",
                          history=history or (f'{status_text} effective {effective}' if effective else ''), status=status,
                          act=f'{number.rsplit("-", 1)[0]} {first[0]} {first[1]}' if first else '', enacted=enacted,
                          extra={'regulation_status': status_text})


ADAPTER = RhodeIsland()
