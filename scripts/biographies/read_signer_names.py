"""Check every Native treaty signer's name against four readings of the printed page, and correct the ones misread.

The signer list (research/biographies/2026-11-24/treaty-signers.json) copied each name from the text layer of GovInfo's
Statutes at Large scans, misreadings included: "W au-pon-eh-see" for "Wau-pon-eh-see", "JNah-yah-to-Shuk" for
"Nah-yah-to-Shuk", "Im-mah-ho^bah" for "Im-mah-ho-bah" (Trevor, Dec. 23, 2026: "Signature I think need a lot of work in
ocr"). No word list can check a Native name, so this compares independent readings of the page instead:

  the recorded name   GovInfo's text layer, from a 150 dpi scan
  loc layer           the text layer of the Library of Congress's own scan of the same volume, 300 dpi
  gov paddle          PaddleOCR (PP-OCRv6, scripts/law/ocr_vote.py) on GovInfo's scan
  loc paddle          PaddleOCR on the Library's scan

A name changes only when at least two readings print the same letters and more readings print them than any other
spelling. Where the readings split evenly, the name stays as recorded and is listed as unsettled for a person to read
on the page. On seven pages read by eye (210 names, research/ocr/benchmark/2026-12-23-signature-names.json), the
recorded names were right 200 times and the voted ones 210.

Steps, each resumable, with their files in --work DIR:
  fetch   the treaty scans from the project's bucket and the volumes from the Library of Congress (about 700 MB)
  pages   find each signature page in both scans
  read    PaddleOCR on both scans' pages (about 30 minutes on four cores)
  vote    write research/reviews/2026-12-23-treaty-signer-names.csv, one row per name that changes or is unsettled
  sheets  pictures of the doubtful names' lines from both scans, for reading by eye
  score   count the benchmark names each reading and the vote get right
  apply   put the corrected names in the signer list, the biography pages and the treaty texts (texts go to DIR/texts
          for `store`), bring back the signers left out only because verify_treaties.py could not find a name or its
          English form that runs on to a second line, and add the signers the list never had
  store   upload the corrected texts under new keys and move their capture index rows

Decisions made by eye are in research/biographies/2026-12-23/signer-name-hand-checks.json, which says what each part holds.

Usage: python3 scripts/biographies/read_signer_names.py <step> --work DIR
"""
import argparse, collections, csv, difflib, functools, json, os, re, shutil, subprocess, sys, unicodedata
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

MARK = re.compile(r"\b(his|her)\s*[xX×+]?\s*mark\b.*$|\[?\s*(?<![a-z])l\.?\s*s\.?\s*\]?\s*$|\[\s*se?al.*$", re.I)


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
            # A mark can stand inside a name ("ISAAC x SHANKS"), and a dash before its English form ("Wong-ge-ge-he—the chief").
            part = re.sub(r'(?<=[\w.])\s+[xX×]{1,2}\s+(?=[A-Z])', ' ', MARK.sub('', part))
            pieces = re.split(r'[,;(—]|--+|(?<=[a-z]{3})\.\s', part)
            for number, piece in enumerate(pieces):
                out.append(tidy(piece))
                if number + 1 < len(pieces):
                    out.append(tidy(f'{piece}, {pieces[number + 1]}'))
    return [piece for piece in out if piece]


def likeness(a, b, least=0):
    """How alike two names are, 0 to 1; 0 when a quick count of shared letters shows they can't reach `least`."""
    matcher = difflib.SequenceMatcher(None, a.lower(), b.lower(), autojunk=False)
    return matcher.ratio() if not least or (matcher.real_quick_ratio() >= least and matcher.quick_ratio() >= least) else 0


def matched(names, pieces):
    """The piece of a page for each name: the best pairs first, each piece used once, none under 0.7 alike."""
    pairs = sorted(((likeness(name, piece, 0.7) - 0.001 * abs(len(name) - len(piece)), n, p) for n, name in enumerate(names) for p, piece in enumerate(pieces)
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
    # A reading that holds the whole name and more beside it ("or Bold Hunter", "Lah-pa-ta-see-e-ta, the") agrees with
    # it; one that holds only a part, cut off at a line's end, says nothing of the rest. A letter or two more or less is
    # a different reading of the name.
    others = [re.sub(r'^(or|and)(\s+|(?=[A-Z]))', '', reading) for reading in others]
    others = [name if loose(name) in loose(reading) and len(loose(reading)) - len(loose(name)) > 2 else reading for reading in others
              if not (loose(reading) in loose(name) and len(loose(name)) - len(loose(reading)) > 2)]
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
        return ('spacing', joined) if joined != name or re.search(r'\s-|-\s', recorded) else ('confirmed', name)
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


def served_rows(scans, rows=None):
    """The capture index rows of the texts the site serves for these scans."""
    import capture_index
    return [row for row in rows or capture_index.read_rows() if row['derived_from'] in scans and row['media_type'] == 'text/plain' and row['redistribution'] == 'yes']


def fetch(work):
    import mirror_captures
    store, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    (work / 'scans').mkdir(parents=True, exist_ok=True)
    (work / 'library').mkdir(parents=True, exist_ok=True)
    (work / 'served').mkdir(parents=True, exist_ok=True)
    scans = set(treaty_scans().values())
    wanted = [(key, work / 'scans' / Path(key).name) for key in scans]
    wanted += [(row['key'], work / 'served' / (Path(row['derived_from']).stem + '.txt')) for row in served_rows(scans)]
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda item: item[1].exists() or store.download_file(bucket, item[0], str(item[1])), wanted))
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
    signers, moved, statutes = load(SIGNERS), load(HAND)['pages'], {row['treaty_key']: row['statutes_at_large'] for row in load(TREATIES)['treaties']}
    with ThreadPoolExecutor(4) as pool:
        library = dict(zip(VOLUMES, pool.map(lambda volume: library_text(work, volume), VOLUMES)))
    squeezed = {volume: [loose(page) for page in found] for volume, found in library.items()}
    words = {volume: [set(re.findall(r'[a-z]{5,}', page.lower())) for page in found] for volume, found in library.items()}
    groups = collections.defaultdict(list)
    for number, signer in enumerate(signers):
        groups[signer['key'], moved.get(str(number), signer['page'])].append(number)
    out, texts, scans = [], {}, treaty_scans()
    for (key, page), numbers in groups.items():
        scan = scans.get(key)
        if not scan:
            continue
        if key not in texts:
            texts[key] = [(page_text, loose(re.sub(r'\s[xX×]\s', ' ', page_text))) for page_text in layer(work / 'scans' / Path(scan).name).split('\f')]
        names = [loose(signers[number]['printed']) for number in numbers]
        volume, _, first = re.match(r'(\d+) (Stat\.|\w+) .*?(\d+)', statutes[key]).groups()
        volume, by_number = int(volume), page - int(first)  # which page of the treaty's PDF this is, counting from its first
        there = [sum(name in squeezed_text for name in names) for _, squeezed_text in texts[key]]
        pdf_page = max(range(len(there)), key=lambda p: (there[p], p == by_number, -p))
        if 0 <= by_number < len(there) and there[by_number] * 2 >= there[pdf_page]:  # the treaty's opening names its signers too
            pdf_page = by_number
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
    from PIL import Image
    with Image.open(image) as opened:
        width = opened.size[0]
    image.unlink()
    boxes = [[[round(float(part)) for part in point] for point in box] for box in found.boxes] if found.txts else []
    save(out, {'lines': list(found.txts or []), 'boxes': boxes, 'width': width})


def reading_files(work, page):
    scan = work / 'readings' / f"{Path(page['scan']).stem}-{page['page']}.json"
    library = work / 'readings' / f"library-{page['volume']}-{page['library_page']}.json" if page['library_page'] else None
    return scan, library


def readings(work, page):
    """reading name -> the page's text in it, for the readings made so far."""
    scan, library = reading_files(work, page)
    out = {}
    if scan.exists():
        out['gov paddle'] = '\n'.join(load(scan)['lines'])
    if library:
        out['loc layer'] = library_text(work, page['volume'])[page['library_page'] - 1]
        if library.exists():
            out['loc paddle'] = '\n'.join(load(library)['lines'])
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
    jobs = {(str(work / 'scans' / Path(page['scan']).name), page['page'], str(reading_files(work, page)[0])) for page in found}
    jobs |= {(str(work / 'library' / f"{page['volume']}.pdf"), page['library_page'], str(reading_files(work, page)[1])) for page in found if page['library_page']}
    jobs = sorted(job for job in jobs if not Path(job[2]).exists())
    print(len(jobs), 'pages to read', flush=True)
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(paddle, jobs))


# vote, score ---------------------------------------------------------------------------------------------------------
COLUMNS = ['key', 'statutes_page', 'index', 'field', 'recorded', 'status', 'name', 'gov_paddle', 'loc_layer', 'loc_paddle', 'by_eye', 'left_out_before']


def vote(work):
    signers = load(SIGNERS)
    hand = load(HAND)
    by_eye = {(row['index'], row['field']): row['name'] for row in hand['names']}
    stay_out = {*hand['not_signers'], *hand['wrong_treaty']}
    counts, rows, met = collections.Counter(), [], set()
    for row in votes(work):
        met.add((row['index'], row['field']))
        if row['index'] in hand['wrong_treaty'] or signers[row['index']].get('source') == 'read by eye':
            continue
        seen = by_eye.get((row['index'], row['field']))
        status = row['status'] if seen is None else 'read by eye'
        counts[status] += 1
        name = row['name'] if seen is None else seen
        left_out = row['field'] == 'printed' and row['index'] not in stay_out and status not in ('unchecked', 'unsettled') and (not signers[row['index']]['ok'] or 'restored' in signers[row['index']])
        counts['left out before'] += left_out
        if not left_out and (status in ('confirmed', 'unchecked') or (status == 'read by eye' and name == tidy(row['recorded']))):
            continue
        rows.append([row['page']['key'], row['page']['statutes_page'], row['index'], row['field'], row['recorded'], status, name,
                     *[row['readings'].get(reading, '') for reading in ('gov paddle', 'loc layer', 'loc paddle')], 'yes' if seen is not None else '', 'yes' if left_out else ''])
    # An English form the page prints and the list lacked: no reading can vote on it.
    for (index, field), name in by_eye.items():
        if (index, field) not in met and not signers[index].get(f'first_{field}') and index not in stay_out:
            rows.append([signers[index]['key'], signers[index]['page'], index, field, '', 'read by eye', name, '', '', '', 'yes', ''])
    with open(REVIEW, 'w', newline='', encoding='utf-8') as handle:
        csv.writer(handle, lineterminator='\n').writerows([COLUMNS, *sorted(rows, key=lambda row: row[2])])
    print(len(signers), 'signers;', dict(counts))


def picture_of(work, pdf, page):
    """The page of a PDF as a 300 dots per inch picture, drawn once."""
    image = work / 'images' / f'{Path(pdf).stem}-{page}.png'
    if not image.exists():
        image.parent.mkdir(exist_ok=True)
        subprocess.run(['pdftoppm', '-r', '300', '-gray', '-png', '-singlefile', '-f', str(page), '-l', str(page), str(pdf), str(image.with_suffix(''))], check=True)
    return image


def crop(work, pdf, page, reading, target):
    """The line of a page image that prints a name, found by PaddleOCR's box for it."""
    from PIL import Image
    if not reading.exists():
        return None
    found = load(reading)
    likely = max(zip(found['boxes'], found['lines']), key=lambda line: max((likeness(piece, target) for piece in segments(line[1]) or [line[1]]), default=0), default=None)
    if not likely:
        return None
    image = picture_of(work, pdf, page)
    whole = Image.open(image)
    scale = whole.size[0] / found['width']
    across, down = [point[0] * scale for point in likely[0]], [point[1] * scale for point in likely[0]]
    return whole.crop((max(0, int(min(across)) - 15), max(0, int(min(down)) - 6), min(whole.size[0], int(max(across)) + 30, int(min(across)) + 780), int(max(down)) + 8))


def sheets(work, statuses=('corrected', 'spacing', 'unsettled'), rows_each=24):
    """Pictures for reading the doubtful names by eye: a row for each, GovInfo's scan at the left and the Library's at
    the right, numbered as in sheets/names.json."""
    from PIL import Image, ImageDraw, ImageFont
    folder = work / 'sheets'
    folder.mkdir(exist_ok=True)
    doubtful = sorted((row for row in votes(work) if row['status'] in statuses), key=lambda row: (statuses.index(row['status']), row['index']))
    save(folder / 'names.json', [{key: row[key] for key in ('index', 'field', 'status', 'recorded', 'name', 'readings')} | {'key': row['page']['key'], 'statutes_page': row['page']['statutes_page']} for row in doubtful])
    wanted = {(work / 'scans' / Path(row['page']['scan']).name, row['page']['page']) for row in doubtful}
    wanted |= {(work / 'library' / f"{row['page']['volume']}.pdf", row['page']['library_page']) for row in doubtful if row['page']['library_page']}
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(lambda one: picture_of(work, *one), sorted(wanted)))
    font = ImageFont.load_default(22)
    for start in range(0, len(doubtful), rows_each):
        sheet = Image.new('L', (1660, rows_each * 62), 255)
        draw = ImageDraw.Draw(sheet)
        for line, row in enumerate(doubtful[start:start + rows_each]):
            page, top = row['page'], line * 62
            scan, library = reading_files(work, page)
            draw.text((4, top + 14), str(start + line), font=font, fill=0)
            for left, picture in ((60, crop(work, work / 'scans' / Path(page['scan']).name, page['page'], scan, row['name'])),
                                  (870, crop(work, work / 'library' / f"{page['volume']}.pdf", page['library_page'], library, row['name']) if library else None)):
                if picture:
                    picture.thumbnail((785, 58))
                    sheet.paste(picture, (left, top))
            draw.line((0, top + 60, 1660, top + 60), fill=180)
        sheet.save(folder / f'sheet-{start // rows_each:02d}.png')
    print(len(doubtful), 'names to read by eye')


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
    if re.sub(r'\bMc(?=[A-Z])', 'MC', name).isupper() or name.islower():  # "JAMES McDANIEL" is all capitals too
        name = ' '.join(word[:1].upper() + word[1:] for word in name.lower().split(' '))
        name = re.sub(r'\bMc([a-z])', lambda match: 'Mc' + match.group(1).upper(), name)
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
    signers, keymap, fixed, hand = load(SIGNERS), load(KEYMAP), corrections(), load(HAND)
    for row in csv.DictReader(open(REVIEW, encoding='utf-8')):
        signer = signers[int(row['index'])]
        if row['left_out_before'] and not signer['ok']:
            signer.update(ok=True, restored='2026-12-24')
    for index in hand['wrong_treaty']:
        signers[index]['ok'] = False
    for index, page in hand['pages'].items():
        signers[int(index)]['page'] = page
    headings = collections.defaultdict(dict)  # biography source -> the misread name of a nation or town -> the right one
    for row in hand['nations']:
        for signer in signers:
            if signer['key'] == row['key'] and signer['nation'] == row['read']:
                signer['first_nation'], signer['nation'] = signer['nation'], row['name']
        headings[keymap.get(row['key'], row['key'])][row['read']] = row['name']
    listed = {(signer['key'], signer['page'], signer['printed']) for signer in signers}
    signers += [{**signer, 'label': None, 'ok': True, 'source': 'read by eye'} for signer in hand['added'] if (signer['key'], signer['page'], signer['printed']) not in listed]
    changes = []  # treaty source key, statutes page, recorded, corrected
    for (index, field), name in sorted(fixed.items()):
        signer = signers[index]
        first = signer.get(f'first_{field}', signer[field])
        if (first or '') == name:
            continue
        # An English form can be missing from the list, or a place name listed as one: neither is a misread name.
        if first and name:
            changes.append((signer['key'], keymap.get(signer['key'], signer['key']), signer['page'], first, name))
        signer[f'first_{field}'], signer[field] = first, name or None
    SIGNERS.write_text(json.dumps(signers, indent=0, ensure_ascii=False) + '\n', encoding='utf-8')
    # The biography pages: a name changes where the page cites the treaty it was misread from.
    folder, moved, touched, kept = REPO / 'content/biographies', [], set(), []
    by_source = collections.defaultdict(dict)
    for _, source, _, old, new in changes:
        by_source[source][display(old)] = display(new)
    for path in sorted(folder.glob('*.yaml')):
        text = path.read_text(encoding='utf-8')
        if not any(source in text for source in [*by_source, *headings]):
            continue
        page = yaml.safe_load(text)
        sources = {event.get('source') for event in page.get('events', [])}
        for old, new in [pair for source in sources & set(headings) for pair in headings[source].items()]:
            page['lead'] = page['lead'].replace(old, new)
            for entry in [*page.get('events', []), *page.get('nations', [])]:
                if headings.get(entry.get('source'), {}).get(old) == new:
                    for field in ('text', 'named_as'):
                        if field in entry:
                            entry[field] = entry[field].replace(old, new)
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
                page = {'key': address, 'former_keys': [*page.get('former_keys', []), page['key']]} | {field: value for field, value in page.items() if field not in ('key', 'former_keys')}
                target = folder / f'{address}.yaml'
        target.write_text(yaml.safe_dump(page, sort_keys=False, allow_unicode=True, width=10000), encoding='utf-8')
        if target != path:
            path.unlink()
        touched.add(page['key'])
    print(len(changes), 'names corrected;', len(touched), 'biography pages changed;', len(moved), 'given a new address;', len(kept), 'keep theirs because the right one is taken:', kept)
    save(work / 'moved.json', moved)
    texts(work, changes)


def texts(work, changes):
    """The treaty texts with the corrected names in them, for `store`. A name is replaced on its own page only."""
    shutil.rmtree(work / 'texts', ignore_errors=True)
    (work / 'texts').mkdir()
    where = {(page['key'], page['statutes_page']): page for page in load(work / 'pages.json')}
    by_scan, missed = collections.defaultdict(list), []
    for key, _, page, old, new in changes:
        # A name listed with a word too many or too few, such as the "or" before an English form, is right in the text as it stands.
        cut = (loose(new) in loose(old) or loose(old) in loose(new)) and abs(len(loose(old)) - len(loose(new))) > 1
        if not cut and likeness(old, new) > 0.6:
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


def store(work):
    """Put the mended texts in the bucket under new keys and move their index rows. The site serves a bucket file only
    while it matches the index it was built with, so the old files stay as they are."""
    import capture_index, datetime, hashlib, mirror_captures
    bucket, today = mirror_captures.bucket_name(), datetime.date.today().isoformat()
    rows, client = capture_index.read_rows(), mirror_captures.client()
    mended, moved = {path.stem: path for path in (work / 'texts').glob('*.txt')}, 0
    for row in served_rows(set(treaty_scans().values()), rows):
        path = mended.get(Path(row['derived_from']).stem)
        if not path or 'read_signer_names.py' in row['obtained']:
            continue
        if hashlib.sha256((work / 'served' / path.name).read_bytes()).hexdigest() != row['sha256']:
            print('the served text has changed since fetch, left alone:', row['key'])
            continue
        data = path.read_bytes()
        digest, key = hashlib.sha256(data).hexdigest(), re.sub(r'(\.ocr-\d{4}-\d{2}-\d{2})?\.txt$', f'.ocr-{today}.txt', row['key'])
        if not mirror_captures.store(client, bucket, key, digest=digest, content_type='text/plain; charset=utf-8', data=data, metadata={'records': row['records'][:1000]}):
            sys.exit(f'{key} does not match after upload')
        row.update({'key': key, 'bytes': str(len(data)), 'sha256': digest,
                    'obtained': f"{row['obtained']}; signers' names and split capitals mended by scripts/biographies/read_signer_names.py, {today}"})
        moved += 1
    capture_index.write_rows(rows)
    print(moved, 'texts stored and their index rows moved')


def text_of(work, scan):
    return (work / 'served' / (Path(scan).stem + '.txt')).read_bytes().decode('utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['fetch', 'pages', 'read', 'vote', 'sheets', 'score', 'apply', 'store'])
    parser.add_argument('--work', required=True, type=Path)
    arguments = parser.parse_args()
    globals()[arguments.step](arguments.work.resolve())
