"""Mend four kinds of misread words in the stored texts of scans, by script (Dec. 24, 2026).

  split capitals   A word's first letter set apart from it ("M unicipal", "F ederal R egister"), which many scans' text layers do, so
                   a search for the word misses it. ocr_vote.joined_capitals() knows the pattern; here, over texts of every kind, a
                   letter is joined only when it makes a common English word, so scraps of misread tables and lettered outlines
                   ("Class B nonimmigrants") stay as they are, and pages that are mostly not English (the Choctaw, Chickasaw and
                   Mvskoke laws, where "W vcenvt" may be right) are left alone.
  capital I        A capital "I" read as a small "l" ("lndian", "loway"): ocr_vote.with_capital_i().
  harmed names     A name the scan's own text layer had right and our reading of the page in December 2026 has wrong ("Davin" for
                   "David", "IGWA" for "ICWA"): that pass took one engine's word over a right name. The layer's word goes back
                   when the text prints it elsewhere, more often than ours, and it is much the likelier word (likelier()).
  nations' names   A nation's name with a letter read as one that looks like it ("Clierokees", "Porno Indians"): the reviewed list in
                   research/ocr/misread-nation-names.csv, by ocr_vote.with_nations_names().

The Federal Register's documents of 1936 to 1993 are being cut again from their pages, with the capitals joined as the last step
there, so their texts are left out.

Steps, with their files in --work DIR:
  find     read every scan text in the bucket, write the mended ones to DIR/texts, and list every changed word with its count in
           research/reviews/<day>-mended-scan-words.csv, except the words of files held back for privacy; --skip leaves out the
           texts of an ocr_scans.py request, whose own write step mends the names
  store    upload the mended texts under new keys and move their capture index rows

Usage: python3 scripts/captures/mend_scan_texts.py <step> --work DIR [--skip REQUEST]
"""
import argparse, collections, concurrent.futures, csv, datetime, difflib, functools, hashlib, json, multiprocessing, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / 'scripts' / folder) for folder in ('captures', 'law', 'review')]
import capture_index, mirror_captures, ocr_vote, word_check  # noqa: E402
from wordfreq import zipf_frequency  # noqa: E402

DAY = datetime.date.today().isoformat()
FOREIGN = 0.25  # a page with this share of words no list knows is not English
STAMP = re.compile(r'(\.ocr-\d{4}-\d{2}-\d{2})?\.txt$')
bucket_client = functools.cache(mirror_captures.client)  # one for each process


def joined(page: str) -> tuple[str, list[tuple[str, str]]]:
    """The page with its split words joined, and what changed."""
    if not ocr_vote.SPLIT_CAPITAL.search(page) and not ocr_vote.CAPITAL_I.search(page):
        return page, []
    words, misread, _ = word_check.misread(page)
    if words >= 20 and misread / words > FOREIGN:
        return page, []
    changes = []

    def join(match: re.Match) -> str:
        whole = ocr_vote.joined_capitals(f' {match.group(0)} ').strip()
        if whole == match.group(0) or '-' in whole or zipf_frequency(whole, 'en') < 2.5:
            return match.group(0)
        changes.append((match.group(0), whole))
        return whole

    def capital(match: re.Match) -> str:
        whole = ocr_vote.with_capital_i(match.group(0))
        if whole != match.group(0):
            changes.append((match.group(0), whole))
        return whole
    return ocr_vote.CAPITAL_I.sub(capital, ocr_vote.SPLIT_CAPITAL.sub(join, page)), changes


def bare(token: str) -> str:
    return re.sub(r'^\W+|\W+$', '', token)


def likelier(old: str, new: str, counts: collections.Counter) -> bool:
    """Whether the layer's word is right and ours a misreading of it. Two words that differ by an ending, or that are both
    common ("Archaeology", "Archeology"), are left as our reading has them, since either may be on the page."""
    ending = old.startswith(new) and ocr_vote.is_word(new) or new.startswith(old) or new.lower().endswith(old.lower())
    if counts[old] < 2 or counts[old] <= counts[new] or ending or re.search(r'[a-z][lI][A-Z]|-l', old):
        return False
    was, now = zipf_frequency(old, 'en'), zipf_frequency(new, 'en')
    if not now and counts[old] >= 3 and counts[new] == 1 and not ocr_vote.uneven(old):
        return True  # a name no list knows ("Winnibigoshish"), printed again and again, against a spelling found once
    if now and counts[new] >= 2 and counts[old] < 10 * counts[new]:
        return False  # an abbreviation or a Latin name may be right ("Lond.", "pennsylvanica")
    return was >= 1.5 and (was - now >= 1.5 or now < 1.5 < was - now + 1.5 or counts[old] >= 20 and counts[old] >= 10 * counts[new])


def restored(page: str, layer: str, counts: collections.Counter) -> tuple[str, list[tuple[str, str]]]:
    """The page as we read it, with the names the layer had right put back, and what changed."""
    ours, theirs = list(ocr_vote.TOKEN.finditer(page)), layer.split()
    if len(ours) > 6000:
        return page, []
    changes, spans = [], []
    pairs = difflib.SequenceMatcher(None, [bare(token).lower() for token in theirs], [bare(token.group(0)).lower() for token in ours], autojunk=False)
    for tag, first, last, start, end in pairs.get_opcodes():
        if tag != 'replace' or not last - first == end - start <= 3:
            continue
        for old, token in zip(map(bare, theirs[first:last]), ours[start:end]):
            new = bare(token.group(0))
            if (re.fullmatch(r"[A-Z][A-Za-z'’-]{3,}", old) and re.fullmatch(r"[A-Za-z0-9'’-]+", new) and ocr_vote.letters(old) != ocr_vote.letters(new)
                    and difflib.SequenceMatcher(None, ocr_vote.letters(old), ocr_vote.letters(new)).ratio() >= 0.6 and likelier(old, new, counts)):
                at = token.start() + token.group(0).index(new)
                spans.append((at, at + len(new), old))
                changes.append((new, old))
    for start, end, old in reversed(spans):
        page = page[:start] + old + page[end:]
    return page, changes


def text_of(key: str) -> str:
    return bucket_client().get_object(Bucket=mirror_captures.bucket_name(), Key=key)['Body'].read().decode('utf-8', 'replace')


def one(job: tuple[str, str, list[int]]) -> tuple[str, list[tuple[str, str]]]:
    key, target, reread = job
    try:
        text = text_of(key)
    except bucket_client().exceptions.NoSuchKey:  # taken down since the index was read
        return key, []
    pages, changes = text.split('\f'), []
    if reread:
        layer, counts = text_of(STAMP.sub('.txt', key)).split('\f'), collections.Counter(map(bare, text.split()))
        for number in reread:
            if number <= min(len(pages), len(layer)):
                pages[number - 1], found = restored(pages[number - 1], layer[number - 1], counts)
                changes += found
    for index, page in enumerate(pages):
        pages[index], found = joined(page)
        changes += found
    text = ocr_vote.with_nations_names('\f'.join(pages), changes)
    if changes:
        Path(target).write_bytes(text.encode('utf-8'))
    return key, changes


def reread_pages() -> dict[str, list[int]]:
    """The pages of each scan that the December 2026 passes read again and replaced, from their logs."""
    pages = collections.defaultdict(set)
    for log in (REPO / 'research' / 'ocr').glob('2026-12-0*-pages.csv'):
        with log.open(encoding='utf-8', newline='') as handle:
            for row in csv.DictReader(handle):
                if row['outcome'] == 'replaced' and row['page'].isdigit():
                    pages[row['key']].add(int(row['page']))
    return {key: sorted(numbers) for key, numbers in pages.items()}


def local(work: Path, key: str) -> Path:
    return work / 'texts' / key.replace('/', '__')


def recut(row: dict) -> bool:
    return bool(re.match(r'federal-register/19[3-9]\d/', row['key']))


def held_for_privacy(row: dict) -> bool:
    return row['redistribution'] == 'no' and 'privacy' in row['rights'].lower()


def find(work: Path, skip: Path | None = None) -> None:
    (work / 'texts').mkdir(parents=True, exist_ok=True)
    reread = reread_pages()
    left_out = {scan.get('text') for scan in json.loads(skip.read_text(encoding='utf-8'))['scans']} if skip else set()
    rows = [row for row in capture_index.read_rows() if row['key'].endswith('.txt') and row['derived_from'] and not recut(row)
            and row['key'] not in left_out]
    held = {row['key'] for row in rows if held_for_privacy(row)}
    jobs = [(row['key'], str(local(work, row['key'])), reread.get(row['derived_from'], []) if '.ocr-2026-12-0' in row['key'] else []) for row in rows]
    # What each text's reading found, kept as it comes, so a stopped run goes on where it was.
    log = work / 'read.jsonl'
    done = dict(json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()) if log.exists() else {}
    with multiprocessing.Pool(8) as pool, log.open('a', encoding='utf-8') as handle:
        for key, changes in pool.imap_unordered(one, [job for job in jobs if job[0] not in done], chunksize=5):
            done[key] = changes
            handle.write(json.dumps([key, changes], ensure_ascii=False) + '\n')
            handle.flush()
    found = [(key, changes) for key, changes in done.items() if changes]
    with (REPO / 'research' / 'reviews' / f'{DAY}-mended-scan-words.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['key', 'was', 'now', 'times'])
        for key, changes in sorted(item for item in found if item[0] not in held):
            for (was, now), times in sorted(collections.Counter(map(tuple, changes)).items()):
                writer.writerow([key, was, now, times])
    print(f'{len(rows)} texts read; {sum(len(changes) for _, changes in found)} words mended in {len(found)}')


def store(work: Path) -> None:
    """The site serves a bucket file only while it matches the index it was built with, so the old files stay."""
    rows, client, bucket = capture_index.read_rows(), mirror_captures.client(), mirror_captures.bucket_name()

    def put(row: dict) -> dict:
        """The row as it reads once its mended text is in the bucket."""
        data = local(work, row['key']).read_bytes()
        digest, key = hashlib.sha256(data).hexdigest(), STAMP.sub(f'.ocr-{DAY}.txt', row['key'])
        if key == row['key']:
            sys.exit(f'{key} was already written today, and the site may be serving it')
        if not mirror_captures.store(client, bucket, key, digest=digest, content_type='text/plain; charset=utf-8', data=data, metadata={'records': row['records'][:1000]}):
            sys.exit(f'{key} does not match after upload')
        return {'key': key, 'bytes': str(len(data)), 'sha256': digest,
                'obtained': f"{row['obtained']}; misread words mended by scripts/captures/mend_scan_texts.py, {DAY}"}

    texts = {path.name for path in (work / 'texts').iterdir()}
    mended = [row for row in rows if local(work, row['key']).name in texts]
    with concurrent.futures.ThreadPoolExecutor(10) as pool:  # every upload is checked before the index changes
        moved = list(pool.map(put, mended))
    new_keys = {row['key']: new['key'] for row, new in zip(mended, moved)}
    for row, new in zip(mended, moved):
        row.update(new)
    capture_index.write_rows(rows)
    capture_index.carry_holds(new_keys)
    print(f'{len(mended)} texts stored and their index rows moved')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('find', 'store'))
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--skip', type=Path)
    options = parser.parse_args()
    if options.step == 'find':
        find(options.work, options.skip)
    else:
        store(options.work)
