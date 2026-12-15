"""Illinois: the Illinois Administrative Code, read from the General Assembly's public file repository (ftp.ilga.gov/JCAR/AdminCode),
which the Joint Committee on Administrative Rules keeps and updates weekly: one HTML file for each section (and for each appendix,
table and illustration), in a folder for each title, named <title><part><subpart letter or 0><section x 10>R.html. The General
Assembly's robots.txt (on www.ilga.gov and ftp.ilga.gov alike) asks automated systems to use this repository rather than the
website, and asks every robot to wait 10 seconds between requests (Crawl-delay: 10), so fetch() reads one file at a time, ten
seconds apart: about 55,000 files, some six days, which only a long-running job (a GitHub runner, in turns) can do. The repository's
server omits its intermediate certificate, which context() adds, as for the statutes (adapters/illinois.py). Each record links to
the same file on the website, www.ilga.gov/commission/jcar/admincode, which serves it as the section's page."""
from __future__ import annotations

import html
import json
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

REPOSITORY = 'https://ftp.ilga.gov'
ROOT_FOLDER = '/JCAR/AdminCode/'
PAGE = 'https://www.ilga.gov/commission/jcar/admincode/{}/{}'
INTERMEDIATE = 'http://crt.sectigo.com/SectigoPublicServerAuthenticationCAOVR40.crt'
CRAWL_DELAY = 10  # seconds, as robots.txt asks
FILE = re.compile(r'^(\d{3})(\d{5})([0-9A-Za-z]{1,2})(.+)R\.html$')
SOURCE = re.compile(r'\(Source:\s*((?:[^()]|\([^()]*\))*)\)\s*$', re.I)
GONE = re.compile(r'^\(?\s*(?:Repealed|Reserved|Renumbered|Recodified|Expired)\b', re.I)
MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' ').replace('−', '-'))


def order(file: str) -> tuple:
    found = FILE.match(file)
    return (found.group(1), found.group(2), found.group(3).upper(), found.group(4)) if found else (file,)


class Illinois(Rules):
    STATE = 'IL'
    NAME = 'Illinois'
    CODE_NAME = 'Illinois Administrative Code'
    CODE_SHORT = 'Ill. Admin. Code'
    AUTHOR = 'Illinois Joint Committee on Administrative Rules'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'illinois-administrative-code'
    SOURCE_NOTE = ("Text read from the Illinois General Assembly's file repository of the Illinois Administrative Code "
                   '(ftp.ilga.gov/JCAR/AdminCode), kept by the Joint Committee on Administrative Rules, in Dec. 2026.')
    WORKERS = 1
    NATION_NAMES = ('Potawatomi', 'Pottawatomie', 'Pottawatomi', 'Kickapoo', 'Kaskaskia', 'Ho-Chunk', 'Meskwaki', 'Shab-eh-nay', 'Miami Tribe',
                    'Peoria Tribe', 'Illinois Confederacy', 'Illinois Confederation')
    PLACE_NAMES = ('Kickapoo State', 'Kickapoo Creek', 'Kickapoo Rail', 'Kaskaskia River', 'Kaskaskia College', 'Kaskaskia Island',
                   'Kaskaskia Road', 'Pottawatomie Park', 'Potawatomi Woods')

    def short_citation(self, number: str) -> str:
        # "3:600.10" (Title 3, Section 600.10) is cited "Ill. Admin. Code tit. 3, § 600.10"; an appendix, "53:100.EXHIBIT A",
        # as the code numbers it, "Ill. Admin. Code tit. 53, § 100.EXHIBIT A".
        title, section = number.split(':', 1)
        return f'{self.CODE_SHORT} tit. {title}, § {section}'

    def opener(self, raw: Path):
        pem = raw / 'intermediate.pem'
        if not pem.exists():
            der = urllib.request.urlopen(urllib.request.Request(INTERMEDIATE, headers={'User-Agent': USER_AGENT}), timeout=60).read()
            pem.write_text(ssl.DER_cert_to_PEM_cert(der))
        context = ssl.create_default_context()
        context.load_verify_locations(cafile=str(pem))
        return urllib.request.build_opener(urllib.request.HTTPSHandler(context=context))

    def fetch(self, raw: Path) -> None:
        """One request every CRAWL_DELAY seconds, one at a time; re-running skips the files already there."""
        raw.mkdir(parents=True, exist_ok=True)
        opener = self.opener(raw)
        last = [0.0]

        def get(url: str, tries: int = 5) -> bytes:
            for attempt in range(tries):
                wait = last[0] + CRAWL_DELAY - time.time()
                if wait > 0:
                    time.sleep(wait)
                last[0] = time.time()
                try:
                    return opener.open(urllib.request.Request(url, headers={'User-Agent': USER_AGENT}), timeout=90).read()
                except urllib.error.HTTPError as error:
                    if error.code in (401, 403, 404, 410) or attempt == tries - 1:
                        raise
                except Exception:
                    if attempt == tries - 1:
                        raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
            raise RuntimeError('unreachable')

        listing = raw / 'contents.json'
        contents = json.loads(listing.read_text()) if listing.exists() else {}
        if not contents.get('complete'):
            root = get(REPOSITORY + ROOT_FOLDER).decode('utf-8', 'replace')
            titles = re.findall(r'HREF="' + re.escape(ROOT_FOLDER) + r'(\d{3})/"', root, re.I)
            for title in titles:
                if title in contents.get('titles', {}):
                    continue
                folder = get(f'{REPOSITORY}{ROOT_FOLDER}{title}/').decode('utf-8', 'replace')
                files = sorted({href.rsplit('/', 1)[1] for href in re.findall(r'HREF="([^"]+R\.html)"', folder, re.I)}, key=order)
                contents.setdefault('titles', {})[title] = files
                listing.write_text(json.dumps(contents))
                print(f'IL: title {title}: {len(files)} files', flush=True)
            contents['complete'] = True
            listing.write_text(json.dumps(contents))
        failed, done = [], 0
        todo = [(title, file) for title, files in contents['titles'].items() for file in files
                if not (raw / 'files' / title / file).exists()]
        print(f'IL: {len(todo)} files to download, about {len(todo) * CRAWL_DELAY / 3600:.1f} hours', flush=True)
        for title, file in todo:
            try:
                data = get(f'{REPOSITORY}{ROOT_FOLDER}{title}/{file}')
            except Exception as error:
                failed.append(f'{title}/{file} ({error})')
                continue
            path = raw / 'files' / title / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            done += 1
            if done % 200 == 0:
                print(f'  {done} of {len(todo)} downloaded', flush=True)
        (raw / 'failed.txt').write_text('\n'.join(failed))
        total = sum(len(files) for files in contents['titles'].values())
        print(f"IL: {len(contents['titles'])} titles, {total} files; {len(failed)} failed", *failed[:10])

    def parse(self, raw: Path) -> Iterator[Section]:
        contents = json.loads((raw / 'contents.json').read_text())
        for title in sorted(contents['titles']):
            for file in contents['titles'][title]:
                path = raw / 'files' / title / file
                if not path.exists():
                    raise SystemExit(f'IL file {title}/{file} was not downloaded: run fetch again')
                section = self.section(title, file, path.read_bytes().decode('windows-1252', 'replace'))
                if section:
                    yield section

    def section(self, title: str, file: str, page: str) -> Section | None:
        found = FILE.match(file)
        if not found:
            return None
        part = str(int(found.group(2)))
        head = re.search(r'<div align="center" class="heading">(.*?)</div>', page, re.S | re.I)
        levels = [text_of(level) for level in re.split(r'<br\s*/?>', head.group(1), flags=re.I)] if head else []
        name = re.search(r'<meta name="sectionname" content="([^"]*)"', page, re.I)
        caption = clean(html.unescape(name.group(1))) if name else (levels[-1].title() if levels else '')
        body = page[head.end():] if head else page
        body = re.sub(r'^.*?<hr\s*/?>', '', body, count=1, flags=re.S | re.I)
        body = re.split(r'</body>', body, flags=re.I)[0]
        body = re.sub(r'<(?:script|style)\b.*?</(?:script|style)>', ' ', body, flags=re.S | re.I)
        text = text_of(re.sub(r'</(?:p|div|tr|li|h\d)>', ' ', body, flags=re.I))
        # The number and catchline open the text as the code prints them ("Section 600.10 Definitions"); keep them as the heading.
        cited = re.match(r'^Section\s+(\d+\.\d+[a-z]?)\s*(.*)$', caption, re.I)
        if cited:
            number, heading = cited.group(1), cited.group(2).strip()
            text = re.sub(r'^Section\s+' + re.escape(number) + r'\s*' + re.escape(heading) + r'\s*', '', text, flags=re.I)
            text = re.sub(r'^Section\s+' + re.escape(number) + r'\b\s*', '', text, flags=re.I)
        else:
            # An appendix, table, exhibit or illustration ("Section 100.EXHIBIT A   Appeal Petition").
            extra = re.match(r'^Section\s+(\d+\.(?:APPENDIX|TABLE|EXHIBIT|ILLUSTRATION)\s+\S+)\s*(.*)$', caption, re.I)
            number = re.sub(r'\s+', ' ', extra.group(1)) if extra else f"{part}.{found.group(3)}{found.group(4)}"
            heading = extra.group(2).strip() if extra else caption
            text = re.sub(r'^' + re.escape(caption) + r'\s*', '', text, flags=re.I)
        history = ''
        source = SOURCE.search(text)
        if source:
            history = source.group(1).strip()
            text = text[:source.start()].strip()
        status = 'repealed' if GONE.match(heading) or GONE.match(text) or not text else 'live'
        # A section's own source note lists the rulemakings that added or amended it; the part's adoption is printed only on the
        # part's contents page, which the repository does not hold. So the act is the rulemaking that added the section when its note
        # says so, and otherwise the part, which groups its siblings for the readers.
        added = re.match(r'(?:Added|Adopted) at (\d+) Ill\. Reg\. (\d+), effective ([A-Z][a-z]+)\.? (\d{1,2}), (\d{4})', history)
        enacted = None
        if added and added.group(3).lower()[:3] in MONTHS:
            enacted = [int(added.group(5)), MONTHS[added.group(3).lower()[:3]], int(added.group(4))]
        act = f'{added.group(1)} Ill. Reg. {added.group(2)}' if added else f'{int(title)}-{part}'
        names = [level.title() if sum(c.islower() for c in level) <= 2 else level for level in levels[:-1]]  # printed in capitals
        names = [re.sub(r'\b(Chapter|Subchapter|Subtitle|Article) ([IVXLC]+|[ivxlc]+|[A-Za-z])\b', lambda m: f'{m.group(1)} {m.group(2).upper()}', n,
                        flags=re.I) for n in names]
        return Section(number=f'{int(title)}:{number}', heading=heading, text=text, url=PAGE.format(title, file),
                       title=f'{int(title)} Ill. Adm. Code {part}', title_name='; '.join(names), history=history, status=status,
                       act=act, enacted=enacted)


ADAPTER = Illinois()
