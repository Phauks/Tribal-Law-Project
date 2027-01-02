# Drafting standards

`standards.yaml` holds the rules each section of the model code, its commentary and the essays about it have to meet: the rule, a sentence to use, a sentence to avoid, who tests it and its source. The page at `/drafting-standards`, the Word document, the PDF and the checker's tests all read this one file.

To change a rule:

1. Trevor approves the change. A rule is changed for every section, never set aside for one.
2. Edit `standards.yaml` and set `revised` to the day of the change. The standards carry a revision date and no version number (Trevor, Jan. 2, 2027).
3. A new rule in parts 1 to 10 also goes into `commentary_rules`, which says whether it applies to comments, notes and essays.
4. If a script can test the rule, change `scripts/drafting_standards/check_draft.py` too, or `check_commentary.py` for part 11, and run `python3 scripts/drafting_standards/test_standards.py`.
5. Write the two documents and the test kit again with `python3 scripts/drafting_standards/build_documents.py site/static/drafting-standards` and `python3 scripts/drafting_standards/build_test_kit.py site/static/drafting-standards`, and delete the ones with the old date. This needs python-docx, LibreOffice and pdftotext.

## Testing a section, a commentary or an essay

`python3 scripts/drafting_standards/test_sections.py` tests every file in `content/provisions/` against every rule of parts 1 to 9, and every file in `content/commentary/` and every essay about the code against part 11 and the rules it applies. It gives each rule one of three results: pass, fail, or open, which means that a reader has to decide. The Checks workflow runs it on each pull request.

- **No exceptions.** One failed rule in any section, a draft included, fails the check. Only a flag from the grammar checker can be set aside, with the reason written in the review (rule 8.1).
- **A reader's answers are on file.** `--form` writes `reviews/<section>.yaml`. The reader answers each open rule there and cannot be the drafter. An answer never overrules the script.
- **A review covers the exact text that was read.** One changed word in the section, or a new revision date on the standards, ends it.
- **A commentary follows its section.** A change to the section also ends the review of its commentary.
- **An essay about the code says so.** Its front matter has `code_choice`, the number of the choice it explains, such as `code_choice: P1`. Essays without it, such as the legal history, keep the [style guide](../../docs/style-guide.md) alone (Trevor accepted this on Jan. 2, 2027).
- **A note has one form.** Under `## Source Note`, each numbered item begins with the part it explains and a label: `1. Subsection (a). Source. Adapted from [@key, § 12].` The labels are Source, In dispute and Drafting choice. With alternatives, begin with `Alternative A, subsection (b).`, or `Alternative A.` for one with no subsections; for a section with no subsections, `This section.` A citation is a key, such as `[@key, § 12]`, or a link whose words give the section, rule, article or page.
- **"Stable" means finished.** A section with that status needs every rule answered, a reading aloud, and the lead author's approval.
- **A missed error becomes a test.** When a reader finds something the script should have caught, add the sentence to `test_standards.py` and the pattern to `check_draft.py`.

`check_layout.py FILE.docx` tests a Word file against part 10 and rule 4.6. `test_framework.py` tests the tests. `build_test_kit.py FOLDER` packs the scripts and the rules into one zip file, which the page at `/drafting-standards` offers to drafters outside the project.

## Sources

Cite a manual by its page or rule number and say what it asks in our own words. Name the problem a rule prevents for the reader, such as vague or padded wording, and not who or what might have written it (Trevor, Jan. 2, 2027). The word list behind rule 9.1 is in `check_draft.py`; it began from the lists in section 8 of the [style guide](../../docs/style-guide.md), which credits them.

Several of the manuals, the Uniform Law Commission's among them, are private copies.
