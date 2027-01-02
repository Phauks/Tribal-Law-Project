#!/usr/bin/env python3
"""Test the tests: that test_sections.py and check_layout.py catch what they should, and let a good section through."""
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

import yaml
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

import build_test_kit
import check_commentary
import check_draft
import check_layout
import test_sections
from test_sections import FAIL, OPEN, PASS, ROOT, RULES, STANDARDS, Section
from test_standards import BAD, GOOD


class Sections(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "99-101.md"
        self.write(GOOD)

    def write(self, text):
        self.path.write_text(text, encoding="utf-8")

    def section(self):
        return Section(self.path, Path(self.folder.name) / "reviews")

    def sign(self, **changes):
        """Fill in the whole form, as a reader would."""
        section = self.section()
        section.write_form()
        review = yaml.safe_load(section.review_path.read_text(encoding="utf-8"))
        review.update(drafter="A. Drafter", reader="B. Reader", read_aloud_by="C. Speaker", approved_by=STANDARDS["author"])
        for answer in review["answers"].values():
            answer["meets"] = True
        review.update(changes)
        section.review_path.write_text(yaml.safe_dump(review), encoding="utf-8")
        return self.section()

    def outcomes(self, section):
        return {result.rule: result.outcome for result in section.results()}

    def test_every_rule_has_a_result(self):
        self.assertEqual(set(self.outcomes(self.section())), {rule["number"] for part in STANDARDS["parts"] for rule in part["rules"] if part["number"] < 10})

    def test_every_script_rule_has_a_check(self):
        """A rule the standards give to a script would pass every time if no check named it."""
        named = {number for module in (check_commentary, check_draft, check_layout, test_sections) for number in re.findall(r'"(\d+\.\d+)"', Path(module.__file__).read_text(encoding="utf-8"))}
        self.assertEqual({rule["number"] for part in STANDARDS["parts"] for rule in part["rules"] if rule["test"] != "Reader"} - named, set())

    def test_a_list_of_definitions_can_be_long(self):
        entries = "\n\n".join(f'({letter}) "{letter.upper()} loan" means a loan of a canoe.' for letter in "abcdefghijkl")
        self.write(f'---\nnumber: "§ 99-103"\ntitle: Definitions\nalternatives: []\nvariables: []\n---\n\nIn this division:\n\n{entries}\n')
        self.assertEqual(self.outcomes(self.section())["5.6"], PASS)
        self.write(self.path.read_text(encoding="utf-8").replace("Definitions", "Loans"))
        self.assertEqual(self.outcomes(self.section())["5.6"], FAIL)

    def test_the_kit_on_the_website_is_current(self):
        folder = ROOT / "site/static/drafting-standards"
        with tempfile.TemporaryDirectory() as fresh:
            built = build_test_kit.build(Path(fresh))
            with zipfile.ZipFile(built) as new, zipfile.ZipFile(folder / built.name) as old:
                self.assertEqual({name: new.read(name) for name in new.namelist()}, {name: old.read(name) for name in old.namelist()}, "run build_test_kit.py site/static/drafting-standards")

    def test_no_section_passes_on_the_script_alone(self):
        outcomes = self.outcomes(self.section())
        self.assertNotIn(FAIL, outcomes.values())
        self.assertIn(OPEN, outcomes.values())

    def test_a_bad_section_fails(self):
        self.write(BAD)
        self.assertEqual({outcome for rule, outcome in self.outcomes(self.section()).items() if rule in ("5.3", "5.4", "5.5", "5.7")}, {FAIL})

    def test_a_full_review_passes(self):
        section = self.sign()
        results = section.results()
        self.assertEqual({result.outcome for result in results}, {PASS})
        self.assertEqual(section.blockers(results), [])

    def test_one_changed_word_ends_the_review(self):
        self.sign()
        self.write(GOOD.replace("two days", "three days"))
        section = self.section()
        self.assertIn(OPEN, self.outcomes(section).values())
        self.assertIn("the lead author has not approved it", section.blockers(section.results()))

    def test_the_drafter_cannot_be_the_reader(self):
        self.assertIn(OPEN, self.outcomes(self.sign(reader="A. Drafter")).values())

    def test_a_reader_can_fail_a_rule(self):
        section = self.sign()
        section.review["answers"]["2.3"] = {"meets": False, "words": "residents"}
        self.assertEqual(self.outcomes(section)["2.3"], FAIL)

    def test_a_reader_cannot_overrule_the_script(self):
        self.write(GOOD.replace("The keeper shall inspect", "The keeper will inspect"))
        section = self.sign()
        section.review["answers"]["1.4"] = {"meets": True}
        self.assertEqual(self.outcomes(section)["1.4"], FAIL)


NOTES = """---
provision: 99-101
authors: [A. Drafter]
status: draft
---

## Comment

Subsection (b) gives the keeper two days because canoes often come back after dark. In our judgment, that is enough time.

## Illustrations

1. A resident returns a canoe on Monday. Under subsection (b), the keeper has until Wednesday to inspect it.

## Source Note

1. Subsection (a). Source. Adapted from [@lakeside-boat-code, § 10], which sets the age at 14.

2. Subsection (b). In dispute. Lakeside inspects every canoe [@lakeside-boat-code, § 12]. Hillside waits for a report [@hillside-dock-rules, § 3].

3. Subsection (c). Drafting choice. We found no source. The person who caused the damage can best prevent it.

4. Subsection (d). Source. Compare [@lakeside-boat-code, § 14].
"""
ESSAY = "---\ntitle: Who Inspects a Canoe\ncode_choice: B1\n---\n\n" + "\n\n".join(["The keeper inspects each canoe after a loan. The next resident may be hurt if nobody looks. A careful keeper finds most damage in a few minutes."] * 25) + "\n"


class Explanations(Sections):
    """The commentary and the essays go through the same review as a section, under part 11."""

    def setUp(self):
        super().setUp()
        folder = Path(self.folder.name)
        self.provision = folder / test_sections.SECTIONS.name / "99-101.md"
        self.provision.parent.mkdir()
        self.provision.write_text(GOOD, encoding="utf-8")
        self.path = folder / "commentary" / "99-101.md"
        self.path.parent.mkdir()
        self.write(NOTES)

    def section(self):
        return test_sections.open_file(self.path, Path(self.folder.name) / "reviews", None)

    def fails(self, text):
        self.write(text)
        return {rule for rule, outcome in self.outcomes(self.section()).items() if outcome == FAIL}

    def test_every_rule_has_a_result(self):
        groups = STANDARDS["commentary_rules"]
        expected = {number for number in groups["as_written"] + groups["changed"] if not number.startswith("10.")} | {"10.2"} | {f"11.{number}" for number in range(1, 12)}
        self.assertEqual(set(self.outcomes(self.section())), expected)
        self.write(ESSAY)
        self.assertIn("11.12", self.outcomes(self.section()))

    def test_a_bad_section_fails(self):
        for old, new, rule in (
            ("gives the keeper two days", "says the keeper shall inspect", "11.2"),
            ("2. Subsection (b). In dispute.", "2. On inspections.", "11.5"),
            ("4. Subsection (d). Source. Compare [@lakeside-boat-code, § 14].", "", "11.5"),
            ("Adapted from [@lakeside-boat-code, § 10]", "Adapted from common practice", "11.6"),
            ("Adapted from", "See", "11.6"),
            ("Under subsection (b), the", "The", "11.11"),
            ("## Illustrations", "## Examples", "10.2"),
            ("In our judgment", "Clearly", "11.9"),
            ("that is enough time.", '"two days is enough time for anyone."', "11.11"),
            ("The person who caused the damage", "The offender", "3.9"),
        ):
            self.assertIn(old, NOTES)
            fails = self.fails(NOTES.replace(old, new))
            self.assertIn(rule, fails, new)
            self.assertEqual("11.1" in fails, any(not number.startswith("11.") for number in fails), new)

    def test_each_alternative_needs_its_notes(self):
        self.provision.write_text('---\nnumber: "§ 99-101"\ntitle: Loans\n---\n\n(a) A resident may borrow a canoe.\n\n```alternative A\n(b) The keeper shall inspect it.\n```\n\n```alternative B\n(b) The resident shall inspect it.\n```\n', encoding="utf-8")
        text = NOTES.split("3. Subsection (c)")[0].replace("2. Subsection (b).", "2. Alternative A, subsection (b).")
        self.assertIn("11.5", self.fails(text))
        self.assertNotIn("11.5", self.fails(text + "3. Alternative B, subsection (b). Drafting choice. We found no source. The resident saw the canoe last.\n"))

    def test_a_changed_section_ends_the_review(self):
        self.sign()
        self.provision.write_text(GOOD.replace("two days", "three days"), encoding="utf-8")
        self.assertIn(OPEN, self.outcomes(self.section()).values())

    def test_one_changed_word_ends_the_review(self):
        self.sign()
        self.write(NOTES.replace("after dark", "at night"))
        self.assertIn(OPEN, self.outcomes(self.section()).values())

    def test_a_reader_can_fail_a_rule(self):
        section = self.sign()
        section.review["answers"]["11.3"] = {"meets": False, "words": "Subsection (b) gives the keeper two days"}
        self.assertEqual(self.outcomes(section)["11.3"], FAIL)

    def test_a_reader_cannot_overrule_the_script(self):
        self.write(NOTES.replace("gives the keeper", "says the keeper shall have"))
        section = self.sign()
        section.review["answers"]["11.2"] = {"meets": True}
        self.assertEqual(self.outcomes(section)["11.2"], FAIL)

    def test_an_essay_has_a_length(self):
        self.assertNotIn("11.12", self.fails(ESSAY))
        self.assertIn("11.12", self.fails(ESSAY[:1200]))

    def test_a_written_citation_is_not_our_prose(self):
        plain = "Each keeper waits for daylight"
        quoted = f'{plain}, because "a lamp at night hides the damage"'
        for citation in (
            "(Ann Lake, [*Boats at Night*](https://example.org/a_(b)), 11 Am. Indian L. Rev. 89, 103 (1983))",
            "(*Lake v. Hill*, 554 U.S. 316, 337 (2008))",
            "([Lakeside Rules of Procedure, Rule 58](https://example.org/rules.pdf))",
            "([Lakeside Rule of Civil Procedure 301(A)](https://example.org/rules.pdf))",
            "([Lakeside Const. art. XIII, § 7(a)](https://example.org/const.pdf); *see* Hillside Code tit. 1, ch. 4, § 10)",
            "(Lakeside Const., at 12)",
            "(*Id.* at 83)",
        ):
            self.assertEqual(self.fails(ESSAY + f"\n{quoted} {citation}.\n"), set(), citation)
        for citation in ("", " (*Lake v. Hill*, 7 Am. Tribal Law 633 (2008))", " ([Lakeside laws](https://example.org/11))"):
            self.assertIn("11.11", self.fails(ESSAY + f"\n{quoted}{citation}.\n"), citation)
        self.assertIn("11.2", self.fails(ESSAY + f"\n{plain} (a keeper shall wait, § 4).\n"))

    def test_a_whole_alternative_can_have_one_note(self):
        self.provision.write_text('---\nnumber: "§ 99-101"\ntitle: Loans\n---\n\n```alternative A\nA resident may borrow a canoe.\n```\n\n```alternative B\n(a) A citizen may borrow a canoe.\n```\n', encoding="utf-8")
        text = NOTES.split("1. Subsection (a)")[0] + "1. Alternative A. Drafting choice. We found no source. A resident lives near the lake.\n"
        self.assertIn("11.5", self.fails(text + "2. Alternative B. Drafting choice. We found no source. A citizen owns the canoes.\n"))
        self.assertEqual(self.fails(text + "2. Alternative B, subsection (a). Drafting choice. We found no source. A citizen owns the canoes.\n"), set())

    def test_a_note_cites_by_link(self):
        note = '4. Subsection (d). Source. Adapted from Lakeside, where a borrower "may not keep a canoe past sunset." '
        for citation in ("[Lakeside Nation, Court Rule 4.410(C), p. 89 (Apr. 1, 2009)](src:lakeside-rule-4/adapted).", "[Lakeside Const. art. 2, p. 1](src:lakeside-const/adapted).", "[Lakeside Judicial Conduct Canon 3, p. 7](src:lakeside-canon-3/adapted).", "Hillside agrees. [Lakeside Code tit. 1, ch. 4, § 10, p. 5](src:lakeside-10/adapted)."):
            self.assertEqual(self.fails(NOTES.split("4. Subsection (d)")[0] + note + citation + "\n"), set(), citation)
        self.assertEqual(self.fails(NOTES.split("4. Subsection (d)")[0] + note + "[Lakeside Code](src:lakeside/adapted).\n"), {"11.6", "11.11"})

    def test_plain_uses_of_said_and_above_pass(self):
        for sentence in ("Nothing said in the meeting can be used later.", "Nothing said can be used if the case returns.", "Custom stands above its statutes.", "The keeper makes no such promise.", "A keeper may refuse such a loan.", "On June 1 the lake opens."):
            self.assertEqual(self.fails(ESSAY + f"\n{sentence}\n"), set(), sentence)
        self.assertIn("3.2", self.fails(ESSAY + "\nThe borrower returned said canoe.\n"))
        self.assertIn("5.5", self.fails(ESSAY + "\nThe rules above apply to a paddle.\n"))

    def test_our_words_outside_a_paragraph_are_tested(self):
        for words in ("## What a victim may ask", "| Version | What changes |\n| --- | --- |\n| A | The victim decides |", "> \u2139\ufe0f **Analysis.** In our judgment, the victim decides.", "::: analysis A Title\nIn our judgment, the victim decides.\n:::"):
            self.assertIn("3.9", self.fails(ESSAY + f"\n{words}\n"), words)
        self.assertNotIn("3.9", self.fails(ESSAY + "\n> The victim may speak first.\n"))

    def test_an_essay_can_pass(self):
        self.write(ESSAY)
        section = self.sign()
        self.assertEqual({result.outcome for result in section.results()}, {PASS})

    # These test the law alone.
    test_a_list_of_definitions_can_be_long = test_the_kit_on_the_website_is_current = test_every_script_rule_has_a_check = None


class Layout(unittest.TestCase):
    source = next((ROOT / "site/static/drafting-standards").glob("*.docx"))

    def broken(self, change):
        document = Document(self.source)
        change(document, next(paragraph for paragraph in document.paragraphs if paragraph.style.name == "Code Level 1"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.docx"
            document.save(path)
            return {rule for rule, _, _ in check_layout.check(path)}

    def test_the_standards_meet_part_10(self):
        self.assertEqual(check_layout.check(self.source), [])

    def test_each_break_is_caught(self):
        def size(document, text):
            text.runs[0].font.size = Pt(12)

        def typeface(document, text):
            text.runs[0].font.name = "Arial"

        def bold(document, text):
            text.runs[0].bold = True

        def struck(document, text):
            text.runs[0].font.strike = True

        def indent(document, text):
            text.paragraph_format.left_indent = Inches(1)

        def empty(document, text):
            text.insert_paragraph_before("")

        def left(document, text):
            text.alignment = WD_ALIGN_PARAGRAPH.LEFT

        def margin(document, text):
            document.sections[2].left_margin = Inches(1.25)

        def number(document, text):
            for run in document.sections[2].footer.paragraphs[0].runs:
                run._r.getparent().remove(run._r)

        for change, rule in ((size, "10.5"), (typeface, "10.4"), (bold, "4.6"), (struck, "4.6"), (indent, "10.7"), (empty, "10.8"), (left, "10.9"), (margin, "10.11"), (number, "10.11")):
            self.assertEqual(self.broken(change), {rule}, change.__name__)


if __name__ == "__main__":
    unittest.main()
