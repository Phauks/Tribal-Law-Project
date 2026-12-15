#!/usr/bin/env python3
"""State attorney general opinions on Indian affairs, as link-only source records (corpus gap 18, state agency law;
research/analyses/2026-12-13-corpus-gaps.md). The map of every state's opinion site is the survey of Dec. 15, 2026
(research/acquisition/state-agency-law/attorney-general-survey.md on the project files mount).

An opinion is kept as Indian law when the attorney general's own listing, subject index or summary names Indians, tribes,
tribal governments or members, reservations, Indian country, Indian gaming or compacts, the Indian Child Welfare Act,
Alaska Natives, Native Hawaiians or a nation by name (INDIAN_WORDS and NATION_NAMES below, less the place names in
NOT_INDIAN). The words that matched are kept in each row of research/state-attorney-general-opinions/<state>/opinions.csv.
Where a listing prints no titles, the script reads each opinion's text and lists the opinions whose text uses those words
in candidates.csv, for a person to read; it writes no record for them.

Each state's route:
  ME  The Law and Legislative Reference Library's master list of opinions and memoranda, 1874 on
      (legislature.maine.gov/lawlib/lldl/agops/agmaster.html: date, subject line, author, recipient, statutes), linking
      PDFs at lldc.mainelegislature.org. The Attorney General's own page (www.maine.gov) answers 403. Selected by subject line.
  MN  The Attorney General's subject list (ag.state.mn.us/Office/Opinions/SUBJECT.asp, 1993 on), and the Legislative
      Reference Library's opinions database (lrl.mn.gov/mngov/agopinions, 1861-2006) searched by the Attorney General's
      own Indian subject codes (MINNESOTA_CODES). Selected by subject heading.
  ND  The Attorney General's Cumulative Subject Index (attorneygeneral.nd.gov, PDF), its INDIANS heading and the lines under
      other headings that name Indians or tribes, mapped to opinion numbers and the PDF links in the opinions-search table.
  SD  The Attorney General's official opinions page (atg.sd.gov), one postback of the year list for each year; the year
      tables print each opinion's number and title. Selected by title.
  AZ  The Attorney General's opinions list (azag.gov/opinions, 2011 on): number, date and "Re:" title. Before 2011 the
      opinions are at the Arizona Memory Project, which answers with a bot challenge, so they are not read.
  OR  The Department of Justice's opinions page (doj.state.or.us), number, requester, date and a one-sentence summary.
  NY  The Attorney General's opinions list (ag.ny.gov/libraries-documents/opinions/opinions-year) and the subject view for
      subject 559 (Native American Reservations). robots.txt closes the paged list (Disallow: /*?*page=), so the list is
      read through its own number filter, by year and then by year and first digit, until each answer fits one page.
      Selected by subject title, abstract, statutes and subject.
  CA  The Attorney General's yearly index (oag.ca.gov/opinions/yearly-index, one page a year, 1976 on), read 10 seconds
      apart (robots.txt Crawl-delay). Selected by the question and conclusion the index prints.
  CT  The Attorney General's year pages (portal.ct.gov/ag/opinions/<year>-formal-opinions), paged by ten. Selected by
      the title and opening lines the year page prints.
  OK  The opinion pages oklahoma.gov's sitemap lists (2023 on), each with a one-line summary in its meta description.
      Selected by that summary; opinions whose text alone uses the words go to candidates.csv.
  KS  The Attorney General's list (ag.ks.gov, 2023 on), with a one-sentence summary of each opinion, selected like the
      others; and Washburn Law School's copy of the 1974-2023 opinions (ksag.washburnlaw.edu), numbers only, each read
      whole for candidates.csv. Washburn's host leaves an intermediate certificate out of its chain (MISSING_INTERMEDIATES).

Not read: Idaho (the opinion posts its list links answer 404), Wyoming (Google Drive's robots.txt disallows the download
address), Nebraska and Michigan (portal terms forbid scripts), Nevada and OSCN (robots.txt Disallow: /), Montana, New Mexico,
Colorado, Alaska and the Arizona Memory Project (bot challenges), North Carolina, Washington and Florida (403 to our
agent), Texas opinion pages (robots.txt closes /node/).

Every request names itself "TribalLawProject/1.0 (research archive)", honors robots.txt and its Crawl-delay (at least a
second between requests to one host), and stops at a 403 or a bot challenge. Every page read is kept in --work/cache/,
so a second run reads nothing again.

Usage:
  python3 scripts/law/state_attorney_general_opinions.py list ME [--work DIR]    # write opinions.csv (and candidates.csv)
  python3 scripts/law/state_attorney_general_opinions.py write ME               # write the records from opinions.csv
  python3 scripts/law/state_attorney_general_opinions.py list all / write all
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, asdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/law/state_statutes'))
sys.path.insert(0, str(ROOT / 'scripts/law/state_rules'))
from rule_adapters.base import USER_AGENT, Rules  # noqa: E402  the rules sweep's polite fetch (honest agent, backoff)

SOURCES = ROOT / 'content/sources'
RESEARCH = ROOT / 'research/state-attorney-general-opinions'
SESSION = '2026-12-15-state-attorney-general-opinions'
SCRIPT = 'scripts/law/state_attorney_general_opinions.py'
TODAY = '2026-12-15'
GENRE = 'Attorney general opinion'
KIND = 'state-agency-document'
DEFAULT_WORK = Path('/tmp/state-attorney-general-opinions')
MINIMUM_DELAY = 1.0  # seconds between requests to one host when robots.txt names no Crawl-delay

OPINION_FIELDS = ['number', 'date', 'title', 'url', 'matched', 'listing', 'detail']
CANDIDATE_FIELDS = ['number', 'date', 'url', 'matched', 'hits', 'listing', 'note']


# Hosts that leave an intermediate certificate out of the chain they send, and where the certificate authority publishes it.
MISSING_INTERMEDIATES = {'ksag.washburnlaw.edu': 'http://cacerts.digicert.com/DigiCertGlobalG2TLSRSASHA2562020CA1-1.crt'}


class Refused(Exception):
    """A host refused us (403, a bot challenge) or robots.txt closes the address. We stop there."""


# --------------------------------------------------------------------------------------------------------------------
# Fetching


class Fetcher:
    """One polite reader for every host: robots.txt first, its Crawl-delay (at least MINIMUM_DELAY) between requests,
    no second try after a 403, and a cache of every page read."""

    def __init__(self, work: Path):
        self.cache = work / 'cache'
        self.cache.mkdir(parents=True, exist_ok=True)
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.delays: dict[str, float] = {}
        self.last: dict[str, float] = {}
        self.requests = 0

    def _robots(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urllib.parse.urlsplit(url)
        host = f'{parts.scheme}://{parts.netloc}'
        if host not in self.robots:
            parser = urllib.robotparser.RobotFileParser()
            try:
                text = self._cached(f'{host}/robots.txt', None, lambda: self._wait_and(host, lambda: self._plain_get(f'{host}/robots.txt', 60)))
                parser.parse(text.decode('utf-8', 'replace').splitlines())
                delay = parser.crawl_delay(USER_AGENT)
            except urllib.error.HTTPError as error:
                if error.code in (401, 403):
                    raise Refused(f'{host}/robots.txt answered {error.code}')
                parser = None  # 404: no robots.txt, nothing closed
                delay = None
            self.robots[host] = parser
            self.delays[host] = max(float(delay or 0), MINIMUM_DELAY)
        return self.robots[host]

    def _wait_and(self, host: str, call):
        wait = self.delays.get(host, MINIMUM_DELAY) - (time.monotonic() - self.last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        try:
            return call()
        finally:
            self.last[host] = time.monotonic()
            self.requests += 1

    def _cached(self, url: str, data: bytes | None, call) -> bytes:
        name = hashlib.sha256(url.encode() + b'\0' + (data or b'')).hexdigest()
        path = self.cache / name
        if path.exists():
            return path.read_bytes()
        body = call()
        if re.search(rb'Just a moment\.\.\.|cf-challenge|captcha-delivery|x-amzn-waf', body[:5000]):
            raise Refused(f'{url} answered with a bot challenge')
        path.write_bytes(body)
        return body

    def allowed(self, url: str) -> bool:
        parser = self._robots(url)
        return parser is None or parser.can_fetch(USER_AGENT, url)

    def _context(self, host: str) -> ssl.SSLContext | None:
        """A TLS context that also trusts the intermediate certificate a host leaves out of its chain (MISSING_INTERMEDIATES)."""
        name = urllib.parse.urlsplit(host).netloc
        if name not in MISSING_INTERMEDIATES:
            return None
        path = self.cache.parent / f'{name}-intermediate.pem'
        if not path.exists():
            request = urllib.request.Request(MISSING_INTERMEDIATES[name], headers={'User-Agent': USER_AGENT})
            path.write_text(ssl.DER_cert_to_PEM_cert(urllib.request.urlopen(request, timeout=60).read()))
        context = ssl.create_default_context()
        context.load_verify_locations(cafile=str(path))
        return context

    def _plain_get(self, url: str, timeout: int) -> bytes:
        context = self._context('{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url)))
        if context is None:
            return Rules.get(url, timeout=timeout)
        for attempt in range(5):
            try:
                request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
                return urllib.request.urlopen(request, timeout=timeout, context=context).read()
            except urllib.error.HTTPError as error:
                if error.code in (401, 403, 404, 410) or attempt == 4:
                    raise
            except Exception:
                if attempt == 4:
                    raise
            time.sleep((2, 4, 8, 16, 60)[attempt])
        raise RuntimeError('unreachable')

    def get(self, url: str, timeout: int = 120) -> bytes:
        if not self.allowed(url):
            raise Refused(f'robots.txt closes {url}')
        host = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url))
        try:
            return self._cached(url, None, lambda: self._wait_and(host, lambda: self._plain_get(url, timeout)))
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                raise Refused(f'{url} answered {error.code}')
            raise

    def post(self, url: str, fields: list[tuple[str, str]], timeout: int = 120) -> bytes:
        if not self.allowed(url):
            raise Refused(f'robots.txt closes {url}')
        host = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url))
        data = urllib.parse.urlencode(fields).encode()

        def send() -> bytes:
            for attempt in range(5):
                try:
                    request = urllib.request.Request(url, data=data, headers={'User-Agent': USER_AGENT, 'Content-Type': 'application/x-www-form-urlencoded'})
                    return urllib.request.urlopen(request, timeout=timeout).read()
                except urllib.error.HTTPError as error:
                    if error.code in (401, 403, 404, 410) or attempt == 4:
                        raise
                except Exception:
                    if attempt == 4:
                        raise
                time.sleep((2, 4, 8, 16, 60)[attempt])
            raise RuntimeError('unreachable')
        try:
            return self._cached(url, data, lambda: self._wait_and(host, send))
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                raise Refused(f'{url} answered {error.code}')
            raise

    def text(self, url: str, timeout: int = 120) -> str:
        return self.get(url, timeout).decode('utf-8', 'replace')


def pdf_text(body: bytes) -> str:
    """A PDF's whole text layer, by pdftotext (poppler)."""
    result = subprocess.run(['pdftotext', '-layout', '-', '-'], input=body, capture_output=True)
    return result.stdout.decode('utf-8', 'replace')


def plain(fragment: str) -> str:
    """HTML to one line of text."""
    fragment = re.sub(r'<(script|style)\b.*?</\1>', ' ', fragment, flags=re.S | re.I)
    fragment = re.sub(r'<br\s*/?>|</p>|</div>|</li>|</td>|</tr>', ' ', fragment, flags=re.I)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', fragment))).strip()


# --------------------------------------------------------------------------------------------------------------------
# Which opinions are Indian law

# Words that mark an opinion as about Indian affairs wherever they appear.
INDIAN_WORDS = re.compile(
    r"\b(?:Indians?|Tribes?|Tribal|Tribally|Native Americans?|American Indians?|Alaska Natives?|Native Alaskans?|Native Hawaiians?|"
    r"Hawaiian Home Lands?|Indian Child Welfare|ICWA|IGRA|Indian Gaming|Gaming Compacts?|Tribal-State|State-Tribal|Rancherias?|"
    r"Pueblos?|Indian Country|McGirt|Public Law 280|Pub\. ?L\. (?:No\. )?(?:83-)?280|P\.L\. ?(?:83-)?280)\b", re.I)

# Nations named by a name that is never a place in these states' listings.
NATION_NAMES = re.compile(
    r"\b(?:Maliseets?|Malecites?|Micmacs?|Mi'?kmaq|Wabanaki|Houlton Band|Aroostook Band|"
    r"Ojibwa?y?e?s?|Anishinaabe|Mille Lacs Band|Leech Lake Band|White Earth (?:Band|Reservation|Nation)|Red Lake (?:Band|Reservation|Nation)|"
    r"Fond du Lac (?:Band|Reservation)|Grand Portage (?:Band|Reservation)|Bois Forte|Nett Lake|Shakopee Mdewakanton|Mdewakanton|"
    r"Prairie Island (?:Indian )?Community|Lower Sioux|Upper Sioux|Lakotas?|Nakotas?|Oglala|Rosebud Sioux|Rosebud Reservation|Pine Ridge|"
    r"Cheyenne River Sioux|Cheyenne River Reservation|Standing Rock|Crow Creek|Lower Brule|Yankton Sioux|Sisseton|Flandreau Santee|Santee Sioux|"
    r"Turtle Mountain|Fort Berthold|Three Affiliated|Mandan,? Hidatsa|Spirit Lake (?:Tribe|Nation|Sioux|Reservation)|Devils Lake Sioux|Trenton Indian|"
    r"Hopi|Navajo Nation|Navajo Reservation|Navajo Tribe|Tohono O'?odham|Pascua Yaqui|Yaqui|Hualapai|Havasupai|Kaibab|Cocopah|Quechan|"
    r"Fort Mojave|Colorado River Indian|Salt River Pima|Gila River Indian|Ak-Chin|San Carlos Apache|White Mountain Apache|Tonto Apache|Yavapai-Apache|Yavapai-Prescott|"
    r"Warm Springs|Siletz|Grand Ronde|Umatilla (?:Tribes|Reservation|Indian)|Confederated Tribes|Coquille (?:Tribe|Indian)|Klamath (?:Tribes?|Indians?|Reservation)|Burns Paiute|"
    r"Shinnecock|Unkechaug|Poospatuck|Tuscarora|St\.? Regis Mohawk|Akwesasne|Haudenosaunee|Iroquois|Six Nations|Seneca Nation|Oneida Nation|Oneida Indian|"
    r"Cayuga Nation|Onondaga Nation|Mohawk (?:Nation|Tribe|Indians?)|Seneca Indians?|Oneida Indians?|Tonawanda (?:Seneca|Band|Reservation|Indians?)|Allegany Reservation|Cattaraugus Reservation|"
    r"Pechanga|Agua Caliente|Cabazon|Morongo|Viejas|Sycuan|Yurok|Hoopa|Karuk|Chemehuevi|Chumash|Miwok|Pomos?|Paiutes?|Washoe Tribe|Tule River|"
    r"Mashantucket|Pequots?|Mohegans?|Schaghticoke|Paugussett|Golden Hill|Eastern Pequot|"
    r"Cherokees?|Choctaws?|Chickasaws?|Muscogee|Creek Nation|Seminole Nation|Osage Nation|Osage Mineral|Kiowa (?:Tribe|Indian)|Comanche Nation|Cheyenne and Arapaho|"
    r"Citizen Potawatomi|Potawatomi|Pottawatomie? (?:Nation|Tribe|Indians?)|Prairie Band|Kickapoo|Sac and Fox|Sac & Fox|Iowa Tribe|Quapaw|Wyandotte Nation|Otoe|Ponca Tribe|Pawnee Nation|Kaw Nation|"
    r"Nez Perce (?:Tribe|Indians?|Reservation)|Coeur d'Alene (?:Tribe|Reservation|Indians?)|Shoshone-Bannock|Shoshone-Paiute|Fort Hall|Duck Valley|Kootenai Tribe|"
    r"Wind River (?:Reservation|Indian)|Eastern Shoshone|Northern Arapaho|Arapahoe? Tribe|Shoshone Tribe)\b", re.I)

# Maine's nations whose name is also a river, a bay, a county or a public authority, counted only when the next words are not one
# of those; and "reservation", counted unless it is a military or federal one or a reservation of rights in a deed.
QUALIFIED_NAMES = re.compile(
    r"\bPenobscots?\b(?!\s+(?:River|Bays?|County|Valley|Marine|Boom|Log|Chemical|Paper|East|Bridge|Theatre|Hotel|Narrows|Savings|Trust|Mutual|Co\b|Company|"
    r"Development|Fishway|and \w+ Bays))|\bPassamaquoddy\b(?!\s+(?:Bay|Land Co|District|Water District|Tidal|Power))|"
    r"(?<!military )(?<!naval )(?<!federal )(?<!Federal )(?<!government )(?<!forest )(?<!mineral )(?<!military and )\breservations?\b(?!\s+(?:for a life|of\b))", re.I)

# Places and things that use the words but are not about Indian affairs.
NOT_INDIAN = re.compile(
    r"\b(?:West Indi\w*|East Indi\w*|Indiana\w*|Indian Ocean|Indian Head|Indian River|Indian Ponds?|Indian Lake|Indian Point|Indian Hill|Indian Stream|"
    r"Indian Creek|Indian Brook|Indian Rock|Indian Trail|Indian Hills?|Indian Wells|Indian Valley|Indian Harbor|Indian Neck|Indian Cove|Indian Orchard|"
    r"Indian Pipe|Indian summer|Indian corn|British India|Cleveland Indians|Pueblo (?:County|of Los Angeles|West)|City of Pueblo|Pueblo, Colorado|"
    r"Ozark Tribe|Tribune\w*)\b", re.I)


def matched_terms(text: str) -> list[str]:
    """The Indian law words a title, subject or summary uses, in order, each once."""
    text = NOT_INDIAN.sub(' ', text)
    found: list[str] = []
    for pattern in (INDIAN_WORDS, NATION_NAMES, QUALIFIED_NAMES):
        for match in pattern.finditer(text):
            word = re.sub(r'\s+', ' ', match.group(0)).lower()
            if word not in found:
                found.append(word)
    return found


# --------------------------------------------------------------------------------------------------------------------
# Rows


@dataclass
class Opinion:
    number: str
    date: str          # YYYY-MM-DD, YYYY-MM or YYYY
    title: str
    url: str
    matched: str = ''  # the words that matched, joined by "; "
    listing: str = ''  # the page the title was read from
    detail: str = ''   # what else the listing prints: requester, statutes, summary


@dataclass
class Candidate:
    number: str
    date: str
    url: str
    matched: str
    hits: int          # how many times the opinion's whole text uses the words (0: not read)
    listing: str = ''
    note: str = ''


def write_csv(path: Path, fields: list[str], rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row) if not isinstance(row, dict) else row)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


def iso_date(text: str, pattern: str) -> str:
    return dt.datetime.strptime(text.strip(), pattern).date().isoformat()


MONTHS = {name: number for number, name in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'], 1)}


def long_date(text: str) -> str:
    """'March 8, 1993' or 'Mar. 8, 1993' to 1993-03-08."""
    match = re.search(r'([A-Z][a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})', text)
    if not match:
        return ''
    month = next((number for name, number in MONTHS.items() if name.startswith(match.group(1).lower()[:3])), 0)
    return f'{match.group(3)}-{month:02d}-{int(match.group(2)):02d}' if month else ''


# --------------------------------------------------------------------------------------------------------------------
# Maine

MAINE_LIST = 'https://legislature.maine.gov/lawlib/lldl/agops/agmaster.html'


def list_maine(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    page = fetcher.text(MAINE_LIST, timeout=600)
    opinions = []
    for row in re.findall(r'<tr>(.*?)</tr>', page, flags=re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, flags=re.S)
        link = re.search(r'href="([^"]+\.pdf)"', row)
        if len(cells) < 7 or not link:
            continue
        date_text, number, title, author, recipient = (plain(cell) for cell in cells[:5])
        try:
            date = iso_date(date_text, '%m/%d/%Y')
        except ValueError:
            date = re.sub(r'\D', '', date_text)[-4:]
        detail = '; '.join(part for part in (f'From: {author}' if author else '', f'To: {recipient}' if recipient else '',
                                             f'Statutes: {plain(cells[6])}' if plain(cells[6]) else '', f'Notes: {plain(cells[11])}' if len(cells) > 11 and plain(cells[11]) else '') if part)
        opinions.append(Opinion(number=number, date=date, title=title, url=link.group(1), listing=MAINE_LIST, detail=detail))
    return opinions, [], len(opinions)


# --------------------------------------------------------------------------------------------------------------------
# Minnesota

MINNESOTA_OPINIONS = 'https://www.ag.state.mn.us/Office/Opinions/'
MINNESOTA_LIBRARY = 'https://www.lrl.mn.gov/mngov/agopinions'
# The Attorney General's subject index codes for Indians (the library's subject list, Dec. 15, 2026). 240 is INDIANS with
# its subheads; the others are subheads under other titles. 335a (PENSIONS - Indian Wars) is about veterans, not Indians.
MINNESOTA_CODES = ['240*', '208c*', '217f3*', '218j9*', '414a5*', '490g*', '494b18*', '521o*', '632d5*', '700a5*']
# 217f3 is "LIQUOR LAWS 1933 - Sale - Minors - Indians & students": the heading joins three subjects, so an opinion under
# it is Indian law only when its description says so; the rest are candidates.
MINNESOTA_MIXED = {'217F3'}


def list_minnesota(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    opinions: list[Opinion] = []
    candidates: list[Candidate] = []
    # The Attorney General's own list, 1993 on: each opinion's date, number and headnote.
    page = fetcher.text(MINNESOTA_OPINIONS + 'DATE.asp')
    listed = 0
    for link, date_text, number, headnote in re.findall(r'<p><a href="([^"]+\.pdf)">\s*<strong>([^<]+)</strong>\s*&mdash;\s*Op\. Atty\. Gen\.\s*([^<]+?)\s*</a><br>(.*?)</p>', page, flags=re.S):
        listed += 1
        opinions.append(Opinion(number=plain(number), date=long_date(date_text), title=plain(headnote), url=urllib.parse.urljoin(MINNESOTA_OPINIONS, link), listing=MINNESOTA_OPINIONS + 'DATE.asp'))
    # The Legislative Reference Library's database, 1861-2006, by subject code.
    form = fetcher.text(MINNESOTA_LIBRARY)

    def hidden(name: str) -> str:
        match = re.search(r'name="%s" id="[^"]*" value="([^"]*)"' % re.escape(name), form)
        return html.unescape(match.group(1)) if match else ''
    seen: set[str] = set()
    # An opinion on both lists (414a-5 of May 4, 1993) is kept from the Attorney General's own list, which prints its headnote.
    on_own_list = {(opinion.date, re.sub(r'[^a-z0-9]', '', opinion.number.lower())) for opinion in opinions}
    for code in MINNESOTA_CODES:
        fields = [(name, hidden(name)) for name in ('__VIEWSTATE', '__VIEWSTATEGENERATOR', '__EVENTVALIDATION')]
        fields += [('ctl00$Main$TextBox_sb', ''), ('ctl00$Main$TextBox_id_search', code), ('ctl00$Main$TextBox_Date_1', ''),
                   ('ctl00$Main$TextBox_Date_2', ''), ('ctl00$Main$TextBox_Date_3', ''), ('ctl00$Main$Button_search_2', 'Search')]
        results = fetcher.post(MINNESOTA_LIBRARY, fields).decode('utf-8', 'replace')
        for row in re.findall(r'<tr><td>(\d\d/\d\d/\d{4})</td>(.*?)</tr>', results, flags=re.S):
            cells = [plain(cell) for cell in re.findall(r'<td>(.*?)</td>', row[1], flags=re.S)]
            link = re.search(r"href='([^']+\.pdf)'", row[1])
            if len(cells) < 4:
                continue
            subject_code, cross, subject, description = cells[:4]
            if not link:
                continue  # a cross reference only, such as "INDIAN WAR PENSIONS - SEE: #335a"
            url = link.group(1)
            date = iso_date(row[0], '%m/%d/%Y')
            if url in seen or (date, re.sub(r'[^a-z0-9]', '', subject_code.lower())) in on_own_list:
                continue
            seen.add(url)
            listed += 1
            described = description and description != '[No Description]'
            title = description if described else subject
            detail = '; '.join(part for part in (f'Subject: {subject}' if described else '', f'Cross references: {cross}' if cross else '') if part)
            if subject_code.upper() in MINNESOTA_MIXED and not matched_terms(description if described else ''):
                candidates.append(Candidate(subject_code, date, url, 'indians', 0, MINNESOTA_LIBRARY, f'Filed under {subject}, a heading that joins minors, Indians and students; to read'))
                continue
            # The subject heading is the Attorney General's classification: it is matched with the title.
            opinions.append(Opinion(number=subject_code, date=date, title=title, url=url, listing=MINNESOTA_LIBRARY,
                                    detail=detail))
    return opinions, candidates, listed


# --------------------------------------------------------------------------------------------------------------------
# North Dakota

NORTH_DAKOTA = 'https://attorneygeneral.nd.gov'
NORTH_DAKOTA_INDEX = f'{NORTH_DAKOTA}/wp-content/uploads/2023/01/CumulativeIndex.pdf'
NORTH_DAKOTA_TABLE = f'{NORTH_DAKOTA}/opinions-search/'
NORTH_DAKOTA_NUMBER = r'\d{2,4}-(?:[A-Z]{1,2}-)?\d+[A-Z]?'


def north_dakota_index_lines(text: str) -> list[tuple[str, str, str]]:
    """The Cumulative Subject Index as (heading, description, opinion number), one for each number it gives."""
    entries: list[tuple[str, str, str]] = []
    heading, buffer, last = '', [], ''
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or re.fullmatch(r'\d+', stripped) or re.fullmatch(r'Subject\s+Date\s+Number', stripped):
            continue
        ending = re.search(r'(\d\d/\d\d/\d\d)\s+(' + NORTH_DAKOTA_NUMBER + r')\s*$', stripped)
        if ending:
            words = re.sub(r'\s*\.{3,}.*$', '', stripped[:ending.start()]).strip()
            if words:
                description = ' '.join(buffer + [words]).strip()
            elif buffer:
                description = ' '.join(buffer).strip()
            else:
                description = last  # a second date and number for the line above
            buffer = []
            last = description
            entries.append((heading, re.sub(r'\s+', ' ', description), ending.group(2)))
        elif not re.search(r'[a-z]', stripped) and not re.search(r'\.{3,}', stripped):
            heading, buffer, last = re.split(r'\s{3,}', stripped)[0], [], ''
        else:
            buffer.append(re.sub(r'\s*\.{3,}\s*$', '', stripped))
    return entries


def north_dakota_number_key(number: str) -> tuple:
    """92-01 and 92-1, or 22-L-01 and 2022-L-01, are one opinion: the index and the table write numbers both ways."""
    parts = number.upper().split('-')
    if not re.fullmatch(r'\d+', parts[0]):
        return (0, number, 0, '')
    year = int(parts[0])
    year += 0 if year >= 100 else (1900 if year >= 40 else 2000)
    letters = '-'.join(part for part in parts[1:-1])
    return year, letters, int(re.sub(r'\D', '', parts[-1]) or 0), re.sub(r'[\d]', '', parts[-1])


def list_north_dakota(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    index = pdf_text(fetcher.get(NORTH_DAKOTA_INDEX))
    table = fetcher.text(NORTH_DAKOTA_TABLE)
    by_number: dict[tuple, tuple[str, str, str, str, str]] = {}
    rows_listed = 0
    for row in re.findall(r'<tr data-row_id="\d+"[^>]*>(.*?)</tr>', table, flags=re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, flags=re.S)
        link = re.search(r'href="([^"]+)"', row)
        if len(cells) >= 4 and link:
            rows_listed += 1
            by_number[north_dakota_number_key(plain(cells[3]) or '0-0')] = (plain(cells[3]), long_date(plain(cells[0])), plain(cells[1]), plain(cells[2]), urllib.parse.urljoin(NORTH_DAKOTA, link.group(1)))
    lines: dict[str, list[str]] = {}
    for heading, description, number in north_dakota_index_lines(index):
        if heading == 'INDIANS' or matched_terms(description):
            lines.setdefault(north_dakota_number_key(number), []).append(f'{heading}: {description}')
    opinions = []
    for number_key, index_lines in lines.items():
        found = by_number.get(number_key)
        if not found:
            print(f'North Dakota: {number_key} is in the index but not in the opinions table', file=sys.stderr)
            continue
        number, date, recipient, kind, url = found
        index_lines = list(dict.fromkeys(index_lines))
        title = re.sub(r'^[^:]+: ', '', next((line for line in index_lines if line.startswith('INDIANS: ')), index_lines[0]))
        opinions.append(Opinion(number=number, date=date, title=title, url=url, listing=NORTH_DAKOTA_INDEX,
                                detail=f'Subject: {" | ".join(index_lines)}; Issued to: {recipient}; Type: {kind}'))
    return opinions, [], rows_listed


# --------------------------------------------------------------------------------------------------------------------
# South Dakota

SOUTH_DAKOTA = 'https://atg.sd.gov/OurOffice/OfficialOpinions/opinions.aspx'


def form_fields(page: str) -> list[tuple[str, str]]:
    """An ASP.NET page's hidden state fields, to post back."""
    return [(name, html.unescape(value)) for name, value in re.findall(r'<input type="hidden" name="(__[A-Z]+)" id="[^"]*" value="([^"]*)"', page)]


def list_south_dakota(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    page = fetcher.text(SOUTH_DAKOTA)
    years = re.findall(r'<option(?: selected="selected")? value="(\d{4})">', page)
    opinions: list[Opinion] = []
    seen: set[str] = set()
    for year in years:
        # The year list posts back on change (__EVENTTARGET dll_Years); the Search button would ignore it.
        fields = [pair for pair in form_fields(page) if pair[0] not in ('__EVENTTARGET', '__EVENTARGUMENT')]
        body = fetcher.post(SOUTH_DAKOTA, fields + [('__EVENTTARGET', 'dll_Years'), ('__EVENTARGUMENT', ''), ('dll_Years', year), ('tb_Search', '')]).decode('utf-8', 'replace')
        table = body[body.find("<span id=\"lbl_Opinions\">"):]
        for row in re.findall(r'<tr><td>(.*?)</tr>', table, flags=re.S):
            cells = re.findall(r'<td>(.*?)</td>', '<td>' + row, flags=re.S)
            link = re.search(r"href='(/OurOffice/OfficialOpinions/opinionhtml\.aspx\?id=\d+)'", row)
            pdf = re.search(r"href='([^']+\.pdf)'", row, flags=re.I)
            if len(cells) < 2 or not link:
                continue
            url = urllib.parse.urljoin(SOUTH_DAKOTA, (pdf or link).group(1))
            if url in seen:
                continue
            seen.add(url)
            number, title = plain(cells[0]), plain(cells[1])
            # The number column cuts three-digit numbers (75-14 for 75-141); the title prints the whole number.
            printed = re.search(r'No\.?\s*(\d\d-\d+)', title, flags=re.I)
            if printed and printed.group(1).startswith(number):
                number = printed.group(1)
            opinions.append(Opinion(number=number, date=year, title=title, url=url, listing=f'{SOUTH_DAKOTA} (year {year})',
                                    detail=f'HTML text: {urllib.parse.urljoin(SOUTH_DAKOTA, link.group(1))}' if pdf else ''))
    return opinions, [], len(opinions)


def date_south_dakota(fetcher: Fetcher, opinion: Opinion) -> None:
    """The year list gives only the year: the date is the first full date in the opinion's HTML text, which is the date line."""
    page = re.search(r'HTML text: (\S+)', opinion.detail)
    if not page:
        return
    text = plain(fetcher.text(page.group(1)))
    found = long_date(text)
    if found.startswith(opinion.date[:4]) or (found and abs(int(found[:4]) - int(opinion.date[:4])) <= 1):
        opinion.date = found


# --------------------------------------------------------------------------------------------------------------------
# Arizona

ARIZONA = 'https://www.azag.gov'


def list_arizona(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    opinions: list[Opinion] = []
    seen: set[str] = set()
    for page_number in range(40):
        address = f'{ARIZONA}/opinions?page={page_number}'
        page = fetcher.text(address)
        for row in re.findall(r'<div class="views-row">(.*?)</div>\s*</div>', page, flags=re.S):
            number = re.search(r'field-opinion-number.*?<span class="field-content">([^<]+)</span>', row, flags=re.S)
            when = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)', row)
            link = re.search(r'<a href="([^"]+)"[^>]*>(.*?)</a>', row, flags=re.S)
            if not (number and link):
                continue
            number_text = plain(number.group(1))
            if number_text.upper().startswith('R'):
                continue  # a pending request for an opinion, not an opinion
            path = urllib.parse.unquote(link.group(1)).replace('/index.php/', '/')
            url = urllib.parse.urljoin(ARIZONA, path)
            if url in seen:
                continue
            seen.add(url)
            opinions.append(Opinion(number=number_text, date=when.group(1) if when else '', title=plain(link.group(2)), url=url, listing=address))
        if f'opinions?page={page_number + 1}' not in page:
            break
    return opinions, [], len(opinions)


# --------------------------------------------------------------------------------------------------------------------
# Oregon

OREGON = 'https://www.doj.state.or.us/oregon-department-of-justice/office-of-the-attorney-general/attorney-general-opinions/'


def list_oregon(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    page = fetcher.text(OREGON)
    opinions = []
    for block in re.findall(r'<div class="result-wrapper">(.*?)</div>', page, flags=re.S):
        number = re.search(r'<p class="opinion-desig">(.*?)</p>', block, flags=re.S)
        requester = re.search(r'<h4 class="result-title">(.*?)</h4>', block, flags=re.S)
        when = re.search(r'<p class="opinion-date">(.*?)</p>', block, flags=re.S)
        link = re.search(r'href="([^"]+\.pdf)"', block)
        summary = [plain(part) for part in re.findall(r'<p>(.*?)</p>', block, flags=re.S) if 'Download full text' not in part]
        if not (number and link):
            continue
        # The page prints no title: the one-sentence summary stands for it.
        opinions.append(Opinion(number=plain(number.group(1)), date=long_date(plain(when.group(1))) if when else '', title=' '.join(summary),
                                url=urllib.parse.urljoin(OREGON, link.group(1)), listing=OREGON, detail=f'Requested by: {plain(requester.group(1))}' if requester else ''))
    return opinions, [], len(opinions)


# --------------------------------------------------------------------------------------------------------------------
# New York

NEW_YORK = 'https://ag.ny.gov'
NEW_YORK_YEARS = f'{NEW_YORK}/libraries-documents/opinions/opinions-year'
NEW_YORK_SUBJECT = f'{NEW_YORK}/libraries-documents/opinions/opinions-subject?field_opinion_subject_name_target_id=559'  # Native American Reservations


def new_york_rows(page: str) -> list[dict]:
    rows = []
    for block in re.split(r'<div class="views-row">', page)[1:]:
        def value_of(name: str) -> str:
            match = re.search(r'views-field-field-%s">.*?<div class="field-content">(.*?)</div>' % name, block, flags=re.S)
            return plain(match.group(1)) if match else ''
        link = re.search(r'<p class="library-name"><a href="([^"]+)"\s*>(.*?)</a>', block, flags=re.S)
        if not link:
            continue
        rows.append({'number': value_of('opinion-number'), 'type': value_of('opinion-type'), 'name': plain(link.group(2)),
                     'url': urllib.parse.urljoin(NEW_YORK, link.group(1).strip()), 'title': value_of('opinion-subject-title'),
                     'abstract': value_of('opinion-abstract'), 'statutes': value_of('opinion-related-statutes')})
    return rows


def new_york_filtered(fetcher: Fetcher, number_prefix: str) -> tuple[list[dict], int]:
    """The opinions whose number holds a prefix, and how many the page says match. robots.txt closes the paged list
    (Disallow: /*?*page=), so the list is read through its own number filter, narrowed until each answer fits one page."""
    address = f'{NEW_YORK_YEARS}?field_opinion_number_value={urllib.parse.quote(number_prefix)}'
    page = fetcher.text(address)
    total = re.search(r'Displaying \d+ to \d+ of (\d+)', page)
    return new_york_rows(page), int(total.group(1)) if total else 0


def list_new_york(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    subject_page = fetcher.text(NEW_YORK_SUBJECT)
    on_subject = {row['url'] for row in new_york_rows(subject_page)}
    first = fetcher.text(NEW_YORK_YEARS)
    listed = int(re.search(r'Displaying \d+ to \d+ of (\d+)', first).group(1))
    rows: dict[str, dict] = {}
    pending = [str(year) for year in range(1990, int(TODAY[:4]) + 1)]
    while pending:
        prefix = pending.pop(0)
        found, total = new_york_filtered(fetcher, prefix)
        if total > len(found):
            pending[:0] = [f'{prefix}-{character}' if '-' not in prefix else f'{prefix}{character}' for character in '0123456789FIS']
            continue
        for row in found:
            if row['number'].startswith(prefix.split('-')[0]):
                rows.setdefault(row['url'], row)
    if len(rows) < listed:
        print(f'New York: {len(rows)} opinions read of the {listed} the list counts', file=sys.stderr)
    opinions: list[Opinion] = []
    for row in rows.values():
        subject = '; Subject: Native American Reservations' if row['url'] in on_subject else ''
        detail = f"Summary: {row['abstract']}{subject}; Type: {row['type']}; Listed as: {row['name']}" + (f"; Statutes: {row['statutes']}" if row['statutes'] else '')
        # The list prints no date: the year the number begins with stands for it.
        year = re.match(r'(\d{4})', row['number'])
        opinions.append(Opinion(number=row['number'], date=year.group(1) if year else '', title=row['title'] or row['name'], url=row['url'],
                                listing=NEW_YORK_YEARS, detail=detail))
    return opinions, [], listed


# --------------------------------------------------------------------------------------------------------------------
# California

CALIFORNIA = 'https://oag.ca.gov/opinions/yearly-index'


def list_california(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    first = fetcher.text(CALIFORNIA)
    years = sorted(set(re.findall(r'<option value="(\d{4})"', first)))
    opinions: list[Opinion] = []
    seen: set[str] = set()
    for year in years:
        address = f'{CALIFORNIA}?conclusion-year%5Bvalue%5D%5Byear%5D={year}'
        page = fetcher.text(address)
        body = page[page.find('<tbody>'):page.find('</tbody>')]
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', body, flags=re.S):
            def cell(name: str) -> str:
                match = re.search(r'views-field-field-opinion-%s"\s*>(.*?)</td>' % name, row, flags=re.S)
                return match.group(1) if match else ''
            link = re.search(r'href="([^"]+)"', cell('number'))
            if not link or link.group(1) in seen:
                continue
            seen.add(link.group(1))
            when = re.search(r'content="(\d{4}-\d\d-\d\d)', cell('conclusion-date'))
            conclusion = cell('conclusion')
            official = re.search(r'Official Citation:\s*(?:<em>)?([^<]+)', conclusion)
            conclusion_text = plain(re.sub(r'<strong>\s*Official Citation:.*', '', conclusion, flags=re.S))
            question = plain(cell('question'))
            detail = f'Summary: Question: {question} Conclusion: {conclusion_text}' + (f'; Official citation: {plain(official.group(1))}' if official else '')
            opinions.append(Opinion(number=plain(cell('number')), date=when.group(1) if when else year, title=question, url=link.group(1), listing=address, detail=detail))
    return opinions, [], len(opinions)


# --------------------------------------------------------------------------------------------------------------------
# Connecticut

CONNECTICUT = 'https://portal.ct.gov/ag/opinions'


def list_connecticut(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    main = fetcher.text(CONNECTICUT)
    year_pages = sorted(set(re.findall(r'href="(https://portal\.ct\.gov/ag/opinions/\d{4}-formal-opinions)"', main)))
    opinions: list[Opinion] = []
    seen: set[str] = set()
    for year_page in year_pages:
        year = re.search(r'/(\d{4})-formal-opinions', year_page).group(1)
        first = fetcher.text(year_page)
        count = int((re.search(r'Page \d+ of (\d+)', first) or re.search(r'(1)', '1')).group(1))
        pages = [first] + [fetcher.text(f'{year_page}?page={number}') for number in range(2, count + 1)]
        for address_number, page in enumerate(pages, 1):
            for item in re.findall(r'<li class="cg-c-list__item cg-c-list__item--results">(.*?)</li>', page, flags=re.S):
                link = re.search(r'<a href="([^"]+)"[^>]*>(.*?)</a>', item, flags=re.S)
                intro = re.search(r'<p class="cg-c-list__intro">(.*?)</p>', item, flags=re.S)
                if not link or link.group(1) in seen:
                    continue
                seen.add(link.group(1))
                heading = plain(link.group(2))
                number = re.search(r'\b((?:19|20)\d\d-\d{1,3})\b', heading)
                opinions.append(Opinion(number=number.group(1) if number else '', date=year, title=heading, url=urllib.parse.urljoin(CONNECTICUT, link.group(1)),
                                        listing=year_page if address_number == 1 else f'{year_page}?page={address_number}',
                                        detail=f'Summary: {plain(intro.group(1))}' if intro and plain(intro.group(1)) else ''))
    return opinions, [], len(opinions)


def date_connecticut(fetcher: Fetcher, opinion: Opinion) -> None:
    """The year page gives only the year: the date is the first full date of that year in the opinion's page."""
    body = fetcher.get(opinion.url)
    text = pdf_text(body) if body[:5] == b'%PDF-' else plain(body.decode('utf-8', 'replace'))
    for match in re.finditer(r'[A-Z][a-z]+\.? \d{1,2}, \d{4}', text):
        found = long_date(match.group(0))
        if found.startswith(opinion.date[:4]):
            opinion.date = found
            return


# --------------------------------------------------------------------------------------------------------------------
# Opinions whose text alone uses the words: candidates for a person to read

CANDIDATE_HITS = 3  # at least this many uses of the words in the whole text


def count_terms(text: str) -> tuple[int, list[str]]:
    text = NOT_INDIAN.sub(' ', text)
    hits, words = 0, []
    for pattern in (INDIAN_WORDS, NATION_NAMES, QUALIFIED_NAMES):
        for match in pattern.finditer(text):
            hits += 1
            word = re.sub(r'\s+', ' ', match.group(0)).lower()
            if word not in words:
                words.append(word)
    return hits, words


def text_candidate(fetcher: Fetcher, number: str, date: str, url: str, listing: str) -> Candidate | None:
    """Read an opinion's whole text (PDF or HTML) and return it as a candidate when it uses the words often enough."""
    try:
        body = fetcher.get(url, timeout=180)
    except (urllib.error.URLError, Refused, TimeoutError, OSError) as error:
        print(f'{url}: not read ({error})', file=sys.stderr)
        return None
    text = pdf_text(body) if body[:5] == b'%PDF-' else plain(body.decode('utf-8', 'replace'))
    hits, words = count_terms(text)
    return Candidate(number, date, url, '; '.join(words), hits, listing, "The listing gives no title or the attorney general's summary does not name Indian affairs; the opinion's text uses the words; to read") if hits >= CANDIDATE_HITS else None


# --------------------------------------------------------------------------------------------------------------------
# Oklahoma

OKLAHOMA = 'https://oklahoma.gov'
OKLAHOMA_SITEMAP = f'{OKLAHOMA}/sitemap.xml'


def list_oklahoma(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    sitemap = fetcher.text(OKLAHOMA_SITEMAP, timeout=300)
    pages = [address for address in re.findall(r'<loc>([^<]+)</loc>', sitemap)
             if re.search(r'/oag/opinions/opinions/ag-opinions/\d{4}/[^/]+\.html$', address) and not re.search(r'/\d{4}\.html$', address)]
    opinions: list[Opinion] = []
    candidates: list[Candidate] = []
    for address in dict.fromkeys(pages):
        page = fetcher.text(address)
        summary = re.search(r'<meta name="description" content="([^"]*)"', page)
        heading = re.search(r'<title>([^<]*)', page)
        pdf = re.search(r'href="([^"]+\.pdf)"', page)
        text = plain(page)
        when = re.search(r'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), ([A-Z][a-z]+ \d{1,2}, \d{4})', text)
        number = re.search(r'(\d{2,4}-\d+)', plain(heading.group(1)) if heading else '')
        url = urllib.parse.urljoin(OKLAHOMA, pdf.group(1)) if pdf else address
        opinion = Opinion(number=number.group(1) if number else '', date=long_date(when.group(1)) if when else '', title=html.unescape(summary.group(1)).strip() if summary else '',
                          url=url, listing=address, detail=f'Opinion page: {address}')
        opinions.append(opinion)
        # The summary is the Attorney General's own: an opinion it does not mark is read whole for the candidates list.
        if not matched_terms(opinion.title) and pdf:
            candidate = text_candidate(fetcher, opinion.number, opinion.date, url, address)
            if candidate:
                candidates.append(candidate)
    return opinions, candidates, len(opinions)


# --------------------------------------------------------------------------------------------------------------------
# Kansas

KANSAS = 'https://www.ag.ks.gov/reports-resources/ag-opinions'
KANSAS_ARCHIVE = 'https://ksag.washburnlaw.edu/opinions/'
# The archive years read whole so far: about 45 opinions a minute at one request a second, so a pass is a few years. Widen
# the range and run `list KS` again; pages already read come from the cache.
KANSAS_ARCHIVE_YEARS = range(1974, 1980)


def list_kansas(fetcher: Fetcher) -> tuple[list[Opinion], list[Candidate], int]:
    """The Attorney General's own list (2023 on) prints a summary of each opinion, so it is selected like the others; Washburn
    Law School's copy of the older opinions (1974-2023) prints only numbers, so each is read whole for the candidates list."""
    page = fetcher.text(KANSAS)
    opinions: list[Opinion] = []
    for row in re.findall(r'<tr>(.*?)</tr>', page, flags=re.S):
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, flags=re.S)
        link = re.search(r'<a href="([^"]+showpublisheddocument[^"]+)"[^>]*>(.*?)</a>', row, flags=re.S)
        if len(cells) < 2 or not link:
            continue
        summary = ' '.join(plain(part) for part in re.findall(r'<p>(.*?)</p>', cells[0], flags=re.S) if part.find('showpublisheddocument') < 0)
        opinions.append(Opinion(number=plain(link.group(2)), date=long_date(plain(cells[1])), title=summary, url=link.group(1), listing=KANSAS))
    listed = len(opinions)
    candidates: list[Candidate] = []
    own = {tuple(int(part) for part in re.findall(r'\d+', opinion.number)[:2]) for opinion in opinions}
    archive = fetcher.text(KANSAS_ARCHIVE + '1990/')
    for year in sorted(set(re.findall(r'href="\.\./(\d{4})/"', archive)) | {'1990'}):
        if int(year) not in KANSAS_ARCHIVE_YEARS:
            continue
        year_page = f'{KANSAS_ARCHIVE}{year}/'
        listing = fetcher.text(year_page)
        for name in dict.fromkeys(re.findall(r'href="(\d{4}-\d+[A-Za-z]?\.pdf)"', listing)):
            number = name[:-4]
            listed += 1
            if tuple(int(part) for part in re.findall(r'\d+', number)[:2]) in own:
                continue
            candidate = text_candidate(fetcher, number, year, year_page + name, year_page)
            if candidate:
                candidates.append(candidate)
    return opinions, candidates, listed


# --------------------------------------------------------------------------------------------------------------------
# The states, their offices, and the driver

# Rows the listing's words matched that the session read and set aside, by URL, with the reason (a company, district or
# river named for a nation is already left out by QUALIFIED_NAMES; these are the ones a pattern cannot tell).
SET_ASIDE: dict[str, str] = {
    'https://lldc.mainelegislature.org/Open/AG/Opinions/1937/ag_19370805.pdf': 'The subject line ("Jurisdiction over certain reservations") does not say which reservations, and the scan\'s text layer is unreadable; to read.',
}


@dataclass
class Office:
    code: str          # postal code, as jurisdictions[].state holds it
    name: str          # "Maine"
    author: str        # the office's name for citation.author
    lister: object     # function(fetcher) -> (opinions listed, candidates, how many opinions the listing holds)
    where: str | dict  # for each record's notes, where the listing is: one phrase, or one for each listing address it starts with
    enrich: object = None  # function(fetcher, opinion) for a selected opinion: what the listing leaves out, such as the full date


OFFICES: dict[str, Office] = {}


def office(code: str, name: str, author: str, where: str, enrich=None):
    def register(function):
        OFFICES[code] = Office(code, name, author, function, where, enrich)
        return function
    return register


office('MN', 'Minnesota', 'Minnesota Attorney General', {
       MINNESOTA_OPINIONS: "the Minnesota Attorney General's list of opinions since 1993 (ag.state.mn.us/Office/Opinions/DATE.asp), which gives each opinion's date, number and headnote",
       MINNESOTA_LIBRARY: "the Minnesota Legislative Reference Library's database of attorney general opinions, 1861-2006 (lrl.mn.gov/mngov/agopinions), searched by the Attorney General's own subject codes for Indians; it gives each opinion's date, subject code and subject heading, and links the library's scan"})(list_minnesota)
office('ND', 'North Dakota', 'North Dakota Attorney General',
       "the North Dakota Attorney General's Cumulative Subject Index (attorneygeneral.nd.gov/wp-content/uploads/2023/01/CumulativeIndex.pdf, current to Sept. 16, 2026), under its INDIANS heading or in a line under another heading that names Indians or tribes, with the date, recipient and file from the Attorney General's opinions table (attorneygeneral.nd.gov/opinions-search/)")(list_north_dakota)
office('SD', 'South Dakota', 'South Dakota Attorney General',
       "the South Dakota Attorney General's list of official opinions by year (atg.sd.gov/OurOffice/OfficialOpinions/opinions.aspx), which gives each opinion's number and title", date_south_dakota)(list_south_dakota)
office('AZ', 'Arizona', 'Arizona Attorney General',
       "the Arizona Attorney General's list of opinions (azag.gov/opinions, 2011 on), which gives each opinion's number, date and subject (\"Re:\")")(list_arizona)
office('OR', 'Oregon', 'Oregon Attorney General',
       "the Oregon Department of Justice's list of attorney general opinions (doj.state.or.us), which gives each opinion's number, requester, date and a one-sentence summary")(list_oregon)
office('NY', 'New York', 'New York Attorney General',
       "the New York Attorney General's list of opinions by year (ag.ny.gov/libraries-documents/opinions/opinions-year), which gives each opinion's number, type, subject title, abstract and statutes, with the subject view for Native American Reservations (subject 559)")(list_new_york)
office('CA', 'California', 'California Attorney General',
       "the California Attorney General's yearly index of opinions (oag.ca.gov/opinions/yearly-index), which gives each opinion's number, the question asked, the conclusion and the date")(list_california)
office('CT', 'Connecticut', 'Connecticut Attorney General',
       "the Connecticut Attorney General's formal opinions by year (portal.ct.gov/ag/opinions/<year>-formal-opinions), which gives each opinion's addressee and number and, for most, its opening lines", date_connecticut)(list_connecticut)
office('OK', 'Oklahoma', 'Oklahoma Attorney General',
       "the Oklahoma Attorney General's opinion pages (oklahoma.gov/oag/opinions/opinions/ag-opinions/, 2023 on, as oklahoma.gov's sitemap lists them), each of which gives the opinion's number, date and a one-line summary and links its PDF")(list_oklahoma)
office('KS', 'Kansas', 'Kansas Attorney General',
       "the Kansas Attorney General's list of opinions (ag.ks.gov/reports-resources/ag-opinions, 2023 on), which gives each opinion's number, a one-sentence summary and the date")(list_kansas)
office('ME', 'Maine', 'Maine Attorney General',
       "the Maine State Law and Legislative Reference Library's master list of attorney general opinions and memoranda (legislature.maine.gov/lawlib/lldl/agops/agmaster.html), which gives each opinion's date, subject line, author and recipient, and links the library's scan")(list_maine)


def state_folder(code: str) -> Path:
    return RESEARCH / code.lower()


def run_list(code: str, fetcher: Fetcher) -> dict:
    entry = OFFICES[code]
    opinions, candidates, listed = entry.lister(fetcher)
    selected, held = [], []
    for opinion in opinions:
        words = matched_terms(f'{opinion.number} {opinion.title}' + (f' {opinion.detail}' if opinion.detail.startswith(('Summary:', 'Subject:')) else ''))
        if not words:
            continue
        opinion.matched = '; '.join(words)
        if opinion.url in SET_ASIDE:
            held.append(Candidate(opinion.number, opinion.date, opinion.url, opinion.matched, 0, opinion.listing, f'Subject line matched; set aside: {SET_ASIDE[opinion.url]}'))
        else:
            if entry.enrich:
                entry.enrich(fetcher, opinion)
            selected.append(opinion)
    selected.sort(key=lambda row: (row.date, row.number, row.url))
    folder = state_folder(code)
    write_csv(folder / 'opinions.csv', OPINION_FIELDS, selected)
    if candidates or held:
        write_csv(folder / 'candidates.csv', CANDIDATE_FIELDS, held + candidates)
    summary = {'state': code, 'listed': listed, 'selected': len(selected), 'candidates': len(candidates) + len(held), 'read': TODAY}
    (folder / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return summary


def slug(text: str, words: int = 7, length: int = 60) -> str:
    text = re.sub(r"['’]", '', html.unescape(text).lower())
    parts = [part for part in re.split(r'[^a-z0-9]+', text) if part][:words]
    out = '-'.join(parts)[:length].strip('-')
    return out or 'opinion'


def date_parts(date: str) -> list[int]:
    return [int(part) for part in date.split('-') if part]


def record_for(entry: Office, row: dict, key: str) -> dict:
    citation: dict = {'type': 'report', 'title': row['title'], 'author': [{'literal': entry.author}], 'genre': GENRE}
    if row['number']:
        citation['number'] = row['number']
    if row['date']:
        citation['issued'] = {'date-parts': [date_parts(row['date'])]}
    citation['URL'] = row['url']
    citation['accessed'] = {'date-parts': [date_parts(TODAY)]}
    listed = f" The listing prints: {row['detail']}." if row['detail'] else ''
    where = entry.where if isinstance(entry.where, str) else next(phrase for prefix, phrase in entry.where.items() if row['listing'].startswith(prefix))
    notes = (f"Listed in {where}.{listed.rstrip('.') + '.' if listed else ''} Kept as an Indian law opinion because the attorney general's own "
             f"listing uses the words: {row['matched']}. Linked, not copied: the opinion is read on the state's site. The opinion's text was not read "
             f"for this record. Written by {SCRIPT}; Unverified.")
    return {
        'key': key,
        'kind': KIND,
        'citation': citation,
        'original_link': row['url'],
        'retrieved': TODAY,
        'rights': {'status': 'no-permission-needed', 'basis': 'link-only',
                   'basis_note': "A state attorney general's official opinion, cited and linked on the state's own site. Linked, not served: state agency law stays link only.",
                   'redistribution': False},
        'jurisdictions': [{'level': 'state', 'state': entry.code}],
        'topics': ['state-indian-law', 'attorney-general-opinions'],
        'access': {'open': True, 'pull_from': ['free-web']},
        'found_in': [SESSION],
        'notes': notes,
        'review': {'status': 'unverified', 'by': SCRIPT, 'date': TODAY, 'checks': [
            {'check': "Indian law opinion: the words of the attorney general's own listing, subject index or summary", 'result': 'missing',
             'detail': f"terms: {row['matched']}; the opinion's text was not read"}]},
    }


def run_write(code: str) -> int:
    entry = OFFICES[code]
    rows = read_csv(state_folder(code) / 'opinions.csv')
    prefix = f"{slug(entry.name)}-attorney-general-opinion"
    # Records this script wrote before for the state are replaced, so a key that changes leaves no stale file.
    for path in SOURCES.glob(f'*/{prefix}-*.yaml'):
        path.unlink()
    used: set[str] = set()
    for row in rows:
        marker = slug(row['number'], 4, 30) if row['number'] else row['date']
        if row['number'] and row['date'] and entry.code in ('MN',):
            marker = f"{slug(row['number'], 4, 30)}-{row['date']}"
        # A title that begins with its own number ("OFFICIAL OPINION NO. 75-141, ...") is slugged from the words after it.
        words = re.sub(r'^\s*official opinion no\.?\s*[\w-]+\s*[,.:]?\s*', '', row['title'], flags=re.I)
        base = f"{prefix}-{marker}-{slug(words, 6, 50)}"
        # The record's title is the subject without the repeated number, and its address has no bare spaces.
        row = {**row, 'title': words.strip() or row['title'], 'url': urllib.parse.quote(row['url'], safe=':/?=&%#')}
        key, count = base, 2
        while key in used:
            key, count = f'{base}-{count}', count + 1
        used.add(key)
        path = SOURCES / key[0] / f'{key}.yaml'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(record_for(entry, row, key), sort_keys=False, allow_unicode=True, width=10_000))
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['list', 'write'])
    parser.add_argument('state', help='a postal code (ME, MN, ...) or "all"')
    parser.add_argument('--work', type=Path, default=DEFAULT_WORK, help='where pages read are cached')
    arguments = parser.parse_args()
    codes = list(OFFICES) if arguments.state.lower() == 'all' else [arguments.state.upper()]
    fetcher = Fetcher(arguments.work)
    for code in codes:
        if arguments.step == 'list':
            try:
                print(json.dumps(run_list(code, fetcher)))
            except Refused as refusal:
                print(json.dumps({'state': code, 'refused': str(refusal)}))
        else:
            print(json.dumps({'state': code, 'records': run_write(code)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
