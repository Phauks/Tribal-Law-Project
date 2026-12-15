"""Wyoming: the Wyoming Administrative Rules, read from the Secretary of State's rules system (rules.wyo.gov), which has no robots.txt
and no terms of use. The site's search page reads everything from its own handler, AjaxHandler.ashx, and the adapter makes the same
calls: Search (every current rule, by agency and program), Search_GetProgramRules (a program's chapters, each with its version id,
reference number, effective date and PDF), GetRuleVersionHTML (the chapter's text, the HTML the site shows in its viewer) and
GetRuleVersionHistory (the chapter's versions). Wyoming prints no history note under a section: each section carries its chapter's
reference number and effective date. Each record links to the chapter's official PDF, the site's "Download" link. 33 chapters
(Dec. 2026) have no HTML text ("not available in an electronic format"); their PDFs are scans with no text layer, so they are listed
at parse time and not read. Sections are numbered "<agency>.<program>.<chapter> § <section>", with the Part, Article or Appendix
named when a chapter starts its numbering again ("044.0002.34 § 1 (Part 2)"), and a program's appendices ("Chapter 0") by letter."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

SITE = 'https://rules.wyo.gov/'
HANDLER = SITE + 'AjaxHandler.ashx?handler='
SEARCH = {'KEYWORD': '', 'CURRENT_YN': 'Y', 'PROPOSED_YN': 'N', 'EMERGENCY_YN': 'N', 'SUPERCEDED_YN': 'N', 'REPEALED_YN': 'N',
          'EXPIRED_YN': 'N', 'CHAPTER_NUM': '', 'REF_NUM': '', 'MODE': '4', 'DATE_START': '', 'DATE_END': ''}
SECTION = re.compile(r'^Sections?\s+(\d+)([A-Za-z]?(?:\.\d+)*(?:\([0-9a-z]+\))*(?:\s*(?:-|–|through|to|and)\s*\d+[A-Za-z]?)?)\s*([.:–—]|-(?!\s*\d))\s*(.*)$')
DIVISION = re.compile(r'^(PART|Part|ARTICLE|Article|SUBPART|Subpart|APPENDIX|Appendix)\s+([0-9]{1,3}|[A-Z]{1,2}|[IVX]{1,5})\b')
CONTENTS_LINE = re.compile(r'\s\d+-\d+\s*$')  # "Section 1. Authority. 30-1": a line of a chapter's own table of contents
DATE = re.compile(r'(\d{2})/(\d{2})/(\d{4})')


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def lines_of(page: str) -> list[str]:
    """The chapter's paragraphs, one a line. Word's spans split words ("con</span><span>struction"), so inline tags go without a space."""
    body = re.sub(r'<!--.*?-->|<script.*?</script>|<style.*?</style>', ' ', page, flags=re.S)
    body = re.sub(r'\s+', ' ', body)
    body = re.sub(r'(?i)</?(?:p|div|tr|li|h\d|br|table|td|th)\b[^>]*>', '\n', body)
    body = html.unescape(re.sub(r'<[^>]+>', '', body)).replace('\xa0', ' ')
    return [line for line in (clean(line) for line in body.split('\n')) if line]


def pdf_lines(path: Path) -> list[str]:
    """The text of a chapter's PDF after the Secretary of State's cover page; empty when the pages are scans with no text."""
    text = subprocess.run(['pdftotext', '-f', '2', '-enc', 'UTF-8', str(path), '-'], capture_output=True).stdout.decode('utf-8', 'replace')
    return [line for line in (clean(line.replace('\xa0', ' ')) for line in text.splitlines()) if line]


class Wyoming(Rules):
    STATE = 'WY'
    NAME = 'Wyoming'
    CODE_NAME = 'Wyoming Administrative Rules'
    CODE_SHORT = 'Wyo. Code R.'
    AUTHOR = 'Wyoming Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'wyoming-administrative-rules'
    SOURCE_NOTE = "Text read from the Wyoming Secretary of State's administrative rules system (rules.wyo.gov) on Dec. 15, 2026."
    WORKERS = 4
    NATION_NAMES = ('Shoshone', 'Arapaho', 'Eastern Shoshone', 'Northern Arapaho', 'Wind River', 'Crow Tribe', 'Sioux', 'Cheyenne Tribe',
                    'Northern Cheyenne')
    PLACE_NAMES = ('Shoshone National Forest', 'Shoshone River', 'Shoshone Canyon', 'Shoshone Lake', 'town of Shoshoni', 'Shoshoni',
                   'Wind River Range', 'Wind River Canyon', 'Wind River Mountains', 'Wind River Basin', 'Arapahoe', 'Indian Paintbrush',
                   'Sioux City')

    def short_citation(self, number: str) -> str:
        """'061.0001.1 § 2' -> '061-0001-1 Wyo. Code R. § 2' (the Bluebook's form for the Code of Wyoming Rules)."""
        chapter, _, section = number.partition(' § ')
        found = re.match(r'^(\d+)\.(\d+)\.(\d+)\s*(.*)$', chapter)
        cite = f"{found.group(1)}-{found.group(2)}-{found.group(3)} Wyo. Code R." + (f' {found.group(4)}' if found.group(4) else '')
        return f'{cite} § {section}' if section else cite

    @staticmethod
    def post(handler: str, fields: dict, tries: int = 5) -> str:
        data = urllib.parse.urlencode(fields).encode()
        for attempt in range(tries):
            try:
                request = urllib.request.Request(HANDLER + handler, data=data, headers={'User-Agent': USER_AGENT})
                return urllib.request.urlopen(request, timeout=120).read().decode('utf-8', 'replace')
            except urllib.error.HTTPError as error:
                if error.code in (401, 403, 404, 410) or attempt == tries - 1:
                    raise
            except Exception:
                if attempt == tries - 1:
                    raise
            time.sleep((2, 4, 8, 16, 60)[attempt])
        raise RuntimeError('unreachable')

    def program_rules(self, program: dict) -> list[dict]:
        page = self.post('Search_GetProgramRules', {'PROGRAM_ID': program['id'], **SEARCH})
        rules = []
        for block in re.split(r'(?=<a [^>]*class="search-rule-link")', page)[1:]:
            link = re.match(r'<a [^>]*data-whatever="(\d+)"[^>]*>(.*?)</a>', block, re.S)
            reference = re.search(r'Reference Number:</strong>\s*([^<]+)<', block)
            effective = re.search(r'Effective Date:</strong>\s*([^<]+)<', block)
            pdf = re.search(r'href="(DownloadFile\.aspx\?[^"]+)"', block)
            rules.append({'id': link.group(1), 'chapter': text_of(link.group(2)), 'reference': clean(reference.group(1)) if reference else '',
                          'effective': clean(effective.group(1)) if effective else '',
                          'pdf': SITE + html.unescape(pdf.group(1)) if pdf else '', 'agency': program['agency'],
                          'program': program['program'], 'program_id': program['id']})
        return rules

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            page = self.post('Search', {**SEARCH, 'PROGRAM_ID': '0', 'AGENCY_ID': '0'})
            programs = []
            for agency in page.split('<div class="agency_container">')[1:]:
                agency_name = text_of(re.search(r'<span class="agency_name">(.*?)</span>', agency, re.S).group(1))
                for found in re.finditer(r'<span class="program_name">(.*?)</span>.*?<span class="program_id hidden">(\d+)</span>', agency, re.S):
                    programs.append({'agency': agency_name, 'program': text_of(found.group(1)), 'id': found.group(2)})
            listed = sum(int(count.replace(',', '')) for count in re.findall(r'<span class="agency_count">([\d,]+)</span>', page))
            rules = []
            with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
                for found in pool.map(self.program_rules, programs):
                    rules += found
            print(f'WY: {len(programs)} programs, {len(rules)} chapters (the search counts {listed})', flush=True)
            listing.write_text(json.dumps({'programs': programs, 'rules': rules, 'listed': listed}, indent=1))
        rules = json.loads(listing.read_text())['rules']
        todo = [(kind, rule['id']) for rule in rules for kind in ('text', 'history')
                if not (raw / kind / f"{rule['id']}.html").exists()]
        failed = []

        def one(job):
            kind, rule_id = job
            try:
                page = self.post('GetRuleVersionHTML' if kind == 'text' else 'GetRuleVersionHistory', {'RULE_VERSION_ID': rule_id})
            except Exception:
                return f'{kind} {rule_id}'
            path = raw / kind / f'{rule_id}.html'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(page)
            return None

        with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
            for done, result in enumerate(pool.map(one, todo), 1):
                if result:
                    failed.append(result)
                if done % 200 == 0:
                    print(f'  {done} of {len(todo)} downloaded', flush=True)
        paper = [rule for rule in rules if (raw / 'text' / f"{rule['id']}.html").exists() and 'is not available in an electronic format'
                 in re.sub(r'(?:&nbsp;|\s)+', ' ', (raw / 'text' / f"{rule['id']}.html").read_text())]
        failed += self.download_all((rule['pdf'], raw / 'pdf' / f"{rule['id']}.pdf") for rule in paper if rule['pdf'])
        print(f'WY: {len(rules)} chapters ({len(paper)} with no HTML text, whose PDFs were read); {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        rules = json.loads((raw / 'contents.json').read_text())['rules']

        def order(rule):
            parts = rule['reference'].split('.')
            return [(int(p) if p.isdigit() else 0, p) for p in parts[:3]] + [rule['id']]

        unavailable = []
        for rule in sorted(rules, key=order):
            page = (raw / 'text' / f"{rule['id']}.html").read_text()
            body = re.search(r'<div class="modal-body-mobile">(.*?)(?:<!-- FOOTER -->|$)', page, re.S)
            lines = lines_of(body.group(1) if body else page)
            lines = lines[:next((i for i, line in enumerate(lines) if line.startswith('For questions regarding the content')), len(lines))]
            if any('is not available in an electronic format' in line for line in lines[:3]):
                pdf = raw / 'pdf' / f"{rule['id']}.pdf"
                lines = pdf_lines(pdf) if pdf.exists() else []
                if not lines:  # the Secretary of State holds the chapter on paper only
                    unavailable.append(rule['reference'])
                    continue
            chapter = '.'.join(rule['reference'].split('.')[:3])
            if chapter.endswith('.0'):  # a program's appendices are all "Chapter 0": name each by its letter
                appendix = re.search(r'Appendix\s+([0-9A-Z]+)\b', rule['chapter'])
                chapter += f' App. {appendix.group(1)}' if appendix else f" ({rule['reference']})"
            effective = DATE.search(rule['effective'])
            history_page = raw / 'history' / f"{rule['id']}.html"
            first = None
            if history_page.exists():
                versions = re.findall(r'Effective Date:\s*(\d{2}/\d{2}/\d{4})\s*to[^<]*<[^R]*?Rule Type:\s*(?:</[^>]+>\s*)?([^<]+)<',
                                      history_page.read_text())
                adopted = [DATE.match(date) for date, kind in versions if 'Emergency' not in kind]
                if adopted:
                    first = min(adopted, key=lambda m: (m.group(3), m.group(1), m.group(2)))
            history = f"Effective {rule['effective']}; Reference Number {rule['reference']}"
            name = f"{rule['agency']}; {rule['program']}; {rule['chapter']}"
            enacted = [int(first.group(3)), int(first.group(1)), int(first.group(2))] if first else (
                [int(effective.group(3)), int(effective.group(1)), int(effective.group(2))] if effective else None)
            # A section opens with "Section 7. Heading." Numbers rise within a chapter; a line whose number does not rise is text
            # (a land description's "Section 16: All"), unless a Part, Article or Appendix heading has just begun a new run, which
            # the number then names ("1 (Part 2)"). A table of contents printed before the sections is dropped.
            sections, current, division, last, contents = [], None, '', 0, False
            for line in lines:
                if not sections and re.match(r'^TABLE OF CONTENTS', line, re.I):
                    contents = True
                found = SECTION.match(line)
                heading_line = DIVISION.match(line)
                if heading_line and not found:
                    division = f'{heading_line.group(1).title()} {heading_line.group(2)}'
                    last = 0
                if found and not CONTENTS_LINE.search(line):
                    value = int(found.group(1))
                    if value <= last and not division and (contents or all(len(' '.join(entry['body'])) < 40 for entry in sections)):
                        sections, last, contents = [], 0, False  # what came before was the chapter's table of contents
                    rises = value > last and (found.group(3) != ':' or value == last + 1 and not re.match(r'(?:All|[NSEW]{1,2}\d?/\d|[NSEW]{1,2}\b)', found.group(4)))
                    # (a land description's "Section 16: All", "Section 21: E1/2" is text)
                    if rises or (value == last and found.group(2) and current and current['suffix'] != found.group(2)):
                        last = value
                        number = found.group(1) + found.group(2).replace(' ', '')
                        current = {'number': f'{number} ({division})' if division else number, 'first': found.group(4), 'body': [],
                                   'suffix': found.group(2)}
                        sections.append(current)
                        continue
                if current is not None:
                    current['body'].append(line)
            if not sections:  # a chapter printed without sections (a table, a fee schedule): read whole
                sections = [{'number': '', 'first': '', 'body': lines[2:] if len(lines) > 2 else lines}]
            seen = set()
            for entry in sections:
                number = f"{chapter} § {entry['number']}" if entry['number'] else chapter
                while number in seen:
                    number += "'"
                seen.add(number)
                first_line = re.sub(r'^[.:]\s*', '', entry['first'])
                heading, rest = first_line, ''
                stop = re.search(r'(?<!\b[A-Z])(?<!\bW\.S)(?<!\bNo)[.:](?=\s|$|[A-Z])', first_line)
                if stop:
                    heading, rest = first_line[:stop.start()].strip(), first_line[stop.end():].strip()
                if len(heading.split()) > 20:  # a section with no catchline, whose first sentence is its text
                    heading, rest = '', first_line
                text = clean(' '.join(([rest] if rest else []) + entry['body']))
                if not text and len(heading) > 60 and not re.search(r'reserved|deleted|repealed', heading, re.I):
                    heading, text = '', first_line  # a one-sentence section with no catchline
                if not entry['number']:
                    heading = rule['chapter']
                status = 'live'
                if re.match(r'^\[?(?:Reserved|Repealed|Expired)\b', heading, re.I) and len(text) < 200 or not text and not heading:
                    status = 'repealed'
                if not text and re.search(r'\b(?:Reserved|Repealed|Deleted)\b', heading or first_line, re.I):
                    status = 'repealed'
                yield Section(number=number, heading=heading, text=text, url=rule['pdf'], title=chapter, title_name=name,
                              history=history, status=status, act=rule['reference'], enacted=enacted)
        if unavailable:
            print(f'WY: {len(unavailable)} chapters are not in electronic form (no text in the HTML or the PDF):', *unavailable)


ADAPTER = Wyoming()
