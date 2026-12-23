#!/usr/bin/env python3
"""Our own reading of a scan, checked word by word against the other readings
of the same pages (thread "Put full document text on the site", Nov. 28, 2026;
Trevor: "couldn't we run ocr with multiple passes or models and do something
similar so we don't have to rely upon external forces").

Readings:
  ours        tesseract on each page of the scan at 300 dpi (the base text)
  layer       the scan's own text layer (pdftotext), when it has one
  others      any other texts of the same document, such as the Caselaw
              Access Project's opinion text (--other, repeatable)

The vote: the texts are lined up word by word with the base (difflib on the
words' plain letters). A name is settled only by the readings' agreement (agreed_name()). Any other base word that is not an English word (wordfreq) is
replaced when another reading has, in the same place, a word that is; and
any base word is replaced when every other reading agrees on the same other
word and that word is an English word. Every change is written to a log with
its page, so a reader can check it against the scan. Words no reading reads
as an English word are listed as unsettled, for a later look (Haiku with the
page image, or a person).

Usage:
  python3 scripts/law/ocr_vote.py SCAN.pdf --other OTHER.html [--other OTHER.txt] --out DIR [--pages 1-25]
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from wordfreq import zipf_frequency

TOKEN = re.compile(r"\S+")
CORE = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")


def plain(token: str) -> str:
    found = CORE.search(token)
    return found.group(0).lower() if found else ""


def is_word(token: str) -> bool:
    core = plain(token)
    return bool(core) and (len(core) <= 2 or zipf_frequency(core.replace("’", "'"), "en") > 0)


def same_shapes(word: str) -> str:
    """The word with the letter groups that print alike written one way, so "tlie" and "the" compare equal."""
    for group, letter in (("li", "h"), ("rn", "m"), ("cl", "d"), ("ii", "n"), ("vv", "w")):
        word = word.replace(group, letter)
    return word


def close(token: str, other: str) -> bool:
    """Whether another reading's word looks like a misreading of this one: nearly the same letters, nearly the same length."""
    one, two = plain(token), plain(other)
    if len(CORE.findall(other)) != 1 or len(two) < 3 or abs(len(one) - len(two)) > 2:
        return False
    return difflib.SequenceMatcher(None, one, two).ratio() >= 0.6 or same_shapes(one) == same_shapes(two)


def letters(token: str) -> str:
    """The token's letters and figures alone, for telling whether two readings of a name agree."""
    return re.sub(r"[^a-z0-9]", "", token.lower())


def name_like(token: str) -> bool:
    """Whether the word may be a name, which no word list can check: it starts with a capital and is not an English
    word, or it is joined with two or more hyphens or has a hyphened part that is not an English word, as Native names
    are printed ("Hopoie", "Ta-tchan-koo-wash-tay", "wau-pon-eh-see")."""
    found = CORE.search(token)
    if not found:
        return False
    core = found.group(0)
    parts = core.split("-")
    if len(parts) > 1:
        return len(parts) > 2 or any(part and not is_word(part) for part in parts)
    return core[0].isupper() and not is_word(core)


def agreed_name(token: str, candidates: list[tuple[str, str]], base_engine: str = "") -> str | None:
    """The reading to put in place of a name, or None to keep it. A name is settled by the readings' agreement and
    never by the word list: until Dec. 23, 2026 one reading's English word was enough, which turned a right "Hopoie"
    into "Hopple" and "Chonkey" into "Monkey". Another spelling needs two readings that agree on it and more readings
    than keep the base's. One reading alone counts only for an English word nearly the same as the base's ("Laranie",
    "Laramie"; a common word may differ a little more), when no reading keeps the base's.

    Each candidate is (engine, word). Two readings by one engine, such as tesseract's of the page as scanned and
    cleared, make the same mistakes, so they count as one."""
    kept = len({engine for engine, candidate in candidates if letters(candidate) == letters(token)} - {base_engine})
    counts: dict[str, list[str]] = {}
    engines: dict[str, set[str]] = {}
    for engine, candidate in candidates:
        if letters(candidate) and letters(candidate) != letters(token):
            counts.setdefault(letters(candidate), []).append(candidate)
            engines.setdefault(letters(candidate), set()).add(engine)
    if not counts:
        return None
    most = max(counts, key=lambda found: (len(engines[found]), len(counts[found])))
    best = counts[most]
    if len(engines[most]) >= 2 and len(engines[most]) > kept and difflib.SequenceMatcher(None, letters(token), letters(best[0])).ratio() >= 0.6:
        return max(set(best), key=best.count)
    if not kept and "-" not in token:
        def sure(word: str) -> bool:
            likeness, known = difflib.SequenceMatcher(None, plain(token), plain(word)).ratio(), zipf_frequency(plain(word), "en")
            return close(token, word) and ((known >= 4.5 and likeness >= 0.75) or (known >= 1 and likeness >= 0.85))
        common = [found for found in counts.values() if sure(found[0])]
        if len(common) == 1:
            return common[0][0]
    return None


# A capital set wide of the rest of its word, which GovInfo's text layers read as two ("W au-pon-eh-see", "N aw-geh-say").
# A and I are words on their own and O starts names printed apart ("O nee"), so they are left.
SPLIT_CAPITAL = re.compile(r"(?<![\w.'’-])([B-HJ-NP-Z])[ ]([a-z][a-z]*(?:['’-][A-Za-z'’-]*)?)(?![\w])")


def joined_capitals(text: str) -> str:
    """The text with a word's first letter put back on it, where the rest is no word by itself: part of a hyphened name,
    or letters that make a common word with the capital and none without it."""
    def join(match: re.Match) -> str:
        capital, rest = match.group(1), match.group(2)
        parts = [part for part in rest.split("-") if part]
        if len(parts) > 1:
            whole = len(parts) > 2 or min(zipf_frequency(part, "en") for part in parts) < 3.5
        elif zipf_frequency(rest, "en") < 1.5:
            whole = zipf_frequency(capital + rest, "en") >= 2.0 or (len(rest) >= 4 and not is_word(rest))
        else:
            whole = zipf_frequency(capital + rest, "en") >= 3.0 and (zipf_frequency(rest, "en") < 3.0 or capital + rest == "The")
        return capital + rest if whole else match.group(0)
    return SPLIT_CAPITAL.sub(join, text)


def page_count(pdf: Path) -> int:
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True)
    found = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
    if not found:
        raise ValueError(f"pdfinfo cannot read the PDF: {info.stderr.strip()[:200]}")
    return int(found.group(1))


def our_reading(pdf: Path, page: int, folder: Path) -> str:
    image = folder / f"page-{page}"
    subprocess.run(["pdftoppm", "-r", "300", "-gray", "-f", str(page), "-l", str(page), "-singlefile", str(pdf), str(image)], check=True)
    run = subprocess.run(["tesseract", f"{image}.pgm", "-", "-l", "eng", "--psm", "3"], capture_output=True, text=True,
                         env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    (folder / f"page-{page}.pgm").unlink(missing_ok=True)
    return run.stdout


# Tesseract's names for the languages scripts/review/word_check.py finds; English is read alongside each.
TESSERACT_LANGUAGES = {"en": "eng", "es": "spa+eng", "fr": "fra+eng", "it": "ita+eng", "de": "deu+eng", "pt": "spa+eng"}
# Dotted leaders in tables ("Navy, paymaster.......") come out of tesseract as runs of e, c and s ("eccsscnccees").
LEADER = re.compile(r"(?<![A-Za-z])[ecsnaorwvu]{4,}(?![A-Za-z])")
# A stretch of leader dots read as short letter groups, dashes and figures ("cece nese eee n ence ..... ").
LEADER_RUN = re.compile(r"(?<![A-Za-z0-9])[ecsnaorwvu.\-+,'·|:]+(?:[ \t]+[ecsnaorwvu.\-+,'·|:]+)+(?![A-Za-z0-9])")


def render(pdf: Path, page: int, folder: Path, dpi: int = 300, longest: int = 4400) -> Path:
    """The page as a grayscale image, at 300 dpi unless that would make its longer side more than 4,400 pixels (a
    scan whose images say 72 dpi has pages 13 by 22 inches, and at 300 dpi each image would take gigabytes to read)."""
    info = subprocess.run(["pdfinfo", "-f", str(page), "-l", str(page), str(pdf)], capture_output=True, text=True).stdout
    size = re.search(r"Page\s+\d+\s+size:\s+([\d.]+)\s+x\s+([\d.]+)", info)
    if size:
        inches = max(float(size.group(1)), float(size.group(2))) / 72
        dpi = max(min(dpi, int(longest / inches)), 100)
    image = folder / f"page-{page}"
    subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-f", str(page), "-l", str(page), "-singlefile", str(pdf), str(image)], check=True)
    return Path(f"{image}.pgm")


def without_show_through(image: Path, level: int = 170) -> Path:
    """The page in black and white, every pixel lighter than the level made white. Most Serial Set scans show the
    other side of the leaf faintly through the paper; tesseract reads that mirrored text as gibberish (a blank back
    page of Rep. No. 101, 26th Cong., 1st Sess. (1840) gave 134 words of it), and this removes it."""
    from PIL import Image
    out = image.with_name(image.stem + "-clear.png")
    Image.open(image).point(lambda value: 255 if value > level else 0).convert("1").save(out)
    return out


def tesseract(image: Path, languages: str = "eng") -> str:
    return subprocess.run(["tesseract", str(image), "-", "-l", languages, "--psm", "3"], capture_output=True, text=True,
                          env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout


ENGINE: dict = {}


def paddle_engine():
    """PaddleOCR's PP-OCRv6 small models on ONNX Runtime, through RapidOCR 3 (package rapidocr), one thread; None when
    the package is not installed. On the 28 failing pages of the Dec. 13, 2026 sample (research/ocr/benchmark/) it
    misread 12.0% of words alone, where our whole earlier vote misread 15.0% and the old RapidOCR 1.2.3 models 19.5%."""
    if "paddle" not in ENGINE:
        try:
            import logging
            from rapidocr import ModelType, OCRVersion, RapidOCR
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
            ENGINE["paddle"] = RapidOCR(params={
                "Det.ocr_version": OCRVersion.PPOCRV6, "Rec.ocr_version": OCRVersion.PPOCRV6,
                "Det.model_type": ModelType.SMALL, "Rec.model_type": ModelType.SMALL,
                "EngineConfig.onnxruntime.intra_op_num_threads": 1, "EngineConfig.onnxruntime.inter_op_num_threads": 1})
        except ImportError:
            ENGINE["paddle"] = None
    return ENGINE["paddle"]


def in_reading_order(boxes: list, texts: list[str], width: int) -> str:
    """The lines an engine found, as a reader reads them: top to bottom, and a page set in two or more columns
    column by column. A gutter is a band of the page's width that no line crosses within a stretch of the page; a
    line wider than a column (a heading, a table row) ends the stretch, so the columns above it are read before it.
    Lines side by side at the same height (a table row's cells) are joined on one line."""
    items = []
    for box, text in zip(boxes, texts):
        xs, ys = [point[0] for point in box], [point[1] for point in box]
        items.append((min(xs), max(xs), min(ys), max(ys), text))
    items.sort(key=lambda item: (item[2] + item[3]) / 2)

    def gutters(group: list) -> list[float]:
        if len(group) < 6:
            return []
        cover = [0] * (width // 10 + 2)
        for left, right, *_ in group:
            for cell in range(int(left) // 10, int(right) // 10 + 1):
                cover[cell] += 1
        found, run = [], None
        body = [index for index, count in enumerate(cover) if count]
        if not body:
            return []
        for index in range(body[0], body[-1] + 1):
            if cover[index] == 0:
                run = index if run is None else run
            else:
                if run is not None and index - run >= max(2, width // 400):
                    left = sum(1 for item in group if item[1] <= run * 10)
                    right = sum(1 for item in group if item[0] >= index * 10)
                    if left >= 3 and right >= 3:
                        found.append((run + index) * 5)
                run = None
        return found

    def lines_of(group: list) -> list[str]:
        out, row, row_bottom = [], [], None
        for item in group:
            middle = (item[2] + item[3]) / 2
            if row and middle > row_bottom:
                out.append("   ".join(text for *_, text in sorted(row)))
                row = []
            if not row:
                row_bottom = item[3]
            row.append(item)
        if row:
            out.append("   ".join(text for *_, text in sorted(row)))
        return out

    # Stretches between lines that cross every gutter of the page.
    page_gutters = gutters(items)
    if not page_gutters:
        return "\n".join(lines_of(items))
    lines, stretch = [], []

    def flush() -> None:
        edges = [0, *gutters(stretch), width + 1]
        for left_edge, right_edge in zip(edges, edges[1:]):
            column = [item for item in stretch if left_edge <= (item[0] + item[1]) / 2 < right_edge]
            lines.extend(lines_of(column))
        stretch.clear()

    for item in items:
        if any(item[0] < gutter < item[1] for gutter in page_gutters):
            flush()
            lines.extend(lines_of([item]))
        else:
            stretch.append(item)
    flush()
    return "\n".join(lines)


def second_reading(image: Path) -> str:
    """The page read by a second engine, PaddleOCR (paddle_engine()), in reading order; empty when the package is not
    installed."""
    return paddle_read(image)[0]


def paddle_read(image: Path) -> tuple[str, bool]:
    """PaddleOCR's reading of the page in reading order, and whether the page lies sideways: most of its text (by
    letters) in boxes taller than they are wide, as on a Federal Register page set landscape across a portrait leaf."""
    engine = paddle_engine()
    if engine is None:
        return "", False
    from PIL import Image
    width = Image.open(image).size[0]
    found = engine(str(image))
    if not found.txts:
        return "", False
    boxes = [[tuple(point) for point in box] for box in found.boxes]
    tall = sum(len(text) for box, text in zip(boxes, found.txts)
               if max(y for _, y in box) - min(y for _, y in box) > 1.5 * (max(x for x, _ in box) - min(x for x, _ in box)))
    return in_reading_order(boxes, list(found.txts), width), tall > 0.5 * sum(len(text) for text in found.txts)


def upright(image: Path, language: str = "en") -> tuple[Path, str]:
    """The page turned upright when PaddleOCR finds it sideways (turned each way, the one whose reading has more
    well-read words wins), and PaddleOCR's reading of it."""
    text, sideways = paddle_read(image)
    if not sideways:
        return image, text
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review"))
    from word_check import misread as measure
    from PIL import Image
    best = (image, text, -1)
    for angle in (90, 270):
        turned = image.with_name(f"{image.stem}-{angle}.png")
        Image.open(image).rotate(angle, expand=True).save(turned)
        reading, _ = paddle_read(turned)
        words, bad, _ = measure(reading, language)
        if words - 2 * bad > best[2]:
            if best[0] != image:
                best[0].unlink(missing_ok=True)
            best = (turned, reading, words - 2 * bad)
        else:
            turned.unlink(missing_ok=True)
    return best[0], best[1]


def without_leaders(text: str, language: str = "en") -> str:
    """The text with tesseract's readings of dotted leaders put back as dots."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review"))
    from word_check import is_read
    text = LEADER.sub(lambda match: match.group(0) if is_read(match.group(0), language) else "." * len(match.group(0)), text)

    def run(match: re.Match) -> str:
        found = match.group(0)
        words = re.findall(r"[a-z]+", found)
        dots = sum(found.count(mark) for mark in ".-")
        common = sum(1 for word in words if len(word) >= 3 and zipf_frequency(word, language) >= 3.0)
        if len(found) >= 10 and words and ((dots >= 3 and common <= len(words) / 3) or (len(words) >= 4 and not common)):
            return found[0] + "." * (len(found) - 2) + found[-1] if found[0] == " " or found[-1] == " " else "." * len(found)
        return found
    return LEADER_RUN.sub(run, text)


def read_page(pdf: Path, page: int, folder: Path, layer: str = "") -> dict:
    """Our best reading of one page, from every reading we have of it:

      clear   tesseract on the page with the show-through removed (the base), in the page's language
      plain   tesseract on the page as scanned, which keeps faint print the clearing can lose
      second  PaddleOCR (PP-OCRv6) on the page as scanned, its lines in reading order
      layer   the scan's own text layer, when it has one

    The base is the clear reading, unless it lost much of what the plain reading found in good words (faint print),
    or PaddleOCR's reading scores better (well-read words less twice the misread ones, in any case). Then the vote (vote()) mends the base's misread words from the other readings. On a page where every reading
    misses most words (a Native-language dictionary, a page of names), the base is kept unvoted, so an English word is
    never put in place of a word of another language."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review"))
    from word_check import misread as measure, page_language
    image = render(pdf, page, folder)
    language = page_language(layer) if layer.strip() else "en"
    turned, second = upright(image, language)
    if turned != image:
        image.unlink(missing_ok=True)
        image = turned
    plain = tesseract(image, TESSERACT_LANGUAGES[language])
    if not layer.strip():
        language = page_language(plain)
        if language != "en":
            plain = tesseract(image, TESSERACT_LANGUAGES[language])
    clear_image = without_show_through(image)
    clear = without_leaders(tesseract(clear_image, TESSERACT_LANGUAGES[language]), language)
    plain = without_leaders(plain, language)
    clear_image.unlink(missing_ok=True)
    (clear_words, _, _), (plain_words, plain_bad, _) = measure(clear, language), measure(plain, language)
    base, other, name = clear, plain, "tesseract-clear"
    if clear_words < 0.7 * plain_words and plain_bad / max(plain_words, 1) < 0.2:
        base, other, name = plain, clear, "tesseract-plain"
    if max(clear_words, plain_words) < 40:
        # Faint or broken print (a 1939 constitution scanned in black and white, its strokes broken): tesseract finds
        # almost nothing until the strokes are thickened.
        from PIL import Image, ImageFilter
        thick_image = image.with_name(image.stem + "-thick.png")
        Image.open(image).filter(ImageFilter.MinFilter(3)).save(thick_image)
        thick = without_leaders(tesseract(thick_image, TESSERACT_LANGUAGES[language]), language)
        thick_image.unlink(missing_ok=True)
        thick_words, thick_bad, _ = measure(thick, language)
        if thick_words >= 2 * max(clear_words, plain_words, 10) and thick_bad / thick_words < 0.35:
            base, other, name = thick, base, "tesseract-thick"
    image.unlink(missing_ok=True)
    # PaddleOCR's reading is the base when it holds more well-read words, less its misread ones, counted in any case,
    # than tesseract's (tables with dotted leaders, degraded typewriter pages, speckled scans, sideways pages);
    # tesseract's stays the base on the rest, where it finds lines PaddleOCR skips.
    from word_check import misread_any_case
    base_words, base_bad = misread_any_case(base, language)
    second_words, second_bad = misread_any_case(second, language) if second.strip() else (0, 0)
    # On a page of names (a treaty's signers), which the word count cannot tell apart, PaddleOCR's is the base when the
    # two are about even: of 210 signers' names on seven Statutes at Large pages it read 206 right, tesseract 158.
    many_names = sum(name_like(word) for word in TOKEN.findall(second)) >= 8
    if second.strip() and second_words - 2 * second_bad > (0.95 if many_names else 1) * (base_words - 2 * base_bad):
        base, second, name = second, base, "paddleocr"
    base_engine = "paddleocr" if name == "paddleocr" else "tesseract"
    others = [(engine, TOKEN.findall(joined_capitals(text))) for engine, text in
              (("layer", layer), ("tesseract" if name == "paddleocr" else "paddleocr", second), ("tesseract", other)) if text.strip()]
    base_words, base_bad, _ = measure(base, language)
    layer_words, layer_bad, _ = measure(layer, language) if layer.strip() else (0, 0, language)
    foreign = base_bad / max(base_words, 1) > 0.25 and (not layer_words or layer_bad / layer_words > 0.25)
    base = joined_capitals(base)
    text, changes, unsettled = (base, [], []) if foreign else vote(base, [words for _, words in others], [engine for engine, _ in others], base_engine)
    words, bad, _ = measure(text, language)
    return {"text": text, "language": language, "words": words, "misread": bad, "changes": changes, "unsettled": unsettled,
            "layer_words": layer_words, "layer_misread": layer_bad, "voted": not foreign, "base": name,
            "engines": ["tesseract-clear", "tesseract-plain"] + (["tesseract-thick"] if name == "tesseract-thick" else []) + (["paddleocr"] if second.strip() else []) + (["layer"] if layer.strip() else [])}


def layer_reading(pdf: Path, page: int) -> str:
    return subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), str(pdf), "-"], capture_output=True, text=True).stdout


def text_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".html", ".htm"):
        text = re.sub(r"(?is)<(script|style|header)\b.*?</\1>", " ", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return text


def aligned(base: list[str], other: list[str]) -> dict[int, str]:
    """For each base word position, the other reading's word in the same place, when the two line up one for one."""
    matcher = difflib.SequenceMatcher(None, [plain(token) for token in base], [plain(token) for token in other], autojunk=False)
    found: dict[int, str] = {}
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag in ("equal", "replace") and a2 - a1 == b2 - b1:
            for offset in range(a2 - a1):
                found[a1 + offset] = other[b1 + offset]
    return found


def vote(base_text: str, others: list[list[str]], engines: list[str] | None = None, base_engine: str = "") -> tuple[str, list[dict], list[str]]:
    """The base text with its misread words mended from the other readings; engines names what read each of them."""
    engines = engines or [str(number) for number in range(len(others))]
    lines = base_text.split("\n")
    flat: list[tuple[int, int, str]] = []
    for line_number, line in enumerate(lines):
        for match in TOKEN.finditer(line):
            flat.append((line_number, match.start(), match.group(0)))
    base = [token for _, _, token in flat]
    maps = [aligned(base, other) for other in others]
    changes, unsettled = [], []
    replaced = list(base)
    # Words split across lines ("territo-" / "ries") are left as printed: each half is not a word on its own.
    split = set()
    for index, (line_number, _, token) in enumerate(flat):
        if token.endswith("-") and index + 1 < len(flat) and flat[index + 1][0] != line_number:
            split.update({index, index + 1})
    for index, token in enumerate(base):
        if index in split or len(CORE.findall(token)) != 1:
            continue
        candidates = [found[index] for found in maps if index in found]
        if candidates and all(plain(candidate) == plain(token) for candidate in candidates):
            continue  # every reading agrees: a name, a Latin or old word, not a misreading
        alternatives = [candidate for candidate in candidates if plain(candidate) and plain(candidate) != plain(token)]
        choice = None
        if name_like(token):
            name = agreed_name(token, [(engine, found[index]) for engine, found in zip(engines, maps) if index in found], base_engine)
            if name is None:
                if not any(letters(candidate) == letters(token) for candidate in candidates):
                    unsettled.append(token)
                continue
            if not is_word(name) or name_like(name):
                # A name is taken as the agreeing readings print it.
                new = name
                replaced[index] = new
                changes.append({"was": token, "now": new, "readings": candidates})
                continue
            choice = name
        elif plain(token) and not is_word(token):
            words = [candidate for candidate in alternatives if is_word(candidate) and close(token, candidate)]
            if words:
                choice = max(set(words), key=words.count)
            elif not any(is_word(candidate) for candidate in candidates):
                unsettled.append(token)
        elif alternatives and len(alternatives) == len(maps) >= 2 and len({plain(c) for c in alternatives}) == 1 and is_word(alternatives[0]) and close(token, alternatives[0]):
            choice = alternatives[0]
        if choice:
            core_old, core_new = CORE.search(token), CORE.search(choice)
            word = core_new.group(0) if core_new else choice
            if core_old:
                # Keep the base's capitals (a small-caps heading read as "Inprans" stays "Indians"), not the other reading's.
                old_core = core_old.group(0)
                word = word.upper() if old_core.isupper() and len(old_core) > 1 else word.capitalize() if old_core[0].isupper() else word.lower()
            new = token[: core_old.start()] + word + token[core_old.end():] if core_old else choice
            replaced[index] = new
            changes.append({"was": token, "now": new, "readings": candidates})
    out_lines = [list(line) for line in lines]
    for (line_number, start, token), new in sorted(zip(flat, replaced), key=lambda item: (-item[0][0], -item[0][1])):
        if new != token:
            out_lines[line_number][start:start + len(token)] = list(new)
    return "\n".join("".join(line) for line in out_lines), changes, unsettled


def misread_share(text: str) -> float:
    words = [token for token in TOKEN.findall(text) if len(plain(token)) >= 3 and plain(token).islower() and token[:1].islower()]
    return sum(1 for token in words if not is_word(token)) / max(len(words), 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scan")
    parser.add_argument("--other", action="append", default=[])
    parser.add_argument("--out", required=True)
    parser.add_argument("--pages")
    args = parser.parse_args()
    pdf, out = Path(args.scan), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    total = page_count(pdf)
    first, last = (int(part) for part in args.pages.split("-")) if args.pages else (1, total)
    other_words = [TOKEN.findall(text_of(Path(path))) for path in args.other]
    pages_out, log, unsettled_all = [], [], []
    before_ours, before_layer = [], []
    with tempfile.TemporaryDirectory() as folder:
        for page in range(first, last + 1):
            ours = our_reading(pdf, page, Path(folder))
            layer = layer_reading(pdf, page)
            before_ours.append(ours)
            before_layer.append(layer)
            readings = [TOKEN.findall(layer)] + other_words
            text, changes, unsettled = vote(ours, [reading for reading in readings if reading])
            pages_out.append(text)
            log.extend({"page": page, **change} for change in changes)
            unsettled_all.extend({"page": page, "word": word} for word in unsettled)
    final = "\f".join(pages_out)
    (out / "voted.txt").write_text(final, encoding="utf-8")
    (out / "ours.txt").write_text("\f".join(before_ours), encoding="utf-8")
    (out / "changes.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "unsettled.json").write_text(json.dumps(unsettled_all, ensure_ascii=False, indent=1), encoding="utf-8")
    report = {
        "pages": last - first + 1,
        "misread_share": {"layer": round(misread_share("\n".join(before_layer)), 4), "ours": round(misread_share("\n".join(before_ours)), 4),
                          "voted": round(misread_share(final), 4)},
        "others": {path: round(misread_share(text_of(Path(path))), 4) for path in args.other},
        "changes": len(log), "unsettled": len(unsettled_all),
    }
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
