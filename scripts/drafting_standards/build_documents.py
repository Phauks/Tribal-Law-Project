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
    """The project's mark, the section sign of site/src/routes/icon.svg, white in a circle."""
    size = 900
    picture = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(picture)
    draw.ellipse((4, 4, size - 4, size - 4), fill=f"#{TEAL}")
    font = ImageFont.truetype(str(ROOT / "pdf/fonts/AtkinsonHyperlegibleNext-Bold.ttf"), 560)
    draw.text((size / 2, size / 2), "\u00a7", font=font, fill="white", anchor="mm")
    data = io.BytesIO()
    picture.resize((450, 450), Image.LANCZOS).save(data, "PNG")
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

    def styles(self):
        self.style("Normal", 10.5, "22201E", after=7)
        centered = [self.style("Title", 38, TEAL, True, before=72, after=18, spacing=1.05)]
        border = self.document.styles["Title"].element.find(qn("w:pPr")).find(qn("w:pBdr"))
        if border is not None:
            border.getparent().remove(border)
        name = self.style("Cover Name", 23, "22201E", after=0, before=34, spacing=1.0)
        rules = element("w:pBdr")
        for side in ("top", "bottom"):
            rules.append(element(f"w:{side}", val="single", sz=8, space=12, color=TEAL))
        name.element.get_or_add_pPr().append(rules)
        centered += [name, self.style("Cover Date", 15, ORANGE, True, after=100, spacing=1.0), self.style("Cover Note", 10.5, MUTED, after=3)]
        for style in centered:
            style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.style("Body", 10.5, after=7)
        self.style("Lead", 12.5, after=12, spacing=1.2)
        self.style("Heading 1", 16, TEAL, True, before=18, after=6, spacing=1.0, keep=True)
        # A numbered part opens a page under a band of color; each rule in it has a smaller heading of its own.
        part = self.style("Part Heading", 19, "FFFFFF", True, after=10, spacing=1.0, based="Heading 1", left=0.1, keep=True)
        part.paragraph_format.right_indent = Inches(0.1)
        part.paragraph_format.page_break_before = True
        shape = part.element.get_or_add_pPr()
        band = element("w:pBdr")
        for side, space in (("top", 9), ("left", 7), ("bottom", 9), ("right", 7)):
            band.append(element(f"w:{side}", val="single", sz=4, space=space, color=TEAL))
        after_keep = next(index for index, child in enumerate(shape) if child.tag in (qn("w:spacing"), qn("w:ind")))
        shape.insert(after_keep, band)
        shape.insert(after_keep + 1, element("w:shd", val="clear", color="auto", fill=TEAL))
        self.style("Heading 2", 12.5, TEAL, True, before=15, after=3, spacing=1.0, left=0.5, hanging=0.5, keep=True).paragraph_format.tab_stops.add_tab_stop(Inches(0.5))
        self.style("Step", 10.5, left=0.3, hanging=0.3, after=4).paragraph_format.tab_stops.add_tab_stop(Inches(0.3))
        self.style("Rule", 10.5, left=0.5, after=4, keep=True).paragraph_format.keep_together = True
        example = self.style("Example", 10, left=1.15, hanging=0.65, after=2, keep=True)
        example.element.get_or_add_pPr().insert(1, element("w:shd", val="clear", color="auto", fill="FBF5EE"))
        example.paragraph_format.tab_stops.add_tab_stop(Inches(1.15))
        source = self.style("Rule Source", 8.5, MUTED, left=0.5, before=3, after=0)
        edge = element("w:pBdr")
        edge.append(element("w:bottom", val="single", sz=4, space=6, color=LINE))
        source.element.get_or_add_pPr().insert(0, edge)
        entry = self.style("Source Entry", 10.5, left=1.5, hanging=1.5, after=4)
        entry.paragraph_format.tab_stops.add_tab_stop(Inches(1.5))
        self.style("Table Text", 9, after=0, spacing=1.1)
        for style in (self.style("Contents Part", 11, TEAL, True, before=9, after=2, keep=True), self.style("Contents", 10.5, left=0.3, after=1, spacing=1.05)):
            style.paragraph_format.tab_stops.add_tab_stop(Inches(6.5), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        self.style("Contents Title", 19, TEAL, True, after=6, spacing=1.0)
        self.style("Running", 8.5, MUTED, after=0).paragraph_format.tab_stops.add_tab_stop(Inches(6.5), WD_TAB_ALIGNMENT.RIGHT)
        # Reading text is justified. Headings, tables, contents, and source lines are not, because short lines would open wide gaps.
        for name in ("Body", "Lead", "Step", "Rule", "Example"):
            self.document.styles[name].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    def paragraph(self, text, style="Body", place=None):
        made = (place or self.document).add_paragraph(style=style)
        for index, part in enumerate(re.split(r"\*([^*]+)\*", curly(text))):
            if part:
                made.add_run(part).italic = bool(index % 2) or None
        return made

    def heading(self, text, level, anchor, style=None):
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
        yield "sources", "Sources", False

    def cover(self):
        mark = self.document.add_paragraph(style="Cover Note")
        mark.paragraph_format.space_before = Pt(20)
        picture = mark.add_run().add_picture(section_mark(), width=Inches(1.35))
        picture._inline.docPr.set("descr", "A section sign in a circle, the mark of the Tribal Law Project")
        self.document.add_paragraph("Tribal Law Project", style="Cover Name")
        title = self.document.add_paragraph(style="Title")
        first, last = self.standards["title"].split(" for the ")
        title.add_run(first).add_break()
        joint = title.add_run("for the")
        joint.font.size, joint.bold = Pt(22), False
        joint.add_break()
        title.add_run(last)
        self.document.add_paragraph(self.revised, style="Cover Date")
        self.document.add_paragraph("Read it online or download it as a Word file or a PDF", style="Cover Note")
        address = self.document.add_paragraph(style="Cover Note")
        self.link(address, f"*{PAGE}*", f"https://{PAGE}", italic=False)
        license = self.document.add_paragraph("Licensed under Creative Commons Attribution 4.0 International (CC BY 4.0)", style="Cover Note")
        license.paragraph_format.space_before = Pt(26)

    def contents(self):
        title = self.document.add_paragraph("Contents", style="Contents Title")
        title.paragraph_format.page_break_before = True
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
        for side, width in (("top", 70), ("left", 90), ("bottom", 70), ("right", 90)):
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
        spacer.paragraph_format.space_after = Pt(4)

    def rule(self, rule):
        self.heading(f"{rule['number']}\t{rule['title']}", 2, rule_anchor(rule))
        self.paragraph(rule["rule"], "Rule")
        for key, label, color in (("passes", "Passes", TEAL), ("fails", "Fails", ORANGE)):
            if rule.get(key):
                example = self.document.add_paragraph(style="Example")
                name = example.add_run(f"{label}\t")
                name.bold, name.font.color.rgb = True, RGBColor.from_string(color)
                example.add_run(curly(rule[key]))
        self.paragraph(f"Test: {rule['test']}. Source: {rule['source']}.", "Rule Source")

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
        self.paragraph(f"{standards['title']}\t{self.revised}", "Running", section.header)
        section.header._element.remove(section.header.paragraphs[0]._p)
        line = self.paragraph("Tribal Law Project, triballawproject.org\tPage ", "Running", section.footer)
        section.footer._element.remove(section.footer.paragraphs[0]._p)
        field(line, "PAGE", "1")
        line.add_run(" of ")
        field(line, "NUMPAGES", str(self.pages.get("total", "")))
        self.cover()
        self.contents()
        first = True
        for part in standards["sections"]:
            self.heading(part["title"], 1, part["id"])
            if first:
                self.document.paragraphs[-1].paragraph_format.page_break_before = True
                self.paragraph(standards["lead"], "Lead")
                first = False
            for text in part["paragraphs"]:
                self.paragraph(text)
            for number, text in enumerate(part.get("steps", []), 1):
                self.paragraph(f"{number}.\t{text}", "Step")
            if "table" in part:
                self.document.paragraphs[-1].paragraph_format.keep_with_next = True
                self.table(part["table"]["columns"], part["table"]["rows"], [1.15, 1.2, 2.55, 1.6])
            for text in part.get("after", []):
                self.paragraph(text)
        for part in standards["parts"]:
            self.heading(f"{part['number']}. {part['title']}", 1, f"part_{part['number']}", "Part Heading")
            for rule in part["rules"]:
                self.rule(rule)
        self.heading("Sources", 1, "sources", "Part Heading")
        self.paragraph("The rules name their sources in short. Each short name stands for the work beside it.")
        for source in standards["sources"]:
            line = self.document.add_paragraph(style="Source Entry")
            line.add_run(f"{source['name']}\t").bold = True
            self.link(line, source["citation"], source["link"])
        self.paragraph("The Tribal Law Project licenses this document under the Creative Commons Attribution 4.0 International License (CC BY 4.0). Anyone may copy, share, and adapt it with credit to the project.").paragraph_format.space_before = Pt(14)
        about = document.core_properties
        about.title, about.author, about.subject, about.comments = standards["title"], "Tribal Law Project", self.revised, ""
        about.language, about.keywords = "en-US", "Tribal law; legislative drafting; model code"
        moment = datetime.datetime.fromisoformat(str(standards["revised"]))
        about.created = about.modified = moment
        for root in (document.element, document.styles.element, section.header._element, section.footer._element, section.first_page_footer._element):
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
