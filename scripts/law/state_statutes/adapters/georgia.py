"""Georgia: the Official Code of Georgia Annotated, read from Public.Resource.Org's bulk release of it (release 73, Aug. 21, 2019).

Georgia's own free code site is published by LexisNexis, whose terms bar automated access, and its terms for the free site
forbid robots. After Georgia v. Public.Resource.Org, Inc., 590 U.S. 255 (2020), held the annotated code free of copyright,
Public.Resource.Org's releases of the whole code (law.resource.org/pub/us/code/ga/) are free to use in bulk; the newest is
release 73 of Aug. 21, 2019, so this is the code as it stood after the 2019 session, not the current code.

The release holds one OpenDocument file per title. Each section prints as its number and catchline ("1-1-1. Enactment of
Code."), then labeled parts: "Statute text", "History" and "Annotations" (the publisher's notes, cross references and case
notes). Only the number, catchline, statute text and history are kept. A section repealed or reserved has "[Repealed]" or
"[Reserved]" in its catchline and no statute text. fetch() downloads the release zip, checks its SHA-256 and unpacks the title
files; there is no address for one section, so each record links to the release's page."""
from __future__ import annotations

import hashlib
import html
import re
import zipfile
from pathlib import Path
from typing import Iterator

from adapters.base import State
from core import Section, clean

PAGE = 'https://law.resource.org/pub/us/code/ga/'
RELEASE = 'gov.ga.ocga.2019.08.21.release.73.zip'
RELEASE_SHA256 = 'c6cc46b0bf370118e32d2ce2d2977413242f35b8dc103c6452cba947eb74f332'
NUMBER = re.compile(r'^(\d+[A-Z]?-\d+[A-Z]?-\d+(?:\.\d+)?)\.\s*(.*)$')
LABELS = ('Statute text', 'History', 'Annotations')
HEADING = re.compile(r'^(TITLE|CHAPTER|ARTICLE|PART|SUBPART)\s+(\d+[A-Z]?)\s*(.*)$')
GONE = re.compile(r'\[(Repealed|Reserved|Redesignated|Renumbered|Expired)\]', re.I)
LAW = re.compile(r'Ga\.\s*L\.\s*(\d{4}),\s*(?:Ex\.\s*Sess\.,\s*)?p\.\s*(\d+)')


def paragraphs(path: Path) -> list[str]:
    xml = zipfile.ZipFile(path).read('content.xml').decode('utf-8')
    out = []
    for _, _, body in re.findall(r'<text:(p|h)\b([^>]*)>(.*?)</text:\1>', xml, re.S):
        body = re.sub(r'<text:(?:tab|line-break)/>', ' ', body)
        body = re.sub(r'<text:s(?: text:c="\d+")?/>', ' ', body)
        out.append(clean(html.unescape(re.sub(r'<[^>]+>', '', body))))
    return out


def name_case(text: str) -> str:
    small = {'and', 'or', 'of', 'the', 'to', 'in', 'for', 'on', 'by', 'a', 'an', 'at', 'with'}
    words = text.rstrip('.').lower().split()
    return ' '.join(word if i and word in small else word[:1].upper() + word[1:] for i, word in enumerate(words))


class Georgia(State):
    STATE = 'GA'
    NAME = 'Georgia'
    CODE_NAME = 'Official Code of Georgia Annotated'
    CODE_SHORT = 'Ga. Code Ann.'
    AUTHOR = 'Georgia General Assembly'
    EDITION = 2019
    RETRIEVED = '2026-12-14'
    KEY_PREFIX = 'georgia-statutes'
    SOURCE_NOTE = ("Text read on Dec. 14, 2026 from Public.Resource.Org's release 73 (Aug. 21, 2019) of the Official Code of Georgia "
                   "Annotated (law.resource.org/pub/us/code/ga/), the code as it stood after the 2019 session; the publisher's "
                   "annotations are left out.")
    NATION_NAMES = ('Cherokee', 'Creek', 'Muscogee', 'Muskogee', 'Yamacraw', 'Yuchi', 'Euchee', 'Hitchiti', 'Seminole', 'New Echota')
    PLACE_NAMES = ('Cherokee County', 'county of Cherokee', 'Cherokee counties', 'Muscogee County', 'county of Muscogee',
                   'Seminole County', 'county of Seminole', 'Creek Road', 'Cherokee Rose', 'Indian Springs', 'Indian Creek',
                   'Lake Seminole', 'Chattahoochee', 'Ocmulgee', 'Oconee', 'Etowah', 'Tallulah', 'Coweta', 'Catoosa')
    WORKERS = 1
    REFERENCE = (r'\b(?:Code )?Sections? (\d+[A-Z]?-\d+[A-Z]?-\d+(?:\.\d+)?)\b', '')

    def printed_label(self, number: str) -> str:
        return number

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} § {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        archive = raw / RELEASE
        if not archive.exists():
            archive.write_bytes(self.get(PAGE + RELEASE, timeout=900))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if digest != RELEASE_SHA256:
            raise SystemExit(f'GA: {RELEASE} has SHA-256 {digest}, expected {RELEASE_SHA256}')
        with zipfile.ZipFile(archive) as release:
            names = [name for name in release.namelist() if re.search(r'\.title\.\d+\.odt$', name)]
            for name in names:
                target = raw / 'titles' / Path(name).name
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(release.read(name))
        print(f'GA: {len(names)} title files from {RELEASE}')

    def parse(self, raw: Path) -> Iterator[Section]:
        seen: dict[str, Section] = {}
        stubs: dict[str, tuple[str, str, list]] = {}
        for path in sorted((raw / 'titles').glob('*.title.*.odt'), key=lambda p: int(re.search(r'\.title\.(\d+)\.odt$', p.name).group(1))):
            lines = paragraphs(path)
            names = {'TITLE': '', 'CHAPTER': '', 'ARTICLE': ''}
            levels: dict[str, list[str]] = {}
            order = ('TITLE', 'CHAPTER', 'ARTICLE', 'PART', 'SUBPART')
            current, state = None, 'other'

            def finish():
                if not current:
                    return
                number = current['number']
                text = clean(' '.join(current['text']))
                lines = [line for line in current['text'] if line]
                history = clean(' '.join(current['history']))
                if history.startswith('(') and history.endswith(')'):
                    history = history[1:-1].strip()
                # A section printed in two versions (before and after an amendment takes effect) leads its catchline with
                # "(Effective until ...)" or "(Effective ...)": both are kept, as one section, so both are judged.
                heading = re.sub(r'^\((?:Effective|Repealed effective)[^)]*\)\s*', '', current['heading'])
                if number in seen:
                    if text:
                        seen[number].text = clean(f'{seen[number].text} [Other version:] {text}') if seen[number].text else text
                        seen[number].lines = seen[number].lines + ['[Other version:]'] + lines if seen[number].lines else lines
                        if seen[number].status != 'live':
                            seen[number].status = 'live'
                    return
                status = 'live'
                gone = GONE.search(heading)
                if gone or not text:
                    status = 'reserved' if gone and gone.group(1).lower() == 'reserved' else 'repealed'
                # A repealed or moved section keeps its number with a one-line note for text: "Reserved. Repealed by Ga. L.
                # 2010, p. 12, ...", "Repealed by ...", "Redesignated as Code Section ...", or just "Reserved."
                elif re.match(r'^(?:Reserved\.\s*)?(?:Repealed|Redesignated|Renumbered)\b', text):
                    status = 'repealed'
                elif re.fullmatch(r'Reserved\.?', text):
                    status = 'reserved'
                heading = GONE.sub('', heading).strip().rstrip('.').strip()
                law = LAW.search(history)
                chapter = '-'.join(number.split('-')[:2])
                # The first session law in the history is the enacting act only when the history starts with it; a history that
                # starts with an older code ("Orig. Code 1863, § 5; ...") names a later amendment first.
                first = law and re.match(r'^(?:Code 1981, § [^,]+, enacted by )?Ga\.\s*L\.', history)
                seen[number] = Section(number=number, heading=heading, text=text, url=PAGE, history=history, status=status,
                                       title=chapter, title_name=current['title_name'],
                                       act=f'{law.group(1)}-p{law.group(2)}' if law else '', enacted=[int(law.group(1))] if first else None,
                                       lines=lines, path=current['path'])

            previous = ''
            for i, line in enumerate(lines):
                if not line:
                    continue
                head = NUMBER.match(line)
                following = next((later for later in lines[i + 1:i + 4] if later), '')
                # A chapter's table of contents ("Sec." then one line per section) can be followed by the chapter's own
                # "Annotations", so a numbered line counts as a section head only if its statute text or history follows,
                # or its annotations follow and the line before it is not another contents line.
                starts = head and (following in ('Statute text', 'History') or
                                   (following == 'Annotations' and not NUMBER.match(previous) and previous != 'Sec.'))
                if head and not starts and re.fullmatch(r'\[?Reserved\]?\.?', head.group(2).strip(), re.I):
                    title_name = ' / '.join(f'{kind.title()} {value}' for kind, value in names.items() if value)
                    stubs.setdefault(head.group(1), ('-'.join(head.group(1).split('-')[:2]), title_name,
                                                    [list(levels[kind]) for kind in order if kind in levels]))
                previous = line
                if starts:
                    finish()
                    title_name = ' / '.join(f'{kind.title()} {value}' for kind, value in names.items() if value)
                    current = {'number': head.group(1), 'heading': head.group(2), 'text': [], 'history': [], 'title_name': title_name,
                               'path': [list(levels[kind]) for kind in order if kind in levels]}
                    state = 'head'
                    continue
                if re.fullmatch(r'[—–-]{3,}', line):
                    state = 'other'
                    continue
                if line in LABELS:
                    state = {'Statute text': 'text', 'History': 'history', 'Annotations': 'notes'}[line]
                    continue
                heading = HEADING.match(line)
                if heading and line == line.upper():
                    kind = heading.group(1)
                    for lower in order[order.index(kind):]:
                        levels.pop(lower, None)
                    levels[kind] = [kind.title(), heading.group(2), name_case(heading.group(3))]
                    if kind in names:
                        names[kind] = f'{heading.group(2)}: {name_case(heading.group(3))}'
                        if kind == 'TITLE':
                            names['CHAPTER'] = names['ARTICLE'] = ''
                        elif kind == 'CHAPTER':
                            names['ARTICLE'] = ''
                    state = 'other'
                    continue
                if current and state == 'text':
                    current['text'].append(line)
                elif current and state == 'history':
                    current['history'].append(line)
            finish()
            current = None
        # A reserved number printed only as "9-11-48. Reserved." (no labeled parts) is kept as a reserved section.
        for number, (chapter, title_name, path) in stubs.items():
            if number not in seen:
                seen[number] = Section(number=number, heading='', text='', url=PAGE, status='reserved', title=chapter, title_name=title_name,
                                       path=path)
        yield from seen.values()


ADAPTER = Georgia()
