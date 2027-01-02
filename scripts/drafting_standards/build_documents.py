#!/usr/bin/env python3
"""Write the drafting standards as a Word document and a PDF.

Both come from content/drafting-standards/standards.yaml, the same file the website page and the checker's tests read. The PDF is made from the Word document by LibreOffice, so the two match page for page. The fonts in pdf/fonts go inside both files.

Usage: python3 scripts/drafting_standards/build_documents.py FOLDER [--draft]
"""
import argparse
import datetime
import io
import re
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path

import yaml
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONT = "Atkinson Hyperlegible Next"
TEAL, MUTED, ORANGE, LINE = "0F4C54", "5A524C", "9A3A12", "E4D8CC"
# The five type sizes of rule 10.5. Nothing in the document uses another.
COVER, DISPLAY, HEADING, TEXT, NOTE = 36, 20, 14, 11, 9
PAGE = "triballawproject.org/drafting-standards"
FILE_NAME = "drafting-standards-{}"


def curly(text):
    """Straight quotation marks to printed ones, and a fixed space after a section mark."""
    text = re.sub(r'(^|[\s(\[])"', "\\1\u201c", text).replace('"', "\u201d")
    text = re.sub(r"(^|[\s(\[\u201c])'", "\\1\u2018", text).replace("'", "\u2019")
    return re.sub(r"(§+|Rule|Section) (?=\d)", "\\1\u00a0", text)


def long_date(value):
    day = datetime.date.fromisoformat(str(value))
    return f"{day:%B} {day.day}, {day.year}"


def element(tag, **attributes):
    made = OxmlElement(tag)
    for key, value in attributes.items():
        made.set(qn(f"w:{key}"), str(value))
    return made


def field(paragraph, instruction, shown, bold=False):
    for kind, text in (("begin", None), (None, instruction), ("separate", None), ("text", shown), ("end", None)):
        run = paragraph.add_run()
        if kind in ("begin", "separate", "end"):
            run._r.append(element("w:fldChar", fldCharType=kind))
        elif kind is None:
            code = element("w:instrText")
            code.set(qn("xml:space"), "preserve")
            code.text = f" {text} "
            run._r.append(code)
        else:
            run.text = text


def section_mark():
    """The cover's mark, which Trevor chose on Jan. 2, 2027: the section sign of site/src/routes/icon.svg inside two rings. The sign is placed by its own ink, so it sits in the exact center."""
    size, middle = 1200, 600
    picture = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(picture)
    for radius, width in ((594, 42), (510, 12)):
        draw.ellipse((middle - radius, middle - radius, middle + radius, middle + radius), outline=f"#{TEAL}", width=width)
    font = ImageFont.truetype(str(ROOT / "pdf/fonts/AtkinsonHyperlegibleNext-Bold.ttf"), 790)
    left, top, right, bottom = font.getbbox("\u00a7")
    draw.text((middle - (left + right) / 2, middle - (top + bottom) / 2), "\u00a7", font=font, fill=f"#{TEAL}")
    data = io.BytesIO()
    picture.resize((600, 600), Image.LANCZOS).save(data, "PNG")
    data.seek(0)
    return data


# The order Word expects these properties in (ECMA-376 part 1, 17.3.1 and 17.4); it may refuse a file that has them in another.
ORDER = {
    "w:pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens spacing ind contextualSpacing jc outlineLvl rPr sectPr".split(),
    "w:tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook".split(),
    "w:trPr": "cantSplit trHeight tblHeader jc".split(),
    "w:tcPr": "tcW gridSpan vMerge tcBorders shd noWrap tcMar vAlign".split(),
}


def put_in_order(root):
    for name, order in ORDER.items():
        for properties in root.iter(qn(name)):
            ranked = sorted(properties, key=lambda child: order.index(child.tag.split("}")[1]))
            for child in ranked:
                properties.append(child)


def rule_anchor(rule):
    return f"rule_{rule['number'].replace('.', '_')}"


class Writer:
    def __init__(self, standards, pages, draft):
        self.standards, self.pages, self.draft = standards, pages, draft
        self.document = Document()
        self.bookmarks = 0
        self.revised = f"Revised {long_date(standards['revised'])}" + (" (draft)" if draft else "")
        self.styles()

    def style(self, name, size, color=None, bold=None, before=0, after=6, spacing=1.15, based="Normal", left=0, hanging=0, keep=False):
        styles = self.document.styles
        style = styles[name] if name in [entry.name for entry in styles] else styles.add_style(name, 1)
        if name != "Normal":
            style.base_style = styles[based]
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for key in list(fonts.attrib):
            del fonts.attrib[key]
        for key in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn(f"w:{key}"), FONT)
        style.font.size, style.font.italic = Pt(size), False
        if bold is not None:
            style.font.bold = bold
        if color:
            style.font.color.rgb = RGBColor.from_string(color)
        form = style.paragraph_format
        form.space_before, form.space_after, form.line_spacing = Pt(before), Pt(after), spacing
        form.left_indent, form.first_line_indent = Inches(left), Inches(-hanging)
        form.keep_with_next = keep
        form.widow_control = True
        return style

    def box(self, style, color, fill=None, size=4, **sides):
        """Lines of one color on the named sides, each the given number of points from the words, and a fill behind them."""
        shape = style.element.get_or_add_pPr()
        for tag in ("w:pBdr", "w:shd"):
            for old in shape.findall(qn(tag)):
                shape.remove(old)
        lines = element("w:pBdr")
        for side in ("top", "left", "bottom", "right"):
            if side in sides:
                lines.append(element(f"w:{side}", val="single", sz=size, space=sides[side], color=color))
        shape.append(lines)
        if fill:
            shape.append(element("w:shd", val="clear", color="auto", fill=fill))

    def styles(self):
        self.style("Normal", TEXT, "22201E")
        centered = [self.style("Title", COVER, TEAL, True, before=64, after=18, spacing=1.05)]
        border = self.document.styles["Title"].element.find(qn("w:pPr")).find(qn("w:pBdr"))
        if border is not None:
            border.getparent().remove(border)
        name = self.style("Cover Name", DISPLAY, "22201E", after=0, before=34, spacing=1.0)
        self.box(name, TEAL, top=12, bottom=12, size=8)
        centered += [name, self.style("Cover Author", HEADING, "22201E", spacing=1.0), self.style("Cover Date", HEADING, ORANGE, True, after=90, spacing=1.0), self.style("Cover Note", TEXT, MUTED, after=3)]
        for style in centered:
            style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.style("Body", TEXT)
        self.style("Heading 1", HEADING, TEAL, True, before=14, spacing=1.0, keep=True)
        # A numbered part opens a page under a band of color; each rule in it has a smaller heading of its own.
        # The band looks the same, at the same height, where the part begins and where it continues. The second sits in the page header, so it needs more room above and below to match.
        for band in (self.style("Part Heading", HEADING, "FFFFFF", True, before=0, after=6, spacing=1.0, based="Heading 1", left=0.1, keep=True), self.style("Part Continued", HEADING, "FFFFFF", True, before=22.5, after=8, spacing=1.0, left=0.1)):
            band.paragraph_format.right_indent = Inches(0.1)
            self.box(band, TEAL, TEAL, top=5, left=7, bottom=5, right=7)
        self.style("Title Continued", HEADING, TEAL, True, before=10, after=6, spacing=1.0)
        self.style("Heading 2", HEADING, TEAL, True, before=6, after=2, spacing=1.0, left=0.6, hanging=0.6, keep=True).paragraph_format.tab_stops.add_tab_stop(Inches(0.6))
        self.style("Step", TEXT, left=0.3, hanging=0.3).paragraph_format.tab_stops.add_tab_stop(Inches(0.3))
        self.style("Rule", TEXT, left=0.6, keep=True).paragraph_format.keep_together = True
        # The two examples are striped: each has a shade of its own.
        for kind, fill in (("Use", "E6F3F4"), ("Avoid", "F6EEE6")):
            example = self.style(f"Example {kind}", TEXT, left=1.35, hanging=0.65, after=0, spacing=1.0, keep=True)
            example.paragraph_format.right_indent = Inches(0.1)
            example.paragraph_format.tab_stops.add_tab_stop(Inches(1.35))
            self.box(example, fill, fill, top=3, left=6, bottom=3, right=6)
        source = self.style("Rule Source", NOTE, MUTED, left=0.6, before=5, after=0, spacing=1.0)
        self.box(source, LINE, bottom=4)
        entry = self.style("Source Entry", TEXT, left=1.6, hanging=1.6)
        entry.paragraph_format.tab_stops.add_tab_stop(Inches(1.6))
        self.style("Table Text", NOTE, after=0, spacing=1.0)
        for style in (self.style("Contents Part", TEXT, TEAL, True, before=3, after=0, spacing=Pt(13), left=0.3, hanging=0.3, keep=True), self.style("Contents", NOTE, left=0.7, hanging=0.45, after=0, spacing=Pt(10.4))):
            style.paragraph_format.tab_stops.add_tab_stop(Inches(3.05), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        self.style("Contents Title", HEADING, TEAL, True, before=10, after=6, spacing=1.0)
        self.style("Running", NOTE, MUTED, after=0).paragraph_format.tab_stops.add_tab_stop(Inches(6.5), WD_TAB_ALIGNMENT.RIGHT)
        # The look of a section of the code: rules 10.6 and 10.7, with the indents the Mille Lacs manual sets for a subsection, a paragraph, and the level below.
        self.style("Code Heading", HEADING, TEAL, True, before=12, spacing=1.0, keep=True)
        self.style("Code Label", TEXT, TEAL, True, before=8, spacing=1.0, keep=True)
        for level in (1, 2, 3):
            self.style(f"Code Level {level}", TEXT, left=0.25 + 0.5 * level, hanging=0.5).paragraph_format.tab_stops.add_tab_stop(Inches(0.25 + 0.5 * level))
        # Reading text is justified. Headings, tables, contents, and source lines are not, because short lines would open wide gaps.
        for name in ("Body", "Step", "Rule", "Example Use", "Example Avoid", "Code Level 1", "Code Level 2", "Code Level 3"):
            self.document.styles[name].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    def paragraph(self, text, style="Body", place=None):
        made = (place or self.document).add_paragraph(style=style)
        for index, part in enumerate(re.split(r"\*([^*]+)\*", curly(text))):
            if part:
                made.add_run(part).italic = bool(index % 2) or None
        return made

    def open_section(self, title, style):
        """Start a new page. If the text runs onto another page, that page repeats the heading at its top, with the word "continued"."""
        section = self.document.add_section(WD_SECTION.NEW_PAGE)
        # Word keeps a section's settings in its last paragraph. An empty one made for them could spill onto a blank page, so they move to the last paragraph with words.
        paragraphs = self.document.element.body.findall(qn("w:p"))
        paragraphs[-2].get_or_add_pPr().append(paragraphs[-1].pPr.find(qn("w:sectPr")))
        paragraphs[-1].getparent().remove(paragraphs[-1])
        section.different_first_page_header_footer = True
        for header in (section.first_page_header, section.header):
            header.is_linked_to_previous = False
            self.paragraph(f"{self.standards['title']}\t{self.revised}", "Running", header)
            header._element.remove(header.paragraphs[0]._p)
        self.paragraph(f"{title}, continued", style, section.header)
        return section

    def heading(self, text, level, anchor, style=None):
        if style == "Part Heading":
            self.open_section(text, "Part Continued")
        made = self.document.add_heading(curly(text), level)
        if style:
            made.style = style
        self.bookmarks += 1
        made._p.insert(1, element("w:bookmarkStart", id=self.bookmarks, name=anchor))
        made._p.append(element("w:bookmarkEnd", id=self.bookmarks))

    def outline(self):
        """Every line of the contents: its bookmark, its words, and whether it is a rule inside a part."""
        for section in self.standards["sections"]:
            yield section["id"], section["title"], False
        for part in self.standards["parts"]:
            yield f"part_{part['number']}", f"{part['number']}. {part['title']}", False
            for rule in part["rules"]:
                yield rule_anchor(rule), f"{rule['number']} {rule['title']}", True
        yield "sample", self.standards["sample"]["title"], False
        yield "sources", "References", False

    def cover(self):
        mark = self.document.add_paragraph(style="Cover Note")
        mark.paragraph_format.space_before = Pt(12)
        picture = mark.add_run().add_picture(section_mark(), width=Inches(1.5))
        picture._inline.docPr.set("descr", "A section sign inside two rings, the mark of the Tribal Law Project")
        self.document.add_paragraph("Tribal Law Project", style="Cover Name")
        title = self.document.add_paragraph(style="Title")
        first, last = self.standards["title"].split(" for the ")
        title.add_run(first).add_break()
        joint = title.add_run("for the")
        joint.font.size, joint.bold = Pt(DISPLAY), False
        joint.add_break()
        title.add_run(last)
        self.document.add_paragraph(self.standards["author"], style="Cover Author")
        self.document.add_paragraph(self.revised, style="Cover Date")
        self.document.add_paragraph("Read it online or download it as a Word file or a PDF", style="Cover Note")
        address = self.document.add_paragraph(style="Cover Note")
        self.link(address, f"*{PAGE}*", f"https://{PAGE}", italic=False)
        license = self.document.add_paragraph("Licensed under Creative Commons Attribution 4.0 International (CC BY 4.0)", style="Cover Note")
        license.paragraph_format.space_before = Pt(26)

    def contents(self):
        columns = self.open_section("Contents", "Title Continued")._sectPr.find(qn("w:cols"))
        columns.set(qn("w:num"), "2")
        columns.set(qn("w:space"), "576")
        self.document.add_paragraph("Contents", style="Contents Title")
        for anchor, text, inside in self.outline():
            line = self.document.add_paragraph(style="Contents" if inside else "Contents Part")
            link = element("w:hyperlink", anchor=anchor, history=1)
            line.add_run(curly(text) + "\t")
            field(line, f"PAGEREF {anchor} \\h", str(self.pages.get(anchor, "")))
            for run in list(line._p.findall(qn("w:r"))):
                link.append(run)
            line._p.append(link)

    def table(self, columns, rows, widths):
        made = self.document.add_table(rows=0, cols=len(columns))
        made.alignment, made.autofit = WD_TABLE_ALIGNMENT.CENTER, False
        properties = made._tbl.tblPr
        borders = element("w:tblBorders")
        for side in ("top", "bottom", "insideH"):
            borders.append(element(f"w:{side}", val="single", sz=4, space=0, color="C9BBAD"))
        properties.append(borders)
        margins = element("w:tblCellMar")
        for side, width in (("top", 30), ("left", 80), ("bottom", 30), ("right", 80)):
            margins.append(element(f"w:{side}", w=width, type="dxa"))
        properties.append(margins)
        for index, cells in enumerate([columns, *rows]):
            row = made.add_row()
            row._tr.get_or_add_trPr().append(element("w:cantSplit"))
            if index == 0:
                row._tr.get_or_add_trPr().append(element("w:tblHeader"))
            for cell, text, width in zip(row.cells, cells, widths):
                cell.width = Inches(width)
                if index == 0:
                    cell._tc.get_or_add_tcPr().append(element("w:shd", val="clear", color="auto", fill="F6EEE6"))
                line = cell.paragraphs[0]
                line.style = "Table Text"
                line.add_run(curly(text)).bold = index == 0 or None
        for column, width in zip(made.columns, widths):
            column.width = Inches(width)
        spacer = self.document.add_paragraph(style="Table Text")
        spacer.paragraph_format.line_spacing = Pt(1)

    def rule(self, rule):
        self.heading(f"{rule['number']}\t{rule['title']}", 2, rule_anchor(rule))
        self.paragraph(rule["rule"], "Rule")
        for key, label, color in (("use", "Use", TEAL), ("avoid", "Avoid", ORANGE)):
            if rule.get(key):
                example = self.document.add_paragraph(style=f"Example {label}")
                name = example.add_run(f"{label}\t")
                name.bold, name.font.color.rgb = True, RGBColor.from_string(color)
                # Two asterisks on each side mark the bold type that rule 4.6 warns against.
                for index, words in enumerate(curly(rule[key]).split("**")):
                    example.add_run(words).bold = bool(index % 2) or None
        self.paragraph(f"Test: {rule['test']}. Source: {rule['source']}.", "Rule Source")

    def sample(self, sample):
        """One section of the code, with its commentary, in the form part 10 sets out."""
        self.heading(sample["title"], 1, "sample", "Part Heading")
        self.paragraph(sample["introduction"])
        for block in sample["blocks"]:
            if "level" in block:
                self.paragraph(f"({block['label']})\t{block['text']}", f"Code Level {block['level']}")
            else:
                self.paragraph(block["text"], {"heading": "Code Heading", "label": "Code Label", "text": "Body"}[block["kind"]])

    def link(self, paragraph, text, address, italic=True):
        identifier = self.document.part.relate_to(address, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), identifier)
        for index, part in enumerate(re.split(r"\*([^*]+)\*", curly(text))):
            if part:
                run = paragraph.add_run(part)
                run.italic = bool(index % 2 and italic) or None
                if index % 2:
                    run.font.color.rgb, run.underline = RGBColor.from_string("1A6D76"), True
                    link.append(run._r)
                    paragraph._p.append(link)

    def write(self, path):
        standards, document = self.standards, self.document
        section = document.sections[0]
        section.page_width, section.page_height = Inches(8.5), Inches(11)
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Inches(1)
        section.different_first_page_header_footer = True
        # Every page has its number, the cover included.
        for footer in (section.first_page_footer, section.footer):
            line = self.paragraph("Tribal Law Project, triballawproject.org\tPage ", "Running", footer)
            footer._element.remove(footer.paragraphs[0]._p)
            field(line, "PAGE", "1")
            line.add_run(" of ")
            field(line, "NUMPAGES", str(self.pages.get("total", "")))
        self.cover()
        self.contents()
        for index, part in enumerate(standards["sections"]):
            # The first sections run on; the table of choices has a page of its own.
            if index == 0:
                self.open_section("About the Standards", "Title Continued")
            elif part["id"] == "choices":
                self.open_section(part["title"], "Title Continued")
            self.document.sections[-1]._sectPr.find(qn("w:cols")).attrib.pop(qn("w:num"), None)
            self.heading(part["title"], 1, part["id"])
            if index == 0:
                self.paragraph(standards["lead"])
            for text in part["paragraphs"] + (part.get("after", []) if "table" in part else []):
                self.paragraph(text)
            for number, text in enumerate(part.get("steps", []), 1):
                self.paragraph(f"{number}.\t{text}", "Step")
            if "table" in part:
                self.document.paragraphs[-1].paragraph_format.keep_with_next = True
                self.table(part["table"]["columns"], part["table"]["rows"], [0.9, 1.3, 2.5, 1.8] if len(part["table"]["columns"]) == 4 else [1.7, 2.1, 2.7])
            for text in [] if "table" in part else part.get("after", []):
                self.paragraph(text)
        for part in standards["parts"]:
            self.heading(f"{part['number']}. {part['title']}", 1, f"part_{part['number']}", "Part Heading")
            for rule in part["rules"]:
                self.rule(rule)
        self.sample(standards["sample"])
        self.heading("References", 1, "sources", "Part Heading")
        self.paragraph("The rules name their sources in short. Each short name stands for the work beside it.")
        for source in standards["sources"]:
            line = self.document.add_paragraph(style="Source Entry")
            line.add_run(f"{source['name']}\t").bold = True
            self.link(line, source["citation"], source["link"])
        self.paragraph("The Tribal Law Project licenses this document under the Creative Commons Attribution 4.0 International License (CC BY 4.0). Anyone may copy, share, and adapt it with credit to the author and the project.").paragraph_format.space_before = Pt(14)
        about = document.core_properties
        about.title, about.author, about.subject, about.comments = standards["title"], standards["author"], self.revised, ""
        about.language, about.keywords = "en-US", "Tribal law; legislative drafting; model code"
        moment = datetime.datetime.fromisoformat(str(standards["revised"]))
        about.created = about.modified = moment
        roots = [document.element, document.styles.element]
        for section in document.sections:
            for part in (section.header, section.first_page_header, section.footer, section.first_page_footer):
                if not part.is_linked_to_previous:
                    roots.append(part._element)
        for root in roots:
            put_in_order(root)
        document.save(path)
        embed_fonts(path)


def embed_fonts(path):
    """Put the four faces of the font inside the Word file, in the form ECMA-376 part 4, 2.8.1 sets out."""
    faces = (("Regular", "embedRegular"), ("Bold", "embedBold"), ("Italic", "embedItalic"), ("BoldItalic", "embedBoldItalic"))
    namespace = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    relations, entries, files = [], [], {}
    for index, (face, tag) in enumerate(faces, 1):
        key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{FONT} {face}")).upper()
        data = bytearray((ROOT / "pdf/fonts" / f"AtkinsonHyperlegibleNext-{face}.ttf").read_bytes())
        mask = bytes.fromhex(key.replace("-", ""))[::-1]
        for position in range(32):
            data[position] ^= mask[position % 16]
        files[f"word/fonts/font{index}.odttf"] = bytes(data)
        relations.append(f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font" Target="fonts/font{index}.odttf"/>')
        entries.append(f'<w:{tag} r:id="rId{index}" w:fontKey="{{{key}}}"/>')
    files["word/fontTable.xml"] = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:fonts {namespace}><w:font w:name="{FONT}"><w:altName w:val="Verdana"/><w:charset w:val="00"/><w:family w:val="swiss"/><w:pitch w:val="variable"/>{"".join(entries)}</w:font></w:fonts>'.encode()
    files["word/_rels/fontTable.xml.rels"] = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(relations)}</Relationships>'.encode()
    with zipfile.ZipFile(path) as package:
        parts = {name: package.read(name) for name in package.namelist()}
    parts.update(files)
    kinds = parts["[Content_Types].xml"].decode()
    if "odttf" not in kinds:
        kinds = re.sub(r"(<Types[^>]*>)", r'\1<Default Extension="odttf" ContentType="application/vnd.openxmlformats-officedocument.obfuscatedFont"/>', kinds, count=1)
    parts["[Content_Types].xml"] = kinds.encode()
    settings = parts["word/settings.xml"].decode()
    if "embedTrueTypeFonts" not in settings:
        settings = re.sub(r"(<w:zoom[^>]*/>)", r"\1<w:embedTrueTypeFonts/>", settings, count=1)
    parts["word/settings.xml"] = settings.encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        for name, data in parts.items():
            package.writestr(zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def page_numbers(pdf, writer):
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout.split("\f")[:-1]
    pages = {"total": len(text)}
    start = next(index for index, page in enumerate(text) if re.search(rf"(?m)^\s*{re.escape(curly(writer.standards['sections'][0]['title']))}\s*$", page))
    for anchor, title, _ in writer.outline():
        words = r"\s+".join(re.escape(word) for word in curly(title).replace("\u00a0", " ").split())
        start = next(index for index in range(start, len(text)) if re.search(rf"(?m)^\s*{words}\s*$", text[index]))
        pages[anchor] = start + 1
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--draft", action="store_true", help="mark the revision date as a draft")
    arguments = parser.parse_args()
    standards = yaml.safe_load((ROOT / "content/drafting-standards/standards.yaml").read_text(encoding="utf-8"))
    arguments.folder.mkdir(parents=True, exist_ok=True)
    word = arguments.folder / (FILE_NAME.format(standards["revised"]) + ("-draft" if arguments.draft else "") + ".docx")
    pages = {}
    for _ in range(2):  # the first pass finds the page numbers the contents list prints
        writer = Writer(standards, pages, arguments.draft)
        writer.write(word)
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run(["soffice", f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", 'pdf:writer_pdf_Export:{"ExportBookmarks":{"type":"boolean","value":"true"},"UseTaggedPDF":{"type":"boolean","value":"true"}}', "--outdir", str(arguments.folder), str(word)], check=True, capture_output=True)
        pages = page_numbers(word.with_suffix(".pdf"), writer)
    print(word, word.with_suffix(".pdf"), f"{pages['total']} pages")


if __name__ == "__main__":
    main()
