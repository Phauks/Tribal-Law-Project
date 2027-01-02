#!/usr/bin/env python3
"""Test every section of the model code, its commentary and the essays about it against the drafting standards, and say for each rule whether the text meets it.

A script decides the rules it can. A person decides the rest and records the answers in a review, one file per section, commentary or essay in content/drafting-standards/reviews/. A review names the exact text that was read: if the text or the standards change afterward, the answers no longer count and the section is read again.

Each rule ends in one of three results: PASS, FAIL, or OPEN, which means that a reader has not answered yet. The command fails if
  - any rule fails in any section, whatever the section's status; or
  - a section marked "stable" has an open rule, no reading aloud, or no approval by the lead author.

Usage:
  python3 test_sections.py                       every section in content/provisions/, its commentary in content/commentary/, and each essay in content/essays/ whose front matter has "code_choice"
  python3 test_sections.py SECTION.md ...        only these
  --form             write the review file a reader fills in, with the script's questions, and keep answers that still count
  --report FILE      write the results as a web page
  --grammar FOLDER   also run LanguageTool, unpacked in FOLDER (needs Java)
  --reviews FOLDER   read and write the reviews here instead
"""
import argparse
import collections
import datetime
import hashlib
import html
import re
import sys
from pathlib import Path

import yaml

import check_commentary
import check_draft

HERE = Path(__file__).resolve().parent
# In the kit that other drafters download, the standards and the sections sit beside this file.
KIT = (HERE / "standards.yaml").exists()
ROOT = HERE if KIT else HERE.parents[1]
SECTIONS = ROOT / ("sections" if KIT else "content/provisions")
COMMENTARY = ROOT / ("commentary" if KIT else "content/commentary")
ESSAYS = ROOT / ("essays" if KIT else "content/essays")
REVIEWS = ROOT / ("reviews" if KIT else "content/drafting-standards/reviews")
STANDARDS = yaml.safe_load((HERE / "standards.yaml" if KIT else ROOT / "content/drafting-standards/standards.yaml").read_text(encoding="utf-8"))
# Part 10 is about the page, not the words: check_layout.py tests it on the Word file.
RULES = {rule["number"]: rule for part in STANDARDS["parts"] if part["number"] < 10 for rule in part["rules"]}
# Part 11 and the rules it applies to a comment, a note or an essay. Rule 10.2 is the one rule of part 10 about a commentary's words.
APPLIED_AS_WRITTEN = STANDARDS["commentary_rules"]["as_written"]
APPLIED = APPLIED_AS_WRITTEN + STANDARDS["commentary_rules"]["changed"]
PART_11 = {rule["number"]: rule for part in STANDARDS["parts"] if part["number"] == 11 for rule in part["rules"]}
ESSAY_RULES = {**{number: rule for number, rule in RULES.items() if number in APPLIED and number != "7.3"}, **{number: rule for number, rule in PART_11.items() if number not in ("11.3", "11.4", "11.5", "11.6", "11.7", "11.8")}}
COMMENTARY_RULES = {**{number: rule for number, rule in RULES.items() if number in APPLIED}, "10.2": next(rule for part in STANDARDS["parts"] for rule in part["rules"] if rule["number"] == "10.2"), **{number: rule for number, rule in PART_11.items() if number != "11.12"}}
PASS, FAIL, OPEN = "PASS", "FAIL", "OPEN"
# Rules that only some sections can break: the words that bring a rule in, and what to say if the section has none of them.
DEFINES = (r"(?i)^title: .*\bdefinitions?\b|\"[^\"]+\"[^.]{0,40}\b(?:means?|includes?|has the meaning)\b", "The section defines no term.")
ONLY_IF = {
    "5.7": (r"(?i)\bpurposes?\b", "The section states no purpose."),
    **dict.fromkeys(("6.3", "6.4", "6.5", "6.6", "6.7", "6.8", "6.9"), DEFINES),
    **dict.fromkeys(("7.2", "7.3"), (r"```alternative", "The section has no alternatives.")),
    "7.6": (r"(?i)\brepeal", "The section repeals nothing."),
}
# The five steps of "How a Draft Is Checked" name these people.
PEOPLE = ("drafter", "reader", "read_aloud_by", "approved_by")

Result = collections.namedtuple("Result", "rule outcome notes")


class Section:
    kind, rules, only_if = "section", RULES, ONLY_IF

    def __init__(self, path, reviews, grammar=None):
        text = path.read_text(encoding="utf-8").replace("\u201c", "\"").replace("\u201d", "\"")
        self.name = path.stem
        self.head, self.body = check_draft.front_matter(re.sub(r"<!--.*?-->", "", text, flags=re.S))
        self.prepare(path)
        self.fingerprint = hashlib.sha256(" ".join(self.read_text().split()).encode()).hexdigest()
        self.review_path = reviews / f"{self.name}.yaml"
        self.review = yaml.safe_load(self.review_path.read_text(encoding="utf-8")) if self.review_path.exists() else {}
        self.problems = []
        found = check_draft.Findings()
        self.check(found)
        if grammar:
            for place, version in self.grammar_texts():
                check_draft.check_grammar(version, grammar, place, found)
        self.found = list(dict.fromkeys(found))

    def prepare(self, path):
        self.title = f"{self.head.get('number', self.name)}. {self.head.get('title', '')}"

    def read_text(self):
        """Everything a reader's answers depend on."""
        return f"{self.head.get('number')} {self.head.get('title')} {self.body}"

    def check(self, found):
        check_draft.check_structure(self.head, self.body, self.name, found)

    def grammar_texts(self):
        for letter, version in check_draft.versions(self.body)[0].items():
            yield f"{self.name} {letter}".strip(), re.sub(r"(?m)^\s*(?:\([0-9A-Za-z]{1,4}\)\s*)+", "", version)

    @property
    def current(self):
        """Whether the review was made on this text, under these standards."""
        return self.review.get("text") == self.fingerprint and str(self.review.get("standards")) == str(STANDARDS["revised"])

    def notes(self, kind, number):
        found = [entry[2:] for entry in self.found if entry[:2] == (kind, number)]
        return [(place.removeprefix(self.name).strip() or "section") + ": " + (f'"{text}": ' if text else "") + advice for place, text, advice in found]

    def false_alarm(self, note):
        """Only the grammar checker can be overruled, and only with a reason (step 2)."""
        return any(alarm.get("reason") and alarm.get("flag") and alarm["flag"] in note for alarm in self.review.get("false_alarms") or [])

    def results(self):
        self.problems = []
        if self.review and not self.current:
            self.problems.append("The text or the standards changed after the review, so its answers no longer count.")
        answers = self.review.get("answers") or {} if self.current else {}
        if self.current and self.review.get("reader") and self.review.get("reader") == self.review.get("drafter"):
            self.problems.append("The reader is the drafter. Step 3 needs a reader who did not write the draft.")
            answers = {}
        if not self.review.get("reader") and any(answer.get("meets") is not None for answer in answers.values()):
            self.problems.append("The review has answers and no reader's name.")
            answers = {}
        results = []
        for number, rule in self.rules.items():
            failures = [note for note in self.notes("FAIL", number) if not (number == "8.1" and self.false_alarm(note))]
            questions = self.notes("READ", number)
            if failures:
                results.append(Result(number, FAIL, failures))
                continue
            pattern, absent = self.only_if.get(number, ("", ""))
            if not questions and (rule["test"] == "Script" or not re.search(pattern, f"title: {self.head.get('title')}\n{self.read_text()}", re.M)):
                results.append(Result(number, PASS, [absent] if absent and rule["test"] != "Script" else []))
                continue
            answer = answers.get(number) or {}
            if number == "8.4" and self.current and self.review.get("read_aloud_by") and answer.get("meets") is not False:
                answer = {"meets": True}
            if answer.get("meets") is True:
                results.append(Result(number, PASS, [f"Read by {self.review.get('reader') or self.review.get('read_aloud_by')}"]))
            elif answer.get("meets") is False:
                results.append(Result(number, FAIL, [f"The reader: {answer.get('words') or 'no words quoted'}"]))
            else:
                results.append(Result(number, OPEN, questions or [rule["rule"]]))
        return self.finish(results)

    def finish(self, results):
        return results

    def blockers(self, results):
        """What stands between this section and "stable"."""
        missing = [f"{sum(result.outcome == OPEN for result in results)} rules have no answer from a reader"] if any(result.outcome == OPEN for result in results) else []
        signed = self.review if self.current else {}
        if not signed.get("read_aloud_by"):
            missing.append("no one has read it aloud")
        if signed.get("approved_by") != STANDARDS["author"]:
            missing.append("the lead author has not approved it")
        return missing

    def write_form(self):
        """The file a reader fills in. Answers that still count stay."""
        kept = (self.review.get("answers") or {}) if self.current else {}
        answers = {}
        for result in self.results():
            rule = self.rules[result.rule]
            # A rule that only the script found broken waits for the draft to be rewritten. Reading aloud has a line of its own, and rule 11.1 follows from the others.
            if result.rule in ("8.4", "11.1") or not kept.get(result.rule) and (result.outcome == PASS or result.outcome == FAIL and rule["test"] == "Script"):
                continue
            questions = self.notes("READ", result.rule)
            old = kept.get(result.rule) or {}
            answers[result.rule] = {"rule": rule["rule"], **({"look_at": questions} if questions else {}), "meets": old.get("meets"), "words": old.get("words")}
        form = {"section": self.name, "standards": str(STANDARDS["revised"]), "text": self.fingerprint, **{person: self.review.get(person) if self.current or person == "drafter" else None for person in PEOPLE}, "false_alarms": (self.review.get("false_alarms") or []) if self.current else [], "answers": answers}
        self.review_path.parent.mkdir(parents=True, exist_ok=True)
        heading = (
            f"# Review of {self.title}\n"
            "# For each rule, write \"meets: true\" or \"meets: false\". If false, quote the words that break the rule after \"words:\".\n"
            "# The reader must not be the drafter. Fill in read_aloud_by after reading the section aloud without stumbling.\n"
            "# Leave \"text\" and \"standards\" alone. They tie these answers to the exact text that was read.\n"
        )
        self.review_path.write_text(heading + yaml.safe_dump(form, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
        self.review = form


class Explanation(Section):
    """What a commentary and an essay share: part 11, and the rules it applies."""
    only_if = {}

    def grammar_texts(self):
        yield self.name, "\n\n".join(check_commentary.plain(paragraph) for paragraph in check_commentary.paragraphs(self.body))

    def finish(self, results):
        """Rule 11.1 is met when every rule from parts 1 to 10 is."""
        others = {result.outcome for result in results if not result.rule.startswith("11.")}
        outcome, note = (FAIL, "A rule of parts 1 to 10 fails.") if FAIL in others else (OPEN, "A rule of parts 1 to 10 needs a reader.") if OPEN in others else (PASS, None)
        return [Result("11.1", outcome, [note] if note else []) if result.rule == "11.1" else result for result in results]


class Commentary(Explanation):
    kind, rules = "commentary", COMMENTARY_RULES
    only_if = {
        "7.3": (r"```alternative|\{\{", "The section has no alternative or placeholder."),
        "11.6": (r"\)\. Source\. |This section\. Source\. ", "No note names a source."),
        "11.7": (r"\bIn dispute\. ", "No note names a dispute."),
        "11.8": (r"\bDrafting choice\. ", "No note names a drafting choice."),
    }

    def prepare(self, path):
        self.provision = None
        beside = path.parent.parent / SECTIONS.name / path.name
        if beside.exists():
            head, self.provision = check_draft.front_matter(re.sub(r"<!--.*?-->", "", beside.read_text(encoding="utf-8"), flags=re.S))
            self.title = f"Commentary on {head.get('number')}. {head.get('title')}"
        else:
            self.title = f"Commentary on {self.name}"
        self.name += "-commentary"

    def read_text(self):
        """A comment has to agree with its section, so a change to either one ends the review."""
        return f"{self.provision} {self.body}"

    def check(self, found):
        check_commentary.check_comment(self.body, self.provision, self.name, found, APPLIED_AS_WRITTEN)


class Essay(Explanation):
    kind, rules = "essay", ESSAY_RULES

    def prepare(self, path):
        self.title = str(self.head.get("title") or self.name)
        if not self.title.startswith("Essay"):
            self.title = f"Essay {self.head.get('code_choice', '')}: {self.title}"

    def read_text(self):
        return f"{self.head.get('title')} {self.body}"

    def check(self, found):
        check_commentary.check_essay(self.body, self.name, found, APPLIED_AS_WRITTEN)


def open_file(path, reviews, grammar):
    head, _ = check_draft.front_matter(path.read_text(encoding="utf-8"))
    return (Commentary if "provision" in head else Essay if "code_choice" in head else Section)(path, reviews, grammar)


def every_file():
    essays = [path for path in sorted(ESSAYS.glob("*.md")) if "code_choice" in check_draft.front_matter(path.read_text(encoding="utf-8"))[0]]
    return [*sorted(SECTIONS.glob("*.md")), *sorted(COMMENTARY.glob("*.md")), *essays]


def page(tested, grammar):
    """The results as one web page that needs nothing else."""
    words = {PASS: "Pass", FAIL: "Fail", OPEN: "Needs a reader"}
    out = []
    for section, results in tested:
        count = collections.Counter(result.outcome for result in results)
        blockers = section.blockers(results)
        verdict = "Does not meet the standards" if count[FAIL] else "Not finished" if blockers else "Meets the standards"
        out.append(f"<section><h2>{html.escape(section.title)}</h2><p class='verdict {FAIL if count[FAIL] else OPEN if blockers else PASS}'>{verdict}</p>")
        out.append(f"<p>{count[PASS]} pass, {count[FAIL]} fail, {count[OPEN]} need a reader.</p>")
        for problem in section.problems:
            out.append(f"<p>{html.escape(problem)}</p>")
        out.append("<table><thead><tr><th>Rule</th><th>Result</th><th>What the test found</th></tr></thead><tbody>")
        order = {FAIL: 0, OPEN: 1, PASS: 2}
        for result in sorted(results, key=lambda result: order[result.outcome]):
            notes = "".join(f"<li>{html.escape(note)}</li>" for note in result.notes)
            out.append(f"<tr><td>{result.rule} {html.escape(section.rules[result.rule]['title'])}</td><td class='{result.outcome}'>{words[result.outcome]}</td><td>{f'<ul>{notes}</ul>' if notes else ''}</td></tr>")
        out.append("</tbody></table></section>")
    style = "body{font:16px/1.5 'Atkinson Hyperlegible Next',system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#22201e;background:#fffaf5}h1,h2{color:#0f4c54;line-height:1.2}table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:.4rem .6rem;border-bottom:1px solid #e4d8cc}th{background:#f6eee6}td:first-child{width:16rem}td:nth-child(2){width:9rem;font-weight:700}ul{margin:0;padding-left:1.1rem}.PASS{color:#0f4c54}.FAIL{color:#9a3a12}.OPEN{color:#5a524c}.verdict{font-weight:700;font-size:1.15rem}@media(max-width:40rem){table,tbody,tr,td{display:block;width:auto!important}thead{display:none}td{border:0;padding:.1rem 0}tr{border-bottom:1px solid #e4d8cc;padding:.5rem 0}}"
    made = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"<!DOCTYPE html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Drafting standards test report</title><style>{style}</style><h1>Drafting Standards Test Report</h1><p>Standards revised {STANDARDS['revised']}. Tested {made}. Grammar checker: {'run' if grammar else 'not run'}.</p>{''.join(out)}</html>\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--form", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--grammar")
    parser.add_argument("--reviews", type=Path, default=REVIEWS)
    arguments = parser.parse_args()
    files = arguments.files or every_file()
    if not files:
        print("No sections to test yet.")
        return 0
    broken, tested = False, []
    for file in files:
        section = open_file(file, arguments.reviews, arguments.grammar)
        if arguments.form:
            section.write_form()
        results = section.results()
        tested.append((section, results))
        count = collections.Counter(result.outcome for result in results)
        blockers = section.blockers(results)
        status = section.head.get("status", "draft")
        print(f"{section.title} [{status}]: {count[PASS]} pass, {count[FAIL]} fail, {count[OPEN]} need a reader")
        for problem in section.problems:
            print(f"  {problem}")
        for result in results:
            if result.outcome == FAIL:
                for note in result.notes:
                    print(f"  FAIL {result.rule} {section.rules[result.rule]['title']}: {note}")
        if status == "stable" and blockers:
            print(f"  FAIL: marked stable, but {'; '.join(blockers)}")
        broken |= bool(count[FAIL]) or status == "stable" and bool(blockers)
        if arguments.form:
            print(f"  The review form is {section.review_path}")
    if arguments.report:
        arguments.report.write_text(page(tested, arguments.grammar), encoding="utf-8")
    print("A text breaks the standards." if broken else "No text breaks a rule that has been decided.")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
