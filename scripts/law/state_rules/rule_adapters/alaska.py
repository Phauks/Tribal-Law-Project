"""Alaska: the Alaska Administrative Code, read from the Legislature's print view of each title
(akleg.gov/basis/aac.asp?media=print&secStart=<title>&secEnd=<title>.99.999), the same service the statutes adapter reads. The print
view has no history or authority lines, so no register numbers and no adoption dates. robots.txt allows /basis/ for every agent
(its Cloudflare content signal says search=yes, ai-train=no, use=reference; this sweep trains nothing)."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

BASE = 'https://www.akleg.gov/basis/aac.asp'
# A heading block: the title (h5), or a part, chapter or article (h6), each with its anchor.
HEADER = re.compile(r"<div style='text-align:center[^>]*><h([56])><b>(.*?)</b></h\1></div>", re.S)
# A rule: its anchor, then its number and catchline in bold.
RULE = re.compile(r'<a name="(\d+\.\d+\.\d+[A-Za-z0-9]*)"></a>\s*<a onclick="checkLink\([^)]*\)" href="[^"]*"><b>(.*?)</b></a></b>', re.S)
GONE = re.compile(r'^\[?(?:Repealed|Annulled|Redesignated|Relocated|Moved|Superseded|Renumbered|Reserved|Expired|Deleted|Transferred|Omitted|Recodified)\b', re.I)
# A rule whose every subsection is repealed: "(a) - (f) Repealed 12/4/76. (g) Repealed 9/22/84."
ALL_GONE = re.compile(r'(?:\([a-z0-9]+\)(?:\s*-\s*\([a-z0-9]+\))?\s*(?:Repealed|Expired|Deleted)[^()]*\s*)+')


def text_of(fragment: str) -> str:
    fragment = re.sub(r'<br\s*/?>|</p>|<p>', ' ', fragment, flags=re.I)
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


class Alaska(Rules):
    STATE = 'AK'
    NAME = 'Alaska'
    CODE_NAME = 'Alaska Administrative Code'
    CODE_SHORT = 'Alaska Admin. Code'
    AUTHOR = 'Alaska Office of the Lieutenant Governor'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'alaska-administrative-code'
    SOURCE_NOTE = ("Text read from the Alaska State Legislature's print view of the Alaska Administrative Code (akleg.gov/basis/aac.asp) "
                   "on Dec. 15, 2026.")
    NATION_NAMES = ('Tlingit', 'Haida', 'Tsimshian', 'Metlakatla', 'Annette Island', 'Athabascan', 'Athabaskan', 'Yupik', "Yup'ik", 'Inupiat',
                    'Inupiaq', 'Aleut', 'Alutiiq', 'Eyak', 'Gwich', 'Native village', 'Native corporation', 'Native corporations',
                    'regional corporation', 'village corporation', 'Alaska Native Claims Settlement', 'ANCSA', 'Eskimo')
    PLACE_NAMES = ('Haida Gwaii', 'Aleutian Islands', 'Aleutians East', 'Aleutians West', 'Aleutian Chain', 'Aleutian', 'Annette Island Reserve airport')
    WORKERS = 3

    def short_citation(self, number: str) -> str:
        """3 AAC 02.010 -> Alaska Admin. Code tit. 3, § 02.010"""
        title, rest = number.split(' AAC ')
        return f'{self.CODE_SHORT} tit. {title}, § {rest}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'titles.json'
        if not listing.exists():
            page = self.get(BASE).decode('windows-1252', 'replace')
            titles = sorted({int(title) for title in re.findall(r"loadTOC\('\s*(\d+)'\)", page)})
            listing.write_text(json.dumps(titles))
        titles = json.loads(listing.read_text())
        failed = self.download_all((f'{BASE}?media=print&secStart={title}&secEnd={title}.99.999', raw / 'titles' / f'{title:02d}.html')
                                   for title in titles)
        print(f'AK: {len(titles)} titles, {len(failed)} failed', *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for title in json.loads((raw / 'titles.json').read_text()):
            page = (raw / 'titles' / f'{title:02d}.html').read_bytes().decode('windows-1252', 'replace')
            marks = sorted([(m.start(), m.end(), 'head', m) for m in HEADER.finditer(page)] +
                           [(m.start(), m.end(), 'rule', m) for m in RULE.finditer(page)], key=lambda mark: mark[0])
            names = {'title': '', 'part': '', 'chapter': '', 'article': ''}
            for index, (start, end, kind, match) in enumerate(marks):
                if kind == 'head':
                    anchor = re.search(r'<a name="([^"]*)"', match.group(2))
                    label = text_of(match.group(2)).rstrip('.')
                    if match.group(1) == '5':
                        names = {'title': label, 'part': '', 'chapter': '', 'article': ''}
                    elif anchor and 'part' in anchor.group(1):
                        names.update(part=label, chapter='', article='')
                    elif (anchor and 'article' in anchor.group(1)) or label.startswith('Article'):
                        names['article'] = label
                    else:
                        names.update(chapter=label, article='')
                    continue
                anchor, head = match.group(1), text_of(match.group(2))
                body_end = marks[index + 1][0] if index + 1 < len(marks) else len(page)
                body = page[end:body_end]
                body = re.sub(r'(?:</?p>|<b>|</b>|\s)*$', '', body)
                text = text_of(body)
                found = re.match(r'^(\d+ AAC \d+\.\d+[A-Za-z0-9]*)\.?\s*(.*)$', head)
                if not found:
                    raise SystemExit(f'AK: cannot read the heading of {anchor}: {head[:80]}')
                printed, heading = found.group(1), found.group(2).strip().rstrip('.').strip()
                # A table of renumbered rules prints rows under anchors like "3.0.050" ("3 AAC 48.050(k) - (n) ... 3 AAC 48.055"):
                # those are not rules, and their anchor never matches the chapter and section they print. The title comes from
                # the anchor, since a heading may misprint it (22 AAC 20.023 prints "20 AAC 20.023").
                title_part, rest = anchor.split('.', 1)
                if printed.split(' AAC ')[1] != rest:
                    continue
                number = f'{title_part} AAC {rest}'
                if number in seen:
                    continue
                seen.add(number)
                status = 'live'
                if not text or GONE.match(text) or ALL_GONE.fullmatch(text) or GONE.match(heading) or re.search(r'\bwere (?:repealed|renumbered)\b', heading):
                    status = 'repealed'
                chapter = '.'.join(anchor.split('.')[:2])
                title_name = ' / '.join(f'{label}' for label in (names['title'], names['part'], names['chapter'], names['article']) if label)
                yield Section(number=number, heading=heading, text=text, url=f'{BASE}#{anchor}', title=chapter, title_name=title_name,
                              status=status)


ADAPTER = Alaska()
