#!/usr/bin/env python3
"""Test the drafting standards, their checker and the documents made from them.

Each sentence the standards say passes must pass the checker, and each one they say fails must be caught by the rule it stands for, unless UNCAUGHT names it. The Word document on the website must carry the current revision date and every rule.
"""
import html
import re
import sys
import unittest
import zipfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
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
    "8.1": "the grammar checker",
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

(b) The boathouse keeper shall inspect a canoe not later than two days after a resident returns it.

(c) Except as provided in subsection (d), if a resident damages a canoe, the resident shall pay the cost of the repair to the {{nation.council}}.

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


def structure(draft):
    found = Findings()
    head, body = check_draft.front_matter(draft)
    check_draft.check_structure(head, body, "section", found)
    return {entry[1] for entry in found if entry[0] == "FAIL"}


class Standards(unittest.TestCase):
    def test_passing_examples_pass(self):
        for rule in RULES:
            if "passes" in rule:
                self.assertEqual(failures(rule["passes"]), set(), rule["number"])

    def test_failing_examples_are_caught(self):
        for rule in RULES:
            if "fails" in rule:
                found = Findings()
                check_draft.check_words(rule["fails"], "example", found)
                caught = rule["number"] in {entry[1] for entry in found}
                self.assertEqual(caught, rule["number"] not in UNCAUGHT, rule["number"])

    def test_sections(self):
        self.assertEqual(structure(GOOD), set())
        self.assertLessEqual({"5.3", "5.4", "5.5", "5.7"}, structure(BAD))

    def test_numbers_run_in_order(self):
        for index, part in enumerate(STANDARDS["parts"], 1):
            self.assertEqual(part["number"], index)
            self.assertEqual([rule["number"] for rule in part["rules"]], [f"{index}.{count}" for count in range(1, len(part["rules"]) + 1)])

    def test_every_source_is_listed(self):
        names = [source["name"] for source in STANDARDS["sources"]] + ["Our rule", "our rule", "our watch list"]
        for rule in RULES:
            for source in re.split(r"; ", rule["source"]):
                self.assertTrue(any(name in source for name in names) or source.endswith("ours"), f"{rule['number']}: {source}")

    def test_documents_match(self):
        folder = ROOT / "site/static/drafting-standards"
        names = sorted(path.name for path in folder.iterdir())
        self.assertEqual(names, [f"drafting-standards-{STANDARDS['revised']}.{kind}" for kind in ("docx", "pdf")])
        with zipfile.ZipFile(folder / names[0]) as package:
            text = html.unescape(re.sub(r"<[^>]+>", "", package.read("word/document.xml").decode("utf-8")))

        def plain(value):
            return re.sub(r"[\s\u00a0]+", " ", value.translate({0x201C: '"', 0x201D: '"', 0x2018: "'", 0x2019: "'"}))

        text = plain(text)
        for rule in RULES:
            self.assertIn(plain(rule["rule"]), text, rule["number"])


if __name__ == "__main__":
    unittest.main()
