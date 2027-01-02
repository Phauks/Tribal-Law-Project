#!/usr/bin/env python3
"""Test the drafting standards, their checker and the documents made from them.

Each sentence the standards say passes must pass the checker, and each one they say fails must be caught by the rule it stands for, unless UNCAUGHT names it. The Word document on the website must carry the current revision date and every rule.
"""
import html
import re
import sys
import unittest
import zipfile
from xml.etree import ElementTree
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import check_commentary
import check_draft
from check_draft import Findings

ROOT = Path(__file__).resolve().parents[2]
STANDARDS = yaml.safe_load((ROOT / "content/drafting-standards/standards.yaml").read_text(encoding="utf-8"))
RULES = [rule for part in STANDARDS["parts"] for rule in part["rules"]]

# Sentences the wording patterns do not catch under their own rule, and what does catch them.
UNCAUGHT = {
    "1.6": "a reader",
    "1.7": "rule 1.5, as \"shall be\"",
    "2.2": "rule 1.4, as \"will\"",
    "2.3": "a reader",
    "2.8": "a reader",
    "3.1": "a reader",
    "5.2": "a reader",
    "6.3": "the structure check",
    "6.6": "the structure check",
    "6.7": "a reader",
    "8.1": "the grammar checker",
    "11.3": "a reader",
    "11.5": "the check of a commentary's notes",
    "11.6": "the check of a commentary's notes",
    "11.7": "a reader",
    "11.8": "a reader",
    "11.11": "the check of a commentary's illustrations",
    "11.13": "a reader",
}

GOOD = """---
number: "§ 99-101"
title: Borrowing a Canoe
alternatives: []
variables: [nation.council]
---

(a) A resident may borrow a canoe from the boathouse if the resident:

(1) is at least 16 years of age;

(2) signs the boathouse register; and

(3) returns the canoe before sunset.

(b) The keeper shall inspect a canoe not later than two days after a resident returns it.

(c) Except as provided in subsection (d), if a resident damages a canoe, the resident shall pay the {{nation.council}} the cost of the repair.

(d) Subsection (c) does not apply to damage that a storm causes.
"""

BAD = """---
number: "§ 99-102"
title: Purpose
alternatives: []
variables: []
---

(a) The resident shall return the canoe as provided in subsection (k).

(1) The keeper shall check the canoe.

The keeper shall lock the boathouse.
"""


def failures(text):
    found = Findings()
    check_draft.check_words(text, "example", found)
    check_draft.check_length([("example", text)], found)
    return {entry[1] for entry in found if entry[0] == "FAIL"}


def explanation(text, kind=None):
    """The rules that the checks for comments and essays find in a text."""
    found = Findings()
    check_commentary.check_wording(text, "example", found, STANDARDS["commentary_rules"]["as_written"])
    return {entry[1] for entry in found if kind in (None, entry[0])}


def structure(draft):
    found = Findings()
    head, body = check_draft.front_matter(draft)
    check_draft.check_structure(head, body, "section", found)
    return {entry[1] for entry in found if entry[0] == "FAIL"}


class Standards(unittest.TestCase):
    def test_passing_examples_pass(self):
        for rule in RULES:
            if "use" in rule:
                test = (lambda text: explanation(text, "FAIL")) if rule["number"].startswith("11.") else failures
                self.assertEqual(test(rule["use"]), set(), rule["number"])

    def test_failing_examples_are_caught(self):
        for rule in RULES:
            if "avoid" in rule:
                if rule["number"].startswith("11."):
                    caught = rule["number"] in explanation(rule["avoid"])
                else:
                    found = Findings()
                    check_draft.check_words(rule["avoid"], "example", found)
                    caught = rule["number"] in {entry[1] for entry in found}
                self.assertEqual(caught, rule["number"] not in UNCAUGHT, rule["number"])

    def test_sections(self):
        self.assertEqual(structure(GOOD), set())
        self.assertLessEqual({"5.3", "5.4", "5.5", "5.7"}, structure(BAD))

    def test_definitions(self):
        good = """---
number: "§ 99-103"
title: Definitions
alternatives: []
variables: []
---

In this division:

(a) "Canoe" means a narrow boat that a person moves with a paddle.

(b) "Keeper" means the person who runs the boathouse.
"""
        self.assertEqual(structure(good), set(), structure(good))
        self.assertIn("6.6", structure(good.replace("In this division:", "These words have these meanings:")))
        self.assertIn("6.6", structure(good.replace('"Keeper" means', "Keeper means")))
        self.assertIn("6.8", structure(good.replace('"Keeper" means', '"Canoe" means')))
        self.assertIn("6.4", structure(good.replace('"Canoe" means', '"Paddle" means')))
        self.assertIn("6.9", failures('"Canoe" has the meaning given in the federal boating law.'))

    def test_numbers_run_in_order(self):
        for index, part in enumerate(STANDARDS["parts"], 1):
            self.assertEqual(part["number"], index)
            self.assertEqual([rule["number"] for rule in part["rules"]], [f"{index}.{count}" for count in range(1, len(part["rules"]) + 1)])

    def test_every_source_is_listed(self):
        names = [source["name"] for source in STANDARDS["sources"]] + ["Our rule", "our rule", "our word list"]
        for rule in RULES:
            for source in re.split(r"; ", rule["source"]):
                self.assertTrue(any(name in source for name in names) or source.endswith("ours"), f"{rule['number']}: {source}")

    def test_the_sorting_for_comments(self):
        """Each rule of parts 1 to 10 is in one of the three groups, and the section for readers names the same rules."""
        groups = STANDARDS["commentary_rules"]
        numbers = [rule["number"] for part in STANDARDS["parts"] if part["number"] < 11 for rule in part["rules"]]
        self.assertEqual(sorted(number for group in groups.values() for number in group), sorted(numbers))

        def named(text):
            found = []
            for first, last in re.findall(r"(\d+\.\d+)(?: to (\d+\.\d+))?", text):
                start = numbers.index(first)
                found += numbers[start:numbers.index(last) + 1 if last else start + 1]
            return found

        section = next(section for section in STANDARDS["sections"] if section["id"] == "commentary")
        for group, words in (("as_written", "as written: "), ("law_only", "only the law: ")):
            paragraph = next(text for text in section["paragraphs"] if words in text)
            self.assertEqual(named(paragraph.split(words)[1]), groups[group], group)
        self.assertEqual([row[0].split(" ")[0] for row in section["table"]["rows"]], groups["changed"])
        titles = {rule["number"]: rule["title"] for rule in RULES}
        for row in section["table"]["rows"]:
            number, title = row[0].split(" ", 1)
            self.assertEqual(title, titles[number])

    def test_words_for_people(self):
        """Rule 3.9 lets the words stand in a quotation, and asks about a title."""
        self.assertIn("3.9", failures("The court shall tell the offender."))
        self.assertNotIn("3.9", explanation('The law says "the victim" (§ 9.06.107).'))
        self.assertEqual(explanation("The Crime Victims Fund pays the cost.", "READ") & {"3.9"}, {"3.9"})
        self.assertNotIn("3.9", explanation("The Crime Victims Fund pays the cost.", "FAIL"))

    def test_changed_rules(self):
        """What the law may not do and a comment may: ask a question, use parentheses, name a case in italics, and cite."""
        for text in ("Who decides?", "A court (or a panel) may decide.", "The court refused in *Green Tree Servicing, LLC v. Duncan* [@green-tree].", "The council acts under § DMR.1.3.120(b).", "The person may say what they saw.", "The report must be signed by the keeper within 10 days."):
            self.assertEqual(explanation(text, "FAIL") - {"2.1"}, set(), text)
        for text, rule in (("The keeper waits \u2014 then acts.", "4.4"), ("The **keeper** acts.", "4.6"), ("It doesn't matter.", "4.5"), ("The BIA wrote it.", "4.5"), ("A nation should copy it.", "11.10")):
            self.assertIn(rule, explanation(text, "FAIL"), text)

    def test_plain_type(self):
        """Rule 4.6 covers each way a draft can mark type, and leaves a placeholder and a section number alone."""
        for text, expected in (("The keeper shall *lock* it.", True), ("The keeper shall _lock_ it.", True), ("The keeper shall ~~lock~~ it.", True), ("The keeper shall <u>lock</u> it.", True), ("The {{nation.peacemaking_body}} shall meet under § 2-104.", False)):
            found = Findings()
            check_draft.check_words(text, "example", found)
            self.assertEqual("4.6" in {entry[1] for entry in found}, expected, text)

    def test_sample_section(self):
        found = Findings()
        for block in STANDARDS["sample"]["blocks"]:
            if "level" in block:
                check_draft.check_words(block["text"], "sample", found)
        self.assertEqual([entry for entry in found if entry[0] == "FAIL"], [])

    def test_type_sizes(self):
        """Rule 10.5: the document itself uses only the five sizes, here in half points."""
        folder = ROOT / "site/static/drafting-standards"
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        used = set()
        with zipfile.ZipFile(next(folder.glob("*.docx"))) as package:
            sizes = {}
            for style in ElementTree.fromstring(package.read("word/styles.xml")).iter(f"{namespace}style"):
                size = style.find(f"{namespace}rPr/{namespace}sz")
                sizes[style.get(f"{namespace}styleId")] = size is not None and size.get(f"{namespace}val")
            for name in package.namelist():
                if re.match(r"word/(document|header\d*|footer\d*)\.xml", name):
                    for paragraph in ElementTree.fromstring(package.read(name)).iter(f"{namespace}p"):
                        if any(text.text for text in paragraph.iter(f"{namespace}t")):
                            used.add(sizes[paragraph.find(f"{namespace}pPr/{namespace}pStyle").get(f"{namespace}val")])
                            used.update(size.get(f"{namespace}val") for size in paragraph.iter(f"{namespace}sz"))
        self.assertEqual(used, {"18", "22", "28", "40", "72"})

    def test_documents_match(self):
        folder = ROOT / "site/static/drafting-standards"
        names = sorted(path.name for path in folder.iterdir())
        self.assertEqual(names, [*(f"drafting-standards-{STANDARDS['revised']}.{kind}" for kind in ("docx", "pdf")), f"drafting-standards-tests-{STANDARDS['revised']}.zip"])
        with zipfile.ZipFile(folder / names[0]) as package:
            text = html.unescape(re.sub(r"<[^>]+>", "", package.read("word/document.xml").decode("utf-8")))

        def plain(value):
            return re.sub(r"[\s\u00a0]+", " ", value.translate({0x201C: '"', 0x201D: '"', 0x2018: "'", 0x2019: "'"}))

        text = plain(text)
        for rule in RULES:
            self.assertIn(plain(rule["rule"]), text, rule["number"])


if __name__ == "__main__":
    unittest.main()
