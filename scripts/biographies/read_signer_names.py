"""Check every Native treaty signer's name against four readings of the printed page, and correct the ones misread.

The signer list (research/biographies/2026-11-24/treaty-signers.json) copied each name from the text layer of GovInfo's
Statutes at Large scans, misreadings included: "W au-pon-eh-see" for "Wau-pon-eh-see", "JNah-yah-to-Shuk" for
"Nah-yah-to-Shuk", "Im-mah-ho^bah" for "Im-mah-ho-bah" (Trevor, Dec. 23, 2026: "Signature I think need a lot of work in
ocr"). No word list can check a Native name, so this compares independent readings of the page instead:

  the recorded name   GovInfo's text layer, from a 150 dpi scan
  loc layer           the text layer of the Library of Congress's own scan of the same volume, 300 dpi
  gov paddle          PaddleOCR (PP-OCRv6, scripts/law/ocr_vote.py) on GovInfo's scan
  loc paddle          PaddleOCR on the Library's scan, for pages where the first three do not all agree

A name changes only when at least two readings print the same letters and more readings print them than any other
spelling. Where the readings split evenly, the name stays as recorded and is listed as unsettled for a person to read
on the page. On seven pages read by eye (210 names, research/ocr/benchmark/2026-12-23-signature-names.json), the
recorded names were right 200 times and the voted ones 210.

Steps, each resumable, with their files in --work DIR:
  fetch   the treaty scans from the project's bucket and the volumes from the Library of Congress (about 700 MB)
  pages   find each signature page in both scans
  read    PaddleOCR on GovInfo's pages, then on the Library's pages still in doubt (about 30 minutes on four cores)
  vote    write research/reviews/2026-12-23-treaty-signer-names.csv, one row per name that changes or is unsettled
  score   count the benchmark names each reading and the vote get right
  apply   put the corrected names in the signer list, the biography pages and the treaty texts (texts go to DIR/texts
          for `store`); decisions made by eye are read from research/biographies/2026-12-23/signer-name-hand-checks.json
  store   upload the corrected texts under new keys and move their capture index rows

Usage: python3 scripts/biographies/read_signer_names.py <step> --work DIR
"""
import argparse, collections, csv, difflib, functools, json, os, re, subprocess, sys, unicodedata
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / 'scripts' / 'law'), str(REPO / 'scripts' / 'captures')]
import ocr_vote  # noqa: E402

SIGNERS = REPO / 'research/biographies/2026-11-24/treaty-signers.json'
KEYMAP = REPO / 'research/biographies/2026-11-24/treaty-keymap.json'
TREATIES = REPO / 'research/raw/2026-11-23/treaties.json'
REVIEW = REPO / 'research/reviews/2026-12-23-treaty-signer-names.csv'
HAND = REPO / 'research/biographies/2026-12-23/signer-name-hand-checks.json'
BENCHMARK = REPO / 'research/ocr/benchmark/2026-12-23-signature-names.json'
LIBRARY = 'https://tile.loc.gov/storage-services/service/ll/llsalvol/llsal_{0:03d}/llsal_{0:03d}.pdf'
# The Library's PDF page for a Statutes at Large page is this many more; its volumes 9 and 12 lack most of the treaties.
OFFSETS = {7: 12, 10: 46, 11: 46, 13: 30, 14: 32, 15: 34, 16: 36}
VOLUMES = [7, 9, 10, 11, 12, 13, 14, 15, 16]

MARK = re.compile(r"\b(his|her)\s*[xX×+]?\s*mark\b.*$|\[?\s*l\.?\s*s\.?\s*\]?\s*$|\[\s*se?al.*$", re.I)


def plain(text):
    """The text without the accents PaddleOCR reads into specks over capitals ("FEÁTHERS")."""
    return ''.join(character for character in unicodedata.normalize('NFD', text or '') if not unicodedata.combining(character))


def loose(text):
    return re.sub(r'[^a-z0-9]', '', plain(text).lower())


def tidy(text):
    """A name with plain apostrophes and hyphens, no space around a hyphen, and no closing punctuation."""
    text = re.sub(r"[’‘`]", "'", text)
    text = re.sub(r'[–—‐‑\u00ad]', '-', text)
    return re.sub(r'\s+', ' ', re.sub(r'\s*-\s*', '-', text)).strip(' .,:;-*•"')


def segments(text):
    """The pieces of a page that can be a name: each line's parts between wide gaps and commas, without "his x mark" and seals."""
    out = []
    for line in text.split('\n'):
        for part in re.split(r'\s{3,}|\t', line.strip()):
            pieces = re.split(r'[,;(]|(?<=[a-z]{3})\.\s', MARK.sub('', part))
            for number, piece in enumerate(pieces):
                out.append(tidy(piece))
                if number + 1 < len(pieces):
                    out.append(tidy(f'{piece}, {pieces[number + 1]}'))
    return [piece for piece in out if piece]


def likeness(a, b):
    return difflib.SequenceMatcher(None, a.lower(), b.lower(), autojunk=False).ratio()


def matched(names, pieces):
    """The piece of a page for each name: the best pairs first, each piece used once, none under 0.7 alike."""
    pairs = sorted(((likeness(name, piece) - 0.001 * abs(len(name) - len(piece)), n, p) for n, name in enumerate(names) for p, piece in enumerate(pieces)
                    if abs(len(name) - len(piece)) <= max(4, 0.35 * len(name))), reverse=True)
    got, used = {}, set()
    for score, n, p in pairs:
        if score < 0.7:
            break
        if n not in got and p not in used:
            got[n] = pieces[p]
            used.add(p)
    return got


def decide(recorded, others):
    """(status, name) from the recorded name and what the other readings print in its place."""
    name = tidy(recorded)
    # A reading that holds the whole name and a word beside it ("or Bold Hunter", "Lah-pa-ta-see-e-ta, the") agrees with
    # it; one that holds only a part, cut off at a line's end, says nothing of the rest.
    others = [re.sub(r'^(or|and)\s+(?=\S)', '', reading, flags=re.I) for reading in others]
    whole = re.findall(r"[a-z0-9']+", plain(name).lower())
    others = [reading for reading in others if (words := re.findall(r"[a-z0-9']+", plain(reading).lower())) == whole or len(words) >= len(whole) or any(word not in whole for word in words)]
    others = [name if loose(name) in loose(reading) and loose(name) != loose(reading) else reading for reading in others
              if loose(reading) == loose(name) or loose(reading) not in loose(name)]
    if not others:
        return 'unchecked', name
    counts = collections.Counter(loose(reading) for reading in [name, *others])
    top, most = counts.most_common(1)[0]
    if most < 2 or sum(1 for count in counts.values() if count == most) > 1:
        return 'unsettled', name
    joined = tidy(ocr_vote.joined_capitals(name.replace('^', '-')))
    forms = collections.Counter(reading for reading in others if loose(reading) == top)
    if loose(name) == top:
        # The letters are right, so only the spacing can be wrong. Names printed with spaces ("Ke o kuk") keep them.
        best, count = forms.most_common(1)[0]
        if best != name and count >= 2 and '-' in best and best.count(' ') < name.count(' '):
            return 'spacing', best
        return ('spacing', joined) if joined != name else ('confirmed', name)
    if len(loose(name)) < 5 or difflib.SequenceMatcher(None, loose(name), top, autojunk=False).ratio() < 0.8:
        return 'unsettled', name  # as likely another name on the page as this one misread
    most = max(forms.values())
    best = [form for form, count in forms.items() if count == most]
    form = max(best, key=lambda reading: difflib.SequenceMatcher(None, reading, joined).ratio())
    if most == 1 and len(forms) > 1 and len(loose(form)) == len(loose(joined)):
        # The readings agree on the letters but not the spaces: the recorded name's spacing holds them.
        rest = iter(re.sub(r'[^A-Za-z0-9]', '', plain(form)))
        form = ''.join(next(rest) if character.isalnum() else character for character in joined)
    return 'corrected', form if plain(name) != name else plain(form)


def layer(pdf, first=None, last=None):
    pages = ['-f', str(first), '-l', str(last or first)] if first else []
    return subprocess.run(['pdftotext', *pages, str(pdf), '-'], capture_output=True, text=True).stdout


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


# fetch ---------------------------------------------------------------------------------------------------------------
def treaty_scans():
    """treaty key -> capture index key of its Statutes at Large PDF."""
    import capture_index
    keymap = load(KEYMAP)
    held = {row['key'] for row in capture_index.read_rows() if row['key'].endswith('.pdf')}
    wanted = {signer['key'] for signer in load(SIGNERS)}
    return {key: found for key in sorted(wanted) for found in [next((f'{folder}/{keymap.get(key, key)}.pdf' for folder in ('treaties', 'jurisdiction') if f'{folder}/{keymap.get(key, key)}.pdf' in held), None)] if found}


def fetch(work):
    import mirror_captures
    store, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    (work / 'scans').mkdir(parents=True, exist_ok=True)
    (work / 'library').mkdir(parents=True, exist_ok=True)

    def one(key):
        target = work / 'scans' / Path(key).name
        if not target.exists():
            store.download_file(bucket, key, str(target))
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(one, treaty_scans().values()))
    for volume in VOLUMES:
        target = work / 'library' / f'{volume}.pdf'
        if not target.exists():
            subprocess.run(['curl', '-sf', '-o', str(target), LIBRARY.format(volume)], check=True)


# pages ---------------------------------------------------------------------------------------------------------------
@functools.cache
def library_text(work, volume):
    """The text layer of each page of a Library of Congress volume, kept in the work folder (a volume takes ten seconds to read)."""
    kept = work / 'library' / f'{volume}.txt'
    if not kept.exists():
        kept.write_text(layer(work / 'library' / f'{volume}.pdf'), encoding='utf-8')
    return kept.read_bytes().decode('utf-8').split('\f')


def pages(work):
    signers, statutes = load(SIGNERS), {row['treaty_key']: row['statutes_at_large'] for row in load(TREATIES)['treaties']}
    with ThreadPoolExecutor(4) as pool:
        library = dict(zip(VOLUMES, pool.map(lambda volume: library_text(work, volume), VOLUMES)))
    squeezed = {volume: [loose(page) for page in found] for volume, found in library.items()}
    words = {volume: [set(re.findall(r'[a-z]{5,}', page.lower())) for page in found] for volume, found in library.items()}
    groups = collections.defaultdict(list)
    for number, signer in enumerate(signers):
        groups[signer['key'], signer['page']].append(number)
    out, texts, scans = [], {}, treaty_scans()
    for (key, page), numbers in groups.items():
        scan = scans.get(key)
        if not scan:
            continue
        if key not in texts:
            texts[key] = [(page_text, loose(page_text)) for page_text in layer(work / 'scans' / Path(scan).name).split('\f')]
        names = [loose(signers[number]['printed']) for number in numbers]
        pdf_page = max(range(len(texts[key])), key=lambda p: (sum(name in texts[key][p][1] for name in names), -p))
        volume = int(statutes[key].split()[0])
        here = set(re.findall(r'[a-z]{5,}', texts[key][pdf_page][0].lower()))

        def alike(p):
            there = words[volume][p]
            return len(here & there) / (len(here | there) or 1) + sum(name in squeezed[volume][p] for name in names) / len(names)
        near = range(page + OFFSETS[volume] - 4, page + OFFSETS[volume] + 3) if volume in OFFSETS else range(len(library[volume]))
        near = [p - 1 for p in near if 0 < p <= len(library[volume])]
        best = max(near, key=alike)
        out.append({'key': key, 'scan': scan, 'page': pdf_page + 1, 'volume': volume, 'statutes_page': page,
                    'library_page': best + 1 if alike(best) >= 0.4 else None, 'signers': numbers})
    save(work / 'pages.json', out)
    print(len(out), 'signature pages;', sum(1 for page in out if page['library_page']), 'found in the Library of Congress scans')


# read ----------------------------------------------------------------------------------------------------------------
def paddle(job):
    pdf, page, out = job
    if Path(out).exists():
        return
    folder = Path(out).parent / f'images-{os.getpid()}'
    folder.mkdir(exist_ok=True)
    image = ocr_vote.render(Path(pdf), page, folder)
    found = ocr_vote.paddle_engine()(str(image))
    image.unlink()
    save(out, list(found.txts or []))


def reading_files(work, page):
    scan = work / 'readings' / f"{Path(page['scan']).stem}-{page['page']}.json"
    library = work / 'readings' / f"library-{page['volume']}-{page['library_page']}.json" if page['library_page'] else None
    return scan, library


def readings(work, page):
    """reading name -> the page's text in it, for the readings made so far."""
    scan, library = reading_files(work, page)
    out = {}
    if scan.exists():
        out['gov paddle'] = '\n'.join(load(scan))
    if library:
        out['loc layer'] = library_text(work, page['volume'])[page['library_page'] - 1]
        if library.exists():
            out['loc paddle'] = '\n'.join(load(library))
    return out


def votes(work, only=None):
    """One row for each name on each page: the printed name, and the English one where the page prints both."""
    signers = load(SIGNERS)
    for page in load(work / 'pages.json'):
        if only and not only(page):
            continue
        rows = [(number, field, signers[number].get(f'first_{field}') or signers[number][field]) for number in page['signers'] for field in ('printed', 'english') if signers[number][field]]
        names = [tidy(recorded) for _, _, recorded in rows]
        found = {reading: matched(names, segments(text)) for reading, text in readings(work, page).items()}
        for n, (number, field, recorded) in enumerate(rows):
            others = {reading: got[n] for reading, got in found.items() if n in got}
            status, name = decide(recorded, list(others.values()))
            yield {'index': number, 'field': field, 'page': page, 'recorded': recorded, 'status': status, 'name': name, 'readings': others}


def read(work):
    (work / 'readings').mkdir(exist_ok=True)
    found = load(work / 'pages.json')
    jobs = [(str(work / 'scans' / Path(page['scan']).name), page['page'], str(reading_files(work, page)[0])) for page in found]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(paddle, jobs))
    doubtful = {(row['page']['key'], row['page']['page']) for row in votes(work) if row['status'] != 'confirmed' or len(row['readings']) < 2 or len({loose(name) for name in [row['recorded'], *row['readings'].values()]}) > 1}
    jobs = sorted({(str(work / 'library' / f"{page['volume']}.pdf"), page['library_page'], str(reading_files(work, page)[1])) for page in found if page['library_page'] and (page['key'], page['page']) in doubtful})
    print(len(jobs), "of the Library's pages to read")
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(paddle, jobs))


# vote, score ---------------------------------------------------------------------------------------------------------
COLUMNS = ['key', 'statutes_page', 'index', 'field', 'recorded', 'status', 'name', 'gov_paddle', 'loc_layer', 'loc_paddle', 'by_eye']


def vote(work):
    signers = load(SIGNERS)
    by_eye = {(row['index'], row['field']): row['name'] for row in load(HAND)} if HAND.exists() else {}
    counts, rows = collections.Counter(), []
    for row in votes(work):
        seen = by_eye.get((row['index'], row['field']))
        status = row['status'] if seen is None else 'read by eye'
        counts[status] += 1
        name = row['name'] if seen is None else seen
        if status in ('confirmed', 'unchecked') or (status == 'read by eye' and name == tidy(row['recorded'])):
            continue
        rows.append([row['page']['key'], row['page']['statutes_page'], row['index'], row['field'], row['recorded'], status, name,
                     *[row['readings'].get(reading, '') for reading in ('gov paddle', 'loc layer', 'loc paddle')], 'yes' if seen is not None else ''])
    with open(REVIEW, 'w', newline='', encoding='utf-8') as handle:
        csv.writer(handle, lineterminator='\n').writerows([COLUMNS, *sorted(rows, key=lambda row: row[2])])
    print(len(signers), 'signers;', dict(counts))


def score(work):
    truth = load(BENCHMARK)['pages']
    found = {(page['key'], page['statutes_page']): page for page in load(work / 'pages.json')}
    signers, right, total = load(SIGNERS), collections.Counter(), 0
    for item in truth:
        page = found[item['key'], item['statutes_page']]
        names = [tidy(name) for name in item['names']]
        total += len(names)
        ballots = {'recorded': [tidy(signers[number].get('first_printed') or signers[number]['printed']) for number in page['signers']],
                   'vote': [row['name'] for row in votes(work, lambda other: other == page) if row['field'] == 'printed'],
                   **{reading: segments(text) for reading, text in readings(work, page).items()}}
        for reading, read_names in ballots.items():
            pool = collections.Counter(read_names)
            right[reading] += sum(1 for name in names if pool[name] > 0 and not pool.subtract([name]))
    print(total, 'names;', dict(right))


# apply ---------------------------------------------------------------------------------------------------------------
def display(name):
    """A name as the biography pages show it (make_treaty_records.py)."""
    name = re.sub(r'\s+', ' ', name.strip(' ,.;:'))
    if name.isupper() or name.islower():
        name = ' '.join(word[:1].upper() + word[1:] for word in name.lower().split(' '))
    return name


def slug(text):
    import unicodedata
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()).strip('-')


def corrections():
    """(index, field) -> the corrected name, with the recorded name's own style of apostrophe."""
    out = {}
    for row in csv.DictReader(open(REVIEW, encoding='utf-8')):
        if row['status'] in ('corrected', 'spacing', 'read by eye'):
            out[int(row['index']), row['field']] = row['name'].replace("'", '’') if '’' in row['recorded'] else row['name']
    return out


def apply(work):
    import yaml
    signers, keymap, fixed = load(SIGNERS), load(KEYMAP), corrections()
    changes = []  # treaty source key, statutes page, recorded, corrected
    for (index, field), name in sorted(fixed.items()):
        signer = signers[index]
        if signer[field] == name:
            continue
        changes.append((signer['key'], keymap.get(signer['key'], signer['key']), signer['page'], signer[field], name))
        signer.setdefault(f'first_{field}', signer[field])
        signer[field] = name
    SIGNERS.write_text(json.dumps(signers, indent=0, ensure_ascii=False) + '\n', encoding='utf-8')
    # The biography pages: a name changes where the page cites the treaty it was misread from.
    folder, moved, touched, kept = REPO / 'content/biographies', [], set(), []
    by_source = collections.defaultdict(dict)
    for _, source, _, old, new in changes:
        by_source[source][display(old)] = display(new)
    for path in sorted(folder.glob('*.yaml')):
        text = path.read_text(encoding='utf-8')
        if not any(source in text for source in by_source):
            continue
        page = yaml.safe_load(text)
        sources = {event.get('source') for event in page.get('events', [])}
        before = page['name']
        for source in sources & set(by_source):
            page['name'] = by_source[source].get(page['name'], page['name'])
            for other in page.get('names', []):
                if other.get('source') == source:
                    other['name'] = by_source[source].get(other['name'], other['name'])
        seen, names = {page['name'].lower()}, []
        for other in page.get('names', []):
            if other['name'].lower() not in seen:
                names.append(other)
            seen.add(other['name'].lower())
        if 'names' in page:
            page['names'] = names
            if not names:
                del page['names']
        if page == yaml.safe_load(text):
            continue
        target = path
        if page['name'] != before and slug(before) == page['key']:
            address = slug(page['name'])
            if address != page['key'] and (folder / f'{address}.yaml').exists():
                kept.append((page['key'], address))
            elif address != page['key']:
                moved.append((page['key'], address))
                page['key'], target = address, folder / f'{address}.yaml'
        target.write_text(yaml.safe_dump(page, sort_keys=False, allow_unicode=True, width=10000), encoding='utf-8')
        if target != path:
            path.unlink()
        touched.add(page['key'])
    print(len(changes), 'names corrected;', len(touched), 'biography pages changed;', len(moved), 'given a new address;', len(kept), 'keep theirs because the right one is taken:', kept)
    save(work / 'moved.json', moved)
    texts(work, changes)


def texts(work, changes):
    """The treaty texts with the corrected names in them, for `store`. A name is replaced on its own page only."""
    (work / 'texts').mkdir(exist_ok=True)
    where = {(page['key'], page['statutes_page']): page for page in load(work / 'pages.json')}
    by_scan, missed = collections.defaultdict(list), []
    for key, _, page, old, new in changes:
        by_scan[where[key, page]['scan']].append((where[key, page]['page'], old, new))
    for scan in sorted({page['scan'] for page in where.values()}):
        served = text_of(work, scan)
        found = served.split('\f')
        for number, old, new in sorted(set(by_scan.get(scan, [])), key=lambda item: -len(item[1])):
            spot = re.compile(r'(?<![\w-])' + re.escape(old) + r'(?![\w-])')
            found[number - 1], count = spot.subn(lambda _: new, found[number - 1])
            if not count:
                missed.append((scan, number, old, new))
        mended = '\f'.join(ocr_vote.joined_capitals(page) for page in found)
        if mended != served:
            (work / 'texts' / (Path(scan).stem + '.txt')).write_text(mended, encoding='utf-8')
    print(len(list((work / 'texts').glob('*.txt'))), 'treaty texts mended;', len(missed), 'corrections not found word for word in the text')
    save(work / 'missed.json', missed)


def text_of(work, scan):
    return (work / 'served' / (Path(scan).stem + '.txt')).read_bytes().decode('utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['fetch', 'pages', 'read', 'vote', 'score', 'apply', 'store'])
    parser.add_argument('--work', required=True, type=Path)
    arguments = parser.parse_args()
    globals()[arguments.step](arguments.work.resolve())
