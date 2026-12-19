"""Illinois: the Illinois Compiled Statutes, read from the General Assembly's public file repository (ftp.ilga.gov/ILCS), one HTML
file for each chapter heading, Act title, article heading and section, in the order the repository's "Section Sequence.txt" lists
them. The General Assembly's robots.txt asks automated systems to use this repository rather than the website, and the website
(www.ilga.gov) turns automated requests away. The repository's server omits its intermediate certificate, which fetch() adds, as
for Connecticut."""
from __future__ import annotations

import html
import re
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterator

from adapters.base import USER_AGENT, State
from core import Section, clean, name_case

REPOSITORY = 'https://ftp.ilga.gov/ILCS'
PAGE = 'https://www.ilga.gov/legislation/ilcs/fulltext.asp?DocName='
INTERMEDIATE = 'http://crt.sectigo.com/SectigoPublicServerAuthenticationCAOVR40.crt'
DOC = re.compile(r'^(\d{4})(\d{5})([AFHK])(.*)$')
CITE = re.compile(r'^\((\d+) ILCS ([\d.]+)/([^)]*)\)')
GONE = re.compile(r'^\(?(?:Repealed|Renumbered|Expired|Omitted|Superseded|Transferred|Amendatory provisions)\b', re.I)


def plain(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def act_number(digits: str) -> str:
    """Five digits: four for the Act's number and a fifth shown after a decimal point when it is not zero (00055 = Act 5.5)."""
    whole = str(int(digits[:4]))
    return whole if digits[4] == '0' else f'{whole}.{digits[4]}'


class Illinois(State):
    STATE = 'IL'
    NAME = 'Illinois'
    CODE_NAME = 'Illinois Compiled Statutes'
    CODE_SHORT = 'Ill. Comp. Stat.'
    AUTHOR = 'Illinois General Assembly'
    EDITION = 2026
    RETRIEVED = '2026-12-03'
    KEY_PREFIX = 'illinois-compiled-statutes'
    SOURCE_NOTE = ("Text read from the Illinois General Assembly's file repository of the Illinois Compiled Statutes (ftp.ilga.gov/ILCS, "
                   'updated Oct. 30, 2026 through Public Act 104-854) on Dec. 3, 2026.')
    NATION_NAMES = ('Potawatomi', 'Pottawatomie', 'Pottawatomi', 'Kickapoo', 'Kaskaskia', 'Ho-Chunk', 'Meskwaki', 'Shab-eh-nay', 'Miami Tribe',
                    'Peoria Tribe', 'Illinois Confederacy', 'Illinois Confederation')
    PLACE_NAMES = ('Kickapoo State', 'Kickapoo Creek', 'Kickapoo Rail', 'Kaskaskia River', 'Kaskaskia College', 'Kaskaskia Island',
                   'Kaskaskia Road', 'Pottawatomie Park', 'Potawatomi Woods')
    WORKERS = 4

    def context(self, raw: Path) -> ssl.SSLContext:
        pem = raw / 'intermediate.pem'
        if not pem.exists():
            der = urllib.request.urlopen(urllib.request.Request(INTERMEDIATE, headers={'User-Agent': USER_AGENT}), timeout=60).read()
            pem.write_text(ssl.DER_cert_to_PEM_cert(der))
        context = ssl.create_default_context()
        context.load_verify_locations(cafile=str(pem))
        return context

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        context = self.context(raw)
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context))

        def get(url: str, tries: int = 4, timeout: int = 90) -> bytes:
            for attempt in range(tries):
                try:
                    return opener.open(urllib.request.Request(url, headers={'User-Agent': USER_AGENT}), timeout=timeout).read()
                except urllib.error.HTTPError as error:
                    if error.code in (403, 404, 410) or attempt == tries - 1:
                        raise
                except Exception:
                    if attempt == tries - 1:
                        raise
                time.sleep(2 * (attempt + 1))
            raise RuntimeError('unreachable')

        self.get = get  # download_all() uses it
        sequence = raw / 'sequence.txt'
        if not sequence.exists():
            sequence.write_bytes(get(f'{REPOSITORY}/aReadMe/Section%20Sequence.txt'))
        docs = [line.strip() for line in sequence.read_text(encoding='utf-8', errors='replace').splitlines() if DOC.match(line.strip())]
        pairs = []
        for doc in docs:
            chapter, act = doc[:4], doc[4:8]
            pairs.append((f"{REPOSITORY}/Ch%20{chapter}/Act%20{act}/{urllib.parse.quote(doc)}.html", raw / 'docs' / f'{doc}.html'))
        failed = self.download_all(pairs)
        print(f'IL: {len(docs)} documents listed, {len(failed)} failed', *failed[:10], flush=True)
        (raw / 'failed.txt').write_text('\n'.join(failed))

    # The Compiled Statutes number sections within Acts (750 ILCS 5/103): the side column lists the Act.
    UNIT = ('Act',)
    KINDS = {'Art': 'Article', 'Div': 'Division', 'Pt': 'Part', 'Ch': 'Chapter', 'Title': 'Title', 'Subdiv': 'Subdivision', 'Subpt': 'Subpart',
             'Subch': 'Subchapter', 'Sub': 'Subpart'}

    def section_label(self, number: str) -> str:
        return f"Sec. {number.split('/', 1)[1]}"

    def printed_label(self, number: str) -> str:
        return self.section_label(number)

    @classmethod
    def divisions(cls, suffix: str, printed: str, names: dict) -> list[list[str]]:
        """The levels a heading document names ("Art. 11 Div. 2" is Division 2 of Article 11), the last named by its printed heading
        ("ARTICLE 11. CORPORATE POWERS" -> "Corporate Powers"), the others by their own headings, read before. A heading that only
        comes before a division ("Art 11 prec Div 1") names no level."""
        if ' prec ' in f' {suffix} ':
            return []
        tokens = re.findall(r'\b(Subdiv|Subpt|Subch|Sub|Art|Div|Pt|Ch|Title)\.?\s*([0-9A-Za-z.-]+?)(?=,|\s|$)', suffix.strip())
        if not tokens:
            return []
        name = re.sub(r'^(?:ARTICLE|PART|DIVISION|CHAPTER|TITLE|SUBDIVISION|SUBPART|SUBCHAPTER|SUBARTICLE)\s+[0-9A-Z.-]+\.?\s*', '', printed.strip(), flags=re.I)
        names[tuple(tokens)] = name_case(re.sub(r'\s*\(Source:.*$', '', name))
        return [[cls.KINDS[kind], number, names.get(tuple(tokens[:index + 1]), '')] for index, (kind, number) in enumerate(tokens)]

    def parse(self, raw: Path) -> Iterator[Section]:
        chapter_name, act_name, article = '', '', ''
        heading_names: dict[tuple, str] = {}
        divisions: list[list[str]] = []
        seen = set()
        lines = (raw / 'sequence.txt').read_text(encoding='utf-8', errors='replace').splitlines()
        for doc in (line.strip() for line in lines):
            match = DOC.match(doc)
            if not match:
                continue
            path = raw / 'docs' / f'{doc}.html'
            if not path.exists():
                continue
            chapter, act, kind = int(match.group(1)), act_number(match.group(2)), match.group(3)
            source = path.read_text(encoding='utf-8', errors='replace')
            body = plain(source)
            if kind == 'A':
                chapter_name = name_case(re.sub(r'^CHAPTER \d+\s*', '', body).strip())
                act_name = article = ''
                divisions = []
                continue
            if kind == 'F':
                found = re.match(r'^\(\d+ ILCS [\d.]+/\)\s*\((.*?)\)', body)
                act_name = found.group(1).rstrip('.').strip() if found else ''
                article = ''
                divisions, heading_names = [], {}
                continue
            if kind == 'H':
                article = re.sub(r'^\(\d+ ILCS [^)]*heading\)\s*', '', body)[:200]
                divisions = self.divisions(match.group(4), article, heading_names) or divisions
                continue
            cite = CITE.match(body)
            if not cite:
                continue
            number = f'{chapter}:{act}/{cite.group(3).strip()}'
            if number in seen:
                continue
            seen.add(number)
            rest = body[cite.end():]
            history = '; '.join(source_note.strip() for source_note in re.findall(r'\(Source: ([^)]*(?:\([^)]*\)[^)]*)*)\)', rest))
            rest = re.sub(r'\(Source: [^)]*(?:\([^)]*\)[^)]*)*\)', ' ', rest)
            # Notes before the section's own words: "(from Ch. 1, par. 301)", "(was 20 ILCS 5/3)", "(Text of Section from P.A. 104-465)".
            rest = re.sub(r'^(?:\s*\((?:from|was|Text of Section|This Section was|Section scheduled to be repealed)[^)]*(?:\([^)]*\)[^)]*)*\))+', '', rest).strip()
            # The catchline, when the section has one, is the run of text printed right after "Sec. <n>. " in its own font tag; older
            # Acts print none, and their first sentence follows a blank tag.
            caught = re.search(r'Sec\. [^<]{1,40}?\.\s*</font></code>((?:<code><font[^>]*>\s*</font></code>)*)<code><font[^>]*>([^<]*)</font>', source)
            heading = clean(html.unescape(caught.group(2))) if caught else ''
            # Right after the number, a catchline runs up to 250 characters. After blank tags it may instead be an older Act's first
            # sentence, so only a short one (12 words or fewer) counts there.
            if len(heading) > 250 or not heading.endswith('.') or (caught and caught.group(1) and len(heading.split()) > 12):
                heading = ''
            text = re.sub(r'^Sec\. \S+\.\s+', '', rest)
            if heading and text.startswith(heading):
                text = text[len(heading):].strip()
                if not text:  # a whole short sentence, not a catchline
                    text, heading = heading, ''
            heading = heading.rstrip('.').strip()
            text = clean(re.sub(r'\(Text of Section [^)]*\)', ' ', text))
            status = 'repealed' if GONE.match(heading) or GONE.match(text) else 'live'
            if status == 'live' and not text:
                status = 'reserved'
            names = [f'Chapter {chapter} {chapter_name}'.strip(), act_name]
            if article:
                names.append(article)
            # The paragraphs as printed, each after a line break: from the one that opens "Sec. 103.", without the notes around them.
            # A paragraph starts after a line break or in a new row of the page's table; a row that holds a table of its own hangs a
            # paragraph's later lines under its words, and goes on the paragraph.
            flowing = re.sub(r'<br\s*/?>|<tr[^>]*>\s*<td[^>]*>\s*(?=<div)', '\x00', source, flags=re.I)
            printed = [plain(piece) for piece in flowing.split('\x00')]
            printed = [line for line in printed if line]
            start = next((i for i, line in enumerate(printed) if line.startswith('Sec. ')), None)
            lines = [line for line in (printed[start:] if start is not None else [])
                     if not re.match(r'^\((?:Source|Text of Section)\b', line)]
            lines = [clean(re.sub(r'\(Source: [^)]*(?:\([^)]*\)[^)]*)*\)', ' ', line)) for line in lines]
            if lines and text:
                at = lines[0].find(text[:40])
                # The number and catchline come off the front; a line that holds only them goes.
                lines[0] = lines[0][at:] if at >= 0 else '' if len(lines) > 1 and lines[1].startswith(text[:40]) else lines[0]
            lines = [line for line in lines if line] if text else []
            outline = [['Chapter', str(chapter), chapter_name], ['Act', act, act_name]] + divisions
            yield Section(number=number, heading=heading, text=text, url=PAGE + urllib.parse.quote(doc), title=f'{chapter} ILCS {act}',
                          lines=lines, path=outline,
                          title_name=' / '.join(name for name in names if name), history=history, status=status,
                          act=f'{chapter}-{act}', enacted=None)

    def short_citation(self, number: str) -> str:
        chapter, rest = number.split(':', 1)
        return f'{chapter} {self.CODE_SHORT} {rest}'


ADAPTER = Illinois()
