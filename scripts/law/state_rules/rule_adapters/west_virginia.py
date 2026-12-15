"""West Virginia: the Code of State Rules, read from the Secretary of State's Administrative Law pages (apps.sos.wv.gov/adlaw/csr).
The search page lists every agency; each agency's page (rule.aspx?agency=<name>) lists every version of every rule it has filed,
by title and series ("1-01"), with its status (Active, Historical, In Progress); each version's page (ruleview.aspx?document=<n>)
lists its documents, of which the "Final File" is the rule as filed and in force, in Word and PDF. The Word file is read (the PDFs of
older rules are often scans with no text; a rule with no Word file is read from its PDF when that has text). Only the Active
version of each series is read. robots.txt closes only the Senate confirmations, service-of-process, email, template,
universal-access and business-PDF paths.

A rule (a series) is read whole, as the code numbers it: title and series ("1-1", cited "W. Va. Code R. § 1-1"), its sections
("§1-1-1. General.") being parts of it. The first section of every rule states its scope, authority, filing date and effective date
("1.3. Filing Date. -- March 29, 2024"); those are the rule's own text, and the version's dates on the Secretary's page are its
history. An Active rule whose final file has no text (a scanned PDF and no Word file) is kept with status 'unreadable', so the
count shows it, and is not read."""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
import urllib.parse
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://apps.sos.wv.gov/adlaw/csr/'
MONTHS = {m: i for i, m in enumerate(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
                                      'October', 'November', 'December'), 1)}


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def series_order(number: str) -> list:
    return [(int(part), '') for part in re.findall(r'\d+', number)] + [(0, number)]


class WestVirginia(Rules):
    STATE = 'WV'
    NAME = 'West Virginia'
    CODE_NAME = 'West Virginia Code of State Rules'
    CODE_SHORT = 'W. Va. Code R.'
    AUTHOR = 'West Virginia Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'west-virginia-code-of-state-rules'
    SOURCE_NOTE = ("Text read from the final filed rule (Word file) on the West Virginia Secretary of State's Code of State Rules pages "
                   '(apps.sos.wv.gov/adlaw/csr) on Dec. 15, 2026.')
    WORKERS = 4
    NATION_NAMES = ('Shawnee', 'Cherokee', 'Lenape', 'Delaware Indian', 'Delaware Nation', 'Mingo', 'Seneca', 'Tuscarora',
                    'Haudenosaunee', 'Iroquois', 'Adena', 'Monongahela culture')
    PLACE_NAMES = ('Mingo County', 'county of Mingo', 'Mingo counties', 'Mingo and', 'Seneca Rocks', 'Seneca State Forest',
                   'Seneca Trail', 'Seneca Caverns', 'Shawnee Lake', 'Shawnee Park', 'Cherokee Falls', 'Indian Creek',
                   'Indian Mills', 'Indian Run', 'Adena Mound')

    def contents(self, raw: Path) -> list[dict]:
        search = self.get(SITE).decode('utf-8', 'replace')
        select = re.search(r'<select name="ctl00\$MainContent\$ddlAgency".*?</select>', search, re.S).group(0)
        agencies = [html.unescape(value) for value in re.findall(r'<option value="([^"]+)"', select)]
        self.download_all([(SITE + 'rule.aspx?agency=' + urllib.parse.quote(agency), raw / 'agencies' / f'{index:04d}.html')
                           for index, agency in enumerate(agencies)])
        # Agencies whose names hold an apostrophe ("Fire Marshal's Office") answer 404 on the agency page: their rules are read
        # from each title and series page (rule.aspx?rule=<title-series>) that no agency page listed.
        select = re.search(r'<select name="ctl00\$MainContent\$ddlTitleSeries".*?</select>', search, re.S).group(0)
        all_series = [html.unescape(value) for value in re.findall(r'<option value="([^"]+)"', select)]
        pages = sorted((raw / 'agencies').glob('*.html'))
        listed = {series for page in pages for series in re.findall(r'rule\.aspx\?rule=([^"&]+)"', page.read_text(errors='replace'))}
        missing = [series for series in all_series if series not in listed]
        self.download_all([(SITE + 'rule.aspx?rule=' + urllib.parse.quote(series), raw / 'series' / f'{series}.html') for series in missing])
        pages += sorted((raw / 'series').glob('*.html'))
        print(f'WV: {len(agencies)} agencies, {len(all_series)} title-series, {len(missing)} read from their own pages', flush=True)
        versions, seen = [], set()
        for path in pages:
            page = path.read_text(errors='replace')
            for row in re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S):
                cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
                document = re.search(r'ruleview\.aspx\?document=(\d+)', row)
                if len(cells) < 6 or not document or document.group(1) in seen:
                    continue
                seen.add(document.group(1))
                status = re.search(r'<span[^>]*>([^<]*)</span>', cells[4])
                versions.append({'agency': text_of(cells[0]), 'series': text_of(cells[1]), 'effective': text_of(cells[2]),
                                 'name': text_of(cells[3]), 'type': text_of(re.sub(r'<span.*', '', cells[4], flags=re.S)),
                                 'status': text_of(status.group(1)) if status else '', 'authority': text_of(cells[5]),
                                 'document': document.group(1)})
        return versions

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            listing.write_text(json.dumps(self.contents(raw), indent=1))
        active = [v for v in json.loads(listing.read_text()) if v['status'] == 'Active']
        failed = self.download_all([(SITE + f"ruleview.aspx?document={v['document']}", raw / 'versions' / f"{v['document']}.html") for v in active])
        files = []
        for version in active:
            path = raw / 'versions' / f"{version['document']}.html"
            if not path.exists():
                continue
            final = self.final_file(path.read_text(errors='replace'))
            if final:
                doc_id, has_word = final
                if has_word:
                    files.append((SITE + f'readfile.aspx?DocId={doc_id}&Format=WORD&KeyWord=', raw / 'word' / f'{doc_id}.doc'))
                else:
                    files.append((SITE + f'readfile.aspx?DocId={doc_id}&Format=PDF', raw / 'pdf' / f'{doc_id}.pdf'))
        failed += self.download_all(files)
        self.convert(raw)
        print(f'WV: {len(active)} active rules, {len(files)} files; {len(failed)} failed', *failed[:10])

    @staticmethod
    def final_file(page: str) -> tuple[str, bool] | None:
        """The DocId of the version's Final File (else its last document with a Word file), and whether it has a Word file."""
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S)
        documents = []
        for row in rows:
            ids = re.findall(r'readfile\.aspx\?DocId=(\d+)&(?:amp;)?Format=(PDF|WORD)', row)
            if ids:
                documents.append((text_of(row), ids[0][0], any(kind == 'WORD' for _, kind in ids)))
        for words, doc_id, word in documents:
            if 'Final File' in words:
                return doc_id, word
        return None

    @staticmethod
    def convert(raw: Path) -> None:
        """Word files to text (LibreOffice, many at a time)."""
        todo = [p for p in sorted((raw / 'word').glob('*.doc')) if not p.with_suffix('.txt').exists()]
        for start in range(0, len(todo), 100):
            batch = todo[start:start + 100]
            with tempfile.TemporaryDirectory() as profile:
                subprocess.run(['soffice', f'-env:UserInstallation=file://{profile}', '--headless', '--convert-to', 'txt:Text (encoded):UTF8',
                                '--outdir', str(raw / 'word'), *map(str, batch)], capture_output=True, timeout=3600)
            print(f'  {min(start + 100, len(todo))} of {len(todo)} Word files converted', flush=True)

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} § {number}'

    def parse(self, raw: Path) -> Iterator[Section]:
        versions = json.loads((raw / 'contents.json').read_text())
        active = [v for v in versions if v['status'] == 'Active']
        by_series: dict[str, list] = {}
        for version in versions:
            by_series.setdefault(version['series'], []).append(version)
        seen, unread = set(), []
        for version in sorted(active, key=lambda v: series_order(v['series'])):
            title, series = (version['series'].split('-') + [''])[:2]
            # "01-01" is numbered "1-1", "11-01B" "11-1B", as the rule's own sections print them ("§11-1B-1").
            number = f"{title.lstrip('0') or '0'}-{series.lstrip('0') or '0'}" if title[:1].isdigit() and series[:1].isdigit() else version['series']
            if number in seen:
                continue
            seen.add(number)
            path = raw / 'versions' / f"{version['document']}.html"
            final = self.final_file(path.read_text(errors='replace')) if path.exists() else None
            text = ''
            if final:
                word_text = raw / 'word' / f'{final[0]}.txt'
                pdf = raw / 'pdf' / f'{final[0]}.pdf'
                if word_text.exists():
                    text = word_text.read_text(errors='replace')
                elif pdf.exists():
                    text = subprocess.run(['pdftotext', '-enc', 'UTF-8', str(pdf), '-'], capture_output=True, text=True).stdout
            text = clean(text.replace('\x0c', ' ').replace('\ufeff', ''))
            # The rule's own heading lines ("TITLE 1 LEGISLATIVE RULE BOARD OF ACCOUNTANCY SERIES 1 BOARD RULES ...") come before §<n>-<n>-1.
            # (older Word files print the section sign in a symbol font, which comes out as an apostrophe or a stray character)
            first = re.search(r'(?:§|\'|\W)\s*' + re.escape(number) + r'-1\b', text)
            if first and first.start() < 1500:
                text = text[first.start():]
            if not text:
                unread.append(number)
            dated = [v for v in by_series.get(version['series'], []) if re.match(r'\d+/\d+/\d{4}$', v['effective'])]
            dates = sorted((([int(part) for part in (v['effective'].split('/')[2], v['effective'].split('/')[0], v['effective'].split('/')[1])], v)
                            for v in dated), key=lambda pair: pair[0])
            history = f"{version['type']} rule, effective {version['effective']}; authority {version['authority']}" + \
                (f"; earlier versions effective {', '.join(v['effective'] for _, v in dates if v is not version)}" if len(dates) > 1 else '')
            yield Section(number=number, heading=version['name'], text=text, url=SITE + f"ruleview.aspx?document={version['document']}",
                          title=title.lstrip('0') or title, title_name=f"Title {int(title) if title.isdigit() else title}: {version['agency']}",
                          history=history, status='live' if text else 'unreadable',
                          act=f"{number} effective {dates[0][1]['effective']}" if dates else '', enacted=dates[0][0] if dates else None,
                          extra={'document': version['document'], 'final_file': final[0] if final else ''})
        print(f'WV: {len(seen)} active rules; {len(unread)} with no readable text (no Word file, scanned PDF):', *unread[:30])


ADAPTER = WestVirginia()
