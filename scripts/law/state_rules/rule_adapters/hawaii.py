"""Hawaii: the Hawaii Administrative Rules. There is no single official text: each department publishes its own chapters, mostly as
PDFs, and the Office of the Lieutenant Governor (ltgov.hawaii.gov/the-office/administrative-rules/), where rules are filed, links
each department's rules page. fetch() reads that list, then each department's page and the rules pages it links on the same host
(one level down), and keeps the PDFs that look like chapters in force: links and file names that say draft, proposed, Ramseyer,
notice, hearing, repealed and the like are left out, and parse() keeps only PDFs that print HAR sections ("§13-5-1 Purpose.").
Each host's robots.txt is read first, and its Crawl-delay kept (humanservices.hawaii.gov and tax.hawaii.gov ask 10 seconds).
Records link to the chapter's PDF.

What this does not reach: departments whose rules page lists no PDFs (Transportation's library page is a script page), pages more
than one level below a department's page, and rules a department does not post. A chapter printed twice (in a title compilation
and on its own) is read once: the longer text of each section is kept.

Native Hawaiians are Native people, not a tribe: as with the statutes, records say "Native Hawaiian or Indian law"."""
from __future__ import annotations

import concurrent.futures
import hashlib
import html
import json
import re
import subprocess
import threading
import time
import urllib.parse
import urllib.robotparser
from collections import defaultdict
from pathlib import Path
from typing import Iterator

from core import Section, clean
from rule_adapters.base import USER_AGENT, Rules

START = 'https://ltgov.hawaii.gov/the-office/administrative-rules/'
SKIP_HOSTS = ('ltgov.hawaii.gov', 'twitter.com', 'x.com', 'facebook.com', 'instagram.com', 'flickr.com', 'indigov.com', 'portal.ehawaii.gov',
              'namechange.ehawaii.gov', 'connectkakou.org', 'readykeiki.org', 'youtube.com', 'linkedin.com', 'capitol.hawaii.gov')
# Links not to follow or keep: drafts, notices and the like, and pages about something else.
NOT_RULES = re.compile(r'(?<![A-Za-z])(?:drafts?|propos\w*|ramseyer|notices?|hearings?|rationale|testimon\w*|comments?|minutes|agendas?|'
                       r'impact|sbrrb|petitions?|summary|faqs?|reports?|news|meetings?|repeal\w*|expired|archiv\w*|forms?|applications?|'
                       r'presentations?|redline|strikethrough|webinars?|survey|press|calendar|events?|jobs?|contact|login|privacy|'
                       r'accessibility|terms-of-use)(?![A-Za-z])', re.I)
RULES_PAGE = re.compile(r'rule|regulation|\bhar\b|har-|admin', re.I)
# A section's first line: "§13-5-1 Purpose.", "§11-60.1-2  Definitions.", "§ 16-77-1 Definitions" (sometimes with no period).
# Some PDFs print "§" in a font that comes out as "'" ("'4-44-1 Definitions."), some scans read it as "S", older chapters print "Sec.".
SECTION = re.compile(r"^\s*(?:§|'|S(?=\d)|Sec\.)\s*(\d+-\d+(?:\.\d+)?-\d+(?:\.\d+)?)\s+(\S.*)$")
# A section number alone on its line, its catchline on the next ("§6-25-1" / "Scope. This chapter ...").
BARE = re.compile(r"^\s*(?:§|'|S(?=\d)|Sec\.)\s*(\d+-\d+(?:\.\d+)?-\d+(?:\.\d+)?)\s*$")
CATCHLINE = re.compile(r'^\s*[A-Z][^.]{0,150}\.(?:\s|$)')
PAGE_LINE = re.compile(r'^\s*(?:§?\s*\d+-\d+(?:\.\d+)?-\d+(?:\.\d+)?|\d+(?:\.\d+)?-\d+|\d+|Page \d+(?: of \d+)?)\s*$')
HISTORY = re.compile(r'[\[(](?:Eff|Am|Comp|Ren|Repealed|Effective)\b.*$', re.S)


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))


def wanted(pdf: dict) -> bool:
    """A PDF to read: not from the Legislative Reference Bureau's directories (lists of chapters, not rules), and not found on
    a page for drafts, notices or archives."""
    if urllib.parse.urlparse(pdf['url']).netloc == 'lrb.hawaii.gov':
        return False
    return not NOT_RULES.search(urllib.parse.unquote(urllib.parse.urlparse(pdf['page']).path))


def file_name(url: str) -> str:
    """A stable local name for a PDF: its host, a short hash of the address, and its own file name."""
    parsed = urllib.parse.urlparse(url)
    base = re.sub(r'[^A-Za-z0-9._-]+', '_', urllib.parse.unquote(parsed.path.rsplit('/', 1)[-1]))[-80:]
    return f"{parsed.netloc}/{hashlib.sha1(url.encode()).hexdigest()[:10]}-{base}"


class Hawaii(Rules):
    STATE = 'HI'
    NAME = 'Hawaii'
    CODE_NAME = 'Hawaii Administrative Rules'
    CODE_SHORT = 'Haw. Code R.'
    AUTHOR = 'State of Hawaii'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'hawaii-administrative-rules'
    SOURCE_NOTE = ("Text read from the chapter's PDF on the issuing department's rules page, as linked from the Office of the Lieutenant "
                   "Governor's list of Hawaii Administrative Rules (ltgov.hawaii.gov), on Dec. 15, 2026.")
    NATION_NAMES = ('Hawaiian', 'Hawaiians', 'kanaka maoli', 'kanaka ʻōiwi', 'aboriginal', 'Office of Hawaiian Affairs', 'Hawaiian home lands',
                    'Hawaiian Homes', 'iwi kupuna', 'kuleana', "ali`i", 'aliʻi', 'Kamehameha Schools', 'public land trust', 'ceded lands',
                    'native tenants', 'traditional and customary', 'Papahānaumokuākea', 'Kahoolawe', "Kaho`olawe", 'Hawaiian Kingdom', 'Kingdom of Hawaii',
                    'Hawaiian language', "`ōlelo Hawai`i", 'ʻōlelo Hawaiʻi', 'Native Hawaiian Roll', 'hula', 'heiau', 'loko i`a', 'ahupua`a', 'ahupuaʻa')
    PLACE_NAMES = ('Hawaiian Electric', 'Hawaiian Islands', 'Hawaiian Telcom', 'Hawaiian Airlines', 'Hawaiian Standard Time', 'Hawaiian waters',
                   'Hawaiian Archipelago', 'Hawaiian archipelago', 'Hawaiian Volcano', 'Hawaiian Tel', 'Hawaiian Humane', 'Hawaiian Ocean View',
                   'Northwestern Hawaiian Islands', 'Hawaiian Acres', 'Hawaiian Paradise Park', 'Hawaiian Beaches', 'Hawaiian Gardens')
    LAW_NAME = 'Native Hawaiian or Indian law'  # records' notes say this, not "Indian law": Native Hawaiians are not a tribe
    WORKERS = 4

    def __init__(self):
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.last: dict[str, float] = defaultdict(float)
        self.locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self.robots_lock = threading.Lock()

    # Politeness: one request at a time per host, at least a second apart, or the host's Crawl-delay.
    def allowed(self, url: str) -> tuple[bool, float]:
        host = urllib.parse.urlparse(url).netloc
        with self.robots_lock:
            known = host in self.robots
        if not known:
            parser = urllib.robotparser.RobotFileParser()
            try:
                parser.parse(self.get(f'https://{host}/robots.txt', tries=2, timeout=30).decode('utf-8', 'replace').splitlines())
            except Exception:
                parser = None  # no robots.txt (or none readable): nothing is closed
            self.robots[host] = parser
        parser = self.robots[host]
        if parser is None:
            return True, 1.0
        return parser.can_fetch(USER_AGENT, url), float(parser.crawl_delay(USER_AGENT) or 1.0)

    def polite_get(self, url: str) -> bytes | None:
        ok, delay = self.allowed(url)
        if not ok:
            print(f'HI: robots.txt closes {url}', flush=True)
            return None
        host = urllib.parse.urlparse(url).netloc
        with self.locks[host]:
            wait = self.last[host] + delay - time.time()
            if wait > 0:
                time.sleep(wait)
            parts = urllib.parse.urlsplit(url)
            # Some links carry characters a request line cannot ("HAR-Chapter-14-–-Insurance...pdf"): quote them.
            safe = parts._replace(path=urllib.parse.quote(parts.path, safe='/%:@!$&\'()*+,;=-._~'),
                                  query=urllib.parse.quote(parts.query, safe='=&%/:+,;@!$\'()*-._~')).geturl()
            try:
                return self.get(safe, tries=3, timeout=60)
            finally:
                self.last[host] = time.time()

    def links(self, page: str, base: str) -> list[tuple[str, str]]:
        found = []
        for href, label in re.findall(r'<a\s[^>]*href=["\']([^"\'#]+)[^"\']*["\'][^>]*>(.*?)</a>', page, re.S | re.I):
            url = urllib.parse.urljoin(base, html.unescape(href.strip()))
            if url.startswith('http'):
                found.append((url.split('#')[0], text_of(label)))
        return found

    @staticmethod
    def state_host(link: str, host: str) -> bool:
        """A rules page to follow: on the department's own host or another state host (a division's own site)."""
        other = urllib.parse.urlparse(link).netloc.lower()
        return other == host or (other.endswith('.hawaii.gov') and other not in SKIP_HOSTS)

    def crawl_host(self, starts: list[str], cache: Path) -> list[dict]:
        """The PDFs linked from a department's rules pages and from the rules pages they link on the same host."""
        pdfs, seen = [], set()
        level = [(url, '') for url in starts]
        for depth in range(2):
            next_level = []
            for url, came_from in level:
                if url in seen:
                    continue
                seen.add(url)
                path = cache / re.sub(r'[^A-Za-z0-9]+', '_', url)[:200]
                if path.exists():
                    page = path.read_text(errors='replace')
                else:
                    try:
                        data = self.polite_get(url)
                    except Exception as error:
                        print(f'HI: {url} failed: {error}', flush=True)
                        continue
                    if data is None:
                        continue
                    page = data.decode('utf-8', 'replace')
                    path.write_text(page)
                host = urllib.parse.urlparse(url).netloc
                for link, label in self.links(page, url):
                    if NOT_RULES.search(label) or NOT_RULES.search(urllib.parse.unquote(link.rsplit('/', 1)[-1])):
                        continue
                    if link.lower().split('?')[0].endswith('.pdf'):
                        pdfs.append({'url': link, 'label': label, 'page': url})
                    elif depth == 0 and self.state_host(link, host) and (RULES_PAGE.search(label) or RULES_PAGE.search(urllib.parse.urlparse(link).path)):
                        next_level.append((link, url))
            level = next_level
        return pdfs

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        (raw / 'pages').mkdir(exist_ok=True)
        listing = raw / 'departments.json'
        if not listing.exists():
            page = self.polite_get(START).decode('utf-8', 'replace')
            body = page.split('<main', 1)[-1]
            departments = {}
            for url, label in self.links(body, START):
                host = urllib.parse.urlparse(url).netloc.lower()
                if any(host == skip or host.endswith('.' + skip) for skip in SKIP_HOSTS) or not label:
                    continue
                departments.setdefault(url, label)
            listing.write_text(json.dumps(departments, indent=1))
        departments = json.loads(listing.read_text())
        by_host = defaultdict(list)
        for url in departments:
            by_host[urllib.parse.urlparse(url).netloc].append(url)
        manifest = raw / 'pdfs.json'
        if not manifest.exists():
            found = []
            with concurrent.futures.ThreadPoolExecutor(self.WORKERS) as pool:
                for host, pdfs in zip(by_host, pool.map(lambda host: self.crawl_host(by_host[host], raw / 'pages'), by_host)):
                    print(f'HI: {host}: {len(pdfs)} PDFs', flush=True)
                    found += pdfs
            unique = {}
            for pdf in found:
                unique.setdefault(pdf['url'], pdf)
            manifest.write_text(json.dumps(list(unique.values()), indent=1))
        pdfs = [pdf for pdf in json.loads(manifest.read_text()) if wanted(pdf)]
        pdf_hosts = defaultdict(list)
        for pdf in pdfs:
            pdf_hosts[urllib.parse.urlparse(pdf['url']).netloc].append(pdf)
        failed = []

        def host_downloads(host):
            bad = []
            for pdf in pdf_hosts[host]:
                path = raw / 'pdfs' / file_name(pdf['url'])
                if path.exists():
                    continue
                try:
                    data = self.polite_get(pdf['url'])
                except Exception as error:
                    bad.append(f"{pdf['url']} ({error})")
                    continue
                if data is None:
                    bad.append(f"{pdf['url']} (robots.txt)")
                    continue
                if not data.startswith(b'%PDF'):
                    bad.append(f"{pdf['url']} (not a PDF)")
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            return bad

        # One stream per host (each at its own pace), several hosts at once.
        with concurrent.futures.ThreadPoolExecutor(16) as pool:
            for bad in pool.map(host_downloads, pdf_hosts):
                failed += bad
        print(f'HI: {len(departments)} department pages, {len(pdfs)} PDFs on {len(pdf_hosts)} hosts, {len(failed)} failed', *failed[:10], sep='\n  ')

    @staticmethod
    def pdf_text(path: Path) -> str:
        cached = path.with_suffix('.txt')
        if not cached.exists():
            result = subprocess.run(['pdftotext', '-enc', 'UTF-8', str(path), '-'], capture_output=True, timeout=300)
            cached.write_bytes(result.stdout)
        return cached.read_text(errors='replace')

    def parse(self, raw: Path) -> Iterator[Section]:
        pdfs = json.loads((raw / 'pdfs.json').read_text())
        best: dict[str, Section] = {}
        for pdf in pdfs:
            path = raw / 'pdfs' / file_name(pdf['url'])
            if not path.exists() or not wanted(pdf):
                continue
            for section in self.sections(self.pdf_text(path), pdf):
                held = best.get(section.number)
                if held is None or len(section.text) > len(held.text):
                    best[section.number] = section

        def order(number: str) -> list:
            return [float(part) if re.fullmatch(r'\d+(?:\.\d+)?', part) else 0 for part in number.split('-')]

        for number in sorted(best, key=order):
            yield best[number]

    def sections(self, text: str, pdf: dict) -> Iterator[Section]:
        text = text.replace('\f', '\n')
        raw_lines = text.splitlines()
        lines = []
        for index, line in enumerate(raw_lines):
            bare = BARE.match(line)
            if bare:
                following = next((later for later in raw_lines[index + 1:index + 4] if later.strip()), '')
                # Kept only when a catchline follows; a bare number before body text is a running page head.
                if CATCHLINE.match(following) and not BARE.match(following):
                    lines.append(f'§{bare.group(1)} {following.strip()}')
                    raw_lines[raw_lines.index(following, index + 1)] = ''
                continue
            if not PAGE_LINE.match(line):
                lines.append(line)
        head = '\n'.join(lines[:60])
        if 'HAWAII ADMINISTRATIVE RULES' not in head.upper() and not any(SECTION.match(line) for line in lines):
            return
        title = re.search(r'TITLE\s+(\d+)\s*\n+\s*(.+)', head)
        chapter = re.search(r'CHAPTER\s+(\d+(?:\.\d+)?)\s*\n+\s*(.+)', head)
        names = []
        if title:
            names.append(f'Title {title.group(1)} {clean(title.group(2)).title()}')
        if chapter:
            names.append(f'Chapter {chapter.group(1)} {clean(chapter.group(2)).title()}')
        current = None
        for line in lines + ['§0-0-0 END']:
            match = SECTION.match(line)
            if match:
                if current:
                    yield self.make_section(*current, pdf, names)
                if match.group(1) == '0-0-0':
                    break
                current = [match.group(1), match.group(2), []]
            elif current:
                current[2].append(line)

    def make_section(self, number: str, first: str, body: list[str], pdf: dict, names: list[str]) -> Section:
        whole = clean(' '.join([first] + body).replace('BACK TO TOP', ' '))
        # The catchline runs to its first period that ends a sentence (not "C.F.R. part"), and may wrap onto the next line ("Specific requirements for / wastewater ...").
        heading_match = re.match(r'^(.{1,250}?)\.(?:\s+(?=[A-Z(\[§"“])(.*))?$', whole, re.S)
        heading, whole = (heading_match.group(1).strip(), (heading_match.group(2) or '').strip()) if heading_match else (whole, '')
        history = ''
        found = HISTORY.search(whole)
        if found:
            history = found.group(0).strip()
            whole = whole[:found.start()].strip()
        status = 'live'
        if re.match(r'^[\[(]?(?:Repealed|Reserved|Renumbered|Transferred|Expired)\b', heading, re.I) or not whole or \
                re.match(r'^\[?(?:Repealed|Reserved|Renumbered)\b', whole, re.I):
            status = 'repealed'
        enacted = None
        effective = re.search(r'\b(?:Eff|Effective)\.?:?\s*([^;\]]*)', history, re.I)
        if effective:
            year = re.search(r'\b(1[89]\d\d|20\d\d)\b', effective.group(1)) or re.search(r'\d{1,2}/\d{1,2}/(\d{2})\b', effective.group(1))
            if year:
                value = int(year.group(1))
                enacted = [value if value > 100 else value + (1900 if value > 30 else 2000)]
        title_part, chapter_part = number.split('-')[0], number.split('-')[1]
        # A PDF holding several chapters (or a cover page) names only one: keep its chapter name only where it is this section's.
        names = [name for name in names if not name.startswith('Chapter ') or name.split()[1] == chapter_part]
        names = names if any(name.startswith('Chapter ') for name in names) else names + [f'Chapter {title_part}-{chapter_part}']
        # Title 10's PDFs print only "Chapter 10-n": name the title, so the sweep reads all of the Hawaiian Home Lands rules (the
        # recall samples found unflagged ones).
        if title_part == '10' and not any(name.startswith('Title ') for name in names):
            names = ['Title 10 Department of Hawaiian Home Lands'] + names
        return Section(number=number, heading=heading, text=whole, url=pdf['url'], title=f'{title_part}-{chapter_part}',
                       title_name=' / '.join(names), history=history,
                       status=status, enacted=enacted, extra={'page': pdf['page'], 'label': pdf['label']})


ADAPTER = Hawaii()
