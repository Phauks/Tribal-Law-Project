"""Montana: the Administrative Rules of Montana, read from the Secretary of State's rules site (rules.mt.gov), a script
application whose public service (rules.mt.gov/api/policy-library-public) it reads too: the collection's tree of titles, chapters
and subchapters, each subchapter's list of rules (with each rule's status and history), each rule in force's record, and the
accessible HTML document of its version in force (rules.mt.gov/policy-library-documents/text/html/<SHA-256>). robots.txt allows
everything. Repealed and transferred rules are listed but not read."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterator

from adapters.minnesota import title_case
from core import Section, clean
from rule_adapters.base import Rules

SITE = 'https://rules.mt.gov'
API = SITE + '/api/policy-library-public'
COLLECTION = 'aec52c46-128e-4279-9068-8af5d5432d74'  # "Administrative Rules of Montana"
PAGE = SITE + '/browse/collections/' + COLLECTION + '/policies/{}'
DOCUMENT = SITE + '/policy-library-documents/text/html/{}'


def text_of(fragment: str) -> str:
    return clean(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).replace('\xa0', ' '))

NOTES = re.compile(r'^(?:Authorizing statute\(s\)|Implementing statute\(s\)|History)\s*:', re.I)
FIRST = re.compile(r'^(?:NEW,\s*)?(?:(\d{4}) MAR p\. (\d+),\s*)?Eff\. (\d{1,2})/(\d{1,2})/(\d{2,4})')


def paragraphs(page: str) -> list[str]:
    body = page[page.find('<div id="documentBody">'):] if '<div id="documentBody">' in page else page
    body = re.sub(r'\s+', ' ', re.sub(r'<style.*?</style>', ' ', body, flags=re.S))
    body = re.sub(r'(?i)</p>|</tr>|<br\s*/?>|</li>|</h\d>', '\n', body)
    body = re.sub(r'(?i)</td>', ' ', body)
    return [line for line in (text_of(part) for part in body.split('\n')) if line]


def folders(node: dict, path: tuple = ()) -> Iterator[tuple[dict, tuple]]:
    for child in node.get('childFolders', []):
        yield child, path
        yield from folders(child, path + (child,))


def field(fields: list, key: str) -> str:
    return next((f.get('value') or '' for f in fields if f.get('key') == key), '')


class Montana(Rules):
    STATE = 'MT'
    NAME = 'Montana'
    CODE_NAME = 'Administrative Rules of Montana'
    CODE_SHORT = 'Mont. Admin. R.'
    AUTHOR = 'Montana Secretary of State'
    EDITION = 2026
    RETRIEVED = '2026-12-15'
    KEY_PREFIX = 'administrative-rules-of-montana'
    SOURCE_NOTE = "Text read from the Montana Secretary of State's Administrative Rules of Montana site (rules.mt.gov), the rule's version in force, on Dec. 15, 2026."
    NATION_NAMES = ('Blackfeet', 'Crow Tribe', 'Crow Indian', 'Northern Cheyenne', 'Assiniboine', 'Sioux', 'Gros Ventre', 'Chippewa Cree',
                    'Rocky Boy', "Rocky Boy's", 'Salish', 'Kootenai', 'Little Shell', 'Fort Peck', 'Fort Belknap', 'Flathead Reservation',
                    'Pend d\'Oreille')
    PLACE_NAMES = ('Flathead County', 'Flathead Lake', 'Flathead River', 'Flathead Valley', 'Kootenai River', 'Kootenai National Forest',
                   'Fort Peck Lake', 'Fort Peck Dam', 'Fort Peck Reservoir', 'Sioux Falls')
    WORKERS = 5

    def short_citation(self, number: str) -> str:
        return f'{self.CODE_SHORT} {number}'

    def fetch(self, raw: Path) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        tree = raw / 'tree.json'
        if not tree.exists():
            tree.write_bytes(self.get(f'{API}/collections/{COLLECTION}/tree'))
        nodes = [node for node, _ in folders(json.loads(tree.read_text())) if node['sectionType'] in ('Chapter', 'Subchapter')]
        failed = self.download_all((f"{API}/browse?collection={COLLECTION}&section={node['uuid']}&query=", raw / 'browse' / f"{node['uuid']}.json")
                                   for node in nodes)
        print(f'MT: {len(nodes)} chapters and subchapters listed, {len(failed)} failed', *failed[:10], flush=True)
        policies = {}
        for node in nodes:
            path = raw / 'browse' / f"{node['uuid']}.json"
            if path.exists():
                for policy in json.loads(path.read_text()).get('childPolicies', []):
                    policies[policy['uuid']] = policy
        live = [uuid for uuid, policy in policies.items() if policy.get('effectiveStatus') == 'EFFECTIVE']
        failed = self.download_all((f'{API}/collections/{COLLECTION}/policies/{uuid}', raw / 'policies' / f'{uuid}.json') for uuid in live)
        print(f'MT: {len(policies)} rules, {len(live)} in force; {len(failed)} records failed', *failed[:10], flush=True)
        pairs = []
        for uuid in live:
            path = raw / 'policies' / f'{uuid}.json'
            if path.exists():
                document = self.document(json.loads(path.read_text())['policy'])
                if document:
                    pairs.append((DOCUMENT.format(document), raw / 'documents' / f'{uuid}.html'))
        failed = self.download_all(pairs)
        print(f'MT: {len(pairs)} documents, {len(failed)} failed', *failed[:10], flush=True)

    @staticmethod
    def document(policy: dict) -> str:
        """The SHA-256 naming the accessible HTML of the version in force."""
        versions = policy.get('policyVersions') or []
        version = next((v for v in versions if v.get('isActive')), None) or next((v for v in versions if v.get('uuid') == policy.get('currentVersionUuid')), None)
        document = (version or {}).get('accessibleHtmlDocument') or {}
        return document.get('contentHashSha256', '')


    def parse(self, raw: Path) -> Iterator[Section]:
        """A number listed twice (a transferred rule's old record and its record in force) keeps the rule in force."""
        kept: dict[str, Section] = {}
        for section in self.rules(raw):
            if section.number not in kept or kept[section.number].status != 'live' and section.status == 'live':
                kept[section.number] = section
        yield from kept.values()

    def rules(self, raw: Path) -> Iterator[Section]:
        seen = set()
        for node, path in folders(json.loads((raw / 'tree.json').read_text())):
            if node['sectionType'] not in ('Chapter', 'Subchapter'):
                continue
            listing = raw / 'browse' / f"{node['uuid']}.json"
            if not listing.exists():
                raise SystemExit(f"MT {node['sectionType'].lower()} {node['sectionId']} was not listed: run fetch again")
            trail = list(path) + [node]
            title_name = ' / '.join(f"{part['sectionType']} {part['sectionId']}: {title_case(part['name']) if part['name'].isupper() else part['name']}"
                                    for part in trail)
            chapter = next((part['sectionId'] for part in trail if part['sectionType'] == 'Chapter'), node['sectionId'])
            for policy in json.loads(listing.read_text()).get('childPolicies', []):
                if policy['uuid'] in seen:
                    continue
                seen.add(policy['uuid'])
                number = policy['citationId']
                raw_name = (policy.get('name') or '').strip()
                name = re.sub(r'\s*\((?:REPEALED|TRANSFERRED)\)\s*$', '', raw_name)
                history = field(policy.get('policyFields') or [], 'history').strip()
                text, status = '', 'live'
                document = raw / 'documents' / f"{policy['uuid']}.html"
                if policy.get('effectiveStatus') != 'EFFECTIVE' or name != raw_name:
                    # Repealed, transferred, expired or not yet in force: listed, not read. One record the service calls in force,
                    # 44.3.2701, is named "(TRANSFERRED)" and has no version in force.
                    status = 'repealed'
                elif not document.exists():
                    if self.document(json.loads((raw / 'policies' / f"{policy['uuid']}.json").read_text())['policy']):
                        raise SystemExit(f'MT rule {number} was not downloaded: run fetch again')
                    status = 'missing'
                else:
                    lines = paragraphs(document.read_text(errors='replace'))
                    if lines and lines[0].startswith(number):
                        lines = lines[1:]  # "2.2.101 MODEL PROCEDURAL RULES"
                    body = []
                    for line in lines:
                        if NOTES.match(line):
                            if not history and line.lower().startswith('history'):
                                history = line.split(':', 1)[1].strip()
                            break
                        body.append(line)
                    text = clean(' '.join(body))
                    # Some older pages print the note in the paragraph: "... 60 days in length. (History: 87-1-241, MCA; IMP, ...)".
                    inline = re.findall(r'\(History:\s*((?:[^()]|\([^()]*\))*)\)\.?', text)
                    if inline:
                        text = clean(re.sub(r'\s*\(History:\s*(?:[^()]|\([^()]*\))*\)\.?', ' ', text))
                        history = history or '; '.join(inline)
                    if not text:  # a page with only its notes: a transferred rule ("TRANS, C. 274, L. 1981") or one "hereby repealed"
                        status = 'repealed' if re.search(r'\b(?:TRANS|TRAMS|REP)\b|REPEALED', f'{history} {raw_name}') else 'missing'
                act, enacted = '', None
                first = FIRST.match(history)
                if first:
                    year = int(first.group(5))
                    year = year if year > 100 else (1900 + year if year > 30 else 2000 + year)
                    enacted = [year, int(first.group(3)), int(first.group(4))]
                    act = f'{first.group(1)} MAR p. {first.group(2)}' if first.group(1) else ''
                yield Section(number=number, heading=title_case(name) if name.isupper() else name, text=text, url=PAGE.format(policy['uuid']),
                              title=chapter, title_name=title_name, history=history, status=status, act=act, enacted=enacted)


ADAPTER = Montana()
