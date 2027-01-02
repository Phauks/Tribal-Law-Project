#!/usr/bin/env python3
"""Test a Word file against part 10 of the drafting standards, which sets the look of the page, and rule 4.6 on plain type.

The file has to use the styles that build_documents.py makes: "Code Heading" for a section heading and "Code Level 1" to "Code Level 3" for the text of the law.

Usage: python3 check_layout.py FILE.docx [FILE.docx ...]

Rules 10.1 to 10.3, 10.10 and 10.12 need a reader, and so do the parts of 10.5, 10.6, 10.9 and 10.11 that depend on what the words are for.
"""
import re
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

FONT = "Atkinson Hyperlegible Next"
SIZES = {36, 20, 14, 11, 9}
# Where the letter or number of each level starts, and where its words start, in inches (rule 10.7).
LEVELS = {"Code Level 1": (0.25, 0.75), "Code Level 2": (0.75, 1.25), "Code Level 3": (1.25, 1.75)}
LEFT = ("Heading", "Code Heading", "Code Label", "Table Text", "Rule Source", "Part ", "Title Continued")


def setting(style, read):
    """A style's value, or the nearest one it is based on."""
    while style is not None:
        value = read(style)
        if value is not None:
            return value
        style = style.base_style
    return None


def check(path):
    document, found = Document(path), []

    def add(rule, place, problem):
        found.append((rule, " ".join(place.split())[:70], problem))

    def check_paragraph(paragraph, body=True):
        text, style = paragraph.text, paragraph.style
        if not text.strip():
            return
        for run in paragraph.runs:
            if not run.text.strip():
                continue
            font = run.font.name or setting(style, lambda item: item.font.name)
            size = run.font.size or setting(style, lambda item: item.font.size)
            if font != FONT:
                add("10.4", text, f"the typeface is {font}")
            if size is None or size.pt not in SIZES:
                add("10.5", text, f"the type is {size.pt if size else 'no set'} points")
            if style.name in LEVELS and any((run.bold, run.italic, run.underline, run.font.strike, run.font.double_strike)):
                add("4.6", text, "bold, italic, underlined or struck-through type in the text of the law")
        if re.search(r"\S {2,}\S", text):
            add("10.8", text, "more than one space in a row")
        alignment = paragraph.alignment if paragraph.alignment is not None else setting(style, lambda item: item.paragraph_format.alignment)
        if style.name in LEVELS:
            form = {name: getattr(paragraph.paragraph_format, name) if getattr(paragraph.paragraph_format, name) is not None else setting(style, lambda item: getattr(item.paragraph_format, name)) for name in ("left_indent", "first_line_indent", "line_spacing", "space_after")}
            words_start = form["left_indent"] or 0
            start = words_start + (form["first_line_indent"] or 0)
            if any(abs(actual - Inches(wanted)) > Inches(0.01) for actual, wanted in zip((start, words_start), LEVELS[style.name])):
                add("10.7", text, f"starts at {start / 914400:.2f} inches and its words at {words_start / 914400:.2f}; the rule is {LEVELS[style.name][0]} and {LEVELS[style.name][1]}")
            if form["line_spacing"] != 1.15 or form["space_after"] != Pt(6):
                add("10.8", text, "the lines are not set at 1.15 with six points after the paragraph")
            if alignment != WD_ALIGN_PARAGRAPH.JUSTIFY:
                add("10.9", text, "the text is not justified")
        elif style.name.startswith(LEFT) and alignment not in (None, WD_ALIGN_PARAGRAPH.LEFT):
            add("10.9", text, "a heading, table or note is not aligned on the left")
        if style.name.startswith(("Heading", "Code Heading")):
            if re.search(r"[^.]\.$", text):
                add("10.6", text, "the heading ends with a period")
            if not setting(style, lambda item: item.font.bold):
                add("10.6", text, "the heading is not bold")
            if not setting(style, lambda item: item.paragraph_format.keep_with_next):
                add("10.6", text, "the heading can be left at the foot of a page")

    blank = 0
    for paragraph in document.paragraphs:
        check_paragraph(paragraph)
        empty = not paragraph.text.strip() and not paragraph._p.xpath(".//w:drawing | .//w:br | ./w:pPr/w:sectPr")
        blank = blank + 1 if empty else 0
        if empty and not (paragraph._p.getprevious() is not None and paragraph._p.getprevious().tag == qn("w:tbl")):
            add("10.8", "an empty line", "room made with an empty line")
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    check_paragraph(paragraph)
    for number, section in enumerate(document.sections, 1):
        if (section.page_width, section.page_height) != (Inches(8.5), Inches(11)):
            add("10.11", f"part {number} of the file", "the paper is not letter size")
        if any(abs(margin - Inches(1)) > Inches(0.01) for margin in (section.left_margin, section.right_margin, section.top_margin, section.bottom_margin)):
            add("10.11", f"part {number} of the file", "a margin is not one inch")
        footers = [section.footer] + ([section.first_page_footer] if section.different_first_page_header_footer else [])
        if not all(re.search(r"\bPAGE\b", footer._element.xml) for footer in footers):
            add("10.11", f"part {number} of the file", "a page has no number")
        for holder in footers + [section.header]:
            for paragraph in holder.paragraphs:
                check_paragraph(paragraph)
    return list(dict.fromkeys(found))


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        return 2
    total = 0
    for path in sys.argv[1:]:
        found = check(path)
        total += len(found)
        for rule, place, problem in found:
            print(f"FAIL {rule} {path}: {place!r}: {problem}")
    print(f"{total} failure(s). Rules 10.1 to 10.3, 10.10 and 10.12 need a reader.")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
