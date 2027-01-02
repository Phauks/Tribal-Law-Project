# Drafting standards

`standards.yaml` holds the rules each section of the model code has to meet: the rule, a sentence to use, a sentence to avoid, who tests it and its source. The page at `/drafting-standards`, the Word document, the PDF and the checker's tests all read this one file.

To change a rule:

1. Trevor approves the change. A rule is changed for every section, never set aside for one.
2. Edit `standards.yaml` and set `revised` to the day of the change. The standards carry a revision date and no version number (Trevor, Jan. 2, 2027).
3. If a script can test the rule, change `scripts/drafting_standards/check_draft.py` too, and run `python3 scripts/drafting_standards/test_standards.py`.
4. Write the two documents again with `python3 scripts/drafting_standards/build_documents.py site/static/drafting-standards`, and delete the ones with the old date. This needs python-docx, LibreOffice and pdftotext.

Cite a manual by its page or rule number and say what it asks in our own words. Name the problem a rule prevents for the reader, such as vague or padded wording, and not who or what might have written it (Trevor, Jan. 2, 2027). The word list behind rule 9.1 is in `check_draft.py`; it began from the lists in section 8 of the [style guide](../../docs/style-guide.md), which credits them.

Several of the manuals, the Uniform Law Commission's among them, are private copies.
