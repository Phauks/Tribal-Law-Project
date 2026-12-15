"""Oregon: the Oregon Administrative Rules, read from the Secretary of State's Oregon Administrative Rules Database
(secure.sos.state.or.us/oard). The chapter list on its search page gives each chapter's page, which lists the chapter's divisions
and rules; each division's page prints the whole text of every rule in force in it, with its authority lines and history. Records
link to the rule's own page (viewSingleRule.action?ruleVrsnRsn=<id>). The host has no robots.txt (the address redirects to
sos.oregon.gov, whose robots.txt closes only SharePoint system folders) and its pages state no terms of use."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://secure.sos.state.or.us/oard/'
RULE_PAGE = SITE + 'viewSingleRule.action?ruleVrsnRsn={}'
SESSION_ID = re.compile(r';JSESSIONID_OARD=[^?\'"]*')
# The filing at the end of a history line: "PEBB 1-1999, f. 12-8-99, cert. ef. 1-1-00", "PEBB 1-2025, amend filed 10/06/2025, ...".
OLD_FILING = re.compile(r'^(.*?), f\.(?: &(?:amp;)?)? (?:& )?(?:cert\. )?(?:ef\. )?(\d{1,2})-(\d{1,2})-(\d{2,4})')
NEW_FILING = re.compile(r'^(.*?), [\w ]*?filed (\d{1,2})/(\d{1,2})/(\d{4})')


def text_of(fragment: str) -> str:
    fragment = re.sub(r'<br\s*/?>|</?p>|</?div[^>]*>|</t[dh]>|</tr>|</li>', ' ', fragment, flags=re.I)
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def filing(line: str) -> tuple[str, list[int] | None]:
    """A history line's rule-making order and the date it was filed."""
    line = re.sub(r'^History:\s*', '', line)
    match = NEW_FILING.match(line)
    if match:
        return match.group(1).strip(), [int(match.group(4)), int(match.group(2)), int(match.group(3))]
    head = re.split(r'[,.]\s', line, maxsplit=1)[0].strip()
    match = OLD_FILING.match(line) or re.search(r'\b(\d{1,2})-(\d{1,2})-(\d{2,4})\b', line)
    if match:
        found = match.groups()[-3:]
        year = int(found[2])
        if year < 100:
            year += 1900 if year > 30 else 2000
        return (match.group(1).strip() if match.re is OLD_FILING else head), [year, int(found[0]), int(found[1])]
    return head, None


class Oregon(Rules):
    STATE = 'OR'
    NAME = 'Oregon'
    CODE_NAME = 'Oregon Administrative Rules'
    CODE_SHORT = 'Or. Admin. R.'
    AUTHOR = 'Oregon Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'oregon-administrative-rules'
    SOURCE_NOTE = ("Text read from the Oregon Secretary of State's Oregon Administrative Rules Database (secure.sos.state.or.us/oard), "
                   "the page of the rule's division, on Dec. 15, 2026.")
    NATION_NAMES = ('Warm Springs', 'Umatilla', 'Siletz', 'Grand Ronde', 'Klamath Tribes', 'Coquille', 'Burns Paiute', 'Paiute',
                    'Cow Creek', 'Umpqua', 'Coos', 'Lower Umpqua', 'Siuslaw', 'Cayuse', 'Walla Walla')
    PLACE_NAMES = ('Klamath County', 'Klamath Falls', 'Umatilla County', 'Coos County', 'Coos Bay', 'Douglas County', 'Siuslaw River',
                   'Umpqua River', 'city of Umatilla', 'Walla Walla, Washington', 'Siletz River', 'Klamath River', 'Coquille River',
                   'city of Coquille', 'Warm Springs Avenue')
    WORKERS = 4

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'chapters.json'
        if not listing.exists():
            page = self.get(SITE + 'ruleSearch.action').decode('utf-8', 'replace')
            select = re.search(r'<select name="selectedChapter".*?</select>', page, re.S).group(0)
            chapters = {name.split(' - ')[0].strip(): value for value, name in re.findall(r'<option value="(\d+)"[^>]*>([^<]*)', select)}
            listing.write_text(json.dumps(chapters))
        chapters = json.loads(listing.read_text())
        failed = self.download_all((f'{SITE}displayChapterRules.action?selectedChapter={value}', raw / 'chapters' / f'{chapter}.html')
                                   for chapter, value in chapters.items())
        divisions = []
        for chapter in chapters:
            path = raw / 'chapters' / f'{chapter}.html'
            if path.exists():
                divisions += list(dict.fromkeys(re.findall(r'selectedDivision=(\d+)', path.read_text(errors='replace'))))
        failed += self.download_all((f'{SITE}displayDivisionRules.action?selectedDivision={division}', raw / 'divisions' / f'{division}.html')
                                    for division in divisions)
        print(f'OR: {len(chapters)} chapters, {len(divisions)} divisions, {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        chapters = json.loads((raw / 'chapters.json').read_text())
        seen = set()
        for chapter in sorted(chapters, key=lambda name: [int(part) if part.isdigit() else part for part in re.findall(r'\d+|\D+', name)]):
            page = SESSION_ID.sub('', (raw / 'chapters' / f'{chapter}.html').read_text(errors='replace'))
            for division in dict.fromkeys(re.findall(r'selectedDivision=(\d+)', page)):
                path = raw / 'divisions' / f'{division}.html'
                if not path.exists():
                    raise SystemExit(f'OR division {division} (chapter {chapter}) was not downloaded: run fetch again')
                yield from self.division(SESSION_ID.sub('', path.read_text(errors='replace')), chapter, seen)

    def division(self, page: str, chapter: str, seen: set) -> Iterator[Section]:
        agency = re.search(r'<h1>(.*?)</h1>', page, re.S)
        board = re.search(r'<h2>(.*?)</h2>', page, re.S)
        division = re.search(r'<h3>(.*?)</h3>', page, re.S)
        names = [text_of(part.group(1)) for part in (agency, board, division) if part]
        title_name = ' / '.join(name for name in names if name)
        for block in page.split("<div class='rule_div'>")[1:]:
            block = block.split('<div class="sos-footer-wrapper">')[0]
            head = re.search(r"<strong><a href='[^']*ruleVrsnRsn=(\d+)'>([^<]+)</a></strong>\s*"
                             r"((?:&nbsp;\s*<strong><span class=\"[^\"]*\">.*?</span></strong>\s*)*)"
                             r"(?:<br>\s*<strong>(.*?)</strong>)?\s*</p>", block, re.S)
            if not head:
                raise SystemExit(f'OR: a rule in chapter {chapter} has no number: {text_of(block)[:120]}')
            rsn, number, heading = head.group(1), text_of(head.group(2)), text_of(head.group(4) or '')
            # A notice printed beside the number: "Temporary rule language in effect until 06/01/2027.", a suspension.
            notice = text_of(head.group(3) or '')
            rest = block[head.end():]
            notes_at = re.search(r'<b>(?:Statutory/Other Authority|Statutes/Other Implemented|History):</b>', rest)
            body = rest[:notes_at.start()] if notes_at else rest
            notes = rest[notes_at.start():] if notes_at else ''
            # Editor's notes ("[ED. NOTE: ...]") and the publisher's links to tables are left out of the text.
            body = re.sub(r'\[\s*(?:ED\.? NOTE|Publications?(?:\s*\[\d+\](?:\s*(?:&amp;|&|and|,)\s*\[\d+\])*)?\s*)\s*:.*?(?:\]|$)', ' ', body, flags=re.S | re.I)
            text = text_of(body)
            authority = re.search(r'<b>Statutory/Other Authority:</b>(.*?)<br>', notes, re.S)
            implemented = re.search(r'<b>Statutes/Other Implemented:</b>(.*?)<br>', notes, re.S)
            history_part = notes.split('<b>History:</b>', 1)[1] if '<b>History:</b>' in notes else ''
            lines = [text_of(line) for line in re.split(r'<br\s*/?>', history_part)]
            lines = [line for line in lines if line]
            history = []
            if authority:
                history.append(f'Statutory/Other Authority: {text_of(authority.group(1))}')
            if implemented:
                history.append(f'Statutes/Other Implemented: {text_of(implemented.group(1))}')
            if lines:
                history.append('History: ' + '; '.join(lines))
            act, enacted = filing(lines[-1]) if lines else ('', None)
            if number in seen:
                continue
            seen.add(number)
            status = 'live'
            if not text or re.match(r'^\[?(?:Repealed|Renumbered|Reserved|Expired|Suspended|Transferred)\b', text, re.I) or \
                    re.fullmatch(r'\[?(?:Repealed|Renumbered|Reserved|Expired|Suspended|Transferred)\.?\]?', heading, re.I):
                status = 'repealed'
            extra = {'division': number.split('-')[1] if number.count('-') >= 2 else ''}
            if notice:
                extra['notice'] = notice
            yield Section(number=number, heading=heading.rstrip('.'), text=text, url=RULE_PAGE.format(rsn), title=chapter,
                          title_name=title_name, history='; '.join(history), status=status, act=act, enacted=enacted,
                          extra=extra)


ADAPTER = Oregon()
