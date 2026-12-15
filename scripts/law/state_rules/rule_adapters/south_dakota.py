"""South Dakota: the Administrative Rules of South Dakota, read from the Legislature's rules service (sdlegislature.gov/api/Rules),
one call per chapter, listed in the Legislature's rules sitemap (sdlegislature.gov/Rules.xml, which robots.txt names). Each
chapter's answer holds the chapter's table of contents and every rule's text, some in the older Word HTML and some in newer Open XML
HTML; each article's answer gives its name, and the service's list of articles (sdlegislature.gov/api/Rules) its agency."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://sdlegislature.gov'
API = SITE + '/api/Rules/'
PAGE = SITE + '/Rules/Administrative/'


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


NUMBER = re.compile(r'^(\d+\s?:\s?\d+(?:\.\d+)?\s?:\s?\d+(?:\.\d+)?\s?:\s?[0-9A-Z]+(?:\s?\.\s?\d+)*[A-Z]?)\s?\.?(?=\s|$)')
SOURCE = re.compile(r'(?:^|\s)(?:Source|Soure|ource)\s*:')
GONE = re.compile(r'^\[?(?:Repealed|Transferred|Reserved|Superseded|Expired|Omitted|Renumbered|Obsolete)\b', re.I)
REGISTER = re.compile(r'(\d+) SDR (\d+)(?:,\s*effective\s+([A-Z][a-z]+)\s+(\d{1,2}),\s*(\d{4}))?')
MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
SMALL = {'a', 'an', 'and', 'as', 'at', 'by', 'for', 'from', 'in', 'into', 'of', 'on', 'or', 'the', 'to', 'with'}


def strip(number: str) -> str:
    """The number as the code prints it: the service pads the title to two digits ("01:15:02"), the code does not ("1:15:02")."""
    return re.sub(r'^0(?=\d)', '', number)


def pad(number: str) -> str:
    return re.sub(r'^(\d)(?=:)', r'0\1', number)


def cap(name: str) -> str:
    words = name.strip().lower().split()
    return ' '.join(w if i and w in SMALL else w[:1].upper() + w[1:] for i, w in enumerate(words))


def lines_of(doc: str) -> list[str]:
    """A rule document's text, one line for each paragraph, table row or line break of its body."""
    body = doc.split('<body', 1)[-1].split('>', 1)[-1]
    body = re.sub(r'\s+', ' ', re.sub(r'<style.*?</style>|<head.*?</head>', ' ', body, flags=re.S))
    body = re.sub(r'(?i)</p>|</tr>|<br\s*/?>|</h\d>|</li>', '\n', body)
    body = re.sub(r'(?i)</td>', ' ', body)
    lines = [clean(html.unescape(re.sub(r'<[^>]+>', ' ', line)).replace('\xa0', ' ')) for line in body.split('\n')]
    return [line for line in lines if line]


class SouthDakota(Rules):
    STATE = 'SD'
    NAME = 'South Dakota'
    CODE_NAME = 'Administrative Rules of South Dakota'
    CODE_SHORT = 'S.D. Admin. R.'
    AUTHOR = 'South Dakota Legislature'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'administrative-rules-of-south-dakota'
    SOURCE_NOTE = "Text read from the South Dakota Legislature's administrative rules service for the rule's chapter (sdlegislature.gov/Rules) on Dec. 15, 2026."
    NATION_NAMES = ('Oglala', 'Lakota', 'Nakota', 'Sioux', 'Rosebud', 'Pine Ridge', 'Cheyenne River', 'Standing Rock', 'Crow Creek',
                    'Lower Brule', 'Ihanktonwan', 'Sisseton', 'Wahpeton', 'Flandreau Santee', 'Santee', 'Sicangu', 'Oceti Sakowin')
    PLACE_NAMES = ('Sioux Falls', 'Big Sioux', 'Sioux City', 'Little Sioux', 'Sioux Valley', 'Sioux Empire', 'Pine Ridge Road')
    WORKERS = 5

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        listing = raw / 'contents.json'
        if not listing.exists():
            index = self.get(SITE + '/Rules.xml').decode('utf-8', 'replace')
            numbers = []
            for sitemap in re.findall(r'<loc>([^<]+)</loc>', index):
                if 'Archived' in sitemap:
                    continue
                numbers += [loc.rsplit('/', 1)[1] for loc in re.findall(r'<loc>([^<]+)</loc>', self.get(sitemap).decode('utf-8', 'replace'))]
            numbers = list(dict.fromkeys(numbers))
            contents = {'titles': [n for n in numbers if ':' not in n], 'articles': [n for n in numbers if n.count(':') == 1],
                        'chapters': [n for n in numbers if n.count(':') == 2], 'rules': [n for n in numbers if n.count(':') == 3]}
            listing.write_text(json.dumps(contents))
            print('SD: ' + ', '.join(f'{len(v)} {k}' for k, v in contents.items()))
        contents = json.loads(listing.read_text())
        if not (raw / 'articles.json').exists():
            (raw / 'articles.json').write_bytes(self.get(API.rstrip('/')))
        pairs = [(API + n, raw / kind / f"{n.replace(':', '-')}.json") for kind in ('articles', 'chapters') for n in contents[kind]]
        failed = self.download_all(pairs)
        print(f'SD: {len(pairs)} articles and chapters, {len(failed)} failed', *failed[:10])


    def parse(self, raw: Path) -> Iterator[Section]:
        contents = json.loads((raw / 'contents.json').read_text())
        agencies = {row['RuleNumber']: (row.get('Agency') or '').strip() for row in json.loads((raw / 'articles.json').read_text())}
        names = {}
        for kind in ('articles', 'chapters'):
            for number in contents[kind]:
                path = raw / kind / f"{number.replace(':', '-')}.json"
                if path.exists():
                    names[number] = (json.loads(path.read_text()).get('Catchline') or '').strip()
        by_chapter: dict[str, list[str]] = {}
        for rule in contents['rules']:
            by_chapter.setdefault(rule.rsplit(':', 1)[0], []).append(rule)
        seen, unnumbered = set(), []
        for chapter in contents['chapters']:
            path = raw / 'chapters' / f"{chapter.replace(':', '-')}.json"
            if not path.exists():
                raise SystemExit(f'SD chapter {chapter} was not downloaded: run fetch again')
            answer = json.loads(path.read_text())
            article = chapter.rsplit(':', 1)[0]
            agency = agencies.get(article, '')
            title_name = (f'Title {int(chapter.split(":")[0])}' + (f': {cap(agency)}' if agency else '')
                          + f' / Article {strip(article)}: {cap(names.get(article, ""))} / Chapter {strip(chapter)}: {cap(answer.get("Catchline") or "")}')
            docs = (answer.get('Html') or '').split('<div><html')[1:]
            catchlines = {}
            for doc in docs:
                for number, line in re.findall(r'Rule=(\d+:\d+:\d+:[0-9.]+[A-Z]?)"[^>]*>.*?</a>(.*?)</p>', doc, re.S):
                    catchlines.setdefault(strip(number), text_of(line))
            # The rule documents follow the chapter's contents. When there are as many as the sitemap lists for the chapter, each takes
            # the sitemap's number, which the rule's page uses (the printed number has a few slips: 5:01:03:03 prints as "5:01:03:02",
            # and appendices print none); otherwise (a chapter's answer that also holds its decimal chapters, 12:41:05 and 12:41:05.01)
            # each takes its printed number.
            rules = [lines for lines in map(lines_of, docs) if lines and not re.match(r'CHAPTER\b', lines[0], re.I)]
            listed = by_chapter.get(chapter, [])
            paired = len(rules) == len(listed)
            for index, lines in enumerate(rules):
                head = NUMBER.match(lines[0])
                if paired:
                    number = strip(listed[index])
                elif head:
                    number = strip(re.sub(r'\s', '', head.group(1)))
                else:
                    unnumbered.append(f'{chapter}: {lines[0][:60]}')
                    continue
                if number in seen:
                    continue
                seen.add(number)
                if not head:  # an appendix: "APPENDIX A", "SEE: § 20:06:08:42(1)", then its source note and the form
                    label = next((line for line in lines[:8] if re.match(r'APPENDIX\b', line, re.I)), '')
                    catchlines.setdefault(number, cap(label) if label else '')
                    head = re.match('', lines[0])
                rest = ' '.join([lines[0][head.end():]] + lines[1:])
                notes = SOURCE.search(rest)
                body = rest[:notes.start()].strip() if notes else rest.strip()
                history = ''
                if notes:
                    after = rest[notes.end():]
                    end = re.search(r'\s(?:General Authority|Law Implemented|Cross-?\s?References?|References?|Notes?|Declaratory Rulings?|'
                                    r'Examples?|(?:Code )?Commission Note|Collateral References?|Editor.s Note|Printing note|Court Decisions|'
                                    r'Revenue Ruling)\s*:', after)
                    history = after[:end.start() if end else len(after)].strip()
                # A run of repealed rules is listed once in the contents ("67:14:31:27 to 67:14:31:31 Repealed"): keep the word only.
                heading = re.sub(r'^(?:to|and|through)\s+[0-9:.]+,?\s*(?:inclusive,?\s*)?', '', catchlines.get(number, '')).rstrip('.').strip()
                bare = re.sub(r'\W', '', heading).lower()
                if heading and re.sub(r'\W', '', body).lower().startswith(bare):
                    # Take the catchline off by its letters, since spacing and dashes differ between the contents and the text.
                    count, cut = 0, 0
                    for cut, char in enumerate(body):
                        if count == len(bare):
                            break
                        if re.match(r'\w', char):
                            count += 1
                    else:
                        cut = len(body)
                    body = body[cut:].lstrip(' .').strip()
                elif not heading:
                    split = re.match(r'(.{1,200}?\.)\s+(?=[A-Z(])', body)
                    if split:
                        heading, body = split.group(1).rstrip('.').strip(), body[split.end():].strip()
                status = 'live'
                if (GONE.match(heading) or GONE.match(body) and len(body) < 300 or not body
                        or len(body) < 300 and re.search(r'(?:\((?:[Rr]epealed|[Tt]ransferred)\b[^)]*\)|(?:^|\.\s)(?:Repealed|Transferred)\b[^.]*)\.?$', body)):
                    status = 'repealed'
                first = REGISTER.search(history)
                act, enacted = '', None
                if first:
                    act = f'{first.group(1)} SDR {first.group(2)}'
                    if first.group(3) and first.group(3).lower() in MONTHS:
                        enacted = [int(first.group(5)), MONTHS.index(first.group(3).lower()) + 1, int(first.group(4))]
                yield Section(number=number, heading=heading, text=body, url=PAGE + pad(number), title=strip(chapter), title_name=title_name,
                              history=history, status=status, act=act, enacted=enacted)
        if unnumbered:
            print(f'SD: {len(unnumbered)} unnumbered documents skipped:', *unnumbered[:10], sep='\n  ')


ADAPTER = SouthDakota()
