"""Idaho: the Idaho Administrative Code (IDAPA), read from the Division of Financial Management's chapter PDFs
(adminrules.idaho.gov/rules/current/<title>/<chapter>.pdf, served from files.dfm.idaho.gov). The list of current chapters loads
on the Current Rules page through the site's own service (wp-json/dfm-document-display/fetch-documents), which asks for the
one-time page token (X-WP-Nonce) that the page hands every visitor; Trevor approved reading it that way on Dec. 15, 2026.
Neither host has a robots.txt. Each chapter opens with a plain-language summary and a table of contents, then prints its
sections as "000. LEGAL AUTHORITY." with each paragraph's effective date in parentheses, "(7-1-25)"."""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

SITE = 'https://adminrules.idaho.gov'
PAGE = SITE + '/current-rules/'
SERVICE = SITE + '/wp-json/dfm-document-display/fetch-documents'
# A section opens its line with a three-digit number, a period and a heading set in capitals, which ends in a period
# ("000.     LEGAL AUTHORITY."), fills its line ("101.     REGISTRATION"), or wraps to a second line that ends in one. A run of reserved numbers ("002. - 003. (Reserved)") and a lone "201. (RESERVED)" are not sections.
START = re.compile(r'(?m)^[ \t]{0,4}(\d{3})\.[ \t]+(?!\(RESERVED\))([A-Z0-9“"\'][^\na-z]*?[A-Z0-9)\]”"\'][ \t]*\.(?=[ \t]*\S|[ \t]*$)'
                   r'|[A-Z0-9“"\'][^\na-z]*[A-Z]{3}[^\na-z]*?[ \t]*$(?:\n[ \t]*[A-Z0-9(][^\na-z]*\.[ \t]*$)?)[ \t]*\n?')
RESERVED = re.compile(r'(?mi)^[ \t]{0,4}\d{3,4}\.?\s*(?:(?:--?|–|—)\s*\d{3}\.\s*)?\(Reserved\)')
DATED = re.compile(r'\((\d{1,2})-(\d{1,2})-(\d{2})\)(?:T|L)?')
GONE = re.compile(r'^\[?(?:Repealed|Superseded|Transferred|Renumbered|Expired|Reserved|Obsolete|Rescinded)\b', re.I)


def two_digit_year(year: str) -> int:
    value = int(year)
    return 2000 + value if value < 50 else 1900 + value


class Idaho(Rules):
    STATE = 'ID'
    NAME = 'Idaho'
    CODE_NAME = 'Idaho Administrative Code'
    CODE_SHORT = 'Idaho Admin. Code r.'
    AUTHOR = 'Idaho Division of Financial Management, Office of the Administrative Rules Coordinator'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'idaho-administrative-code'
    SOURCE_NOTE = ("Text read from the Idaho Office of the Administrative Rules Coordinator's PDF of the rule's chapter of the Idaho "
                   'Administrative Code (adminrules.idaho.gov/rules/current) on Dec. 15, 2026.')
    WORKERS = 3
    NATION_NAMES = ("Coeur d'Alene Tribe", 'Nez Perce', 'Shoshone-Bannock', 'Shoshone-Paiute', 'Kootenai Tribe', 'Fort Hall',
                    'Duck Valley', 'Lapwai', 'Shoshone', 'Bannock', 'Paiute')
    PLACE_NAMES = ('Nez Perce County', 'Nez Perce National Forest', 'Nez Perce-Clearwater', 'Nez Perce National Historical Park',
                   'Shoshone County', 'Shoshone Falls', 'city of Shoshone', 'City of Shoshone', 'Shoshone, Idaho', 'Bannock County',
                   'Bannock Range', 'Fort Hall Mine', 'Kootenai County', 'Kootenai River', 'Kootenai Health', 'Paiute Creek')

    def short_citation(self, number: str) -> str:
        """"02.08.01.000" -> "Idaho Admin. Code r. 02.08.01.000"."""
        return f'{self.CODE_SHORT} {number}'

    @staticmethod
    def chapters() -> list[dict]:
        """The current chapters, as the Current Rules page lists them: its token, then one call to its service."""
        page = Rules.get(PAGE).decode('utf-8', 'replace')
        token = re.search(r'var dfmFetchDocuments = \{"nonce":"([0-9a-f]+)"', page)
        if not token:
            raise SystemExit('ID: the Current Rules page no longer prints its token; look at the page again')
        body = json.dumps({'azurePayload': {'documentType': 'currentRules'}}).encode()
        headers = {'User-Agent': USER_AGENT, 'Content-Type': 'application/json', 'X-WP-Nonce': token.group(1)}
        for attempt in range(5):
            try:
                request = urllib.request.Request(SERVICE, data=body, headers=headers, method='POST')
                return json.loads(urllib.request.urlopen(request, timeout=120).read())['data']
            except Exception:
                if attempt == 4:
                    raise
                time.sleep((2, 4, 8, 16)[attempt])
        raise RuntimeError('unreachable')

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'chapters.json'
        if not listing.exists():
            rows = [row for row in self.chapters() if row.get('isCurrent') == 'True' and row.get('file')]
            listing.write_text(json.dumps(rows, indent=1))
        rows = json.loads(listing.read_text())
        failed = self.download_all((SITE + row['file'], raw / 'pdfs' / row['file'].rsplit('/', 1)[1]) for row in rows)
        print(f'ID: {len(rows)} chapters, {len(failed)} failed', *failed[:10])

    @staticmethod
    def pdf_text(path: Path) -> str:
        cache = path.with_suffix('.txt')
        if not cache.exists():
            cache.write_text(subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'], capture_output=True, text=True).stdout)
        text = cache.read_text()
        # Drop each page's running head ("02.08.01 - SHEEP AND GOAT RULES ...") and its "Page 3" foot.
        text = re.sub(r'(?m)^[ \t]*(?:Section \d{3}[ \t]+)?Page \d+[ \t]*$', '', text)
        # Some chapters print a page head instead: "IDAHO ADMINISTRATIVE CODE ... IDAPA 35.01.02" and a line naming the agency and chapter.
        text = re.sub(r'(?m)^(\f?)IDAHO ADMINISTRATIVE CODE[^\n]*IDAPA \d[\d.]*[^\n]*\n[^\n]*\n', r'\1', text)
        return text.replace('‑', '-')

    def parse(self, raw: Path) -> Iterator[Section]:
        rows = sorted(json.loads((raw / 'chapters.json').read_text()), key=lambda row: row['documentNumber'])
        seen = set()
        for row in rows:
            chapter = row['documentNumber'].strip()
            path = raw / 'pdfs' / row['file'].rsplit('/', 1)[1]
            if not path.exists():
                raise SystemExit(f'ID chapter {chapter} was not downloaded: run fetch again')
            text = self.pdf_text(path)
            # The body starts after the table of contents, whose last row ends in leader dots and a page number.
            pages = text.split('\f')
            body = '\n'.join(re.sub(r'(?m)^[ \t]*' + re.escape(chapter) + r'[ \t]*[-–—][ \t]*[^\na-z]+$', '', page) for page in pages)
            contents = list(re.finditer(r'(?m)\.{4,}[ \t]*\d+[ \t]*$', body))
            starts = [match for match in START.finditer(body, contents[-1].end() if contents else 0) if '....' not in match.group(0)]
            name = clean(re.sub(r'^' + re.escape(chapter) + r'\s*[-–—]\s*', '', row.get('documentName') or ''))
            title_name = f"IDAPA {chapter[:2]}: {clean(row.get('agency') or '')} / Chapter {chapter} - {name}"
            for index, match in enumerate(starts):
                number = f'{chapter}.{match.group(1)}'
                end = starts[index + 1].start() if index + 1 < len(starts) else len(body)
                chunk = body[match.end():end]
                chunk = RESERVED.split(chunk)[0]
                if number in seen:
                    continue
                seen.add(number)
                heading = clean(match.group(2)).rstrip('.').strip()
                if heading.isupper():  # set in capitals: title case, but an acronym the text itself prints in capitals stays so
                    acronyms = set(re.findall(r'\b[A-Z][A-Z0-9]{1,}\b', chunk))
                    heading = re.sub(r"[A-Za-z0-9][A-Za-z0-9']*", lambda word: word.group(0) if word.group(0) in acronyms
                                     else word.group(0).capitalize(), heading)
                rule = clean(chunk)
                dates = [(two_digit_year(found.group(3)), int(found.group(1)), int(found.group(2))) for found in DATED.finditer(chunk)]
                history = ' '.join(dict.fromkeys(found.group(0) for found in DATED.finditer(chunk)))
                enacted = list(min(dates)) if dates else None
                status = 'repealed' if GONE.match(heading) or GONE.match(rule) or not rule else 'live'
                yield Section(number=number, heading=heading, text=rule, url=SITE + row['file'], title=chapter, title_name=title_name,
                              history=history, status=status, act='', enacted=enacted)


ADAPTER = Idaho()
